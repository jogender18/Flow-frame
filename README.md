# FlowFrame

Turn a tutorial transcript into a plain-language explanation and editable,
timestamped learning steps.

FlowFrame embeds YouTube videos but does not download them or scrape captions.
Provide a timestamped transcript directly or upload a WebVTT (`.vtt`) caption
file. The transcript is sent to Groq to generate an explanation and steps; the
YouTube video URL is not sent to the model. Generated timestamps must match
transcript cue times, and each supporting excerpt must appear in the supplied
transcript.
Step generation uses Qwen 3.8 27B, an open-weight model hosted by Groq.

## Requirements

- Python 3.10+
- A Groq API key

## Run locally

```sh
python -m venv .venv
# Git Bash on Windows:
source .venv/Scripts/activate
# macOS or Linux:
# source .venv/bin/activate
pip install -r requirements.txt
export GROQ_API_KEY="your-api-key"
flask --app app run --debug
```

Open <http://127.0.0.1:5000>.

Pasted transcripts must include a timestamp at the beginning of each line,
for example:

```text
[00:00:12] Create a new project.
[00:00:24] Open the main source file.
```

If a transcript has no timestamps, FlowFrame explains that it cannot create
reliable jump points instead of making up times. When captions are unavailable
through a permitted method, paste the transcript or upload the video's `.vtt`
caption file.

## Tests

```sh
python -m unittest discover -s tests
```
