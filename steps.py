import json
import os
import re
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


def _grounded_text(value: str, cues: Sequence[TranscriptCue]) -> bool:
    normalized = _normalized_text(value)
    if not normalized:
        return False
    needle = value.strip() if len(normalized) == 1 else normalized
    pattern = re.escape(needle).replace(r"\ ", r"\s+")
    return any(
        re.search(
            rf"(?<!\w){pattern}(?!\w)",
            cue.text,
            0 if len(normalized) == 1 else re.IGNORECASE,
        )
        for cue in cues
    )


def parse_visualization(
    value: Any, cues: Sequence[TranscriptCue]
) -> dict[str, Any] | None:
    supported_types = {"flowchart", "graph", "tree", "stack", "queue"}
    if not isinstance(value, dict):
        return None
    visualization_type = value.get("type")
    if not isinstance(visualization_type, str) or visualization_type not in supported_types:
        return None

    is_structure = visualization_type in {"stack", "queue"}
    max_nodes = 12 if visualization_type == "flowchart" else 8
    title = value.get("title")
    nodes = [] if is_structure else value.get("nodes")
    edges = [] if is_structure else value.get("edges")
    frames = value.get("frames")
    if (
        not isinstance(title, str)
        or not title.strip()
        or not isinstance(nodes, list)
        or (not is_structure and not 2 <= len(nodes) <= max_nodes)
        or not isinstance(edges, list)
        or (not is_structure and not edges)
        or len(edges) > 20
        or not isinstance(frames, list)
        or not 1 <= len(frames) <= 20
    ):
        return None

    node_ids: set[str] = set()
    node_labels: dict[str, str] = {}
    normalized_nodes: list[dict[str, str]] = []
    for node in nodes:
        if not isinstance(node, dict):
            return None
        node_id = node.get("id")
        label = node.get("label")
        if (
            not isinstance(node_id, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", node_id)
            or node_id in node_ids
            or not isinstance(label, str)
            or not label.strip()
            or len(label) > 20
            or not _grounded_text(label, cues)
        ):
            return None
        node_ids.add(node_id)
        node_labels[node_id] = label.strip()
        normalized_nodes.append({"id": node_id, "label": label.strip()})

    normalized_edges: list[dict[str, str]] = []
    for edge in edges:
        if not isinstance(edge, dict):
            return None
        source = edge.get("from")
        target = edge.get("to")
        citation = _visualization_citation(edge, cues)
        if (
            not isinstance(source, str)
            or not isinstance(target, str)
            or source not in node_ids
            or target not in node_ids
            or source == target
            or citation is None
            or (
                visualization_type in {"graph", "tree"}
                and (
                    not _grounded_text(node_labels[source], [citation[2]])
                    or not _grounded_text(node_labels[target], [citation[2]])
                )
            )
        ):
            return None
        normalized_edges.append({"from": source, "to": target})

    normalized_frames: list[dict[str, Any]] = []
    previous_time = -1.0
    for frame in frames:
        if not isinstance(frame, dict):
            return None
        active = [] if is_structure else frame.get("active", [])
        citation = _visualization_citation(frame, cues)
        if (
            not isinstance(active, list)
            or (not is_structure and not active)
            or any(
                not isinstance(node_id, str) or node_id not in node_ids
                for node_id in active
            )
            or citation is None
            or citation[0] < previous_time
            or any(
                not _grounded_text(node_labels[node_id], [citation[2]])
                for node_id in active
            )
        ):
            return None

        normalized_frame: dict[str, Any] = {
            "active": active,
            "caption": citation[1],
            "timestamp": format_timestamp(citation[0]),
            "seconds": citation[0],
            "excerpt": citation[1],
        }
        if is_structure:
            items = frame.get("items")
            if (
                not isinstance(items, list)
                or len(items) > 10
                or any(
                    not isinstance(item, str)
                    or not item.strip()
                    or len(item) > 20
                    or not _grounded_text(item, [citation[2]])
                    for item in items
                )
            ):
                return None
            normalized_frame["items"] = [item.strip() for item in items]
        normalized_frames.append(normalized_frame)
        previous_time = citation[0]

    return {
        "type": visualization_type,
        "title": title.strip()[:100],
        "nodes": normalized_nodes,
        "edges": normalized_edges,
        "frames": normalized_frames,
    }


def _visualization_citation(
    value: dict[str, Any], cues: Sequence[TranscriptCue]
) -> tuple[float, str, TranscriptCue] | None:
    timestamp = value.get("timestamp")
    excerpt = value.get("excerpt")
    if not isinstance(timestamp, str) or not isinstance(excerpt, str) or not excerpt.strip():
        return None
    try:
        start = parse_timestamp(timestamp)
    except ValueError:
        return None
    cue = next(
        (
            item
            for item in cues
            if round(item.start, 3) == round(start, 3)
            and _normalized_text(excerpt) in _normalized_text(item.text)
        ),
        None,
    )
    return (start, excerpt.strip()[:500], cue) if cue else None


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
        "visualization": parse_visualization(payload.get("visualization"), cues),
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
        "supporting excerpt copied from the cue at that timestamp. Also create an "
        "optional visualization only when the transcript explicitly supports it. "
        "Supported types are flowchart, graph, tree, stack, and queue. Use node "
        "labels and stack/queue item labels that appear verbatim in the transcript. "
        "Every edge and frame must include a timestamp copied from a cue start and "
        "an exact excerpt copied from that cue. For stack/queue frames include the "
        "current items in order; nodes, edges, and active may be omitted. If the "
        "transcript lacks enough evidence, set "
        "visualization to null. Return only JSON with this shape: "
        '{"summary":"...","steps":[{"title":"...","explanation":"...",'
        '"timestamp":"HH:MM:SS.mmm","excerpt":"..."}],'
        '"visualization":{"type":"graph","title":"...","nodes":['
        '{"id":"a","label":"A"},{"id":"b","label":"B"}],"edges":[{"from":"a","to":"b",'
        '"timestamp":"HH:MM:SS.mmm","excerpt":"..."}],"frames":['
        '{"active":["a"],"timestamp":"HH:MM:SS.mmm","excerpt":"..."}]}}\n\nTranscript:\n'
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
