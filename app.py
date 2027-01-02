import re
from urllib.parse import parse_qs, urlparse

from flask import Flask, render_template, request
from werkzeug.utils import secure_filename

from steps import StepGenerationError, generate_guide
from transcripts import TranscriptError, parse_transcript


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
DEMO_VISUALIZATION = {
    "type": "graph",
    "title": "Breadth-first search: visit neighbors level by level",
    "nodes": [
        {"id": "a", "label": "A"},
        {"id": "b", "label": "B"},
        {"id": "c", "label": "C"},
        {"id": "d", "label": "D"},
        {"id": "e", "label": "E"},
    ],
    "edges": [
        {"from": "a", "to": "b"},
        {"from": "a", "to": "c"},
        {"from": "b", "to": "d"},
        {"from": "c", "to": "e"},
    ],
    "frames": [
        {
            "active": ["a"],
            "caption": "Start at A and add it to the queue.",
            "timestamp": "00:00:05.000",
            "seconds": 5,
            "excerpt": "Start at node A and add it to the queue.",
        },
        {
            "active": ["b", "c"],
            "caption": "Visit A's neighbors B and C.",
            "timestamp": "00:00:10.000",
            "seconds": 10,
            "excerpt": "From A, visit neighbors B and C.",
        },
        {
            "active": ["d"],
            "caption": "Continue outward from B to D.",
            "timestamp": "00:00:15.000",
            "seconds": 15,
            "excerpt": "Next, visit D from B.",
        },
        {
            "active": ["e"],
            "caption": "Continue outward from C to E.",
            "timestamp": "00:00:20.000",
            "seconds": 20,
            "excerpt": "Then visit E from C.",
        },
    ],
}


def youtube_video_id(value: str) -> str | None:
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in _YOUTUBE_HOSTS:
        return None

    if parsed.hostname == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    elif parsed.path == "/watch":
        candidate = parse_qs(parsed.query).get("v", [""])[0]
    else:
        segments = [segment for segment in parsed.path.split("/") if segment]
        candidate = segments[1] if len(segments) >= 2 and segments[0] in {
            "embed",
            "shorts",
            "live",
        } else ""
    return candidate if _YOUTUBE_ID.fullmatch(candidate) else None


def _render_page(
    *,
    video_url: str = "",
    video_id: str | None = None,
    transcript_text: str = "",
    summary: str | None = None,
    steps: list[dict] | None = None,
    visualization: dict | None = None,
    error: str | None = None,
):
    return render_template(
        "index.html",
        video_url=video_url,
        video_id=video_id,
        transcript_text=transcript_text,
        summary=summary,
        steps=steps or [],
        visualization=visualization,
        demo_visualization=DEMO_VISUALIZATION,
        error=error,
    )


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return _render_page()

    video_url = request.form.get("video_url", "").strip()
    video_id = youtube_video_id(video_url)
    if not video_id:
        return _render_page(
            video_url=video_url,
            error="Enter a valid YouTube video link.",
        )

    transcript_text = request.form.get("transcript_text", "").strip()
    transcript_file = request.files.get("transcript_file")
    is_vtt = False
    if transcript_file and transcript_file.filename:
        if not secure_filename(transcript_file.filename).lower().endswith(".vtt"):
            return _render_page(
                video_url=video_url,
                video_id=video_id,
                transcript_text=transcript_text,
                error="Upload a WebVTT caption file with a .vtt extension.",
            )
        try:
            transcript_text = transcript_file.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return _render_page(
                video_url=video_url,
                video_id=video_id,
                error="The .vtt file must use UTF-8 text encoding.",
            )
        is_vtt = True

    if not transcript_text:
        return _render_page(
            video_url=video_url,
            video_id=video_id,
            error=(
                "No usable transcript was provided. FlowFrame does not scrape "
                "YouTube captions or download videos; paste a timestamped "
                "transcript or upload a .vtt file."
            ),
        )

    try:
        cues = parse_transcript(transcript_text, is_vtt=is_vtt)
        guide = generate_guide(cues)
    except (TranscriptError, StepGenerationError) as error:
        return _render_page(
            video_url=video_url,
            video_id=video_id,
            transcript_text=transcript_text if not is_vtt else "",
            error=str(error),
        )

    return _render_page(
        video_url=video_url,
        video_id=video_id,
        summary=guide["summary"],
        steps=guide["steps"],
        visualization=guide.get("visualization"),
    )


@app.errorhandler(413)
def file_too_large(_error):
    return _render_page(error="The transcript file is too large. Maximum size is 2 MB."), 413


if __name__ == "__main__":
    app.run()
