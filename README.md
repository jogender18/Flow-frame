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
- Optional client-side TinyASR transcription from a user-selected audio file.
- Clear loading, empty, and error states.
- Transcript-grounding checks: timestamps must match transcript cues, and
  excerpts must appear in the matching cue.

## Technology

- **App:** Python 3.10+, Flask, Jinja templates, vanilla JavaScript and CSS.
- **Generation:** Qwen 3.8 27B open-weight model, served by Groq.
- **Tests:** Python `unittest`.

## Privacy and current limitations

- The video is embedded from YouTube; FlowFrame does not download videos or
  scrape captions.
- Caption retrieval is not implemented. Learners must provide timestamped
  transcript text, upload a `.vtt` file, or choose an audio file for local
  transcription.
- TinyASR runs in the browser and downloads its pinned WebAssembly runtime and
  English/Russian/Ukrainian speech model from its upstream project on first
  use. The selected audio stays on the device; only the resulting transcript
  is sent to the configured guide-generation provider when the learner submits
  the guide. TinyASR cannot transcribe audio directly from the YouTube link.
- The transcript is sent to Groq for generation; the YouTube URL is not sent to
  the model.
- Generation requires a Groq API key and is unavailable if the Groq service is
  unavailable. There is no local-model fallback yet.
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

Set your Groq API key and start the app:

```sh
export GROQ_API_KEY="your-api-key"
flask --app app run --debug
```

Open <http://127.0.0.1:5000>. Keep the API key in your environment; do not add
it to source control.

Pasted transcripts need a timestamp at the start of each line:

```text
[00:00:12] Create a new project.
[00:00:24] Open the main source file.
```

The optional TinyASR path accepts browser-decodable audio up to 100 MB and 30
minutes. The user selects the audio language. It runs locally in a modern
browser; it downloads roughly 32 MB of speech-model data plus the runtime from
the upstream project. Audio starts at timestamp zero, so use audio that matches
the linked video and starts at the same point. The wasm runtime and model files
are served at a pinned revision from the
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
