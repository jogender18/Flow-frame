import json
import os
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

from transcripts import TranscriptCue, format_timestamp, parse_timestamp


MODEL = "gemini-3.5-flash-lite"
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
STEP_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "explanation": {"type": "string"},
                    "timestamp": {"type": "string"},
                    "excerpt": {"type": "string"},
                },
                "required": ["title", "explanation", "timestamp", "excerpt"],
            },
        }
    },
    "required": ["summary", "steps"],
}


class StepGenerationError(RuntimeError):
    pass


def _transcript_for_prompt(cues: Sequence[TranscriptCue]) -> str:
    return "\n".join(
        f"[{format_timestamp(cue.start)}] {cue.text}" for cue in cues
    )


def _normalized_text(value: str) -> str:
    return " ".join(value.split()).casefold()


def parse_generated_steps(
    response_text: str, cues: Sequence[TranscriptCue]
) -> list[dict[str, Any]]:
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError as error:
        raise StepGenerationError("Gemini returned invalid JSON.") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("steps"), list):
        raise StepGenerationError("Gemini returned an unexpected step format.")
    if not payload["steps"]:
        raise StepGenerationError("Gemini did not find any actionable steps.")
    if len(payload["steps"]) > 20:
        raise StepGenerationError("Gemini returned too many steps; try a shorter transcript.")

    cues_by_time: dict[float, list[TranscriptCue]] = {}
    for cue in cues:
        cues_by_time.setdefault(round(cue.start, 3), []).append(cue)
    steps: list[dict[str, Any]] = []
    previous_time = -1.0

    for item in payload["steps"]:
        if not isinstance(item, dict):
            raise StepGenerationError("Gemini returned a malformed step.")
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
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError as error:
        raise StepGenerationError("Gemini returned invalid JSON.") from error

    summary = payload.get("summary") if isinstance(payload, dict) else None
    if not isinstance(summary, str) or not summary.strip():
        raise StepGenerationError("Gemini did not return a plain-language explanation.")

    return {
        "summary": summary.strip()[:800],
        "steps": parse_generated_steps(response_text, cues),
    }


def generate_guide(
    cues: Sequence[TranscriptCue], *, api_key: str | None = None
) -> dict[str, Any]:
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise StepGenerationError(
            "Gemini is not configured. Set the GEMINI_API_KEY environment variable."
        )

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
            "model": MODEL,
            "input": prompt,
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": STEP_RESPONSE_SCHEMA,
            },
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        GEMINI_ENDPOINT,
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8")).get("error", {}).get(
                "message", ""
            )
        except (json.JSONDecodeError, UnicodeDecodeError):
            detail = ""
        message = f"Gemini request failed ({error.code})."
        if detail:
            message = f"{message} {detail}"
        raise StepGenerationError(message) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise StepGenerationError(
            "Could not reach the Gemini API or the request timed out. Try again."
        ) from error
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, IndexError, TypeError) as error:
        raise StepGenerationError("Gemini returned an unreadable response.") from error

    try:
        response_text = next(
            block["text"]
            for step in result["steps"]
            if step.get("type") == "model_output"
            for block in step.get("content", [])
            if block.get("type") == "text" and isinstance(block.get("text"), str)
        )
    except (AttributeError, KeyError, IndexError, TypeError, StopIteration) as error:
        raise StepGenerationError("Gemini returned no generated steps.") from error
    return parse_generated_guide(response_text, cues)
