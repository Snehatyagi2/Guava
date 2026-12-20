document.addEventListener("DOMContentLoaded", async () => {
  const LEVELS = ["off", "lite", "full", "ultra", "super_ultra"];
  const btn = document.getElementById("cycle");

  async function refresh() {
    const data = await chrome.storage.local.get(["guavaLevel"]);
    const level = LEVELS.includes(data.guavaLevel) ? data.guavaLevel : "off";
    btn.textContent = level === "off" ? "Mode: OFF" : `Mode: ${level[0].toUpperCase() + level.slice(1)}`;
  }

  btn.addEventListener("click", async () => {
    const data = await chrome.storage.local.get(["guavaLevel"]);
    const cur = LEVELS.includes(data.guavaLevel) ? data.guavaLevel : "off";
    const next = LEVELS[(LEVELS.indexOf(cur) + 1) % LEVELS.length];
    await chrome.storage.local.set({ guavaLevel: next });
    await refresh();
  });

  await refresh();
});
