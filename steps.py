import json
import os
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

from transcripts import TranscriptCue, format_timestamp, parse_timestamp


MODEL = "qwen/qwen3.8-27b"
OLLAMA_MODEL = "qwen2.5:7b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OLLAMA_BASE_URL = "http://localhost:11434/v1"
SUPPORTED_PROVIDERS = {"groq", "ollama", "openai-compatible"}


class StepGenerationError(RuntimeError):
    pass


def _transcript_for_prompt(cues: Sequence[TranscriptCue]) -> str:
    return "\n".join(
        f"[{format_timestamp(cue.start)}] {cue.text}" for cue in cues
    )


def _normalized_text(value: str) -> str:
    return " ".join(value.split()).casefold()


def _generation_config(
    api_key: str | None = None,
) -> tuple[str, str, str, str | None]:
    provider = os.environ.get("FLOWFRAME_LLM_PROVIDER", "ollama").strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        options = ", ".join(sorted(SUPPORTED_PROVIDERS))
        raise StepGenerationError(
            f"Unsupported FLOWFRAME_LLM_PROVIDER. Choose one of: {options}."
        )

    model = os.environ.get("FLOWFRAME_LLM_MODEL", "").strip()
    if not model:
        if provider == "ollama":
            model = OLLAMA_MODEL
        elif provider == "groq":
            model = MODEL
        else:
            raise StepGenerationError(
                "Set FLOWFRAME_LLM_MODEL to the model name configured with your provider."
            )

    base_url = os.environ.get("FLOWFRAME_LLM_BASE_URL", "").strip()
    if not base_url:
        if provider == "groq":
            base_url = GROQ_BASE_URL
        elif provider == "ollama":
            base_url = OLLAMA_BASE_URL
        else:
            raise StepGenerationError(
                "Set FLOWFRAME_LLM_BASE_URL to your provider's OpenAI-compatible API base URL."
            )
    try:
        parsed_url = urlsplit(base_url)
        valid_url = (
            parsed_url.scheme in {"http", "https"}
            and parsed_url.hostname is not None
            and parsed_url.username is None
            and parsed_url.password is None
            and not parsed_url.query
            and not parsed_url.fragment
        )
    except ValueError:
        valid_url = False
    if not valid_url:
        raise StepGenerationError(
            "FLOWFRAME_LLM_BASE_URL must be an HTTP or HTTPS base URL without credentials, query, or fragment."
        )

    configured_key = api_key or os.environ.get("FLOWFRAME_LLM_API_KEY")
    if provider == "groq":
        configured_key = configured_key or os.environ.get("GROQ_API_KEY")
    if provider != "ollama" and not configured_key:
        if provider == "groq":
            raise StepGenerationError(
                "Set GROQ_API_KEY or FLOWFRAME_LLM_API_KEY for Groq."
            )
        raise StepGenerationError(
            "Set FLOWFRAME_LLM_API_KEY for the configured hosted provider."
        )

    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    return provider, model, endpoint, configured_key


def parse_generated_steps(
    response_text: str, cues: Sequence[TranscriptCue]
) -> list[dict[str, Any]]:
    if not isinstance(response_text, str):
        raise StepGenerationError("The model returned invalid JSON.")
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError as error:
        raise StepGenerationError("The model returned invalid JSON.") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("steps"), list):
        raise StepGenerationError("The model returned an unexpected step format.")
    if not payload["steps"]:
        raise StepGenerationError("The model did not find any actionable steps.")
    if len(payload["steps"]) > 20:
        raise StepGenerationError("The model returned too many steps; try a shorter transcript.")

    cues_by_time: dict[float, list[TranscriptCue]] = {}
    for cue in cues:
        cues_by_time.setdefault(round(cue.start, 3), []).append(cue)
    steps: list[dict[str, Any]] = []
    previous_time = -1.0

    for item in payload["steps"]:
        if not isinstance(item, dict):
            raise StepGenerationError("The model returned a malformed step.")
        title = item.get("title")
        explanation = item.get("explanation")
        timestamp = item.get("timestamp")
        excerpt = item.get("excerpt")
        if not all(
            isinstance(field, str) and field.strip()
            for field in (title, explanation, timestamp, excerpt)
        ):
            raise StepGenerationError("A generated step is missing a required field.")

        try:
            start = parse_timestamp(timestamp)
        except ValueError as error:
            raise StepGenerationError("A generated step has an invalid timestamp.") from error

        matching_cues = cues_by_time.get(round(start, 3))
        if not matching_cues or start < previous_time:
            raise StepGenerationError(
                "Generated timestamps must match transcript cues and stay in video order."
            )
        cue = next(
            (
                candidate
                for candidate in matching_cues
                if _normalized_text(excerpt) in _normalized_text(candidate.text)
            ),
            None,
        )
        if cue is None:
            raise StepGenerationError(
                "A generated excerpt was not found in its timestamped transcript cue."
            )

        steps.append(
            {
                "title": title.strip()[:100],
                "explanation": explanation.strip()[:400],
                "timestamp": format_timestamp(start),
                "seconds": start,
                "excerpt": excerpt.strip()[:500],
            }
        )
        previous_time = start

    return steps


def parse_generated_guide(
    response_text: str, cues: Sequence[TranscriptCue]
) -> dict[str, Any]:
    if not isinstance(response_text, str):
        raise StepGenerationError("The model returned invalid JSON.")
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError as error:
        raise StepGenerationError("The model returned invalid JSON.") from error

    summary = payload.get("summary") if isinstance(payload, dict) else None
    if not isinstance(summary, str) or not summary.strip():
        raise StepGenerationError("The model did not return a plain-language explanation.")

    return {
        "summary": summary.strip()[:800],
        "steps": parse_generated_steps(response_text, cues),
    }


def generate_guide(
    cues: Sequence[TranscriptCue], *, api_key: str | None = None
) -> dict[str, Any]:
    provider, model, endpoint, api_key = _generation_config(api_key)

    prompt = (
        "Explain this software tutorial transcript for a beginner, using only "
        "information explicitly supported by the transcript. First write a short, "
        "plain-language summary (2 to 4 sentences) that explains the main idea "
        "without jargon or invented details. Then create an ordered list of up to "
        "12 practical learning steps. Each step must have a short title, concise "
        "explanation, timestamp copied exactly from a cue start, and an exact "
        "supporting excerpt copied from the cue at that timestamp. Return only JSON "
        "with this shape: "
        '{"summary":"...","steps":[{"title":"...","explanation":"...",'
        '"timestamp":"HH:MM:SS.mmm","excerpt":"..."}]}\n\nTranscript:\n'
        f"{_transcript_for_prompt(cues)}"
    )
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Explain software tutorials for beginners using only "
                        "transcript evidence. Return a JSON object only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key and provider != "ollama":
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(
            request, timeout=300 if provider == "ollama" else 60
        ) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            error_payload = json.loads(error.read().decode("utf-8"))
            detail = error_payload.get("error", "")
            if isinstance(detail, dict):
                detail = detail.get("message", "")
            if not isinstance(detail, str):
                detail = ""
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            detail = ""
        message = f"{provider.title()} request failed ({error.code})."
        if detail:
            message = f"{message} {detail}"
        raise StepGenerationError(message) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise StepGenerationError(
            f"Could not reach the {provider} endpoint or the request timed out. "
            "Check the provider configuration and try again."
        ) from error
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, IndexError, TypeError) as error:
        raise StepGenerationError(f"{provider.title()} returned an unreadable response.") from error

    try:
        response_text = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise StepGenerationError(f"{provider.title()} returned no generated steps.") from error
    return parse_generated_guide(response_text, cues)
