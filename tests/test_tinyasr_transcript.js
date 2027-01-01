const assert = require("node:assert/strict");
const test = require("node:test");

const { wordsToTimestampedTranscript } = require("../static/tinyasr-transcript.js");

test("groups TinyASR words into timestamped sentences", () => {
  const transcript = wordsToTimestampedTranscript([
    { text: "Open", start: 1.25 },
    { text: "the", start: 1.5 },
    { text: "terminal.", start: 1.75 },
    { text: "Run", start: 4 },
    { text: "npm", start: 4.2 },
    { text: "install.", start: 4.5 },
  ]);

  assert.equal(
    transcript,
    "[00:00:01.250] Open the terminal.\n[00:00:04.000] Run npm install.",
  );
});

test("respects TinyASR joined words and flushes at line breaks", () => {
  const transcript = wordsToTimestampedTranscript([
    { text: "hello", start: 0 },
    { text: ",", start: 0.1, join: true },
    { text: "world", start: 0.2 },
    { text: "\n", start: 1 },
    { text: "again.", start: 2 },
  ]);

  assert.equal(
    transcript,
    "[00:00:00.000] hello, world\n[00:00:02.000] again.",
  );
});

test("rejects missing or malformed timestamped speech", () => {
  assert.throws(
    () => wordsToTimestampedTranscript([]),
    /did not detect speech/,
  );
  assert.throws(
    () => wordsToTimestampedTranscript([{ text: "hello", start: -1 }]),
    /malformed timestamped words/,
  );
});
