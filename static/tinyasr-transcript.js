(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.TinyASRTranscript = api;
  }
})(globalThis, function () {
  function timestamp(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) {
      throw new Error("TinyASR returned an invalid word timestamp.");
    }
    const milliseconds = Math.floor(seconds * 1000);
    const hours = Math.floor(milliseconds / 3600000);
    const minutes = Math.floor((milliseconds % 3600000) / 60000);
    const wholeSeconds = Math.floor((milliseconds % 60000) / 1000);
    const fraction = milliseconds % 1000;
    return [hours, minutes, wholeSeconds]
      .map((part) => String(part).padStart(2, "0"))
      .join(":") + `.${String(fraction).padStart(3, "0")}`;
  }

  function wordsToTimestampedTranscript(words) {
    if (!Array.isArray(words) || words.length === 0) {
      throw new Error("TinyASR did not detect speech in this audio.");
    }

    const lines = [];
    let text = "";
    let start = null;
    const flush = () => {
      if (text.trim()) lines.push(`[${timestamp(start)}] ${text.trim()}`);
      text = "";
      start = null;
    };

    for (const word of words) {
      if (
        !word ||
        typeof word.text !== "string" ||
        !Number.isFinite(word.start) ||
        word.start < 0
      ) {
        throw new Error("TinyASR returned malformed timestamped words.");
      }
      const value = word.text.trim();
      if (!value || value === "\n" || value === "\n\n") {
        flush();
        continue;
      }

      const separator = text && !word.join ? " " : "";
      if (text && text.length + separator.length + value.length > 240) flush();
      if (start === null) start = word.start;
      text += `${text && !word.join ? " " : ""}${value}`;

      if (/[.!?。？！؟]$/.test(value)) flush();
    }
    flush();

    if (lines.length === 0) {
      throw new Error("TinyASR did not detect speech in this audio.");
    }
    return lines.join("\n");
  }

  return { wordsToTimestampedTranscript };
});
