"use strict";
const token = document.querySelector("meta[name=token]").content;
const log = document.getElementById("log");
let drawn = 0;
const cards = new Map();            // question id -> card element

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;   // never innerHTML: texts come from users and models
  return e;
}
async function post(path, body) {
  const r = await fetch(path, {method: "POST", headers: {"X-Token": token}, body: JSON.stringify(body)});
  if (!r.ok) throw new Error((await r.json().catch(() => ({error: "The studio did not accept that."}))).error);
}
function media(file, alt) {
  const src = "/media/" + encodeURIComponent(file);
  if (file.endsWith(".mp4")) {
    const v = el("video");
    v.src = src; v.controls = true; v.loop = true; v.muted = true; v.autoplay = true; v.playsInline = true;
    v.addEventListener("pointerdown", () => post("/viewed", {file}).catch(() => {}), {once: true});
    return v;
  }
  const i = el("img");
  i.src = src; i.alt = alt || file;
  i.addEventListener("click", ev => {
    ev.stopPropagation();
    const big = document.getElementById("big");
    big.replaceChildren(Object.assign(el("img"), {src, alt: i.alt}));
    document.getElementById("zoom").showModal();
    post("/viewed", {file}).catch(() => {});
  });
  return i;
}
function question(e) {
  const c = el("div", "card");
  c.append(el("p", "", e.question));
  if (e.why) c.append(el("p", "why", e.why));
  const box = el("div", "options"), picked = new Set();
  for (const o of e.options) {
    const wrap = el("div");
    if (o.media) { const m = el("div", "media1"); m.append(media(o.media, o.label)); wrap.append(m); }
    const b = el("button", "option");
    b.type = "button"; b.setAttribute("aria-pressed", "false");
    b.append(el("b", "", o.label));
    if (o.label === e.recommended) b.append(el("span", "rec", "my recommendation"), el("br"));
    b.append(el("small", "", o.description || ""));
    b.addEventListener("click", () => {
      const on = !picked.has(o.label);
      if (!e.multi) { picked.clear(); box.querySelectorAll(".option").forEach(x => x.setAttribute("aria-pressed", "false")); }
      on ? picked.add(o.label) : picked.delete(o.label);
      b.setAttribute("aria-pressed", String(on));
    });
    wrap.append(b);
    box.append(wrap);
  }
  const row = el("div", "row"), note = el("input"), go = el("button", "go", "Answer");
  note.placeholder = "Anything to add, or something else entirely";
  note.setAttribute("aria-label", "Comment on: " + e.question);
  go.type = "button";
  const status = el("div", "done");
  go.addEventListener("click", async () => {
    if (!picked.size && !note.value.trim()) { status.textContent = "Pick an option or write a comment first."; return; }
    try { await post("/answer", {id: e.id, choice: [...picked], comment: note.value}); poll(); }
    catch (err) { status.textContent = err.message; }
  });
  row.append(note, go);
  c.append(box, row, status);
  cards.set(e.id, {status, go});
  return c;
}
function draw(e) {
  if (e.kind === "message") { log.append(el("div", "msg " + e.who + (e.error ? " error" : ""), e.text)); }
  else if (e.kind === "show") {
    const c = el("div", "card");
    if (e.caption) c.append(el("p", "", e.caption));
    const m = el("div", "media");
    e.files.forEach(f => m.append(media(f, e.caption)));
    c.append(m); log.append(c);
  } else if (e.kind === "ask") { log.append(question(e)); }
  else if (e.kind === "answer") {
    const c = cards.get(e.id);
    if (c) { c.status.textContent = "Recorded: " + [e.choice, e.comment].filter(Boolean).join(" / ") + ". You can change it."; c.go.textContent = "Change"; }
  } else if (e.kind === "preference") {
    const li = el("li", "", e.text + " ");
    li.append(el("small", "", `(${e.source}, ${e.strength})`));
    document.getElementById("prefs").append(li);
  }
}
async function poll() {
  try {
    const d = await (await fetch("/events")).json();
    document.getElementById("session").textContent = d.session;
    document.getElementById("state").textContent = d.busy ? "the agent is working; pictures take a minute or two"
      : d.agent ? "" : "answers are saved; your designer reads them in the next turn";
    for (; drawn < d.events.length; drawn++) draw(d.events[drawn]);
  } catch { document.getElementById("state").textContent = "the studio is not running"; }
}
document.getElementById("say").addEventListener("submit", async ev => {
  ev.preventDefault();
  const t = document.getElementById("text");
  if (!t.value.trim()) return;
  try { await post("/message", {text: t.value}); t.value = ""; poll(); }
  catch (err) { document.getElementById("state").textContent = err.message; }
});
document.getElementById("text").addEventListener("keydown", ev => {
  if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); document.getElementById("say").requestSubmit(); }
});
document.getElementById("close").addEventListener("click", () => document.getElementById("zoom").close());
poll();
setInterval(poll, 2000);
