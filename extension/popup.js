document.addEventListener("DOMContentLoaded", async () => {
  const statusEl = document.getElementById("status");
  const savedEl = document.getElementById("saved");
  const toggleBtn = document.getElementById("toggle");

  async function refresh() {
    const data = await chrome.storage.local.get(["guavaActive", "totalSavedTokens"]);
    const active = Boolean(data.guavaActive);
    statusEl.textContent = active ? "ON" : "OFF";
    savedEl.textContent = String(data.totalSavedTokens || 0);
  }

  toggleBtn.addEventListener("click", async () => {
    const data = await chrome.storage.local.get(["guavaActive"]);
    await chrome.storage.local.set({ guavaActive: !Boolean(data.guavaActive) });
    await refresh();
  });

  await refresh();
});
