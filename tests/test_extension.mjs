import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const elementsById = {};
const storageData = {};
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
    offsetWidth: 84,
    offsetHeight: 42,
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

const chatForm = makeEl("form", "chat-form", { left: 200, top: 680, right: 900, width: 700, height: 56 });
const promptBox = makeEl("div", "prompt-textarea");
const petEl = makeEl("div", "guava-pet");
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
await new Promise((r) => setTimeout(r, 15));

// 1. Anchored on top-right of chat bar, idle state initially
assert.equal(modeLabel.textContent, "OFF");
assert.ok(petEl.className.includes("state-idle"));
assert.equal(petEl.style.left, "804px");
assert.equal(petEl.style.top, "644px");

// 2. Clicking pet activates Lite -> jumping animation + appends rule
promptBox.innerText = "Explain React useMemo.";
await petBtn._listeners.click[0]();
assert.equal(modeLabel.textContent, "Lite");
assert.ok(petEl.className.includes("state-active"));
assert.ok(promptBox.innerText.includes("[Guava-Lite:"));

// 3. AI finishes replying -> mascot pulls out animated signboard with % saved
assistantEls = [{ innerText: "New object ref each render. Wrap prop in useMemo." }];
observerCb();
await new Promise((r) => setTimeout(r, 780));
assert.ok(petEl.className.includes("show-board"));
assert.ok(petEl.className.includes("state-celebrate"));
assert.match(boardEl.textContent, /^Saved ~\d+% tokens!$/);

console.log("CHAT-BAR PET TESTS PASSED");
process.exit(0);
