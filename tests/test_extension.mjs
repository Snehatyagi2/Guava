import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

// Minimal DOM & Chrome API harness for extension/content.js
const listeners = {};
const elementsById = {};
const storageData = { guavaActive: false, totalSavedTokens: 223 };

function makeElement(tag, id = "") {
  const el = {
    tagName: tag.toUpperCase(),
    id,
    className: "",
    title: "",
    src: "",
    style: {},
    innerText: "",
    textContent: "",
    value: "",
    children: [],
    _listeners: {},
    classList: {
      _set: new Set(),
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
      toggle(c, force) {
        if (force === undefined) force = !this._set.has(c);
        if (force) this._set.add(c); else this._set.delete(c);
      },
      contains(c) { return this._set.has(c); },
    },
    addEventListener(type, fn) {
      this._listeners[type] = this._listeners[type] || [];
      this._listeners[type].push(fn);
    },
    dispatchEvent(evt) {
      for (const fn of this._listeners[evt.type] || []) fn(evt);
      for (const fn of listeners[evt.type] || []) fn({ ...evt, target: el });
    },
    contains(target) { return target === el; },
    closest() { return null; },
    focus() {},
    getBoundingClientRect() { return { left: 100, top: 100, width: 280, height: 40 }; },
  };
  if (id) elementsById[id] = el;
  return el;
}

const promptBox = makeElement("div", "prompt-textarea");
const pillEl = makeElement("div", "guava-pill");
const mascotWrap = makeElement("div", "guava-mascot-wrap");
const mascotImg = makeElement("img", "guava-mascot-img");
const dramaTag = makeElement("span", "guava-drama-tag");
const toggleBtn = makeElement("button", "guava-toggle-btn");
const compressBtn = makeElement("button", "guava-compress-btn");
const briefBtn = makeElement("button", "guava-brief-btn");
const statsSpan = makeElement("span", "guava-stats");

Object.defineProperty(pillEl, "innerHTML", {
  set() {},
  get() { return ""; },
});

Object.defineProperty(statsSpan, "innerHTML", {
  set(v) { statsSpan._html = v; statsSpan.textContent = v.replace(/<[^>]+>/g, ""); },
  get() { return statsSpan._html || ""; },
});

const sandbox = {
  console,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  Math,
  Event: class { constructor(type) { this.type = type; } },
  InputEvent: class { constructor(type, opts = {}) { this.type = type; Object.assign(this, opts); } },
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
      if (tag === "div") {
        pillEl._mounted = true;
        return pillEl;
      }
      return makeElement(tag);
    },
    querySelector(sel) {
      if (sel === "#prompt-textarea") return promptBox;
      return null;
    },
    addEventListener(type, fn) {
      listeners[type] = listeners[type] || [];
      listeners[type].push(fn);
    },
  },
};

const code = fs.readFileSync(new URL("../extension/content.js", import.meta.url), "utf-8");
vm.runInNewContext(code, sandbox);

// Wait for initState microtask
await new Promise((r) => setTimeout(r, 20));

// 1. Fresh load must show 0 tok (NOT -223!) and Reply: OFF, with idle float animation
assert.equal(statsSpan.textContent, "0 tok");
assert.equal(briefBtn.textContent, "Reply: OFF");
assert.equal(toggleBtn.textContent, "Guava OFF");
assert.equal(mascotWrap.className, "guava-anim-idle");

// 2. Typing a large prompt triggers dramatic reaction + predicted total tokens
promptBox.innerText =
  "Hi there ChatGPT, your assignment is to conduct a comprehensive investigation into our slow database. " +
  "Could you please help me in order to optimize this very slow query? ".repeat(9) +
  "Thank you so much!";
promptBox.dispatchEvent({ type: "input" });
await new Promise((r) => setTimeout(r, 10));
const beforeMatch = statsSpan.textContent.match(/^(\d+) tok \(~(\d+) est\)/);
assert.ok(beforeMatch && Number(beforeMatch[1]) >= 130 && Number(beforeMatch[2]) > Number(beforeMatch[1]));
assert.match(dramaTag.textContent, /Whoa|Heavy|Huge/);

await compressBtn._listeners.click[0]();
await new Promise((r) => setTimeout(r, 10));
assert.ok(!promptBox.innerText.toLowerCase().includes("could you please"));
assert.match(statsSpan.textContent, /\(\d+ saved\)/);
assert.equal(mascotWrap.className, "guava-anim-saved");
assert.equal(dramaTag.textContent, "Yay! Saved!");

// Clicking Optimize a second time must NOT double-count savings
const savedAfterFirst = statsSpan.textContent;
await compressBtn._listeners.click[0]();
await new Promise((r) => setTimeout(r, 10));
assert.match(statsSpan.textContent, /already concise/);
assert.notEqual(savedAfterFirst, "");

// 3. Reply button cycles OFF -> Lite (short) -> Full (proper) -> Ultra (detailed) -> OFF
await briefBtn._listeners.click[0]();
assert.equal(briefBtn.textContent, "Reply: Lite");
assert.ok(promptBox.innerText.includes("[Reply: Lite"));

await briefBtn._listeners.click[0]();
assert.equal(briefBtn.textContent, "Reply: Full");
assert.ok(promptBox.innerText.includes("[Reply: Full"));

await briefBtn._listeners.click[0]();
assert.equal(briefBtn.textContent, "Reply: Ultra");
assert.ok(promptBox.innerText.includes("[Reply: Ultra"));

await briefBtn._listeners.click[0]();
assert.equal(briefBtn.textContent, "Reply: OFF");
assert.ok(!promptBox.innerText.includes("[Reply:"));

console.log("ALL EXTENSION DOM TESTS PASSED");
process.exit(0);
