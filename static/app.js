const form = document.querySelector("#generate-form");
const generateButton = document.querySelector("#generate-button");
const loadingMessage = document.querySelector("#loading-message");
const transcriptFile = document.querySelector("#transcript_file");
const mediaFile = document.querySelector("#media_file");
const mediaFileName = document.querySelector("#media-file-name");
const audioLanguage = document.querySelector("#audio-language");
const transcribeButton = document.querySelector("#transcribe-button");
const transcriptionStatus = document.querySelector("#transcription-status");
let transcriptionWorker;

form?.addEventListener("submit", () => {
  generateButton.disabled = true;
  generateButton.querySelector("span:first-child").textContent = "Generating…";
  loadingMessage.hidden = false;
});

transcriptFile?.addEventListener("change", () => {
  const file = transcriptFile.files?.[0];
  if (file) {
    document.querySelector("#transcript_text").value = "";
    transcriptFile.closest(".upload-control").querySelector("strong").textContent = file.name;
  }
});

mediaFile?.addEventListener("change", () => {
  const file = mediaFile.files?.[0];
  mediaFileName.textContent = file?.name || "Choose an audio or video file";
  transcribeButton.disabled = !file;
  transcriptionStatus.hidden = true;
  transcriptionStatus.textContent = "";
});

transcribeButton?.addEventListener("click", async () => {
  const file = mediaFile.files?.[0];
  if (!file || transcribeButton.disabled) return;
  const isVideo =
    file.type.startsWith("video/") ||
    (!file.type.startsWith("audio/") &&
      /\.(avi|mkv|mov|mp4|mpeg|mpg|webm)$/i.test(file.name));
  const isAudio = file.type.startsWith("audio/") ||
    /\.(aac|flac|m4a|mp3|ogg|opus|wav)$/i.test(file.name);
  if (!isVideo && !isAudio) {
    showTranscriptionError("Choose a supported audio or video file.");
    return;
  }
  if (file.size > 100 * 1024 * 1024) {
    showTranscriptionError("Choose a file smaller than 100 MB.");
    return;
  }

  transcribeButton.disabled = true;
  generateButton.disabled = true;
  mediaFile.disabled = true;
  audioLanguage.disabled = true;
  transcriptionStatus.hidden = false;
  transcriptionStatus.classList.remove("transcription-error");
  transcriptionStatus.textContent = "Preparing audio in your browser…";

  try {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass || !window.OfflineAudioContext) {
      throw new Error("This browser does not support local audio decoding.");
    }
    const sourceAudio = isVideo
      ? await captureVideoAudio(file, AudioContextClass, (ratio) => {
          transcriptionStatus.textContent =
            `Extracting audio locally… ${Math.round(ratio * 100)}%`;
        })
      : await file.arrayBuffer();
    const context = new AudioContextClass();
    let decoded;
    try {
      decoded = await context.decodeAudioData(sourceAudio);
    } finally {
      await context.close();
    }
    if (decoded.duration > 30 * 60) {
      throw new Error("For this MVP, audio must be 30 minutes or shorter.");
    }

    const offline = new OfflineAudioContext(
      1,
      Math.ceil(decoded.duration * 16000),
      16000,
    );
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const audio = (await offline.startRendering()).getChannelData(0).slice();
    decoded = null;

    transcriptionWorker?.terminate();
    transcriptionWorker = new Worker(transcribeButton.dataset.workerUrl);
    transcriptionWorker.onmessage = (event) => {
      const message = event.data;
      if (message.type === "status") {
        transcriptionStatus.textContent = message.text;
      } else if (message.type === "progress") {
        transcriptionStatus.textContent =
          `Transcribing locally… ${Math.round(message.ratio * 100)}%`;
      } else if (message.type === "done") {
        try {
          document.querySelector("#transcript_text").value =
            window.TinyASRTranscript.wordsToTimestampedTranscript(message.words);
          if (transcriptFile) transcriptFile.value = "";
          transcriptionStatus.textContent =
            "Transcript ready. Review or edit it, then explain the tutorial.";
        } catch (error) {
          showTranscriptionError(error.message);
        }
        transcriptionWorker.terminate();
        transcriptionWorker = null;
        transcribeButton.disabled = false;
        generateButton.disabled = false;
        mediaFile.disabled = false;
        audioLanguage.disabled = false;
      } else if (message.type === "error") {
        transcriptionWorker?.terminate();
        transcriptionWorker = null;
        showTranscriptionError(message.text);
      }
    };
    transcriptionWorker.onerror = () => {
      transcriptionWorker?.terminate();
      transcriptionWorker = null;
      showTranscriptionError(
        "TinyASR could not start. Check your connection and try again.",
      );
    };
    transcriptionWorker.postMessage(
      { type: "transcribe", audio, language: audioLanguage.value },
      [audio.buffer],
    );
  } catch (error) {
    showTranscriptionError(error.message || "Could not prepare this audio file.");
  }
});

