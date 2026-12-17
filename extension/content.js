(() => {
  if (document.getElementById("guava-pill")) return;

  const LEVELS = ["off", "lite", "full", "ultra"];
  const RULES = {
    lite: "[Guava-Lite: No filler, hedging, or intros. Keep normal sentences. Keep code verbatim.]",
    full: "[Guava-Full: Drop articles (a/an/the) and filler. Terse fragments/bullets only. Keep code verbatim.]",
    ultra: "[Guava-Ultra: Fragments, abbrevs (fn/db/cfg), arrows (->). Zero prose. Keep code verbatim.]",
  };

  let level = "off";

  function findChatInput() {
    const candidates = [
      document.querySelector('div#prompt-textarea[contenteditable="true"]'),
      document.querySelector('div[contenteditable="true"][role="textbox"]'),
      document.querySelector('rich-textarea div[contenteditable="true"]'),
      document.querySelector("textarea"),
    ];
    return candidates.find((el) => el && (!el.style || el.style.display !== "none")) || null;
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
      if (typeof document.execCommand === "function") {
        document.execCommand("insertText", false, value);
      }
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

  function getSprite(name) {
    if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.getURL) {
      return chrome.runtime.getURL(`sprites/${name}.png`);
    }
    return `sprites/${name}.png`;
  }

  const pill = document.createElement("div");
  pill.id = "guava-pill";
  pill.innerHTML = `
    <img id="guava-mascot-img" alt="Guava" title="Drag to move" />
    <button id="guava-mode-btn" type="button">Guava: OFF</button>
    <button id="guava-apply-btn" type="button" title="Append Caveman rule to your draft">+ Rule</button>
  `;
  document.body.appendChild(pill);

  const mascotImg = document.getElementById("guava-mascot-img");
  const modeBtn = document.getElementById("guava-mode-btn");
  const applyBtn = document.getElementById("guava-apply-btn");

  function render() {
    const active = level !== "off";
    pill.classList.toggle("active", active);
    mascotImg.src = getSprite(active ? "dance" : "cool");
    modeBtn.textContent = active ? `Guava: ${level[0].toUpperCase() + level.slice(1)}` : "Guava: OFF";
    applyBtn.style.display = active ? "inline-block" : "none";
  }

  for (const btn of [modeBtn, applyBtn]) {
    btn.addEventListener("mousedown", (e) => e.preventDefault());
  }

  modeBtn.addEventListener("click", async () => {
    level = LEVELS[(LEVELS.indexOf(level) + 1) % LEVELS.length];
    if (chrome?.storage?.local) await chrome.storage.local.set({ guavaLevel: level });
    render();
  });

  applyBtn.addEventListener("click", () => {
    if (level === "off") return;
    const input = findChatInput();
    if (!input) return;
    const raw = getInputText(input).replace(/\n*\[Guava-(?:Lite|Full|Ultra):[^\]]+\]$/i, "").trim();
    const next = raw ? `${raw}\n${RULES[level]}` : RULES[level];
    setInputText(input, next);
  });

  // Smooth drag-and-drop without stealing button clicks
  let drag = null;
  pill.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button")) return;
    const rect = pill.getBoundingClientRect();
    drag = { sx: e.clientX, sy: e.clientY, ox: rect.left, oy: rect.top, moved: false };
    pill.classList.add("dragging");
    if (pill.setPointerCapture) pill.setPointerCapture(e.pointerId);
  });
  pill.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.sx;
    const dy = e.clientY - drag.sy;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    const maxL = Math.max(0, window.innerWidth - pill.offsetWidth);
    const maxT = Math.max(0, window.innerHeight - pill.offsetHeight);
    pill.style.left = `${Math.min(Math.max(0, drag.ox + dx), maxL)}px`;
    pill.style.top = `${Math.min(Math.max(0, drag.oy + dy), maxT)}px`;
    pill.style.right = "auto";
    pill.style.bottom = "auto";
  });
  async function endDrag(e) {
    if (!drag) return;
    const moved = drag.moved;
    drag = null;
    pill.classList.remove("dragging");
    if (pill.hasPointerCapture && pill.hasPointerCapture(e.pointerId)) pill.releasePointerCapture(e.pointerId);
    if (moved && chrome?.storage?.local) {
      const rect = pill.getBoundingClientRect();
      await chrome.storage.local.set({ guavaPos: { left: rect.left, top: rect.top } });
    }
  }
  pill.addEventListener("pointerup", endDrag);
  pill.addEventListener("pointercancel", endDrag);

  (async () => {
    if (chrome?.storage?.local) {
      const saved = await chrome.storage.local.get(["guavaLevel", "guavaPos"]);
      if (LEVELS.includes(saved.guavaLevel)) level = saved.guavaLevel;
      if (saved.guavaPos && typeof saved.guavaPos.left === "number") {
        pill.style.left = `${saved.guavaPos.left}px`;
        pill.style.top = `${saved.guavaPos.top}px`;
        pill.style.right = "auto";
        pill.style.bottom = "auto";
      }
    }
    render();
  })();
})();
