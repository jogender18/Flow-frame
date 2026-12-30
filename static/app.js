const form = document.querySelector("#generate-form");
const generateButton = document.querySelector("#generate-button");
const loadingMessage = document.querySelector("#loading-message");
const transcriptFile = document.querySelector("#transcript_file");
const stepsList = document.querySelector(".steps-list");
const stepMap = document.querySelector("#step-map");

function jumpToStep(step) {
  const player = document.querySelector("#video-player");
  if (!player || !step) return;
  const timestamp = step.querySelector(".step-timestamp");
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
}

function updateStepMap() {
  if (!stepMap || !stepsList) return;
  const cards = [...stepsList.querySelectorAll(".step-card")];
  const items = [...stepMap.querySelectorAll(".step-map-item")];

  items.forEach((item, index) => {
    const card = cards[index];
    if (!card) {
      item.remove();
      return;
    }
    const title = card.querySelector(".step-title").value.trim();
    const timestamp = card.querySelector(".step-timestamp").value.trim();
    const button = item.querySelector(".step-map-node");
    button.dataset.stepIndex = index;
    button.setAttribute("aria-label", `Jump to step ${index + 1}: ${title} at ${timestamp}`);
    button.querySelector(".map-number").textContent = String(index + 1).padStart(2, "0");
    button.querySelector(".map-timestamp").textContent = timestamp;
    button.querySelector(".map-title").textContent = title;
  });

  if (cards.length === 0) {
    const emptyState = document.createElement("div");
    emptyState.className = "map-empty";
    emptyState.id = "map-empty";
    const icon = document.createElement("span");
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "↗";
    const copy = document.createElement("p");
    copy.textContent = "Your visual learning path is empty.";
    emptyState.append(icon, copy);
    stepMap.replaceWith(emptyState);
  }
}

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
  button.addEventListener("click", () => jumpToStep(button.closest(".step-card")));
});

stepMap?.addEventListener("click", (event) => {
  const button = event.target.closest(".step-map-node");
  if (!button) return;
  const card = stepsList?.querySelectorAll(".step-card")[Number(button.dataset.stepIndex)];
  jumpToStep(card);
});

stepsList?.addEventListener("input", updateStepMap);

document.querySelectorAll(".remove-step").forEach((button) => {
  button.addEventListener("click", () => {
    const list = button.closest(".steps-list");
    button.closest(".step-card").remove();
    updateStepMap();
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
