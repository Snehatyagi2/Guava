(() => {
  if (document.getElementById("guava-pill")) return;

  let guavaActive = false;
  let totalSavedTokens = 0;
  let celebrationTimer = null;
  let currentMood = "idle";

  const FILLER_REGEXES = [
    /\b(?:could you please|can you please|would you please|please)\b/gi,
    /\b(?:hi|hello|hey)\s+(?:there|ai|assistant|chatgpt|claude|gemini)[,!.\s]*/gi,
    /\b(?:thank you so much|thanks in advance|thank you|thanks)[!.\s]*$/gim,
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
      document.querySelector("#prompt-textarea") ||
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

  function getMascotSVG(mood) {
    const faceMap = {
      idle: `
        <circle cx="23" cy="28" r="2.2" fill="#1f2937"/>
        <circle cx="34" cy="28" r="2.2" fill="#1f2937"/>
        <path d="M25 34 Q28.5 37 32 34" stroke="#1f2937" stroke-width="2" fill="none" stroke-linecap="round"/>
      `,
      cool: `
        <rect x="17" y="24" width="10" height="6" rx="2" fill="#111827"/>
        <rect x="30" y="24" width="10" height="6" rx="2" fill="#111827"/>
        <line x1="27" y1="26" x2="30" y2="26" stroke="#111827" stroke-width="2"/>
        <path d="M25 35 Q28.5 37.5 32 35" stroke="#1f2937" stroke-width="2" fill="none" stroke-linecap="round"/>
      `,
      saved: `
        <path d="M19 25 L24 28 L19 31" stroke="#1f2937" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M38 25 L33 28 L38 31" stroke="#1f2937" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M24 33 Q28.5 40 33 33 Z" fill="#dc2626" stroke="#1f2937" stroke-width="1.5"/>
      `,
      confused: `
        <circle cx="22.5" cy="27.5" r="4" fill="#ffffff" stroke="#1f2937" stroke-width="1.8"/>
        <circle cx="34.5" cy="27.5" r="4" fill="#ffffff" stroke="#1f2937" stroke-width="1.8"/>
        <circle cx="22.5" cy="27.5" r="1.4" fill="#1f2937"/>
        <circle cx="34.5" cy="27.5" r="1.4" fill="#1f2937"/>
        <ellipse cx="28.5" cy="36" rx="2.6" ry="3.2" fill="#991b1b" stroke="#1f2937" stroke-width="1.4"/>
      `,
      sad: `
        <path d="M19 26 L24 29 L19 32" stroke="#1f2937" stroke-width="2.2" fill="none" stroke-linecap="round"/>
        <path d="M38 26 L33 29 L38 32" stroke="#1f2937" stroke-width="2.2" fill="none" stroke-linecap="round"/>
        <path d="M24 37 Q28.5 33 33 37" stroke="#1f2937" stroke-width="2.2" fill="none" stroke-linecap="round"/>
      `,
      angry: `
        <line x1="18" y1="22" x2="25" y2="25" stroke="#1f2937" stroke-width="2.4" stroke-linecap="round"/>
        <line x1="39" y1="22" x2="32" y2="25" stroke="#1f2937" stroke-width="2.4" stroke-linecap="round"/>
        <circle cx="22.5" cy="27.5" r="2.2" fill="#1f2937"/>
        <circle cx="34.5" cy="27.5" r="2.2" fill="#1f2937"/>
        <path d="M23 36 Q28.5 32 34 36 Q28.5 40 23 36 Z" fill="#991b1b" stroke="#1f2937" stroke-width="1.5"/>
      `,
    };

    const fxMap = {
      saved: `
        <path class="guava-star" d="M8 12 L10 7 L12 12 L17 14 L12 16 L10 21 L8 16 L3 14 Z" fill="#fbbf24"/>
        <path class="guava-star" d="M47 9 L48.5 5.5 L50 9 L53.5 10.5 L50 12 L48.5 15.5 L47 12 L43.5 10.5 Z" fill="#fbbf24"/>
        <text x="4" y="34" font-size="10" fill="#60a5fa" font-weight="bold">♪</text>
        <text x="46" y="33" font-size="10" fill="#60a5fa" font-weight="bold">♫</text>
      `,
      cool: `
        <path class="guava-star" d="M8 13 L9.5 9 L11 13 L15 14.5 L11 16 L9.5 20 L8 16 L4 14.5 Z" fill="#fbbf24"/>
        <path class="guava-star" d="M47 11 L48.5 7.5 L50 11 L53.5 12.5 L50 14 L48.5 17.5 L47 14 L43.5 12.5 Z" fill="#fbbf24"/>
      `,
      angry: `
        <text x="5" y="16" font-size="15" font-weight="900" fill="#ef4444">!</text>
        <text x="12" y="13" font-size="12" font-weight="900" fill="#ef4444">!</text>
      `,
      confused: `
        <text x="5" y="15" font-size="13" font-weight="900" fill="#f59e0b">!!</text>
      `,
      sad: `
        <circle cx="9" cy="14" r="4" fill="#e5e7eb" opacity="0.9"/>
        <circle cx="48" cy="16" r="3.5" fill="#e5e7eb" opacity="0.9"/>
      `,
      idle: "",
    };

    const legs =
      mood === "saved"
        ? `<path d="M23 45 L20 51" stroke="#65a30d" stroke-width="3.2" stroke-linecap="round"/>
           <path d="M34 45 L39 49" stroke="#65a30d" stroke-width="3.2" stroke-linecap="round"/>`
        : "";

    return `
      <svg id="guava-mascot-svg" viewBox="0 0 58 54" aria-hidden="true">
        ${fxMap[mood] || ""}
        <g id="guava-body-group">
          ${legs}
          <!-- Pear-shaped lime green Guava body -->
          <path d="M29 12 C21 12, 13 21, 13 32 C13 42, 20 47, 29 47 C38 47, 45 42, 45 32 C45 21, 37 12, 29 12 Z"
                fill="#a3e635" stroke="#1f2937" stroke-width="2.2"/>
          <!-- Pink inner guava slice on right -->
          <path d="M40 20 C45 24, 46 35, 40 42 C37 37, 37 25, 40 20 Z"
                fill="#fb7185" stroke="#1f2937" stroke-width="1.8"/>
          <!-- Stem & leaf -->
          <path d="M29 12 Q29 7 31 5" stroke="#78350f" stroke-width="2.5" fill="none" stroke-linecap="round"/>
          <path d="M30 8 Q39 3 41 10 Q34 14 30 8 Z" fill="#22c55e" stroke="#1f2937" stroke-width="1.6"/>
          <!-- Left & right little arms -->
          <path d="M14 31 Q9 28 11 25" stroke="#65a30d" stroke-width="3" fill="none" stroke-linecap="round"/>
          <path d="M44 31 Q49 28 47 25" stroke="#65a30d" stroke-width="3" fill="none" stroke-linecap="round"/>
          ${faceMap[mood] || faceMap.idle}
        </g>
      </svg>
    `;
  }

  function resolveMood(draftTokens) {
    if (currentMood === "saved") return { mood: "saved", label: "Tokens Saved!" };
    if (draftTokens >= 600) return { mood: "angry", label: "Tokens Low!" };
    if (draftTokens >= 350) return { mood: "sad", label: "Almost Done!" };
    if (draftTokens >= 150) return { mood: "confused", label: "Running Out..." };
    if (guavaActive) return { mood: "cool", label: "All Good!" };
    return { mood: "idle", label: "Guava Ready" };
  }

  const pill = document.createElement("div");
  pill.id = "guava-pill";
  pill.innerHTML = `
    <div id="guava-mascot-wrap">
      <span id="guava-mood-badge">Guava Ready</span>
      <div id="guava-mascot-slot"></div>
    </div>
    <button id="guava-toggle-btn" type="button">Guava: OFF</button>
    <button id="guava-compress-btn" type="button">Minify</button>
    <span id="guava-stats">0 tok</span>
  `;
  document.body.appendChild(pill);

  const mascotWrap = document.getElementById("guava-mascot-wrap");
  const mascotSlot = document.getElementById("guava-mascot-slot");
  const moodBadge = document.getElementById("guava-mood-badge");
  const toggleBtn = document.getElementById("guava-toggle-btn");
  const compressBtn = document.getElementById("guava-compress-btn");
  const statsSpan = document.getElementById("guava-stats");

  function renderState(draftTokens = 0) {
    const { mood, label } = resolveMood(draftTokens);
    pill.className = `${guavaActive ? "active " : ""}mood-${mood}`;
    mascotWrap.className = `guava-anim-${mood}`;
    mascotSlot.innerHTML = getMascotSVG(mood);
    moodBadge.textContent = label;
    toggleBtn.textContent = guavaActive ? "Guava: ON" : "Guava: OFF";
    statsSpan.textContent = `${draftTokens} tok | saved ${totalSavedTokens}`;
  }

  function triggerHappyDance(draftTokens) {
    currentMood = "saved";
    renderState(draftTokens);
    if (celebrationTimer) clearTimeout(celebrationTimer);
    celebrationTimer = setTimeout(() => {
      currentMood = "idle";
      renderState(estimateTokens(getInputText(findChatInput())));
    }, 3200);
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
    const savedNow = Math.max(0, before - after);
    totalSavedTokens += savedNow;
    setInputText(input, minified);
    await persistState();
    if (savedNow > 0 || guavaActive) {
      triggerHappyDance(after);
    } else {
      renderState(after);
    }
  });

  async function handleDraftChange(e) {
    const input = findChatInput();
    if (!input || (e && e.target && !input.contains(e.target) && e.target !== input)) return;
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
  }

  document.addEventListener("input", handleDraftChange);
  document.addEventListener("keyup", handleDraftChange);

  initState();
})();
