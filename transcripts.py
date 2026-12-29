import html
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TranscriptCue:
    start: float
    end: float
    text: str


class TranscriptError(ValueError):
    pass


_TIME_PATTERN = r"(?:\d{1,2}:)?\d{2}:\d{2}(?:[.,]\d{1,3})?"
_TIME_COMPONENTS = re.compile(
    r"^(?:(\d{1,2}):)?(\d{2}):(\d{2})(?:[.,](\d{1,3}))?$"
)
_CUE_TIMING = re.compile(
    rf"^\s*(?P<start>{_TIME_PATTERN})\s+-->\s+"
    rf"(?P<end>{_TIME_PATTERN})(?:\s+.*)?$"
)
_TEXT_TIMING = re.compile(
    rf"^\s*\[?(?P<time>{_TIME_PATTERN})\]?"
    r"(?:\s*[-|]\s*|\s+)(?P<text>\S.*)$"
)
_TAG = re.compile(r"<[^>]*>")


def parse_timestamp(value: str) -> float:
    match = _TIME_COMPONENTS.fullmatch(value.strip())
    if not match:
        raise TranscriptError(f"Invalid timestamp: {value}")

    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    if minutes >= 60 or seconds >= 60:
        raise TranscriptError(f"Invalid timestamp: {value}")
    milliseconds = (match.group(4) or "").ljust(3, "0")
    return hours * 3600 + minutes * 60 + seconds + int(milliseconds or 0) / 1000


def format_timestamp(value: float) -> str:
    milliseconds = round(value * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{milliseconds:03}"


def _clean_text(value: str) -> str:
    value = _TAG.sub("", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def parse_transcript(value: str, *, is_vtt: bool = False) -> list[TranscriptCue]:
    if not value or not value.strip():
        raise TranscriptError("The transcript is empty.")

    cues = _parse_vtt(value) if is_vtt else _parse_timestamped_text(value)
    if not cues:
        raise TranscriptError(
            "No timestamped transcript cues were found. Paste lines beginning "
            "with a timestamp (for example, [00:01:12] ...), or upload a .vtt file."
        )

    return sorted(cues, key=lambda cue: cue.start)


def _parse_vtt(value: str) -> list[TranscriptCue]:
    cues: list[TranscriptCue] = []
    for block in re.split(r"\r?\n\s*\r?\n", value.strip()):
        lines = block.splitlines()
        if not lines or lines[0].strip().startswith(
            ("WEBVTT", "NOTE", "STYLE", "REGION")
        ):
            continue

        timing_index = next(
            (index for index, line in enumerate(lines) if "-->" in line), None
        )
        if timing_index is None:
            continue

        match = _CUE_TIMING.fullmatch(lines[timing_index])
        if not match:
            continue

        text = _clean_text(" ".join(lines[timing_index + 1 :]))
        if not text:
            continue

        start = parse_timestamp(match.group("start"))
        end = parse_timestamp(match.group("end"))
        if end < start:
            continue
        cues.append(TranscriptCue(start=start, end=end, text=text))
    return cues


def _parse_timestamped_text(value: str) -> list[TranscriptCue]:
    cues: list[TranscriptCue] = []
    for line in value.splitlines():
        match = _TEXT_TIMING.fullmatch(line)
        if not match:
            continue

        start = parse_timestamp(match.group("time"))
        text = _clean_text(match.group("text"))
        if text:
            cues.append(TranscriptCue(start=start, end=start, text=text))
    return cues
