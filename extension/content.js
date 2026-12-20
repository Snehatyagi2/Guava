(() => {
  if (document.getElementById("guava-pet")) return;

  const LEVELS = ["off", "lite", "full", "ultra", "super_ultra"];
  const RULES = {
    lite: "[Guava-Lite: No filler, hedging, or intros. Keep normal sentences. Keep code verbatim.]",
    full: "[Guava-Full: Drop articles (a/an/the) and filler. Terse fragments/bullets only. Keep code verbatim.]",
    ultra: "[Guava-Ultra: 1-2 sentences max. Zero apologies ('sorry') or long explanations. Code/results only.]",
    super_ultra: "[Guava-SuperUltra: STRICT 1-2 sentences max. Zero apologies/fluff/explanations. Code/results ONLY.]",
  };
  const LABELS = { off: "OFF", lite: "Lite", full: "Full", ultra: "Ultra", super_ultra: "SuperUltra" };
  const EXPECTED_SAVINGS_PCT = { off: 0, lite: 35, full: 65, ultra: 78, super_ultra: 85 };

  let level = "off";
  let tokenBudget = 12000;
  let utilizedTokens = 0;
  let celebrating = false;
  let warningActive = false;
  let warnPromptOpen = false;
  let warnDismissed = false;
  let boardTimer = null;
  let settleTimer = null;
  let lastMsgCount = 0;

  function estimateTokens(text) {
    const cleaned = (text || "").trim();
    if (!cleaned) return 0;
    const chunks = cleaned.match(/[A-Za-z0-9_]+|[^\s\w]|\n/g) || [];
    return Math.max(1, Math.ceil(chunks.length * 1.1));
  }

  function findChatInput() {
    const candidates = [
      document.querySelector('div#prompt-textarea[contenteditable="true"]'),
      document.querySelector('div[contenteditable="true"][role="textbox"]'),
      document.querySelector('rich-textarea div[contenteditable="true"]'),
      document.querySelector("textarea"),
    ];
    return candidates.find((el) => el && (!el.style || el.style.display !== "none")) || null;
  }

  function findChatBarContainer(input) {
    if (!input) return null;
    let cur = input;
    let best = input.parentElement || input;
    for (let i = 0; i < 6 && cur && cur !== document.body; i += 1) {
      if (typeof cur.getBoundingClientRect === "function") {
        const r = cur.getBoundingClientRect();
        if (r.width >= 260 && r.height >= 40 && r.height <= 220) best = cur;
      }
      cur = cur.parentElement;
    }
    return best;
  }

  function findThinkButton(bar) {
    const scope = bar && typeof bar.querySelectorAll === "function" ? bar : document;
    const buttons = scope.querySelectorAll ? scope.querySelectorAll("button") : [];
    for (const btn of buttons) {
      const label = (btn.innerText || btn.textContent || btn.getAttribute?.("aria-label") || "").trim().toLowerCase();
      if (label === "think" || label.includes("think")) {
        if (typeof btn.getBoundingClientRect === "function") {
          const r = btn.getBoundingClientRect();
          if (r.width > 0 && r.height > 0 && r.top > window.innerHeight * 0.35) return btn;
        } else {
          return btn;
        }
      }
    }
    return null;
  }

  function getInputText(el) {
    if (!el) return "";
    return el.tagName === "TEXTAREA" ? el.value : el.innerText || el.textContent || "";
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
      if (typeof document.execCommand === "function") document.execCommand("insertText", false, value);
    }
    if (getInputText(el).trim() !== value.trim()) {
      if (typeof el.replaceChildren === "function") {
        el.replaceChildren(
          ...value.split("\n").map((line) => {
            const p = document.createElement("p");
            p.textContent = line || "\u200B";
            return p;
          })
        );
      } else {
        el.innerText = value;
      }
    }
    el.dispatchEvent(new InputEvent("input", { bubbles: true, data: value, inputType: "insertReplacementText" }));
  }

  function injectRuleForLevel(targetLevel) {
    const input = findChatInput();
    if (!input) return;
    const raw = getInputText(input).replace(/\n*\[Guava-(?:Lite|Full|Ultra|SuperUltra):[^\]]+\]$/i, "").trim();
    if (targetLevel !== "off") {
      setInputText(input, raw ? `${raw}\n${RULES[targetLevel]}` : RULES[targetLevel]);
    } else if (raw !== getInputText(input).trim()) {
      setInputText(input, raw);
    }
  }

  function getSprite(name) {
    if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.getURL) {
      return chrome.runtime.getURL(`sprites/${name}.png`);
    }
    return `sprites/${name}.png`;
  }

  const pet = document.createElement("div");
  pet.id = "guava-pet";
  pet.innerHTML = `
    <div id="guava-warn-popup">
      <div id="guava-warn-text">Token limit below 40%! Shift to Super Ultra mode?</div>
      <div id="guava-warn-actions">
        <button id="guava-warn-yes" type="button">Yes, Super Ultra</button>
        <button id="guava-warn-no" type="button">Dismiss</button>
      </div>
    </div>
    <div id="guava-board">Saved 0%!</div>
    <button id="guava-pet-btn" type="button" title="Click to cycle Guava mode">
      <img id="guava-mascot-img" alt="Guava pet" />
      <span id="guava-mode-label">OFF</span>
    </button>
  `;
  document.body.appendChild(pet);

  const warnText = document.getElementById("guava-warn-text");
  const warnYesBtn = document.getElementById("guava-warn-yes");
  const warnNoBtn = document.getElementById("guava-warn-no");
  const board = document.getElementById("guava-board");
  const petBtn = document.getElementById("guava-pet-btn");
  const mascotImg = document.getElementById("guava-mascot-img");
  const modeLabel = document.getElementById("guava-mode-label");

  function positionOnChatBar() {
    const input = findChatInput();
    const bar = findChatBarContainer(input);
    const petWidth = pet.offsetWidth || 44;
    const petHeight = pet.offsetHeight || 50;
    const thinkBtn = findThinkButton(bar) || findThinkButton(document);

    if (thinkBtn && typeof thinkBtn.getBoundingClientRect === "function") {
      const tRect = thinkBtn.getBoundingClientRect();
      const barRect = bar && typeof bar.getBoundingClientRect === "function" ? bar.getBoundingClientRect() : null;
      const anchorTop =
        barRect && barRect.top >= window.innerHeight * 0.35 && barRect.top <= tRect.top
          ? barRect.top
          : tRect.top - 12;
      const left = Math.min(Math.max(8, tRect.left + (tRect.width - petWidth) / 2), window.innerWidth - petWidth - 8);
      const top = Math.max(8, anchorTop - petHeight + 4);
      pet.style.left = `${left}px`;
      pet.style.top = `${top}px`;
      pet.style.right = "auto";
      pet.style.bottom = "auto";
      return;
    }

    if (bar && typeof bar.getBoundingClientRect === "function") {
      const rect = bar.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0 && rect.top >= window.innerHeight * 0.35) {
        const left = Math.min(Math.max(8, rect.right - petWidth - 115), window.innerWidth - petWidth - 8);
        const top = Math.max(8, rect.top - petHeight + 4);
        pet.style.left = `${left}px`;
        pet.style.top = `${top}px`;
        pet.style.right = "auto";
        pet.style.bottom = "auto";
        return;
      }
    }
    pet.style.right = "120px";
    pet.style.bottom = "76px";
    pet.style.left = "auto";
    pet.style.top = "auto";
  }

  function remainingPct() {
    const rem = Math.max(0, tokenBudget - utilizedTokens);
    return Math.round((rem / Math.max(1, tokenBudget)) * 100);
  }

  function render() {
    const active = level !== "off";
    const stateClass = celebrating ? "state-celebrate" : warningActive ? "state-active" : active ? "state-active" : "state-idle";
    const showBoard = celebrating || warningActive;
    pet.className = `${active ? "active " : ""}${stateClass}${showBoard ? " show-board" : ""}${warningActive && !celebrating ? " warn-board" : ""}${warnPromptOpen ? " show-warn-popup" : ""}`;
    mascotImg.src = getSprite(celebrating ? "saved" : warningActive ? "angry" : active ? "dance" : "cool");
    modeLabel.textContent = `${LABELS[level]} · ${remainingPct()}%`;
    positionOnChatBar();
  }

  function showSavingsBoard(pct) {
    celebrating = true;
    board.textContent = `Saved ~${pct}% tokens!`;
    render();
    if (boardTimer) clearTimeout(boardTimer);
    boardTimer = setTimeout(() => {
      celebrating = false;
      if (warningActive) {
        board.textContent = `⚠ ${remainingPct()}% tokens left!`;
      }
      render();
    }, 4500);
  }

  async function evaluateBudget(addedTokens) {
    utilizedTokens += Math.max(0, addedTokens);
    const remPct = remainingPct();
    if (remPct < 40) {
      warningActive = true;
      board.textContent = `⚠ ${remPct}% tokens left!`;
      if (level !== "ultra" && level !== "super_ultra") {
        level = "ultra";
        injectRuleForLevel("ultra");
      }
      if (!warnDismissed && level !== "super_ultra") {
        warnText.textContent = `Token limit below 40% (${remPct}% left). Shift to Super Ultra mode?`;
        warnPromptOpen = true;
      }
      if (chrome?.storage?.local) await chrome.storage.local.set({ guavaLevel: level, utilizedTokens });
    }
    render();
  }

  for (const btn of [petBtn, warnYesBtn, warnNoBtn]) {
    btn.addEventListener("mousedown", (e) => e.preventDefault());
  }

  petBtn.addEventListener("click", async () => {
    level = LEVELS[(LEVELS.indexOf(level) + 1) % LEVELS.length];
    if (chrome?.storage?.local) await chrome.storage.local.set({ guavaLevel: level });
    injectRuleForLevel(level);
    render();
  });

  warnYesBtn.addEventListener("click", async () => {
    level = "super_ultra";
    warnPromptOpen = false;
    warnDismissed = true;
    if (chrome?.storage?.local) await chrome.storage.local.set({ guavaLevel: level });
    injectRuleForLevel("super_ultra");
    render();
  });

  warnNoBtn.addEventListener("click", () => {
    warnPromptOpen = false;
    warnDismissed = true;
    render();
  });

  function getMessageNodes() {
    return document.querySelectorAll(
      '[data-message-author-role="assistant"], [data-message-author-role="user"], .font-claude-message, model-response'
    );
  }

  function countAssistantMessages() {
    return document.querySelectorAll(
      '[data-message-author-role="assistant"], .font-claude-message, model-response'
    ).length;
  }

  function computeEstimatedSavings(lastReplyEl) {
    if (level === "off") return 0;
    const basePct = EXPECTED_SAVINGS_PCT[level] || 65;
    const text = (lastReplyEl && (lastReplyEl.innerText || lastReplyEl.textContent)) || "";
    const words = text.trim().split(/\s+/).filter(Boolean).length;
    if (words > 0 && words <= 45) return Math.min(88, basePct + 8);
    return basePct;
  }

  if (typeof MutationObserver !== "undefined" && document.body) {
    const observer = new MutationObserver(() => {
      positionOnChatBar();
      const count = countAssistantMessages();
      if (count > 0 && count >= lastMsgCount) {
        if (settleTimer) clearTimeout(settleTimer);
        settleTimer = setTimeout(async () => {
          const all = document.querySelectorAll(
            '[data-message-author-role="assistant"], .font-claude-message, model-response'
          );
          if (all.length > lastMsgCount || (all.length > 0 && lastMsgCount === 0)) {
            lastMsgCount = all.length;
            const lastEl = all[all.length - 1];
            const replyTokens = estimateTokens(lastEl.innerText || lastEl.textContent || "");
            await evaluateBudget(replyTokens);
            if (level !== "off") {
              showSavingsBoard(computeEstimatedSavings(lastEl));
            }
          }
        }, 700);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  if (typeof window.addEventListener === "function") {
    window.addEventListener("resize", positionOnChatBar);
  }

  (async () => {
    if (chrome?.storage?.local) {
      const saved = await chrome.storage.local.get(["guavaLevel", "tokenBudget", "utilizedTokens"]);
      if (LEVELS.includes(saved.guavaLevel)) level = saved.guavaLevel;
      if (typeof saved.tokenBudget === "number" && saved.tokenBudget >= 1000) tokenBudget = saved.tokenBudget;
      if (typeof saved.utilizedTokens === "number") utilizedTokens = saved.utilizedTokens;
    }
    const existingText = Array.from(getMessageNodes())
      .map((el) => el.innerText || el.textContent || "")
      .join("\n");
    if (existingText) utilizedTokens = Math.max(utilizedTokens, estimateTokens(existingText));
    lastMsgCount = countAssistantMessages();
    await evaluateBudget(0);
  })();
})();
