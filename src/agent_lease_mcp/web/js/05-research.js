// ── Výzkum ──
const RS_LABEL = {running: "Probíhající výzkum", synthesizing: "Syntéza", done: "Hotovo", partial: "Částečně", failed: "Selhalo", cancelled: "Zrušeno"};
const RS_FIN = ["succeeded", "failed", "dead_letter", "cancelled", "needs_review"];
let rsSel = null, rsFilter = "all", rsTab = "summary";
function loadResearch() {
  fetch("/api/research").then(r => r.ok ? r.json() : Promise.reject(r)).then(d => { dashResearch = d.research || []; renderResearchPage(); })
    .catch(() => { document.getElementById("rsList").textContent = "Výzkum se nepodařilo načíst."; });
}
const rsParts = r => (r.parts || []).filter(p => p.role === "part");
function rsProgress(r) {
  if (r.state === "done") return 100;
  const parts = rsParts(r), fin = parts.filter(p => RS_FIN.includes(p.state)).length;
  return Math.round(100 * (fin + (r.state === "partial" ? 1 : 0)) / (parts.length + 1));
}
function rsSteps(r) {
  const st = r.state, stopped = ["failed", "cancelled"].includes(st);
  return [["Zadání", "done"], ["Části", st === "running" ? "now" : stopped && !r.synth_id ? "fail" : "done"],
    ["Syntéza", st === "synthesizing" ? "now" : ["done", "partial"].includes(st) ? "done" : stopped && r.synth_id ? "fail" : ""],
    ["Hotovo", st === "done" ? "done" : st === "partial" ? "warn" : stopped ? "fail" : ""]];
}
const URL_RE = /https?:[/][/][^ <>()"'`]+/g, FILE_RE = /(?:^|[ (`])((?:[A-Za-z0-9_.-]+[/])*[A-Za-z0-9_.-]+[.](?:md|py|ts|tsx|js|cjs|json|toml|rs|yml|yaml))(?![A-Za-z0-9_])/g;
const flat = t => String(t || "").split(String.fromCharCode(10)).join(" ").split(String.fromCharCode(9)).join(" ");
const trimUrl = u => { while (u && ".,;:!?)]".includes(u.slice(-1))) u = u.slice(0, -1); return u; };
function rsRefs(r) {
  const text = flat([r.question, r.summary].join(" "));
  const urls = [...new Set((text.match(URL_RE) || []).map(trimUrl))];
  const files = [...new Set([...text.matchAll(FILE_RE)].map(m => m[1]))].filter(f => !urls.some(u => u.includes(f)));
  return {urls, files};
}
function renderResearchPage() {
  const runs = dashResearch;
  const kb = dashKnowledge;
  const active = (runs || []).filter(r => ["running", "synthesizing"].includes(r.state));
  const fin = (runs || []).filter(r => ["done", "partial", "failed", "cancelled"].includes(r.state));
  const allRefs = new Set(); (runs || []).forEach(r => { const x = rsRefs(r); x.urls.forEach(u => allRefs.add(u)); });
  const spend = (runs || []).reduce((s, r) => s + (r.spend_tokens || 0), 0);
  metricsRow("rsMetrics", [
    ["Aktivní výzkumy", runs ? active.length : "—", "search", "cyan"],
    ["Probíhající části", runs ? runs.reduce((s, r) => s + rsParts(r).filter(p => !RS_FIN.includes(p.state)).length, 0) : "—", "flask", "orange"],
    ["Dokončené", runs ? runs.filter(r => ["done", "partial"].includes(r.state)).length : "—", "check", "green"],
    ["Citované zdroje", runs ? allRefs.size : "—", "link", "purple", "Odkazy uvedené v zadáních a souhrnech"],
    ["Spotřeba tokenů", runs ? spend.toLocaleString("cs-CZ") : "—", "bars", "purple", "Součet spotřeby posledních výzkumů"],
    ["Úspěšnost", runs && fin.length ? Math.round(100 * runs.filter(r => r.state === "done").length / fin.length) + " %" : "—", "star", "cyan", "Hotové bez výpadku ze všech ukončených"],
  ]);
  if (currentView !== "research") return;
  if (runs === null) return;
  const F = {all: () => true, active: r => ["running", "synthesizing"].includes(r.state), done: r => ["done", "partial"].includes(r.state), failed: r => ["failed", "cancelled"].includes(r.state)};
  const list = runs.filter(F[rsFilter]);
  setHTMLIfChanged(document.getElementById("rsChips"), chipsHTML([["all", `Vše (${runs.length})`], ["active", `Probíhající (${runs.filter(F.active).length})`], ["done", `Dokončené (${runs.filter(F.done).length})`], ["failed", `Neúspěšné (${runs.filter(F.failed).length})`]], rsFilter, "data-rs-filter"));
  document.querySelectorAll("[data-rs-filter]").forEach(b => b.onclick = () => { rsFilter = b.dataset.rsFilter; renderResearchPage(); });
  if (rsSel === null || !runs.some(r => r.id === rsSel)) rsSel = (active[0] || runs[0] || {}).id ?? null;
  setHTMLIfChanged(document.getElementById("rsList"), list.length ? list.map(r => {
    const p = rsProgress(r), who = [...new Set(rsParts(r).map(x => x.recipient).filter(Boolean))];
    return `<button type="button" class="pg-item${r.id === rsSel ? " on" : ""}" data-rs="${r.id}"><span class="pg-ic">${icon(["running", "synthesizing"].includes(r.state) ? "search" : r.state === "done" ? "check" : "cube")}</span><span class="pg-item-body"><span class="pg-item-title">${esc(r.question)}</span><span class="pg-item-sub">#${r.id} · ${esc(RS_LABEL[r.state] || r.state)} · ${esc(when(r.created_at))}</span><span class="pg-item-foot">${(who.length ? who : [r.requester]).map(whoBadge).join("")}<span class="bar"><i style="width:${p}%"></i></span><b>${p} %</b></span></span></button>`;
  }).join("") : `<div class="empty">${runs.length ? "Pro tento filtr nic není." : "Zatím žádný výzkum. Zadej ho tlačítkem Nový výzkum."}</div>`);
  document.querySelectorAll("[data-rs]").forEach(b => b.onclick = () => { rsSel = Number(b.dataset.rs); renderResearchPage(); });
  const r = runs.find(x => x.id === rsSel), det = document.getElementById("rsDetail");
  if (!r) { setHTMLIfChanged(det, "<div class='empty'>Vyber výzkum ze seznamu.</div>"); setHTMLIfChanged(document.getElementById("rsParts"), ""); setHTMLIfChanged(document.getElementById("rsLinks"), ""); return; }
  const p = rsProgress(r), parts = rsParts(r), done = parts.filter(x => x.state === "succeeded").length, refs = rsRefs(r);
  const tone = r.state === "done" ? "ok" : ["failed", "cancelled"].includes(r.state) ? "bad" : r.state === "partial" ? "muted" : "";
  const concl = r.state === "done" ? ["", "Výzkum je hotový", "Zjištění jsou neověřená, dokud je nepotvrdí jiný agent nebo člověk v paměti."]
    : r.state === "partial" ? ["warn", "Souhrn je neúplný", "Část podtémat nedoběhla včas" + (r.reason ? ": " + r.reason : ".")]
    : ["failed", "cancelled"].includes(r.state) ? ["warn", RS_LABEL[r.state], r.reason || "Důvod není zaznamenaný."]
    : ["", "Výzkum běží", `Hotovo ${done} z ${parts.length} částí${r.state === "synthesizing" ? ", běží syntéza" : ""}. Termín ${when(r.deadline_at)}.`];
  const tabs = [["summary", "Hlavní zjištění"], ["question", "Zadání"], ["details", "Detaily"]];
  const body = rsTab === "summary" ? (r.summary ? mdLite(r.summary) : `<p class="note">${["running", "synthesizing"].includes(r.state) ? "Souhrn vznikne po syntéze." : "Souhrn není k dispozici."}</p>`)
    : rsTab === "question" ? `<p style="white-space:pre-wrap">${esc(r.question)}</p>`
    : `<dl class="kv"><dt>Zadal</dt><dd>${esc(nameOf(r.requester))}</dd><dt>Druh</dt><dd>${esc(r.kind)}</dd>${r.model ? `<dt>Model</dt><dd>${esc(r.model)}</dd>` : ""}${r.repo ? `<dt>Repozitář</dt><dd class="path">${esc(r.repo)}${r.repo_commit ? " @ " + esc(r.repo_commit.slice(0, 10)) : ""}</dd>` : ""}<dt>Tokeny</dt><dd>${esc((r.spend_tokens || 0).toLocaleString("cs-CZ"))} z ${esc((r.budget_tokens || 0).toLocaleString("cs-CZ"))}</dd><dt>Zadáno</dt><dd>${esc(when(r.created_at))}</dd><dt>Termín</dt><dd>${esc(when(r.deadline_at))}</dd>${r.finished_at ? `<dt>Dokončeno</dt><dd>${esc(when(r.finished_at))}</dd>` : ""}${r.reason ? `<dt>Poznámka</dt><dd>${esc(r.reason)}</dd>` : ""}</dl>`;
  setHTMLIfChanged(det, `<div class="pg-head">${icon("search")}<h2 title="${esc(r.question)}">${esc(r.question)}</h2><span class="pill ${tone}">${esc(RS_LABEL[r.state] || r.state)}</span></div>`
    + `<p class="pg-desc">#${r.id} · ${esc(r.kind)} · zadal ${esc(nameOf(r.requester))}</p>`
    + `<div class="pg-progress">Celkový postup<span class="bar" role="progressbar" aria-valuenow="${p}" aria-valuemin="0" aria-valuemax="100" aria-label="Postup výzkumu"><i style="width:${p}%"></i></span><b>${p} %</b></div>`
    + stepperHTML(rsSteps(r))
    + `<div class="tabs" role="tablist">${tabs.map(([id, l]) => `<button type="button" role="tab" data-rs-tab="${id}" aria-selected="${id === rsTab}">${l}</button>`).join("")}</div>`
    + `<div class="tab-body" role="tabpanel">${body}</div>`
    + `<div class="conclusion ${concl[0]}">${icon("flag")}<div><b>${esc(concl[1])}</b>${esc(concl[2])}</div></div>`
    + (["running", "synthesizing"].includes(r.state) ? '<div class="pg-actions"><button class="btn" data-rs-cancel>✕ Zrušit výzkum</button></div>' : ""));
  det.querySelectorAll("[data-rs-tab]").forEach(b => b.onclick = () => { rsTab = b.dataset.rsTab; renderResearchPage(); });
  const cancel = det.querySelector("[data-rs-cancel]");
  if (cancel) cancel.onclick = () => { if (!confirm("Zrušit výzkum včetně běžících částí a syntézy?")) return; cancel.disabled = true; post("/api/research-cancel", {id: r.id}).then(() => loadResearch()); };
  document.getElementById("rsPartsCount").textContent = `(${parts.length})`;
  const PART = s => s === "succeeded" ? ["ok", "✓"] : ["failed", "dead_letter", "cancelled"].includes(s) ? ["bad", "✕"] : s === "needs_review" ? ["warn", "!"] : ["started", "leased"].includes(s) ? ["work", "▸"] : ["", "○"];
  setHTMLIfChanged(document.getElementById("rsParts"), parts.length ? parts.map(x => { const [t, sym] = PART(x.state); return `<li class="src-row"><span class="st-dot ${t}" aria-hidden="true">${sym}</span><span class="task-text" title="${esc(x.topic)}">${esc(x.topic)}</span>${x.recipient ? whoBadge(x.recipient) : ""}<span class="sr-only">${esc(x.state || "neznámý stav")}</span></li>`; }).join("") : "<li class='empty'>Výzkum nemá samostatné části.</li>");
  setHTMLIfChanged(document.getElementById("rsLinks"), refs.urls.length || refs.files.length
    ? refs.urls.map(u => `<a class="link-row" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${icon("link")}<span>${esc(u.replace(/^https?:[/][/]/, ""))}</span>↗</a>`).join("") + refs.files.slice(0, 12).map(f => `<div class="link-row">${icon("doc")}<span title="${esc(f)}">${esc(f)}</span></div>`).join("")
    : "<div class='empty'>Souhrn neuvádí žádné odkazy ani soubory.</div>");
  void kb;
}
document.getElementById("rsNew").onclick = () => {
  const q = prompt("Na co se má výzkum zaměřit? Úkol dostane Ada a spustí ho nástrojem research.");
  if (!q || !q.trim()) return;
  post("/api/send", {kind: "task", to: "claude-code", text: "Spusť prosím výzkum nástrojem research a pak mi shrň výsledek: " + q.trim()})
    .then(ok => { if (ok) alert("Úkol jsem poslal Adě. Výzkum se tady objeví, jakmile ho spustí."); });
};

