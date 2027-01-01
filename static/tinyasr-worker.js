const REVISION = "388ffb2eb7d3ba39d9c6b39272f2d6a47b1dc454";
const BASE_URL = `https://raw.githubusercontent.com/dkaraush/tinyasr/${REVISION}`;
let exports;
let models;

function memory() {
  return new Uint8Array(exports.memory.buffer);
}

function readString(pointer) {
  if (!pointer) return "";
  const bytes = memory();
  let end = pointer;
  while (bytes[end]) end += 1;
  return new TextDecoder().decode(bytes.subarray(pointer, end));
}

function allocateBytes(bytes) {
  const pointer = exports.tinyasr_alloc(bytes.length);
  new Uint8Array(exports.memory.buffer, pointer, bytes.length).set(bytes);
  return [pointer, bytes.length];
}

async function fetchAsset(path, label, decompress = false) {
  postMessage({ type: "status", text: `Loading ${label}…` });
  const response = await fetch(`${BASE_URL}/${path}`, { mode: "cors", credentials: "omit" });
  if (!response.ok) {
    throw new Error(`Could not download ${label} (${response.status}).`);
  }
  let data = await response.arrayBuffer();
  if (decompress) {
    if (!self.DecompressionStream) {
      throw new Error("This browser cannot unpack the TinyASR model file.");
    }
    data = await new Response(
      new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip")),
    ).arrayBuffer();
  }
  return new Uint8Array(data);
}

async function loadModel() {
  if (models) return models;
  const [wasm, model, vad] = await Promise.all([
    fetchAsset("web/tinyasr.wasm", "TinyASR engine"),
    fetchAsset("models/en-ru-uk.tzf.gz", "TinyASR speech model (about 32 MB, first use only)", true),
    fetchAsset("models/silero_vad.onnx.gz", "speech detector", true),
  ]);
  postMessage({ type: "status", text: "Starting the on-device speech recognizer…" });
  const module = await WebAssembly.compile(wasm);
  const instance = await WebAssembly.instantiate(module, {
    env: { now: () => performance.now() / 1000 },
  });
  exports = instance.exports;

  const [modelPointer, modelLength] = allocateBytes(model);
  const [vadPointer, vadLength] = allocateBytes(vad);
  const errorPointer = exports.tinyasr_alloc(512);
  memory().fill(0, errorPointer, errorPointer + 512);
  const loadedModels = exports.tinyasr_load(
    modelPointer,
    modelLength,
    vadPointer,
    vadLength,
    errorPointer,
    512,
  );
  const error = readString(errorPointer);
  exports.tinyasr_dealloc(modelPointer, modelLength);
  exports.tinyasr_dealloc(vadPointer, vadLength);
  exports.tinyasr_dealloc(errorPointer, 512);
  if (!loadedModels) {
    throw new Error(error || "TinyASR could not load its speech model.");
  }
  models = loadedModels;
  return models;
}

function transcribe(model, audio, language) {
  const encodedLanguage = new TextEncoder().encode(`${language}\0`);
  const [languagePointer, languageLength] = allocateBytes(encodedLanguage);
  const errorPointer = exports.tinyasr_alloc(512);
  memory().fill(0, errorPointer, errorPointer + 512);
  const file = exports.tinyasr_file_new(
    model,
    languagePointer,
    1,
    errorPointer,
    512,
  );
  const error = readString(errorPointer);
  exports.tinyasr_dealloc(languagePointer, languageLength);
  exports.tinyasr_dealloc(errorPointer, 512);
  if (!file) throw new Error(error || "TinyASR could not start transcription.");

  const words = [];
  const collect = () => {
    for (let result = exports.tinyasr_file_next(file); result; result = exports.tinyasr_file_next(file)) {
      const decoded = JSON.parse(readString(result));
      if (!Array.isArray(decoded)) throw new Error("TinyASR returned invalid word data.");
      words.push(...decoded);
    }
  };
  return { file, words, collect };
}

self.onmessage = async (event) => {
  if (event.data?.type !== "transcribe") return;
  let file;
  try {
    const model = await loadModel();
    const audio = event.data.audio;
    if (!(audio instanceof Float32Array) || audio.length === 0) {
      throw new Error("The selected file did not contain usable audio.");
    }
    const transcription = transcribe(model, audio, event.data.language);
    file = transcription.file;
    const chunkSize = 80000;
    for (let offset = 0; offset < audio.length; offset += chunkSize) {
      const chunk = audio.subarray(offset, Math.min(offset + chunkSize, audio.length));
      const pointer = exports.tinyasr_alloc(chunk.length * 4);
      new Float32Array(exports.memory.buffer, pointer, chunk.length).set(chunk);
      exports.tinyasr_file_push(file, pointer, chunk.length);
      exports.tinyasr_dealloc(pointer, chunk.length * 4);
      transcription.collect();
      postMessage({
        type: "progress",
        ratio: Math.min(1, (offset + chunk.length) / audio.length),
      });
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    exports.tinyasr_file_finish(file);
    transcription.collect();
    if (transcription.words.length === 0) {
      throw new Error("TinyASR did not detect speech in this audio.");
    }
    postMessage({ type: "done", words: transcription.words });
  } catch (error) {
    postMessage({
      type: "error",
      text: error.message || "TinyASR could not transcribe this audio.",
    });
  } finally {
    if (file) exports.tinyasr_file_free(file);
  }
};
