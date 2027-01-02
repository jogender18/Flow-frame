# FlowFrame

**Make video tutorials easier to understand and follow.**

FlowFrame turns a tutorial transcript into a plain-language explanation and an
editable, timestamped learning guide. Learners can watch the video, understand
the main idea, and jump to the exact moments that support each step.

## The problem

Tutorial videos are useful, but it can be hard to keep track of unfamiliar
ideas, actions, and timestamps while watching. Rewinding and taking notes
interrupts the learning process.

## How FlowFrame works

1. Add a YouTube video link.
2. Paste a timestamped transcript or upload a WebVTT (`.vtt`) caption file.
3. FlowFrame creates a beginner-friendly explanation and ordered steps.
4. Watch the video beside the guide, jump to a step's timestamp, then edit or
   remove steps as needed.

Each step includes a short title, explanation, timestamp, and supporting
transcript excerpt.

## MVP features

- Responsive interface for desktop and mobile.
- Plain-language overview followed by editable learning steps.
- Transcript parsing for timestamped text and WebVTT files.
- Timestamp links that jump the embedded video to the relevant moment.
- Clear loading, empty, and error states.
- Transcript-grounding checks: timestamps must match transcript cues, and
  excerpts must appear in the matching cue.

## Technology

- **App:** Python 3.10+, Flask, Jinja templates, vanilla JavaScript and CSS.
- **Generation:** Local Ollama by default, with hosted OpenAI-compatible
  providers available through environment configuration.
- **Tests:** Python `unittest`.

## Privacy and current limitations

- The video is embedded from YouTube; FlowFrame does not download videos or
  scrape captions.
- Caption retrieval is not implemented. Learners must provide timestamped
  transcript text or a `.vtt` file.
- The transcript is sent to the configured model provider; the YouTube URL is
  not sent to the model. With Ollama, inference runs on the machine hosting
  FlowFrame. With a hosted provider, review that provider's data-retention terms.
- Ollama must be running and have the selected model available. There is no
  automatic fallback to a hosted provider.
- Accounts, quizzes, payments, and broad support for every video type are
  outside the MVP.

## Run locally

Clone the MVP branch:

```sh
git clone --branch flowframe/mvp https://github.com/jogender18/Flow-frame.git
cd Flow-frame
```

Create and activate a virtual environment, then install dependencies:

```sh
py -m venv .venv
# Git Bash on Windows:
source .venv/Scripts/activate
# macOS or Linux:
# source .venv/bin/activate
python -m pip install -r requirements.txt
```

Pull the local Ollama model once, then start FlowFrame. Ollama uses
`http://localhost:11434/v1` by default and needs no API key:

```sh
ollama pull qwen2.5:7b
export FLOWFRAME_LLM_PROVIDER=ollama
export FLOWFRAME_LLM_MODEL="qwen2.5:7b"
flask --app app run --debug
```

Open <http://127.0.0.1:5000>. Ollama must be running on the same machine as
FlowFrame.

On Windows PowerShell, set the provider variables for the current terminal
before starting Flask:

```powershell
$env:FLOWFRAME_LLM_PROVIDER = "ollama"
$env:FLOWFRAME_LLM_MODEL = "qwen2.5:7b"
flask --app app run --debug
```

For a deployed app, set `FLOWFRAME_LLM_PROVIDER=openai-compatible` and configure
the hosted provider's OpenAI-compatible endpoint, model name, and server-side
API key. For example, with OpenRouter:

```sh
export FLOWFRAME_LLM_PROVIDER=openai-compatible
export FLOWFRAME_LLM_BASE_URL="https://openrouter.ai/api/v1"
export FLOWFRAME_LLM_MODEL="provider/model"
export FLOWFRAME_LLM_API_KEY="your-api-key"
```

Replace the model placeholder with a model ID available from your provider.
Keep the API key on the server; never put it in browser code or commit it.

Groq remains available if explicitly selected:

```sh
export FLOWFRAME_LLM_PROVIDER=groq
export GROQ_API_KEY="your-api-key"
```

The provider defaults to local Ollama if `FLOWFRAME_LLM_PROVIDER` is unset.
You can override the model with `FLOWFRAME_LLM_MODEL`.

If Ollama reports that `llama-server.exe` is missing on Windows, repair or
reinstall Ollama using the
[official Windows installer](https://ollama.com/download/windows). Do not
delete `%USERPROFILE%\.ollama`, which normally contains downloaded models.
Verify Ollama first with `ollama run qwen2.5:7b`. A YouTube link alone cannot
be transcribed; FlowFrame does not retrieve or extract YouTube audio.

Pasted transcripts need a timestamp at the start of each line:

```text
[00:00:12] Create a new project.
[00:00:24] Open the main source file.
```

## Tests

Run the parser, generation, and route tests from the project root:

```sh
python -m unittest discover -s tests
```
