import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const elementsById = {};
const storageData = { tokenBudget: 10000, utilizedTokens: 0 };
let assistantEls = [];
let observerCb = null;

function makeEl(tag, id = "", rect = { left: 200, top: 680, right: 900, width: 700, height: 56 }) {
  const el = {
    tagName: tag.toUpperCase(),
    id,
    className: "",
    src: "",
    style: {},
    innerText: "",
    textContent: "",
    value: "",
    offsetWidth: 44,
    offsetHeight: 50,
    _listeners: {},
    addEventListener(t, fn) { (this._listeners[t] ||= []).push(fn); },
    dispatchEvent() {},
    closest(sel) { return sel === "form" ? chatForm : null; },
    focus() {},
    getBoundingClientRect() { return rect; },
  };
  if (id) elementsById[id] = el;
  return el;
}

const chatForm = makeEl("div", "chat-bar", { left: 200, top: 680, right: 900, width: 700, height: 56 });
const thinkBtn = makeEl("button", "think-btn", { left: 740, top: 695, right: 800, width: 60, height: 28 });
thinkBtn.textContent = "Think";
chatForm.querySelectorAll = (sel) => (sel === "button" ? [thinkBtn] : []);
const promptBox = makeEl("div", "prompt-textarea");
promptBox.parentElement = chatForm;
const petEl = makeEl("div", "guava-pet");
const warnText = makeEl("div", "guava-warn-text");
const warnYesBtn = makeEl("button", "guava-warn-yes");
const warnNoBtn = makeEl("button", "guava-warn-no");
const boardEl = makeEl("div", "guava-board");
const petBtn = makeEl("button", "guava-pet-btn");
const mascotImg = makeEl("img", "guava-mascot-img");
const modeLabel = makeEl("span", "guava-mode-label");

Object.defineProperty(petEl, "innerHTML", { set() {}, get() { return ""; } });

const sandbox = {
  console,
  Math,
  setTimeout,
  clearTimeout,
  Event: class { constructor(t) { this.type = t; } },
  InputEvent: class { constructor(t, o = {}) { this.type = t; Object.assign(this, o); } },
  MutationObserver: class {
    constructor(cb) { observerCb = cb; }
    observe() {}
  },
  window: { innerWidth: 1280, innerHeight: 800, getSelection: () => null, addEventListener() {} },
  chrome: {
    runtime: { getURL: (p) => `chrome-extension://test/${p}` },
    storage: {
      local: {
        async get(keys) {
          const out = {};
          for (const k of keys) if (k in storageData) out[k] = storageData[k];
          return out;
        },
        async set(obj) { Object.assign(storageData, obj); },
      },
    },
  },
  document: {
    body: { appendChild() {} },
    getElementById(id) {
      if (id === "guava-pet") return petEl._mounted ? petEl : null;
      return elementsById[id] || null;
    },
    createElement(tag) {
      if (tag === "div") { petEl._mounted = true; return petEl; }
      return makeEl(tag);
    },
    querySelector(sel) {
      if (sel.includes("prompt-textarea")) return promptBox;
      return null;
    },
    querySelectorAll() {
      return assistantEls;
    },
  },
};

vm.runInNewContext(fs.readFileSync(new URL("../extension/content.js", import.meta.url), "utf-8"), sandbox);
await new Promise((r) => setTimeout(r, 20));

// 1. Anchored above Think, 100% remaining initially
assert.equal(modeLabel.textContent, "OFF · 100%");
assert.ok(petEl.className.includes("state-idle"));

// 2. Clicking pet activates Lite -> appends rule
promptBox.innerText = "Explain React useMemo.";
await petBtn._listeners.click[0]();
assert.ok(modeLabel.textContent.startsWith("Lite"));
assert.ok(promptBox.innerText.includes("[Guava-Lite:"));

// 3. Large AI reply pushes remaining <40% -> shows warning board & Super Ultra popup
const hugeReply = "token ".repeat(6200);
assistantEls = [{ innerText: hugeReply }];
observerCb();
await new Promise((r) => setTimeout(r, 780));
assert.ok(petEl.className.includes("show-warn-popup"));
assert.ok(modeLabel.textContent.startsWith("Ultra"));

// 4. Clicking 'Yes, Super Ultra' shifts to SuperUltra mode
await warnYesBtn._listeners.click[0]();
assert.ok(modeLabel.textContent.startsWith("SuperUltra"));
assert.ok(promptBox.innerText.includes("[Guava-SuperUltra:"));

console.log("40% BUDGET WARNING & SUPER ULTRA TESTS PASSED");
process.exit(0);
