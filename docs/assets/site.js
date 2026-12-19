"use strict";

const copy = document.querySelector("[data-copy]");
const status = document.querySelector(".copy-status");
if (copy && status && navigator.clipboard) {
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    const commands = document.getElementById(copy.dataset.copy);
    try {
      await navigator.clipboard.writeText(commands.textContent);
      status.textContent = "Commands copied.";
    } catch {
      status.textContent = "Copy unavailable. Select the commands to copy them.";
    }
  });
}
