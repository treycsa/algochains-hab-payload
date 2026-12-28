// Runs the script of one web page without a browser, for test_pages.py. The clock is made up, so an hour takes no time.
//
// Reads {"script": text, "ids": {id: is it hidden at the start}, "wide": pixels, "address": what the page has to ask for,
// "steps": [[answer, seconds], ...]} and prints, after each step, what stands in each element: HTML, or null if it is hidden. An answer is
// what the server sends, or one of these words:
//   "none"   nobody listens there
//   "hangs"  nothing ever comes back
//   "stops"  the answer begins, and its end never comes
//   "wide"   somebody makes the window narrower
//   "touch"  a finger touches each drawing in the middle, and stays there
//   "leave"  it goes away
"use strict";
const vm = require("vm"), job = JSON.parse(require("fs").readFileSync(0, "utf8"));
const timers = new Map(), elements = {};
let now = 0, number = 0, mode;

const escaped = s => String(s).replace(/[&<>]/g, c => `&#${c.charCodeAt()};`);

class Element {
  constructor(hidden, id) {                  // all are of one size, and only the panel of the filmed page stands on the right
    Object.assign(this, {hidden, innerHTML: "", style: {}, clientWidth: job.wide, clientHeight: 600, offsetTop: 16, offsetHeight: 160,
      offsetWidth: job.wide / 4, offsetLeft: id === "side" ? job.wide * 0.7 : job.wide / 20});
  }
  set textContent(text) { this.innerHTML = escaped(text); }
  append(...all) { for (const x of all) this.innerHTML += x instanceof Element ? "<br>" : escaped(x); }
  getBoundingClientRect() { return {left: 0, top: 0}; }
  setAttribute(name, value) { this[name] = value; }
}
for (const [id, hidden] of Object.entries(job.ids)) elements[id] = new Element(hidden, id);

function find(id) {                          // a part can also be inside a drawing
  if (!elements[id] && Object.values(elements).some(e => e.innerHTML.includes(` id="${id}"`))) elements[id] = new Element(false);
  return elements[id] || null;
}

function fetch(url, {signal}) {
  if (url !== job.address) {
    console.error(`The page asks for ${url}.`);
    process.exit(2);
  }
  const never = new Promise((_, no) => signal.addEventListener("abort", () => no(new Error("aborted"))));
  never.catch(() => {});
  if (mode === "none") return Promise.reject(new Error("refused"));
  if (mode === "hangs") return never;
  const text = JSON.stringify(mode);
  return Promise.resolve({json: () => mode === "stops" ? never : Promise.resolve(JSON.parse(text))});
}

const timer = every => (run, ms) => { timers.set(++number, {run, at: now + ms, every: every && ms}); return number; };
const page = vm.createContext({
  fetch, AbortController, performance: {now: () => now},
  setTimeout: timer(false), setInterval: timer(true), clearTimeout: n => timers.delete(n),
  document: {getElementById: find, createElement: () => new Element(false)},
});

async function pass(ms) {
  const end = now + ms;
  for (;;) {
    for (let i = 0; i < 5; i++) await new Promise(setImmediate);       // whatever waits for an answer goes on
    const [n, next] = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at || a[0] - b[0])[0] || [];
    if (!next) break;
    now = next.at;
    if (next.every) next.at += next.every; else timers.delete(n);
    next.run();
  }
  now = end;
}

(async () => {
  const seen = [];
  mode = job.steps[0][0];
  vm.runInContext(job.script, page);
  for (const [answer, seconds] of job.steps) {
    if (answer === "wide") { for (const e of Object.values(elements)) e.clientWidth *= 0.6; page.onresize(); }
    else if (answer === "touch") for (const e of Object.values(elements)) e.onpointermove?.({clientX: e.clientWidth / 2, clientY: 100});
    else if (answer === "leave") for (const e of Object.values(elements)) e.onpointerleave?.();
    else mode = answer;
    await pass(1000 * seconds);
    seen.push(Object.fromEntries(Object.entries(elements).map(([id, e]) => [id, e.hidden ? null : e.innerHTML])));
  }
  console.log(JSON.stringify(seen));
})();
