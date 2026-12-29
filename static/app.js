const form = document.querySelector("#generate-form");
const generateButton = document.querySelector("#generate-button");
const loadingMessage = document.querySelector("#loading-message");
const transcriptFile = document.querySelector("#transcript_file");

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
