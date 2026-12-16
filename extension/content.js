(() => {
  if (document.getElementById("guava-pill")) return;

  let guavaActive = false;
  let totalSavedTokens = 0;

  const FILLER_REGEXES = [
    /\b(?:could you please|can you please|would you please|please)\b/gi,
    /\b(?:hi|hello|hey)\s+(?:there|ai|assistant|chatgpt|claude|gemini)[,!.\s]*/gi,
    /\b(?:thank you so much|thanks in advance|thank you|thanks)[!.\s]*/gi,
    /\b(?:i would like you to|i want you to)\b/gi,
  ];

  function estimateTokens(text) {
    if (!text) return 0;
    const chunks = text.match(/[A-Za-z0-9_]+|[^\s\w]|\n/g) || [];
    return Math.max(1, Math.ceil(chunks.length * 1.1));
  }

  function minifyText(text) {
    const parts = text.split(/(```[\s\S]*?```)/g);
    return parts
      .map((part, idx) => {
        if (idx % 2 === 1) return part;
        let out = part;
        for (const re of FILLER_REGEXES) out = out.replace(re, "");
        return out.replace(/[ \t]+/g, " ").replace(/\n{3,}/g, "\n\n").trim();
      })
      .filter(Boolean)
      .join("\n");
  }

  function findChatInput() {
    return (
      document.querySelector('textarea#prompt-textarea') ||
      document.querySelector('div[contenteditable="true"][role="textbox"]') ||
      document.querySelector('rich-textarea div[contenteditable="true"]') ||
      document.querySelector("textarea")
    );
  }

  function getInputText(el) {
    if (!el) return "";
    return el.tagName === "TEXTAREA" ? el.value : el.innerText || "";
  }

  function setInputText(el, value) {
    if (!el) return;
    if (el.tagName === "TEXTAREA") {
      el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    } else {
      el.innerText = value;
      el.dispatchEvent(new InputEvent("input", { bubbles: true }));
    }
  }

  const pill = document.createElement("div");
  pill.id = "guava-pill";
  pill.innerHTML = `
    <button id="guava-toggle-btn" type="button">Guava: OFF</button>
    <button id="guava-compress-btn" type="button">Minify</button>
    <span id="guava-stats">0 tok</span>
  `;
  document.body.appendChild(pill);

  const toggleBtn = document.getElementById("guava-toggle-btn");
  const compressBtn = document.getElementById("guava-compress-btn");
  const statsSpan = document.getElementById("guava-stats");

  function renderState(draftTokens = 0) {
    pill.classList.toggle("active", guavaActive);
    toggleBtn.textContent = guavaActive ? "Guava: ON" : "Guava: OFF";
    statsSpan.textContent = `${draftTokens} tok | saved ${totalSavedTokens}`;
  }

  async function persistState() {
    await chrome.storage.local.set({ guavaActive, totalSavedTokens });
  }

  async function initState() {
    const saved = await chrome.storage.local.get(["guavaActive", "totalSavedTokens"]);
    guavaActive = Boolean(saved.guavaActive);
    totalSavedTokens = Number(saved.totalSavedTokens || 0);
    renderState(estimateTokens(getInputText(findChatInput())));
  }

  toggleBtn.addEventListener("click", async () => {
    guavaActive = !guavaActive;
    await persistState();
    renderState(estimateTokens(getInputText(findChatInput())));
  });

  compressBtn.addEventListener("click", async () => {
    const input = findChatInput();
    const raw = getInputText(input);
    if (!raw.trim()) return;
    const before = estimateTokens(raw);
    let minified = minifyText(raw);
    if (guavaActive && !minified.startsWith("[Guava")) {
      minified = `[Guava terse/diff-only mode]\n${minified}`;
    }
    const after = estimateTokens(minified);
    totalSavedTokens += Math.max(0, before - after);
    setInputText(input, minified);
    await persistState();
    renderState(after);
  });

  document.addEventListener("input", async (e) => {
    const input = findChatInput();
    if (!input || !input.contains(e.target)) return;
    const raw = getInputText(input);
    const lower = raw.trim().toLowerCase();
    if (lower === "guava" || lower.startsWith("guava ")) {
      if (!guavaActive) {
        guavaActive = true;
        await persistState();
      }
    } else if (lower === "end" || lower === "guava end") {
      if (guavaActive) {
        guavaActive = false;
        await persistState();
      }
    }
    renderState(estimateTokens(raw));
  });

  initState();
})();
