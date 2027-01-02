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

document.querySelectorAll(".concept-visualization").forEach((container) => {
  initializeConceptVisualization(container);
});

function initializeConceptVisualization(container) {
  let data;
  try {
    data = JSON.parse(container.dataset.visualization);
  } catch {
    container.textContent = "The transcript-supported diagram could not be loaded.";
    return;
  }
  const title = document.createElement("p");
  title.className = "concept-title";
  title.textContent = data.title;
  const controls = document.createElement("div");
  controls.className = "concept-controls";
  const previousButton = createControlButton("Previous frame", "←");
  const playButton = createControlButton("Play animation", "Play");
  const nextButton = createControlButton("Next frame", "→");
  const frameNumber = document.createElement("span");
  frameNumber.className = "concept-frame-number";
  controls.append(previousButton, playButton, nextButton, frameNumber);

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("concept-diagram");
  svg.setAttribute("viewBox", "0 0 720 280");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", data.title);
  const caption = document.createElement("p");
  caption.className = "concept-caption";
  caption.setAttribute("aria-live", "polite");
  const jumpButton = createControlButton("Jump to this video moment", "Jump to video ↗");
  jumpButton.classList.add("concept-jump");
  if (container.dataset.demo === "true" || !document.querySelector("#video-player")) {
    jumpButton.hidden = true;
  }
  container.append(title, controls, svg, caption, jumpButton);
  if (data.frames.length < 2) playButton.disabled = true;

  let currentFrame = 0;
  let timer;
  const render = () => {
    const frame = data.frames[currentFrame];
    frameNumber.textContent =
      `Frame ${currentFrame + 1} of ${data.frames.length} · ${frame.timestamp}`;
    caption.textContent = frame.caption;
    jumpButton.dataset.seconds = String(frame.seconds);
    drawConceptFrame(svg, data, frame);
  };
  const stop = () => {
    window.clearInterval(timer);
    timer = undefined;
    playButton.textContent = "Play";
    playButton.setAttribute("aria-label", "Play animation");
  };
  const advance = (delta) => {
    currentFrame = (currentFrame + delta + data.frames.length) % data.frames.length;
    render();
  };

  previousButton.addEventListener("click", () => advance(-1));
  nextButton.addEventListener("click", () => advance(1));
  playButton.addEventListener("click", () => {
    if (timer) {
      stop();
      return;
    }
    playButton.textContent = "Pause";
    playButton.setAttribute("aria-label", "Pause animation");
    timer = window.setInterval(() => advance(1), 1800);
  });
  jumpButton.addEventListener("click", () => {
    const player = document.querySelector("#video-player");
    if (!player) return;
    const url = new URL(player.src);
    url.searchParams.set("start", Math.floor(Number(jumpButton.dataset.seconds)));
    player.src = url.toString();
  });
  render();
}

function createControlButton(label, text) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "concept-control";
  button.setAttribute("aria-label", label);
  button.textContent = text;
  return button;
}

