import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const elementsById = {};
const storageData = {};

function makeEl(tag, id = "") {
  const el = {
    tagName: tag.toUpperCase(),
    id,
    className: "",
    src: "",
    style: {},
    innerText: "",
    textContent: "",
    value: "",
    _listeners: {},
    classList: {
      _s: new Set(),
      toggle(c, f) { f ? this._s.add(c) : this._s.delete(c); },
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
      contains(c) { return this._s.has(c); },
    },
    addEventListener(t, fn) { (this._listeners[t] ||= []).push(fn); },
    dispatchEvent() {},
    closest() { return null; },
    focus() {},
    getBoundingClientRect() { return { left: 100, top: 100, width: 160, height: 36 }; },
  };
  if (id) elementsById[id] = el;
  return el;
}

const promptBox = makeEl("div", "prompt-textarea");
const pillEl = makeEl("div", "guava-pill");
const mascotImg = makeEl("img", "guava-mascot-img");
const modeBtn = makeEl("button", "guava-mode-btn");
const applyBtn = makeEl("button", "guava-apply-btn");

Object.defineProperty(pillEl, "innerHTML", { set() {}, get() { return ""; } });

const sandbox = {
  console,
  Math,
  Event: class { constructor(t) { this.type = t; } },
  InputEvent: class { constructor(t, o = {}) { this.type = t; Object.assign(this, o); } },
  window: { innerWidth: 1280, innerHeight: 800, getSelection: () => null },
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
      if (id === "guava-pill") return pillEl._mounted ? pillEl : null;
      return elementsById[id] || null;
    },
    createElement(tag) {
      if (tag === "div") { pillEl._mounted = true; return pillEl; }
      return makeEl(tag);
    },
    querySelector(sel) {
      if (sel.includes("prompt-textarea")) return promptBox;
      return null;
    },
  },
};

vm.runInNewContext(fs.readFileSync(new URL("../extension/content.js", import.meta.url), "utf-8"), sandbox);
await new Promise((r) => setTimeout(r, 15));

assert.equal(modeBtn.textContent, "Guava: OFF");
assert.equal(applyBtn.style.display, "none");

await modeBtn._listeners.click[0]();
assert.equal(modeBtn.textContent, "Guava: Lite");
assert.equal(applyBtn.style.display, "inline-block");

promptBox.innerText = "Explain React useMemo.";
applyBtn._listeners.click[0]();
assert.ok(promptBox.innerText.startsWith("Explain React useMemo."));
assert.ok(promptBox.innerText.includes("[Guava-Lite:"));

await modeBtn._listeners.click[0]();
assert.equal(modeBtn.textContent, "Guava: Full");
applyBtn._listeners.click[0]();
assert.ok(promptBox.innerText.includes("[Guava-Full:"));

await modeBtn._listeners.click[0]();
assert.equal(modeBtn.textContent, "Guava: Ultra");

await modeBtn._listeners.click[0]();
assert.equal(modeBtn.textContent, "Guava: OFF");
assert.equal(applyBtn.style.display, "none");

console.log("ZERO-LAG CAVEMAN EXTENSION TESTS PASSED");
process.exit(0);
