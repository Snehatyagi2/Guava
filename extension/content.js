(() => {
  if (document.getElementById("guava-pill")) return;

  let guavaActive = false;
  let totalSavedTokens = 0;
  let briefLevel = "off"; // "off" | "lite" | "full" | "ultra"
  let celebrationTimer = null;
  let danceFrameTimer = null;
  let danceFrame = 0;
  let currentMood = "idle";

  const BRIEF_LEVELS = ["off", "lite", "full", "ultra"];
  const BRIEF_RULES = {
    lite: "[Reply: concise, no filler; code verbatim]",
    full: "[Reply: caveman-full, bullets/diffs only; code verbatim]",
    ultra: "[Reply: caveman-ultra, fragments/arrows (->); code verbatim]",
  };

  const FILLER_REGEXES = [
    /\b(?:could you please|can you please|would you please|would you mind|if you don't mind|kindly|please)\b/gi,
    /\b(?:hi|hello|hey)\s+(?:there|ai|assistant|chatgpt|claude|gemini)[,!.\s]*/gi,
    /\b(?:thank you so much|thanks in advance|thank you|thanks)[!.\s]*$/gim,
    /\b(?:i would like you to|i want you to|i am wondering if you could|can you help me to)\b/gi,
    /\b(?:it is important to note that|please note that|as a matter of fact|in order to|for the purpose of|at this point in time|due to the fact that)\b/gi,
    /\b(?:basically|actually|literally|honestly|definitely|really|very)\b/gi,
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

  function getSpriteUrl(mood) {
    const fileMap = {
      idle: "cool.png",
      cool: "cool.png",
      saved: danceFrame % 2 === 0 ? "saved.png" : "dance.png",
      confused: "confused.png",
      sad: "sad.png",
      angry: "angry.png",
    };
    return chrome.runtime.getURL(`sprites/${fileMap[mood] || "cool.png"}`);
  }

  function resolveMood(draftTokens) {
    if (currentMood === "saved") return { mood: "saved", title: "Tokens Saved!" };
    if (draftTokens >= 600) return { mood: "angry", title: "Tokens Low! (600+ tokens)" };
    if (draftTokens >= 350) return { mood: "sad", title: "Almost Done! (350+ tokens)" };
    if (draftTokens >= 150) return { mood: "confused", title: "Running Out... (150+ tokens)" };
    if (guavaActive) return { mood: "cool", title: "Guava ON — All Good!" };
    return { mood: "idle", title: "Guava Ready (drag to move)" };
  }

  const pill = document.createElement("div");
  pill.id = "guava-pill";
  pill.innerHTML = `
    <div id="guava-mascot-wrap" title="Guava Ready">
      <img id="guava-mascot-img" alt="Guava mascot" />
    </div>
    <button id="guava-toggle-btn" type="button" title="Toggle Guava mode">OFF</button>
    <button id="guava-compress-btn" type="button" title="Remove filler words from your draft">Optimize</button>
    <button id="guava-brief-btn" type="button" title="Cycle short-reply mode (OFF / Lite / Full / Ultra)">Reply: OFF</button>
    <span id="guava-stats">0 tok<span id="guava-saved-badge"></span></span>
  `;
  document.body.appendChild(pill);

  const mascotWrap = document.getElementById("guava-mascot-wrap");
  const mascotImg = document.getElementById("guava-mascot-img");
  const toggleBtn = document.getElementById("guava-toggle-btn");
  const compressBtn = document.getElementById("guava-compress-btn");
  const briefBtn = document.getElementById("guava-brief-btn");
  const statsSpan = document.getElementById("guava-stats");

  function renderState(draftTokens = 0) {
    const { mood, title } = resolveMood(draftTokens);
    pill.className = `${guavaActive ? "active " : ""}mood-${mood}`;
    mascotWrap.className = `guava-anim-${mood}`;
    mascotWrap.title = title;
    mascotImg.src = getSpriteUrl(mood);
    toggleBtn.textContent = guavaActive ? "Guava ON" : "Guava OFF";
    briefBtn.textContent = `Reply: ${briefLevel === "off" ? "OFF" : briefLevel[0].toUpperCase() + briefLevel.slice(1)}`;
    briefBtn.classList.toggle("brief-on", briefLevel !== "off");
    statsSpan.innerHTML = `${draftTokens} tok` + (totalSavedTokens > 0 ? `<span id="guava-saved-badge">-${totalSavedTokens}</span>` : "");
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
    pill.setPointerCapture(e.pointerId);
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
    if (pill.hasPointerCapture(e.pointerId)) pill.releasePointerCapture(e.pointerId);
    if (wasMoved) {
      const rect = pill.getBoundingClientRect();
      await chrome.storage.local.set({ guavaPos: { left: rect.left, top: rect.top } });
    }
  }

  pill.addEventListener("pointerup", endDrag);
  pill.addEventListener("pointercancel", endDrag);

  async function persistState() {
    await chrome.storage.local.set({ guavaActive, totalSavedTokens, briefLevel });
  }

  async function initState() {
    const saved = await chrome.storage.local.get(["guavaActive", "totalSavedTokens", "guavaPos", "briefLevel"]);
    guavaActive = Boolean(saved.guavaActive);
    totalSavedTokens = Number(saved.totalSavedTokens || 0);
    if (BRIEF_LEVELS.includes(saved.briefLevel)) briefLevel = saved.briefLevel;
    if (saved.guavaPos && typeof saved.guavaPos.left === "number" && typeof saved.guavaPos.top === "number") {
      applyPosition(saved.guavaPos.left, saved.guavaPos.top);
    }
    renderState(estimateTokens(getInputText(findChatInput())));
  }

  toggleBtn.addEventListener("click", async () => {
    guavaActive = !guavaActive;
    await persistState();
    renderState(estimateTokens(getInputText(findChatInput())));
  });

  briefBtn.addEventListener("click", async () => {
    briefLevel = BRIEF_LEVELS[(BRIEF_LEVELS.indexOf(briefLevel) + 1) % BRIEF_LEVELS.length];
    await persistState();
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
    if (!raw.trim()) return;
    // Preserve any [Reply: ...] tag at the end while minifying user prose
    const replyMatch = raw.match(/(\n*\[Reply:[^\]]+\])$/i);
    const body = replyMatch ? raw.slice(0, replyMatch.index) : raw;
    const tag = replyMatch ? replyMatch[1] : "";
    const before = estimateTokens(body);
    const minifiedBody = minifyText(body);
    const after = estimateTokens(minifiedBody);
    if (after < before) {
      totalSavedTokens += before - after;
      const finalDraft = minifiedBody + tag;
      setInputText(input, finalDraft);
      await persistState();
      triggerHappyDance(estimateTokens(finalDraft));
    } else {
      renderState(estimateTokens(raw));
    }
  });

  async function handleDraftChange(e) {
    const input = findChatInput();
    if (!input || (e && e.target && !input.contains(e.target) && e.target !== input)) return;
    const raw = getInputText(input);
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
    renderState(estimateTokens(raw));
  }

  document.addEventListener("input", handleDraftChange);
  document.addEventListener("keyup", handleDraftChange);

  initState();
})();
