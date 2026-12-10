// ── Stránky Kvalita, Výzkum, Paměť, Nastavení (předlohy 01/03/04/06, jen skutečná data) ──
const IC = {
  search:'<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
  layers:'<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
  flask:'<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/><path d="M7.5 15h9"/>',
  check:'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  bookmark:'<path d="M6 3h12v18l-6-4-6 4z"/>',
  bars:'<path d="M5 20V12M10 20V8M15 20v-6M20 20V4"/>',
  target:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  doc:'<path d="M6 3h9l4 4v14H6z"/><path d="M9 12h7M9 16h5"/>',
  link:'<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  pulse:'<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  shield:'<path d="M12 3 4 6v6c0 4 4 7 8 9 4-2 8-5 8-9V6Z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
  star:'<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  alert:'<path d="M12 4 2.5 20h19z"/><path d="M12 10v4M12 17v.5"/>',
  db:'<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/>',
  folder:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  network:'<circle cx="12" cy="5" r="2.5"/><circle cx="5" cy="19" r="2.5"/><circle cx="19" cy="19" r="2.5"/><path d="M12 7.5v4M12 11.5 6.5 17M12 11.5l5.5 5.5"/>',
  flag:'<path d="M5 21V4"/><path d="M5 4h12l-2 4 2 4H5"/>',
  gear:'<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  users:'<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M16 4.5a3.5 3.5 0 0 1 0 7M18 14c2 .8 3 2.7 3 6"/>',
  lock:'<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  stop:'<circle cx="12" cy="12" r="9"/><path d="M9 9h6v6H9z"/>',
  sliders:'<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  cube:'<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  review:'<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="12" r="2.5"/><path d="M6 8.5v7M8.5 6H12a4 4 0 0 1 4 4v-.5"/>',
  bridge:'<path d="M3 17h18M5 17V9M19 17V9M5 9c4 4 10 4 14 0"/>',
};
function icon(n) { return `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[n] || ""}</svg>`; }
function paintIcons(root = document) {
  root.querySelectorAll("i[data-ic]:not([data-painted])").forEach(i => { i.innerHTML = icon(i.dataset.ic); i.dataset.painted = "1"; i.setAttribute("aria-hidden", "true"); });
}
paintIcons();
function metricsRow(id, items) {
  setHTMLIfChanged(document.getElementById(id), items.map(([label, value, ic, tone, title, goto]) =>
    `<div class="metric" data-tone-card="${tone}"${title ? ` title="${esc(title)}"` : ""}${goto ? ` data-mgoto="${goto}" tabindex="0" role="link"` : ""}><span class="metric-icon" aria-hidden="true">${icon(ic)}</span><div><div class="metric-label">${esc(label)}</div><div class="metric-value${String(value).length > 7 ? " small" : ""}">${esc(value)}</div></div></div>`).join(""));
}
// Klik na dlaždici se cílem (data-mgoto): „attn“ = panel Čeká na tebe, jinak stránka.
document.addEventListener("click", e => { const m = e.target.closest("[data-mgoto]"); if (!m) return;
  if (m.dataset.mgoto === "attn") { renderAttention(); document.getElementById("attnDialog").showModal(); } else showView(m.dataset.mgoto); });
