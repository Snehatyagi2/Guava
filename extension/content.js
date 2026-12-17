(() => {
  if (document.getElementById("guava-pill")) return;

  let guavaActive = false;
  let sessionSavedTokens = 0;
  let totalSavedTokens = 0;
  let briefLevel = "off"; // "off" | "lite" | "full" | "ultra"
  let celebrationTimer = null;
  let danceFrameTimer = null;
  let danceFrame = 0;
  let currentMood = "idle";
  let statusNotice = "";

  const BRIEF_LEVELS = ["off", "lite", "full", "ultra"];
  const BRIEF_RULES = {
    lite: "[Reply: Lite — very brief, <60 words, bullets only]",
    full: "[Reply: Full — clear, balanced, proper explanation]",
    ultra: "[Reply: Ultra — very detailed, thorough deep dive]",
  };
  const REPLY_ESTIMATE_MULTIPLIER = {
    off: 1.5,
    lite: 0.4,
    full: 1.2,
    ultra: 2.5,
  };

  const REWRITE_RULES = [
    [/\b(?:could you please|can you please|would you please|would you mind|if you don't mind|kindly|please)\b/gi, ""],
    [/\b(?:hi|hello|hey)\s+(?:there|ai|assistant|chatgpt|claude|gemini)[,!.\s]*/gi, ""],
    [/\b(?:thank you so much|thanks in advance|thank you|thanks)[!.\s]*$/gim, ""],
    [/\b(?:i would like you to|i want you to|i am wondering if you could|can you help me to)\b/gi, ""],
    [/\b(?:your assignment is to|your task is to)\b/gi, "Task:"],
    [/\b(?:conduct a comprehensive investigation into)\b/gi, "Investigate"],
    [/\b(?:it is important to note that|please note that|as a matter of fact|due to the fact that)\b/gi, ""],
    [/\b(?:in order to|for the purpose of)\b/gi, "to"],
    [/\b(?:at this point in time)\b/gi, "now"],
    [/\b(?:basically|actually|literally|honestly|definitely|really|very|comprehensive)\b/gi, ""],
  ];

  function estimateTokens(text) {
    const cleaned = (text || "").trim();
    if (!cleaned) return 0;
    const chunks = cleaned.match(/[A-Za-z0-9_]+|[^\s\w]|\n/g) || [];
    return Math.max(1, Math.ceil(chunks.length * 1.1));
  }

  function minifyText(text) {
    const parts = (text || "").split(/(```[\s\S]*?```)/g);
    return parts
      .map((part, idx) => {
        if (idx % 2 === 1) return part;
        let out = part;
        for (const [re, replacement] of REWRITE_RULES) {
          out = out.replace(re, replacement);
        }
        return out
          .replace(/\s+([,.!?;:])/g, "$1")
          .replace(/[ \t]+/g, " ")
          .replace(/\n{3,}/g, "\n\n")
          .trim();
      })
      .filter(Boolean)
      .join("\n");
  }

  function isVisible(el) {
    if (!el) return false;
    if (el.style && el.style.display === "none") return false;
    if (typeof el.getBoundingClientRect === "function") {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 && rect.height === 0) return false;
    }
    return true;
  }

  function findChatInput() {
    const candidates = [
      document.querySelector('div#prompt-textarea[contenteditable="true"]'),
      document.querySelector('#prompt-textarea[contenteditable="true"]'),
      document.querySelector('div[contenteditable="true"][role="textbox"]'),
      document.querySelector('rich-textarea div[contenteditable="true"]'),
      document.querySelector("#prompt-textarea"),
      document.querySelector("textarea"),
    ];
    for (const el of candidates) {
      if (el && isVisible(el)) return el;
    }
    return candidates.find(Boolean) || null;
  }

  function getInputText(el) {
    if (!el) return "";
    const raw = el.tagName === "TEXTAREA" ? el.value : el.innerText || el.textContent || "";
    return raw.replace(/\u200B/g, "").trim() === "" ? "" : raw;
  }

  function setInputText(el, value) {
    if (!el) return;
    if (el.tagName === "TEXTAREA") {
      el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      return;
    }
    el.focus();
    const sel = window.getSelection ? window.getSelection() : null;
    if (sel && document.createRange) {
      const range = document.createRange();
      range.selectNodeContents(el);
      sel.removeAllRanges();
      sel.addRange(range);
      if (typeof document.execCommand === "function") {
        document.execCommand("insertText", false, value);
      }
    }
    // Verify DOM actually updated (ProseMirror sometimes ignores execCommand when focus shifted)
    if (getInputText(el).trim() !== value.trim()) {
      if (typeof el.replaceChildren === "function" && typeof document.createElement === "function") {
        const lines = value.split("\n").map((line) => {
          const p = document.createElement("p");
          p.textContent = line || "\u200B";
          return p;
        });
        el.replaceChildren(...lines);
      } else {
        el.innerText = value;
      }
    }
    el.dispatchEvent(new InputEvent("input", { bubbles: true, data: value, inputType: "insertReplacementText" }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function getSpriteUrl(mood) {
    const fileMap = {
      idle: "cool.png",
      cool: "cool.png",
      saved: danceFrame % 2 === 0 ? "saved.png" : "dance.png",
      confused: "confused.png",
      sad: "sad.png",
      angry: "angry.png",
    };
    const file = fileMap[mood] || "cool.png";
    if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.getURL) {
      return chrome.runtime.getURL(`sprites/${file}`);
    }
    return `sprites/${file}`;
  }

  function resolveMood(draftTokens) {
    if (currentMood === "saved") return { mood: "saved", drama: "Yay! Saved!" };
    if (draftTokens >= 450) return { mood: "angry", drama: "Huge! Tokens Low!" };
    if (draftTokens >= 250) return { mood: "sad", drama: "Heavy Prompt!" };
    if (draftTokens >= 130) return { mood: "confused", drama: "Whoa, Big Prompt!" };
    if (guavaActive) return { mood: "cool", drama: "All Good!" };
    return { mood: "idle", drama: "Ready" };
  }

  const pill = document.createElement("div");
  pill.id = "guava-pill";
  pill.innerHTML = `
    <div id="guava-mascot-wrap" title="Guava Ready (drag to move)">
      <img id="guava-mascot-img" alt="Guava mascot" />
    </div>
    <span id="guava-drama-tag">Ready</span>
    <button id="guava-toggle-btn" type="button" title="Toggle Guava mode">Guava OFF</button>
    <button id="guava-compress-btn" type="button" title="Rewrite prompt concisely">Optimize</button>
    <button id="guava-brief-btn" type="button" title="Reply length: Lite (short) / Full (proper) / Ultra (detailed)">Reply: OFF</button>
    <span id="guava-stats">0 tok</span>
  `;
  document.body.appendChild(pill);

  const mascotWrap = document.getElementById("guava-mascot-wrap");
  const mascotImg = document.getElementById("guava-mascot-img");
  const dramaTag = document.getElementById("guava-drama-tag");
  const toggleBtn = document.getElementById("guava-toggle-btn");
  const compressBtn = document.getElementById("guava-compress-btn");
  const briefBtn = document.getElementById("guava-brief-btn");
  const statsSpan = document.getElementById("guava-stats");

  function predictTotalTokens(draftTokens) {
    if (draftTokens === 0) return 0;
    const mult = REPLY_ESTIMATE_MULTIPLIER[briefLevel] ?? 1.5;
    return Math.round(draftTokens + Math.max(20, draftTokens * mult));
  }

  function renderState(draftTokens = 0) {
    const { mood, drama } = resolveMood(draftTokens);
    pill.className = `${guavaActive ? "active " : ""}mood-${mood}`;
    mascotWrap.className = `guava-anim-${mood}`;
    dramaTag.textContent = drama;
    const targetSrc = getSpriteUrl(mood);
    if (mascotImg.src !== targetSrc) mascotImg.src = targetSrc;
    toggleBtn.textContent = guavaActive ? "Guava ON" : "Guava OFF";
    briefBtn.textContent = `Reply: ${briefLevel === "off" ? "OFF" : briefLevel[0].toUpperCase() + briefLevel.slice(1)}`;
    briefBtn.classList.toggle("brief-on", briefLevel !== "off");

    if (statusNotice) {
      statsSpan.textContent = statusNotice;
      return;
    }
    const estTotal = predictTotalTokens(draftTokens);
    const estPart = draftTokens > 0 ? ` (~${estTotal} est)` : "";
    const savedPart = sessionSavedTokens > 0 ? `<span id="guava-saved-badge">(${sessionSavedTokens} saved)</span>` : "";
    statsSpan.innerHTML = `${draftTokens} tok${estPart}${savedPart}`;
  }

  function triggerHappyDance(draftTokens) {
    currentMood = "saved";
    danceFrame = 0;
    renderState(draftTokens);
    if (danceFrameTimer) clearInterval(danceFrameTimer);
    danceFrameTimer = setInterval(() => {
      danceFrame += 1;
      mascotImg.src = getSpriteUrl("saved");
    }, 380);
    if (celebrationTimer) clearTimeout(celebrationTimer);
    celebrationTimer = setTimeout(() => {
      if (danceFrameTimer) clearInterval(danceFrameTimer);
      danceFrameTimer = null;
      currentMood = "idle";
      renderState(estimateTokens(getInputText(findChatInput())));
    }, 3000);
  }

  function applyPosition(left, top) {
    const maxLeft = Math.max(0, window.innerWidth - pill.offsetWidth);
    const maxTop = Math.max(0, window.innerHeight - pill.offsetHeight);
    pill.style.left = `${Math.min(Math.max(0, left), maxLeft)}px`;
    pill.style.top = `${Math.min(Math.max(0, top), maxTop)}px`;
    pill.style.right = "auto";
    pill.style.bottom = "auto";
  }

  let dragState = null;

  pill.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button")) return;
    const rect = pill.getBoundingClientRect();
    dragState = { startX: e.clientX, startY: e.clientY, origLeft: rect.left, origTop: rect.top, moved: false };
    pill.classList.add("dragging");
    if (pill.setPointerCapture) pill.setPointerCapture(e.pointerId);
  });

  pill.addEventListener("pointermove", (e) => {
    if (!dragState) return;
    const dx = e.clientX - dragState.startX;
    const dy = e.clientY - dragState.startY;
    if (!dragState.moved && Math.hypot(dx, dy) < 4) return;
    dragState.moved = true;
    applyPosition(dragState.origLeft + dx, dragState.origTop + dy);
  });

  async function endDrag(e) {
    if (!dragState) return;
    const wasMoved = dragState.moved;
    dragState = null;
    pill.classList.remove("dragging");
    if (pill.hasPointerCapture && pill.hasPointerCapture(e.pointerId)) {
      pill.releasePointerCapture(e.pointerId);
    }
    if (wasMoved && chrome?.storage?.local) {
      const rect = pill.getBoundingClientRect();
      await chrome.storage.local.set({ guavaPos: { left: rect.left, top: rect.top } });
    }
  }

  pill.addEventListener("pointerup", endDrag);
  pill.addEventListener("pointercancel", endDrag);

  async function persistState() {
    if (chrome?.storage?.local) {
      await chrome.storage.local.set({ guavaActive, totalSavedTokens });
    }
  }

  async function initState() {
    if (chrome?.storage?.local) {
      const saved = await chrome.storage.local.get(["guavaActive", "totalSavedTokens", "guavaPos"]);
      guavaActive = Boolean(saved.guavaActive);
      totalSavedTokens = Number(saved.totalSavedTokens || 0);
      if (saved.guavaPos && typeof saved.guavaPos.left === "number" && typeof saved.guavaPos.top === "number") {
        applyPosition(saved.guavaPos.left, saved.guavaPos.top);
      }
    }
    renderState(estimateTokens(getInputText(findChatInput())));
  }

  // Keep focus in the chat editor when clicking pill buttons
  for (const btn of [toggleBtn, compressBtn, briefBtn]) {
    btn.addEventListener("mousedown", (e) => e.preventDefault());
  }

  toggleBtn.addEventListener("click", async () => {
    guavaActive = !guavaActive;
    await persistState();
    renderState(estimateTokens(getInputText(findChatInput())));
  });

  briefBtn.addEventListener("click", () => {
    briefLevel = BRIEF_LEVELS[(BRIEF_LEVELS.indexOf(briefLevel) + 1) % BRIEF_LEVELS.length];
    const input = findChatInput();
    const raw = getInputText(input);
    const cleaned = raw.replace(/\n*\[Reply:[^\]]+\]$/i, "").trim();
    if (cleaned && briefLevel !== "off") {
      setInputText(input, `${cleaned}\n${BRIEF_RULES[briefLevel]}`);
    } else if (raw !== cleaned) {
      setInputText(input, cleaned);
    }
    renderState(estimateTokens(getInputText(input)));
  });

  compressBtn.addEventListener("click", async () => {
    const input = findChatInput();
    const raw = getInputText(input);
    if (!raw.trim()) {
      statusNotice = "Type a prompt first";
      renderState(0);
      setTimeout(() => {
        statusNotice = "";
        renderState(estimateTokens(getInputText(findChatInput())));
      }, 1500);
      return;
    }

    const replyMatch = raw.match(/(\n*\[Reply:[^\]]+\])$/i);
    const body = replyMatch ? raw.slice(0, replyMatch.index) : raw;
    const tag = replyMatch ? replyMatch[1] : "";
    const before = estimateTokens(body);
    const minifiedBody = minifyText(body);
    const after = estimateTokens(minifiedBody);

    if (after < before && minifiedBody.trim() !== body.trim()) {
      const savedNow = before - after;
      const finalDraft = minifiedBody + tag;
      setInputText(input, finalDraft);
      // Only count savings if the DOM text actually updated
      if (getInputText(findChatInput()).trim() === finalDraft.trim()) {
        sessionSavedTokens += savedNow;
        totalSavedTokens += savedNow;
        await persistState();
        triggerHappyDance(estimateTokens(finalDraft));
      } else {
        statusNotice = "Could not update editor";
        renderState(before);
        setTimeout(() => {
          statusNotice = "";
          renderState(estimateTokens(getInputText(findChatInput())));
        }, 1500);
      }
    } else {
      statusNotice = `${before} tok (already concise)`;
      renderState(before);
      setTimeout(() => {
        statusNotice = "";
        renderState(estimateTokens(getInputText(findChatInput())));
      }, 1500);
    }
  });

  let lastSyncedText = null;

  async function syncFromEditor() {
    const input = findChatInput();
    if (!input) return;
    const raw = getInputText(input);
    if (raw === lastSyncedText) return;
    lastSyncedText = raw;

    const lower = raw.trim().toLowerCase();
    if (lower === "guava end" || lower.startsWith("guava end ") || lower === "end") {
      if (guavaActive) {
        guavaActive = false;
        await persistState();
      }
    } else if (lower === "guava" || lower.startsWith("guava ")) {
      if (!guavaActive) {
        guavaActive = true;
        await persistState();
      }
    }
    if (currentMood !== "saved") {
      renderState(estimateTokens(raw));
    }
  }

  document.addEventListener("input", () => syncFromEditor(), true);
  document.addEventListener("keyup", () => syncFromEditor(), true);
  document.addEventListener("paste", () => {
    setTimeout(() => syncFromEditor(), 30);
  }, true);
  setInterval(() => syncFromEditor(), 450);

  initState();
})();