function drawConceptFrame(svg, data, frame) {
  const namespace = "http://www.w3.org/2000/svg";
  const make = (tag, attributes = {}) => {
    const element = document.createElementNS(namespace, tag);
    for (const [name, value] of Object.entries(attributes)) {
      element.setAttribute(name, String(value));
    }
    return element;
  };
  const addText = (parent, text, x, y, className, maxWidth) => {
    const element = make("text", { x, y, class: className, "text-anchor": "middle" });
    if (maxWidth) {
      element.setAttribute("textLength", String(maxWidth));
      element.setAttribute("lengthAdjust", "spacingAndGlyphs");
    }
    element.textContent = text;
    parent.append(element);
  };
  svg.replaceChildren();

  const positions = new Map();
  if (data.type === "flowchart") {
    data.nodes.forEach((node, index) => {
      positions.set(node.id, {
        x: 100 + (index % 4) * 175,
        y: 65 + Math.floor(index / 4) * 90,
      });
    });
  } else {
    data.nodes.forEach((node, index) => {
      const angle = (2 * Math.PI * index) / data.nodes.length - Math.PI / 2;
      positions.set(node.id, {
        x: 360 + Math.cos(angle) * 205,
        y: 140 + Math.sin(angle) * 100,
      });
    });
  }

  if (["stack", "queue"].includes(data.type)) {
    drawStructureFrame(svg, data, frame, make, addText);
    return;
  }

  if (["flowchart", "tree"].includes(data.type)) {
    const definitions = make("defs");
    const marker = make("marker", {
      id: "concept-arrow",
      markerWidth: 8,
      markerHeight: 8,
      refX: 7,
      refY: 4,
      orient: "auto",
      markerUnits: "strokeWidth",
    });
    marker.append(make("path", { d: "M0 0 L8 4 L0 8 z", class: "concept-arrowhead" }));
    definitions.append(marker);
    svg.append(definitions);
  }

  for (const edge of data.edges) {
    const from = positions.get(edge.from);
    const to = positions.get(edge.to);
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const length = Math.hypot(dx, dy);
    const ux = dx / length;
    const uy = dy / length;
    const edgeOffset = Math.min(
      58 / Math.max(Math.abs(ux), 0.001),
      24 / Math.max(Math.abs(uy), 0.001),
    );
    svg.append(make("line", {
      x1: from.x + ux * edgeOffset,
      y1: from.y + uy * edgeOffset,
      x2: to.x - ux * edgeOffset,
      y2: to.y - uy * edgeOffset,
      class: "concept-edge",
      ...(data.type === "flowchart" || data.type === "tree"
        ? { "marker-end": "url(#concept-arrow)" }
        : {}),
    }));
  }

  const active = new Set(frame.active);
  for (const node of data.nodes) {
    const { x, y } = positions.get(node.id);
    const shape = make("rect", {
      x: x - 58, y: y - 24, width: 116, height: 48, rx: 12,
      class: `concept-node${active.has(node.id) ? " is-active" : ""}`,
    });
    svg.append(shape);
    addText(svg, node.label, x, y + 4, "concept-node-label", 100);
  }
}

function drawStructureFrame(svg, data, frame, make, addText) {
  const items = frame.items;
  if (!items.length) {
    addText(svg, `The ${data.type} is empty`, 360, 145, "concept-direction");
    return;
  }
  if (data.type === "queue") {
    const itemWidth = Math.min(90, (680 - (items.length - 1) * 8) / items.length);
    const startX = (720 - items.length * itemWidth - (items.length - 1) * 8) / 2;
    items.forEach((item, index) => {
      const x = startX + index * (itemWidth + 8) + itemWidth / 2;
      svg.append(make("rect", {
        x: x - itemWidth / 2, y: 112, width: itemWidth, height: 56, rx: 10,
        class: `concept-node${index === 0 ? " is-active" : ""}`,
      }));
      addText(svg, item, x, 145, "concept-node-label", Math.max(12, itemWidth - 8));
    });
    addText(svg, "FRONT", startX + itemWidth / 2, 95, "concept-direction");
    addText(svg, "REAR", startX + (items.length - 1) * (itemWidth + 8) + itemWidth / 2, 200, "concept-direction");
    return;
  }

  const itemHeight = Math.min(38, 210 / items.length);
  items.forEach((item, index) => {
    const y = 230 - (index + 1) * itemHeight;
    svg.append(make("rect", {
      x: 310, y, width: 100, height: itemHeight, rx: 8,
      class: `concept-node${index === items.length - 1 ? " is-active" : ""}`,
    }));
    addText(svg, item, 360, y + itemHeight / 2 + 4, "concept-node-label", 92);
  });
  addText(svg, "TOP", 360, Math.max(12, 225 - items.length * itemHeight), "concept-direction");
  addText(svg, "BOTTOM", 360, 255, "concept-direction");
}