document.addEventListener("keydown", e => { const m = e.target.closest && e.target.closest("[data-mgoto]"); if (m && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); m.click(); } });
function when(t) {
  if (t === null || t === undefined || t === "") return "";
  const d = typeof t === "number" ? new Date(t * 1000) : new Date(t);
  if (isNaN(d)) return "";
  const day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime(), today = day(new Date());
  const hm = d.toLocaleTimeString("cs-CZ", {hour: "2-digit", minute: "2-digit"});
  return day(d) === today ? "Dnes " + hm : day(d) === today - 86400000 ? "Včera " + hm : d.toLocaleDateString("cs-CZ", {day: "numeric", month: "numeric"}) + " " + hm;
}
function agentKey(a) { return a === "claude-code" || a === "claude-code-bridge" ? "ada" : a === "codex" || a === "codex-bridge" ? "nox" : ""; }
function whoBadge(a) { const k = agentKey(a); return `<span class="who-badge ${k || "other"}">${esc(k === "ada" ? "Ada" : k === "nox" ? "Nox" : nameOf(a))}</span>`; }
function actItem(agent, t, text) {
  const k = agentKey(agent), plain = String(text || "").replace(/[*`]/g, "");
  const face = k ? `<img class="act-portrait" src="/assets/${k}.webp" alt="">` : `<span class="act-portrait act-initial" aria-hidden="true">${esc(initial(agent))}</span>`;
  return `<li class="act" data-agent="${k || "human"}">${face}<div class="act-body"><div class="act-head"><b>${esc(k === "ada" ? "Ada" : k === "nox" ? "Nox" : nameOf(agent))}</b><time>${esc(when(t))}</time></div><p>${esc(plain.slice(0, 140))}${plain.length > 140 ? "…" : ""}</p></div></li>`;
}
function chipsHTML(items, current, attr) {
  return items.map(([id, label]) => `<button type="button" class="chip${id === current ? " on" : ""}" ${attr}="${esc(id)}" aria-pressed="${id === current}">${esc(label)}</button>`).join("");
}
const STEP_SR = {done: "hotovo", now: "probíhá", fail: "selhalo", warn: "vyžaduje kontrolu", "": "čeká"};
function stepperHTML(steps) {
  return `<ol class="stepper">${steps.map(([label, s]) => `<li class="${s}"><span class="node" aria-hidden="true">${s === "done" ? "✓" : s === "fail" ? "✕" : s === "warn" ? "!" : ""}</span>${esc(label)}<span class="sr-only">: ${STEP_SR[s] || s}</span></li>`).join("")}</ol>`;
}
function inlineMd(s) { return esc(s).replace(/[*][*](.+?)[*][*]/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>"); }
function mdLite(text) {
  const out = []; let list = false;
  for (const raw of String(text || "").split(String.fromCharCode(10))) {
    const line = raw.trimEnd(), li = /^[ ]*(?:[-*•]|[0-9]+[.)])[ ]+(.*)/.exec(line);
    if (li) { if (!list) { out.push("<ul>"); list = true; } out.push(`<li>${inlineMd(li[1])}</li>`); continue; }
    if (list) { out.push("</ul>"); list = false; }
    if (!line.trim()) continue;
    const h = /^#{1,6}[ ]+(.*)/.exec(line);
    out.push(h ? `<h4>${inlineMd(h[1])}</h4>` : `<p>${inlineMd(line)}</p>`);
  }
  if (list) out.push("</ul>");
  return `<div class="md">${out.join("")}</div>`;
}
function dedupeActivity(list) {
  const seen = new Set();   // Nox posílá výsledek úkolu i jako odpověď na každou navázanou zprávu
  return list.filter(m => { const k = m.agent + "|" + String(m.text || "").replace(/^(Done|Hotovo) #[0-9]+: */, "").slice(0, 120); return !seen.has(k) && seen.add(k); });
}
function renderPageActivity() {
  const items = dedupeActivity(historyMessages().filter(m => agentKey(m.agent) && !isSystem(m)).reverse()).slice(0, 8);
  const html = items.length ? items.map(m => actItem(m.agent, Date.now() / 1000 - (m.seconds_ago || 0), m.text)).join("") : "<li class='empty'>Čekám na zprávy Ady a Noxe.</li>";
  document.querySelectorAll('[data-activity="agents"]').forEach(el => setHTMLIfChanged(el, html));
}
function renderPages() {
  if (currentView === "quality") renderQualityGate();
  else if (currentView === "research") renderResearchPage();
  else if (currentView === "memory") renderMemoryPage();
  else if (currentView === "settings") renderSettings();
  else if (currentView === "ops") renderOpsTasks();
  if (["quality", "research"].includes(currentView)) renderPageActivity();
}

// ── Kvalita ──
let qgFilter = "all", rvFilter = "you";
const QG_OPEN = s => ["REVIEW", "SETUP_REQUIRED"].includes(s);
function qgLatest() {
  const seen = new Set();
  // Nejnovější běh na repo; navíc každý starší běh, který čeká jen na lidské schválení (review #117).
  return (qgRecords || []).filter(r => (!seen.has(r.repository) && seen.add(r.repository)) || (r.policy_review_required && r.policy_review_status !== "approved"));
}
function renderQualityGate() {
  const latest = qgLatest(), all = latestReviewsAll || [];
  document.querySelectorAll("[data-qg-mode]").forEach(el => { el.textContent = qgRecords === null ? "Výsledky nejsou dostupné" : "Zaznamenané běhy kontrol"; });
  document.getElementById("qgCompactSummary").innerHTML = qgSummary(latest);
  document.querySelectorAll("[data-qg-state]").forEach(el => { el.title = QG_STATUS[el.dataset.qgState].meaning; });
  document.getElementById("qgCompactTable").innerHTML = qgTable(latest, {compact: true});
  document.querySelectorAll("#qgCompactTable [data-qg-project]").forEach(b => b.onclick = () => { qgSelected = latest[Number(b.dataset.qgProject)].run_id; showView("quality"); });
  const n = s => latest.filter(r => r.overall_status === s).length, known = qgRecords !== null;
  const approved = all.filter(r => r.verdict === "approved").length;
  metricsRow("qgMetrics", [
    ["Repozitáře", known ? latest.length : "—", "layers", "cyan"],
    ["Kontroly PASS", known ? n("PASS") : "—", "check", "green", "Poslední běh v repozitáři prošel všemi povinnými kontrolami"],
    ["Kontroly FAIL", known ? n("FAIL") : "—", "alert", "orange"],
    ["Ke kontrole", known ? latest.filter(r => QG_OPEN(r.overall_status)).length : "—", "flask", "purple"],
    ["Schválená review", all.length ? `${approved} / ${all.length}` : "—", "review", "purple", "Review se schvalujícím verdiktem ze všech zaznamenaných"],
    ["Čeká na tebe", latestReviewsAll === null ? "—" : all.filter(r => r.state === "escalated").length, "flag", "cyan", "Eskalovaná review po 3 kolech oprav", "attn"],
  ]);
  if (currentView !== "quality") return;
  const rows = latest.filter(r => qgFilter === "all" || (qgFilter === "open" ? QG_OPEN(r.overall_status) : r.overall_status === qgFilter));
  setHTMLIfChanged(document.getElementById("qgChips"), chipsHTML([["all", `Vše (${latest.length})`], ["PASS", `PASS (${n("PASS")})`], ["FAIL", `FAIL (${n("FAIL")})`], ["open", `Ke kontrole (${latest.filter(r => QG_OPEN(r.overall_status)).length})`]], qgFilter, "data-qg-filter"));
  document.querySelectorAll("[data-qg-filter]").forEach(b => b.onclick = () => { qgFilter = b.dataset.qgFilter; renderQualityGate(); });
  document.getElementById("qgRepoCount").textContent = known ? `(${latest.length})` : "";
  if (qgSelected === null || !latest.some(r => r.run_id === qgSelected)) qgSelected = rows[0] ? rows[0].run_id : null;
  setHTMLIfChanged(document.getElementById("qgProjectTable"), rows.length ? rows.map(r => {
    const name = String(r.repository || "").split("/").filter(Boolean).pop() || r.repository;
    return `<button type="button" class="pg-item${r.run_id === qgSelected ? " on" : ""}" data-qg-run="${r.run_id}" title="${esc(r.repository)}"><span class="pg-ic">${icon("shield")}</span><span class="pg-item-body"><span class="pg-item-title">${esc(name)}</span><span class="pg-item-sub">${esc(r.branch || "větev neuvedena")} · ${esc(when(r.timestamp))}</span><span class="pg-item-foot">${qgBadge(r.overall_status)}${r.agent ? whoBadge(r.agent) : ""}</span></span></button>`;
  }).join("") : `<div class="empty">${known ? "Žádný zaznamenaný běh kontrol pro tento filtr." : "Výsledky kontrol nejsou dostupné."}</div>`);
  document.querySelectorAll("[data-qg-run]").forEach(b => b.onclick = () => { qgSelected = Number(b.dataset.qgRun); renderQualityGate(); });
  const pending = qgRequests.filter(q => q.state !== "completed").slice(0, 5);
  const requestLabels = {queued: "čeká ve frontě", running: "kontroly běží", busy: "čeká na volný runner", refused: "je potřeba nastavení", interrupted: "běh byl přerušen"};
  setHTMLIfChanged(document.getElementById("qgRequests"), pending.length ? `<div class="qg-req"><b>Požadavky na kontrolu</b><ul>${pending.map(q => `<li>${esc(String(q.repository).split("/").pop())} · ${esc(requestLabels[q.state] || q.state)}${q.detail ? " · " + esc(q.detail) : ""}</li>`).join("")}</ul></div>` : "");
  renderQualityProject();
  // stav review
  const RS = [["approved", "Schválená", "ok", "✓"], ["awaiting_review", "Čeká na review", "work", "○"], ["changes_requested", "Požadované změny", "warn", "!"], ["escalated", "Čeká na tebe", "bad", "!"], ["closed", "Uzavřená", "", "–"]];
  setHTMLIfChanged(document.getElementById("qgReviewStats"), latestReviewsAll === null ? "<li class='empty'>Načítám…</li>" : RS.map(([s, label, tone, sym]) => `<li><span class="st-dot ${tone}" aria-hidden="true">${sym}</span>${label}<b>${all.filter(r => r.state === s).length}</b></li>`).join(""));
  const openAll = all.filter(r => r.state !== "closed").sort((a, b) => (b.state === "escalated") - (a.state === "escalated") || b.id - a.id);
  const RV = {you: r => r.state === "escalated", merge: r => r.state === "approved", work: r => ["awaiting_review", "changes_requested", "working"].includes(r.state), all: () => true};
  if (rvFilter === "you" && latestReviewsAll !== null && !openAll.some(RV.you)) rvFilter = "all";
  const open = openAll.filter(RV[rvFilter]);
  document.getElementById("qgOpenCount").textContent = latestReviewsAll === null ? "" : `(${openAll.length})`;
  setHTMLIfChanged(document.getElementById("rvChips"), chipsHTML([["you", `Čeká na tebe (${openAll.filter(RV.you).length})`], ["merge", `Schválené k uzavření (${openAll.filter(RV.merge).length})`], ["work", `Rozpracované (${openAll.filter(RV.work).length})`], ["all", "Vše"]], rvFilter, "data-rv-filter"));
  document.querySelectorAll("[data-rv-filter]").forEach(b => b.onclick = () => { rvFilter = b.dataset.rvFilter; renderQualityGate(); });
  setHTMLIfChanged(document.getElementById("qgOpenReviews"), open.length ? open.map(v => {
    const st = REVIEW[v.state] || [v.state, ""];
    return `<div class="rv-row"><span class="st-dot ${st[1] === "gone" ? "" : st[1]}" aria-hidden="true">${v.state === "approved" ? "✓" : v.state === "escalated" || v.state === "changes_requested" ? "!" : "○"}</span><div class="rv-main"><b title="${esc(v.topic)}">#${v.id} ${esc(v.topic)}</b><span>${esc(String(v.repo || "").split("/").pop())} · ${esc(nameOf(v.author))}${v.reviewer ? " → " + esc(nameOf(v.reviewer)) : ""} · ${esc(st[0])}</span></div>${v.state === "escalated" ? `<button class="btn" data-rv-grant="${v.id}">Povolit kolo</button>` : ""}<button class="btn" data-rv-close="${v.id}" data-rv-state="${esc(v.state)}">Uzavřít</button></div>`;
  }).join("") : `<div class="empty">${latestReviewsAll === null ? "Načítám…" : rvFilter === "all" ? "Žádné otevřené review." : "V této skupině nic není."}</div>`);
  document.querySelectorAll("[data-rv-close]").forEach(b => b.onclick = () => {
    const reason = prompt(`Proč uzavřít review #${b.dataset.rvClose}? (zapíše se do historie)`, b.dataset.rvState === "approved" ? "zamergováno" : "nahrazeno novějším review");
    if (reason && reason.trim()) { b.disabled = true; post("/api/review-close", {id: Number(b.dataset.rvClose), reason}).then(ok => { if (!ok) b.disabled = false; }); }
  });
  document.querySelectorAll("[data-rv-grant]").forEach(b => b.onclick = () => {
    const reason = prompt("Proč povolit další kolo oprav? (zapíše se do historie)");
    if (reason && reason.trim()) { b.disabled = true; grantCycle(Number(b.dataset.rvGrant), reason).then(ok => { if (!ok) b.disabled = false; }); }
  });
}
function renderQualityProject() {
  const r = qgSelected === null ? null : (qgRecords || []).find(x => x.run_id === qgSelected);
  const el = document.getElementById("qgProjectDetail");
  document.getElementById("qgProjectTitle").textContent = r ? String(r.repository).split("/").filter(Boolean).pop() : "Detail kontroly";
  document.getElementById("qgLastCheck").textContent = r ? when(r.timestamp) : "";
  if (!r) { setHTMLIfChanged(el, `<div class="empty">${qgRecords === null ? "Výsledky nejsou dostupné." : "Vyber kontrolu ze seznamu."}</div>`); return; }
  const tone = s => s === "PASS" ? "done" : s === "FAIL" ? "fail" : s === "REVIEW" ? "warn" : "";
  const history = (qgRecords || []).filter(x => x.repository === r.repository && x.run_id !== r.run_id).slice(0, 6);
  const canApprove = r.policy_review_required && r.policy_review_status !== "approved" && r.review_status === "approved" && Object.values(r.checks || {}).every(c => !c.required || c.status === "PASS");
  const executionLabels = {not_started: "Kontroly nebyly spuštěny", busy: "Runner je obsazený", unverified: "Průběh kontrol nelze ověřit", interrupted: "Kontroly byly přerušeny", completed: "Kontroly byly dokončeny"};
  setHTMLIfChanged(el, `<div class="pg-progress">Celkový stav ${qgBadge(r.overall_status)}<span class="h-sub">${esc(r.repository)}</span></div>`
    + (r.execution_status ? `<p class="pg-desc">${esc(executionLabels[r.execution_status] || "Stav spuštění není známý")}${r.error ? ": " + esc(r.error) : ""}</p>` : "")
    + stepperHTML(QG_CHECKS.map(([key, label]) => [label, tone(r.checks?.[key]?.status)]))
    + `<dl class="kv qg-kv"><dt>Větev</dt><dd>${esc(r.branch || "neuvedena")}</dd><dt>Commit</dt><dd class="path">${esc(r.commit_sha || "neuveden")}</dd><dt>Agent</dt><dd>${esc(r.agent ? nameOf(r.agent) : "neuveden")}</dd><dt>Review</dt><dd>${esc(r.review_status === "approved" ? "schváleno pro tento commit" : r.review_status === "pending" ? "čeká na nezávislé review" : r.review_status || "není dostupné")}${r.reviewer ? " · " + esc(nameOf(r.reviewer)) : ""}</dd><dt>Změny testů a pravidel</dt><dd>${r.policy_review_required ? r.policy_review_status === "approved" ? "kritické změny schválil člověk" : "kritické změny čekají na tvé schválení" : "schválení není potřeba"}</dd></dl>`
    + `<div class="qg-check-grid">${QG_CHECKS.map(([key, label]) => { const c = r.checks?.[key]; return `<section class="card"><h3>${label}</h3>${qgBadge(c?.status || "NOT_RUN")}<p>${esc(c?.value || c?.detail || "Výsledek není dostupný.")}</p></section>`; }).join("")}</div>`
    + (canApprove ? '<div class="pg-actions"><button class="btn" id="qgApprovePolicy">Schválit kritické změny</button></div>' : "")
    + (qgLogs(r) ? `<div class="detail-section"><h3>Protokoly</h3>${qgLogs(r)}</div>` : "")
    + (history.length ? `<div class="detail-section"><h3>Předchozí běhy</h3><ul>${history.map(h => `<li>${esc(when(h.timestamp))} · ${qgBadge(h.overall_status)} · ${esc((h.commit_sha || "").slice(0, 10))}</li>`).join("")}</ul></div>` : ""));
  const approve = document.getElementById("qgApprovePolicy");
  if (approve) approve.onclick = () => {
    const reason = prompt("Proč schvaluješ změny testů nebo pravidel pro tento commit?");
    if (!reason || reason.trim().length < 10 || !confirm("Schválit kritické změny pro commit " + r.commit_sha + "?")) return;
    approve.disabled = true;
    post("/api/quality-policy-approve", {run_id: r.run_id, commit_sha: r.commit_sha, reason}).then(ok => { if (!ok) approve.disabled = false; });
  };
}