function showTranscriptionError(message) {
  transcriptionStatus.textContent = message;
  transcriptionStatus.hidden = false;
  transcriptionStatus.classList.add("transcription-error");
  transcribeButton.disabled = false;
  generateButton.disabled = false;
  mediaFile.disabled = false;
  audioLanguage.disabled = false;
}

async function captureVideoAudio(file, AudioContextClass, onProgress) {
  if (!window.MediaRecorder || !AudioContextClass.prototype.createMediaElementSource) {
    throw new Error("This browser cannot locally extract audio from video files. Try a supported audio file.");
  }

  const videoUrl = URL.createObjectURL(file);
  const video = document.createElement("video");
  video.preload = "metadata";
  video.playsInline = true;
  video.className = "visually-hidden";
  document.body.append(video);

  let context;
  let recorder;
  try {
    const metadataReady = new Promise((resolve, reject) => {
      video.addEventListener("loadedmetadata", resolve, { once: true });
      video.addEventListener(
        "error",
        () => reject(new Error("Your browser cannot play this video file.")),
        { once: true },
      );
    });
    video.src = videoUrl;
    video.load();
    await metadataReady;

    if (!Number.isFinite(video.duration) || video.duration <= 0) {
      throw new Error("Could not read the video duration.");
    }
    if (video.duration > 30 * 60) {
      throw new Error("For this MVP, video files must be 30 minutes or shorter.");
    }

    context = new AudioContextClass();
    await context.resume();
    const source = context.createMediaElementSource(video);
    const destination = context.createMediaStreamDestination();
    source.connect(destination);

    const mimeType = ["audio/webm;codecs=opus", "audio/mp4"].find(
      (type) => MediaRecorder.isTypeSupported?.(type),
    );
    recorder = mimeType
      ? new MediaRecorder(destination.stream, { mimeType })
      : new MediaRecorder(destination.stream);
    const chunks = [];

    const recordedAudio = new Promise((resolve, reject) => {
      recorder.addEventListener("dataavailable", (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      });
      recorder.addEventListener(
        "error",
        () => reject(new Error("Could not capture audio from this video.")),
        { once: true },
      );
      recorder.addEventListener(
        "stop",
        () => resolve(new Blob(chunks, { type: recorder.mimeType })),
        { once: true },
      );
      video.addEventListener(
        "timeupdate",
        () => {
          const ratio = video.currentTime / video.duration;
          if (Number.isFinite(ratio)) onProgress(Math.min(1, ratio));
        },
      );
      video.addEventListener(
        "ended",
        () => {
          if (recorder.state !== "inactive") recorder.stop();
        },
        { once: true },
      );
    });

    recorder.start(1000);
    await video.play();
    return await (await recordedAudio).arrayBuffer();
  } finally {
    if (recorder && recorder.state !== "inactive") recorder.stop();
    video.pause();
    video.removeAttribute("src");
    video.load();
    video.remove();
    if (context && context.state !== "closed") await context.close();
    URL.revokeObjectURL(videoUrl);
  }
}

document.querySelectorAll(".timestamp-button").forEach((button) => {
  button.addEventListener("click", () => {
    const player = document.querySelector("#video-player");
    if (!player) return;
    const timestamp = button.closest(".step-card").querySelector(".step-timestamp");
    const match = timestamp.value.trim().match(
      /^(?:(\d{1,2}):)?(\d{2}):(\d{2})(?:[.,](\d{1,3}))?$/,
    );
    if (!match || Number(match[2]) >= 60 || Number(match[3]) >= 60) {
      timestamp.setAttribute("aria-invalid", "true");
      timestamp.focus();
      return;
    }
    timestamp.removeAttribute("aria-invalid");
    const seconds =
      Number(match[1] || 0) * 3600 +
      Number(match[2]) * 60 +
      Number(match[3]) +
      Number(`0.${(match[4] || "").padEnd(3, "0")}`);
    const url = new URL(player.src);
    url.searchParams.set("start", Math.floor(seconds));
    player.src = url.toString();
  });
});

document.querySelectorAll(".remove-step").forEach((button) => {
  button.addEventListener("click", () => {
    const list = button.closest(".steps-list");
    button.closest(".step-card").remove();
    if (list.children.length) return;

    const emptyState = document.createElement("div");
    emptyState.className = "empty-state";
    const title = document.createElement("h3");
    title.textContent = "No steps left";
    const copy = document.createElement("p");
    copy.textContent = "Your guide is empty. Generate steps again whenever you are ready.";
    emptyState.append(title, copy);
    list.replaceWith(emptyState);
  });
});
