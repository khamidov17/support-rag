(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const messages = $("messages"), form = $("ask-form"), input = $("question"), sendBtn = $("send");
  const SUGGESTIONS = ["How do I reset my password?", "How do I cancel my subscription?", "What are the API rate limits?"];

  // ---- settings (persisted when storage is available) ----
  const settings = { strategy: "recursive", rerank: true };
  try { Object.assign(settings, JSON.parse(localStorage.getItem("rag-settings") || "{}")); } catch (e) { /* ignore */ }
  $("strategy").value = settings.strategy; $("rerank").checked = !!settings.rerank;
  function saveSettings() {
    settings.strategy = $("strategy").value; settings.rerank = $("rerank").checked;
    try { localStorage.setItem("rag-settings", JSON.stringify(settings)); } catch (e) { /* ignore */ }
  }
  $("strategy").addEventListener("change", saveSettings);
  $("rerank").addEventListener("change", saveSettings);
  function drawer(open) {
    $("drawer").classList.toggle("open", open); $("drawer").setAttribute("aria-hidden", String(!open));
    $("scrim").classList.toggle("hidden", !open);
  }
  $("settings-btn").onclick = () => drawer(true);
  $("close-drawer").onclick = $("scrim").onclick = () => drawer(false);

  // ---- tabs ----
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => { x.classList.toggle("active", x === t); x.setAttribute("aria-selected", String(x === t)); });
    $("tab-chat").classList.toggle("hidden", t.dataset.tab !== "chat");
    $("tab-upload").classList.toggle("hidden", t.dataset.tab !== "upload");
    if (t.dataset.tab === "upload") loadDocs();
  }));

  // ---- rendering ----
  function esc(s) { return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function inline(s) {
    return esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\[(\d+)\]/g, (m, n) => `<button type="button" class="chip" data-n="${n}" aria-expanded="false">${n}</button>`);
  }
  function renderText(text) {
    const out = []; let list = null;
    for (const line of text.split("\n")) {
      const m = line.match(/^\s*(\d+)[.)]\s+(.*)/);
      if (m) { (list = list || []).push(m[2]); continue; }
      if (list) { out.push("<ol>" + list.map((x) => `<li>${inline(x)}</li>`).join("") + "</ol>"); list = null; }
      if (line.trim()) out.push(`<p>${inline(line)}</p>`);
    }
    if (list) out.push("<ol>" + list.map((x) => `<li>${inline(x)}</li>`).join("") + "</ol>");
    return out.join("");
  }
  function addMsg(cls) {
    $("empty") && $("empty").remove();
    const el = document.createElement("div"); el.className = "msg " + cls; messages.appendChild(el);
    return el;
  }
  function bubble(parent, html) { const b = document.createElement("div"); b.className = "bubble"; b.innerHTML = html; parent.appendChild(b); return b; }
  function scroll() { messages.scrollTop = messages.scrollHeight; }

  function wireChips(msgEl, bubbleEl, state) {
    bubbleEl.querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
      const n = Number(chip.dataset.n), open = chip.getAttribute("aria-expanded") === "true";
      msgEl.querySelectorAll(".source-card").forEach((c) => c.remove());
      bubbleEl.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-expanded", "false"));
      if (open) return;
      chip.setAttribute("aria-expanded", "true");
      const src = state.sources[n - 1], cit = state.citations.find((c) => c.n === n);
      const card = document.createElement("div"); card.className = "source-card";
      card.innerHTML = src
        ? `<div class="t">${esc(src.title)}</div><div class="h">${esc(src.heading_path || src.document_id)}</div>` +
          (cit && cit.quote ? `<blockquote>&ldquo;${esc(cit.quote)}&rdquo;</blockquote>` : "")
        : "<div class=\"h\">Source not available</div>";
      bubbleEl.after(card);
    }));
  }
  function footer(msgEl, d) {
    const l = d.latency_ms || {}, t = d.tokens || {};
    const f = document.createElement("div"); f.className = "footer";
    const cost = d.cost_usd ? `$${d.cost_usd.toFixed(5)}` : "$0";
    f.textContent = `${Math.round(l.total || 0)} ms (retrieve ${Math.round(l.retrieve || 0)}, rerank ${Math.round(l.rerank || 0)}, generate ${Math.round(l.generate || 0)})` +
      (t.input ? ` · ${t.input}→${t.output || 0} tokens` : "") + ` · ${cost}`;
    msgEl.appendChild(f);
  }
  function handoff(msgEl, data) {
    const h = document.createElement("div"); h.className = "handoff";
    h.innerHTML = `<strong>I don't know &mdash; handed to a human</strong>${esc(data.message || "")}`;
    msgEl.appendChild(h);
  }

  // ---- ask (SSE) ----
  let busy = false;
  function ask(question) {
    if (busy) return; busy = true; sendBtn.disabled = true;
    const u = addMsg("user"); bubble(u, `<p>${esc(question)}</p>`);
    const a = addMsg("bot"); const b = bubble(a, ""); b.classList.add("cursor");
    const state = { sources: [], citations: [], text: "" };
    const qs = new URLSearchParams({ question, strategy: settings.strategy, rerank: String(settings.rerank) });
    const es = new EventSource("/api/ask/stream?" + qs);
    let ended = false;
    const end = () => { ended = true; es.close(); b.classList.remove("cursor"); busy = false; sendBtn.disabled = false; input.focus(); scroll(); };
    const on = (name, fn) => es.addEventListener(name, (e) => { try { fn(JSON.parse(e.data)); } catch (err) { console.error(err); } });
    on("sources", (d) => { state.sources = d; });
    on("token", (d) => { state.text += d; b.innerHTML = renderText(state.text); scroll(); });
    on("citations", (d) => { state.citations = d; });
    on("done", (d) => {
      b.innerHTML = renderText(d.answer || state.text); b.classList.remove("cursor");
      wireChips(a, b, state); footer(a, d); end();
    });
    on("abstain", (d) => { b.remove(); handoff(a, d); if (d.latency_ms) footer(a, d); end(); });
    es.onerror = () => {
      if (ended) return;
      b.remove(); const err = document.createElement("div"); err.className = "handoff";
      err.innerHTML = "<strong>Something went wrong</strong>The request failed or was rate limited. Please try again in a moment.";
      a.appendChild(err); end();
    };
  }
  form.addEventListener("submit", (e) => { e.preventDefault(); const q = input.value.trim(); if (!q) return; input.value = ""; ask(q); });
  SUGGESTIONS.forEach((s) => {
    const btn = document.createElement("button"); btn.type = "button"; btn.textContent = s;
    btn.onclick = () => ask(s); $("suggestions").appendChild(btn);
  });

  // ---- documents ----
  const fileIn = $("file");
  fileIn.addEventListener("change", () => { $("file-label").textContent = fileIn.files[0] ? fileIn.files[0].name : "Choose a file or drop it here"; });
  const drop = $("drop");
  ["dragover", "dragenter"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { fileIn.files = e.dataTransfer.files; fileIn.dispatchEvent(new Event("change")); } });
  drop.addEventListener("click", (e) => { e.preventDefault(); fileIn.click(); });

  $("upload-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!fileIn.files[0]) { $("upload-status").textContent = "Choose a file first."; return; }
    const fd = new FormData(); fd.append("file", fileIn.files[0]);
    $("upload-btn").disabled = true; $("upload-status").textContent = "Uploading and indexing...";
    try {
      const r = await fetch("/api/documents?sync=true", { method: "POST", body: fd });
      const d = await r.json().catch(() => ({}));
      $("upload-status").textContent = r.ok ? `Indexed ${d.document_id || fileIn.files[0].name}.` : `Upload failed (${r.status}): ${d.detail || "error"}`;
      if (r.ok) { fileIn.value = ""; $("file-label").textContent = "Choose a file or drop it here"; loadDocs(); }
    } catch (err) { $("upload-status").textContent = "Upload failed: network error."; }
    $("upload-btn").disabled = false;
  });
  async function loadDocs() {
    const ul = $("docs");
    try {
      const r = await fetch("/api/documents"); if (!r.ok) throw new Error(r.status);
      const data = await r.json(); const docs = Array.isArray(data) ? data : data.documents || [];
      ul.innerHTML = docs.length ? "" : '<li class="muted">No documents yet.</li>';
      docs.forEach((d) => {
        const li = document.createElement("li");
        li.innerHTML = `<div class="name"><b>${esc(d.title || d.id)}</b><span>${esc(d.id)}${d.category ? " · " + esc(d.category) : ""}${d.source_type ? " · " + esc(d.source_type) : ""}</span></div>`;
        const del = document.createElement("button"); del.textContent = "Delete";
        del.onclick = async () => { if (confirm("Delete " + (d.title || d.id) + "?")) { await fetch("/api/documents/" + encodeURI(d.id), { method: "DELETE" }); loadDocs(); } };
        li.appendChild(del); ul.appendChild(li);
      });
    } catch (err) { ul.innerHTML = '<li class="muted">Could not load documents.</li>'; }
  }
  $("refresh").onclick = loadDocs;
})();
