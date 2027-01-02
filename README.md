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
- Optional animated, transcript-grounded diagrams for flowcharts, graphs,
  trees, stacks, and queues, with controls to step through cited moments.
- Built-in interactive BFS walkthrough and agent-architecture demo.
- GitHub follow and contact links for Jogender.
- Transcript parsing for timestamped text and WebVTT files.
- Timestamp links that jump the embedded video to the relevant moment.
- Optional client-side TinyASR transcription from a user-selected audio or
  video file.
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
  transcript text, upload a `.vtt` file, or choose an audio/video file for
  local transcription.
- TinyASR runs in the browser and downloads its pinned WebAssembly runtime and
  English/Russian/Ukrainian speech model from its upstream project on first
  use. Audio/video files the learner selects stay on the device; for video
  files, the browser captures the audio locally as the video plays. Only the
  resulting transcript is sent to the configured guide-generation provider
  when the learner submits the guide. TinyASR cannot transcribe directly from
  the YouTube link.
- The transcript is sent to the configured model provider; the YouTube URL is
  not sent to the model. By default, Ollama runs inference locally on the same
  machine as FlowFrame, so transcripts are not sent to a hosted model provider.
- Ollama must be running and have the selected model available. There is no
  automatic fallback to a hosted provider.
- Diagrams are only shown when the transcript supplies enough specific,
  timestamped evidence for a supported structure. They are not visual analysis
  of the video; if details are missing, FlowFrame keeps the text guide and
  explains why it could not draw a reliable diagram.
- Accounts, quizzes, payments, and broad support for every video type are
  outside the MVP.

## Run locally

Clone the MVP branch:

```sh
git clone --branch feat/tinyasr-video-file-audio https://github.com/jogender18/Flow-frame.git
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

### Troubleshooting Ollama on Windows

If `ollama run qwen2.5:7b` returns an error that `llama-server.exe` is missing,
Ollama's inference runner is missing from its installation. This is an Ollama
installation problem, not a FlowFrame or Qwen Code problem. Quit Ollama from
the system tray, then run the current official
[Ollama for Windows installer](https://ollama.com/download/windows) to repair
or update it. If the runner is still missing, uninstall Ollama from Windows
Installed apps and install it again. Do not delete `%USERPROFILE%\.ollama`,
which normally contains downloaded models.

Reopen Ollama and verify inference works before starting FlowFrame:

```powershell
ollama run qwen2.5:7b "Say hello in one short sentence."
```

The `cmake` command mentioned in some missing-runner errors is for building
Ollama from source; it is not required for a normal Windows installation.

To use Groq instead, set `FLOWFRAME_LLM_PROVIDER=groq` and `GROQ_API_KEY`.
Other hosted OpenAI-compatible providers require `FLOWFRAME_LLM_PROVIDER`,
`FLOWFRAME_LLM_BASE_URL`, `FLOWFRAME_LLM_MODEL`, and `FLOWFRAME_LLM_API_KEY`.
Keep hosted API keys in the server environment; do not add them to source
control.

Pasted transcripts need a timestamp at the start of each line:

```text
[00:00:12] Create a new project.
[00:00:24] Open the main source file.
```

The optional TinyASR path accepts browser-playable audio or video files up to
100 MB and 30 minutes. The user selects the audio language. For video input,
the browser plays the selected local file and captures its audio locally; the
video and audio are not uploaded. Transcription runs in a modern browser and
downloads roughly 32 MB of speech-model data plus the runtime from the upstream
project. Audio timestamps start at zero, so use media that matches the linked
video and starts at the same point. A YouTube link by itself cannot be
transcribed; FlowFrame does not retrieve or extract YouTube audio. The wasm
runtime and model files are served at a pinned revision from the
[TinyASR WebAssembly project](https://github.com/dkaraush/tinyasr) and its
[TelegramMessenger model collection](https://huggingface.co/TelegramMessenger/TinyASR)
([Apache-2.0 license](https://github.com/dkaraush/tinyasr/blob/388ffb2eb7d3ba39d9c6b39272f2d6a47b1dc454/LICENSE)).
The audio file is decoded and transcribed in the browser; only the resulting
transcript is sent to the configured guide-generation provider when the learner
submits the guide.

## Tests

Run the parser, generation, and route tests from the project root:

```sh
python -m unittest discover -s tests
node --test tests/test_tinyasr_transcript.js
```
