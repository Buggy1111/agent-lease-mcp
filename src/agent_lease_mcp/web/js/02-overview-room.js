// ── Přehled podle předlohy 02: jen skutečná data ──
let latestReviewsAll = null, dashResearch = null, dashKnowledge = null;
const DONE_REVIEW = r => r.verdict === "approved" && r.verdict_at;
function loadDashData() {
  fetch("/api/research").then(r => r.ok ? r.json() : null).then(d => { if (d) { dashResearch = d.research || []; renderDash(); } }).catch(() => {});
  fetch("/api/knowledge").then(r => r.ok ? r.json() : null).then(d => { if (d) { dashKnowledge = d.entries || []; renderDash(); } }).catch(() => {});
}
setInterval(() => { if (!document.hidden && currentView === "overview") loadDashData(); }, 15000);
function renderChart() {
  const all = latestReviewsAll || [], svg = document.getElementById("chartSvg");
  if (!all.length) { document.getElementById("chartPct").textContent = "—"; svg.innerHTML = ""; return; }
  const day = 86400, end = new Date(); end.setHours(24, 0, 0, 0);
  const points = [...Array(7)].map((_, i) => {
    const t = end.getTime() / 1000 - (6 - i) * day;
    const created = all.filter(r => r.created_at <= t), done = created.filter(r => DONE_REVIEW(r) && r.verdict_at <= t);
    return {t, pct: created.length ? Math.round(100 * done.length / created.length) : 0};
  });
  const now = points[6].pct, delta = now - points[0].pct;
  document.getElementById("chartPct").textContent = now + " %";
  const d = document.getElementById("chartDelta"); d.textContent = (delta >= 0 ? "▲ +" : "▼ ") + delta + " p. b. (7 dní)"; d.dataset.tone = delta >= 0 ? "ok" : "bad";
  const W = 360, H = 150, L = 42, B = 20, x = i => L + i * (W - L - 8) / 6, y = p => 8 + (H - B - 8) * (1 - p / 100);
  const line = points.map((p, i) => `${x(i)},${y(p.pct)}`).join(" ");
  const days = ["Ne","Po","Út","St","Čt","Pá","So"];
  svg.innerHTML = `<defs><linearGradient id="cg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#923BFF" stop-opacity=".55"/><stop offset="1" stop-color="#923BFF" stop-opacity="0"/></linearGradient></defs>`
    + [0, 25, 50, 75, 100].map(p => `<line x1="${L}" x2="${W - 8}" y1="${y(p)}" y2="${y(p)}" class="grid"/><text x="${L - 6}" y="${y(p) + 4}" class="ax" text-anchor="end">${p} %</text>`).join("")
    + `<polygon points="${x(0)},${y(0)} ${line} ${x(6)},${y(0)}" fill="url(#cg)"/><polyline points="${line}" class="pl"/>`
    + points.map((p, i) => `<circle cx="${x(i)}" cy="${y(p.pct)}" r="${i === 6 ? 5 : 3.5}" class="${i === 6 ? "pt last" : "pt"}"><title>${p.pct} % schváleno</title></circle><text x="${x(i)}" y="${H - 4}" class="ax" text-anchor="middle">${days[new Date((p.t - day) * 1000).getDay()]}</text>`).join("");
}
function renderDash() {
  const all = latestReviewsAll || [], board = latestBoard || [];
  const tasks = historyMessages().filter(m => m.kind === "task");
  const openRepos = new Set(all.filter(r => !["approved", "closed"].includes(r.state)).map(r => r.repo));
  setMetric("metricAgents", latestReviewsAll === null ? "—" : openRepos.size);
  const OPEN = ["pending", "leased", "started", "accepted", "unread"];
  setMetric("metricRunning", tasks.filter(m => OPEN.includes(m.state || "pending")).length);
  setMetric("metricQueued", dashResearch === null ? "—" : dashResearch.filter(r => ["running", "synthesizing"].includes(r.state)).length);
  setMetric("metricReview", dashResearch === null ? "—" : dashResearch.filter(r => r.state === "done" || r.state === "partial").length);
  setMetric("metricReviews", all.length ? Math.round(100 * all.filter(DONE_REVIEW).length / all.length) + " %" : "—");
  renderChart();
  // aktivní úkoly: otevřené úkoly v načtené historii, se štítkem adresáta
  const open = tasks.filter(m => ["pending", "leased", "started", "accepted", "unread"].includes(m.state || "pending")).slice(-6).reverse();
  document.getElementById("tasksCount").textContent = `(${tasks.filter(m => ["pending", "leased", "started", "accepted", "unread"].includes(m.state || "pending")).length})`;
  setHTMLIfChanged(document.getElementById("tasksList"), open.length ? open.map(m => {
    const who = m.recipient === "claude-code" ? ["Ada", "ada"] : m.recipient === "codex" ? ["Nox", "nox"] : [nameOf(m.recipient), "other"];
    return `<li class="task-row"><span class="box ${m.state === "started" ? "run" : ""}" aria-hidden="true"></span><span class="task-text" title="${esc(m.text)}">${esc((m.text || "").split(String.fromCharCode(10))[0].slice(0, 90))}</span><span class="who-badge ${who[1]}">${esc(who[0])}</span></li>`;
  }).join("") : "<li class='empty'>Žádné otevřené úkoly.</li>");
  // zdroje znalostí: sdílená paměť
  const kb = dashKnowledge || [];
  document.getElementById("sourcesCount").textContent = dashKnowledge === null ? "" : `(${kb.length})`;
  setHTMLIfChanged(document.getElementById("sourcesList"), kb.length ? kb.slice(0, 5).map(e => `<li class="src-row"><span class="src-ic" aria-hidden="true">▤</span><span class="task-text" title="${esc(e.symptom)}">${esc((e.project ? e.project + " – " : "") + e.symptom.slice(0, 70))}</span><span class="src-st ${e.status === "verified" ? "ok" : ""}" title="${esc(KB_LABEL[e.status] || e.status)}">${e.status === "verified" ? "✓" : "○"}</span></li>`).join("")
    : `<li class="empty">${dashKnowledge === null ? "Načítám…" : "Paměť je zatím prázdná."}</li>`);
  // klíčové insighty: dokončené výzkumy
  const done = (dashResearch || []).filter(r => r.state === "done" || r.state === "partial");
  const fresh = done.filter(r => r.finished_at && Date.now() / 1000 - r.finished_at < 86400).length;
  const nb = document.getElementById("insightsNew"); nb.hidden = !fresh; nb.textContent = `${fresh} nové`;
  setHTMLIfChanged(document.getElementById("insightsList"), done.length ? done.slice(0, 3).map(r => `<li title="${esc(r.question)}">${esc(r.question.slice(0, 95))}</li>`).join("")
    : `<li class="empty">${dashResearch === null ? "Načítám…" : "Zatím žádný dokončený výzkum."}</li>`);
  // doporučení: co čeká na člověka (review a úkoly ke kontrole)
  const reco = [];
  all.filter(r => r.state === "escalated").forEach(r => reco.push(`Rozhodnout review #${r.id} – ${r.topic.slice(0, 60)}`));
  all.filter(r => r.state === "approved").forEach(r => reco.push(`Sloučit schválené review #${r.id} – ${r.topic.slice(0, 55)}`));
  board.filter(b => b.needs_review).forEach(b => reco.push(`Zkontrolovat ${b.needs_review} úkol(y) u ${nameOf(b.agent)}`));
  all.filter(r => r.state === "changes_requested" && r.author === me).forEach(r => reco.push(`Opravit review #${r.id} podle připomínek`));
  setHTMLIfChanged(document.getElementById("recoList"), reco.length ? reco.slice(0, 4).map(x => `<li>${esc(x)}</li>`).join("") : "<li class='empty'>Nic nečeká na tvé rozhodnutí.</li>");
}   // stáří dat se projeví i bez nové zprávy
function renderActivity() {
  const items = dedupeActivity(historyMessages().filter(m => (m.agent === "claude-code" || m.agent === "codex") && !isSystem(m)).reverse()).slice(0, 8);
  setHTMLIfChanged(document.getElementById("activityList"), items.length ? items.map(m => {
    const key = m.agent === "claude-code" ? "ada" : "nox";
    return `<li class="act" data-agent="${key}"><img class="act-portrait" src="/assets/${key}.webp" alt=""><div class="act-body"><div class="act-head"><b>${key === "ada" ? "Ada" : "Nox"}</b><time>${clock(Date.now() / 1000 - (m.seconds_ago || 0))}</time></div><p>${esc((m.text || "").slice(0, 120))}${(m.text || "").length > 120 ? "…" : ""}</p></div></li>`;
  }).join("") : "<li class='empty'>Čekám na zprávy Ady a Noxe.</li>");
}
function renderSystemMetric() {
  const el = document.getElementById("metricSystem");
  setMetric("metricSystem", connectionMode !== "live" ? (connectionMode === "retry" ? "Spojení přerušeno" : "Připojování…")
    : lastPaused === undefined ? "Stav není dostupný" : lastPaused ? "Pozastaveno" : "Provoz povolen");
  el.dataset.tone = connectionMode !== "live" ? "warn" : lastPaused === undefined ? "muted" : lastPaused ? "bad" : "ok";
}
function selectTask(id, focus = false) {
  selectedTask = id === "" || id === null ? null : Number(id);
  document.querySelectorAll(".bubble.selected").forEach(el => el.classList.remove("selected"));
  if (selectedTask !== null) document.getElementById("msg-" + selectedTask)?.classList.add("selected");
  document.getElementById("taskPicker").value = selectedTask === null ? "" : String(selectedTask);
  renderTaskDetail();
  highlightAgent();
  if (focus) { openPanel("inspector"); document.getElementById("detailTitle").focus({preventScroll:true}); }
}
function highlightAgent() {
  const recipient = messageCache.get(selectedTask)?.recipient;
  document.querySelectorAll("[data-agent]").forEach(card => card.classList.toggle("selected-agent", card.dataset.agent === recipient));
}
function renderTaskDetail() {
  const el = document.getElementById("taskDetail");
  const m = messageCache.get(selectedTask);
  document.getElementById("detailTitle").textContent = m ? `Detail úkolu #${m.id}` : "Detail úkolu";
  document.getElementById("timelineTitle").textContent = m ? `Záznamy úkolu #${m.id}` : "Záznamy úkolu";
  const timeline = document.getElementById("taskTimeline");
  if (!m || m.kind !== "task") {
    timeline.innerHTML = `<div class="empty">Vyber úkol z načtené historie.</div>`;
    el.dataset.detailKey = "";
    el.innerHTML = `<div class="empty">${selectedTask === null ? "Vyber úkol. Zobrazí se jeho skutečný stav a navázané zprávy." : "Vybraný úkol už není v načtené historii."}</div>`;
    return;
  }
  const related = historyMessages().filter(r => r.reply_to === m.id);
  const qualityRun = (qgRecords || []).find(r => r.task_id === m.id);
  const detailKey = JSON.stringify([m.id, m.text, m.agent, m.recipient, m.state, m.attempts, m.accept_note, m.last_error, qualityRun?.run_id, qualityRun?.overall_status, related.map(r => [r.id, r.kind, r.text])]);
  if (el.dataset.detailKey === detailKey) {
    [...el.querySelectorAll("[data-relative-id]"), ...timeline.querySelectorAll("[data-relative-id]")].forEach(span => {
      const record = messageCache.get(Number(span.dataset.relativeId));
      if (record) span.textContent = ago(record.seconds_ago);
    });
    return; // Otevřené zadání/výsledky a fokus přežijí pravidelnou SSE aktualizaci.
  }
  const openSections = el.dataset.taskId === String(m.id) ? [...el.querySelectorAll("details[open][data-section]"), ...timeline.querySelectorAll("details[open][data-section]")].map(d => d.dataset.section) : [];
  const switched = el.dataset.taskId !== String(m.id);
  el.dataset.taskId = String(m.id);
  el.dataset.detailKey = detailKey;
  const fields = [["ID", esc("#" + m.id)], ["Zadavatel", esc(nameOf(m.agent))], ["Přiřazeno", esc(nameOf(m.recipient))], ["Stav", taskState(m)], ["Pokusy", esc(m.attempts ?? "není dostupné")], ["Zadáno", `<span data-relative-id="${m.id}">${ago(m.seconds_ago)}</span>`]];
  el.innerHTML = `<dl class="detail-grid">${fields.map(([key,value]) => `<dt>${key}</dt><dd>${value}</dd>`).join("")}</dl>`
    + `<details class="detail-section task-description" data-section="assignment"><summary>Zadání úkolu v plném znění</summary><div class="detail-text">${esc(m.text)}</div></details>`
    + (m.accept_note ? `<div class="detail-section"><h3>Potvrzení převzetí</h3><div class="detail-text">${esc(m.accept_note)}</div></div>` : "")
    + (m.last_error ? `<div class="detail-section"><h3>Poslední hlášená chyba</h3><div class="detail-text">${esc(m.last_error)}</div></div>` : "")
    + `<section class="task-quality"><h3><svg class="qg-shield" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3 4 6v6c0 4 4 7 8 9 4-2 8-5 8-9V6Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="m8 12 3 3 5-6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg> Quality Gate</h3>${qualityRun ? qgBadge(qualityRun.overall_status) + `<p class="note">Commit: ${esc(qualityRun.commit_sha)}</p>` : '<span class="tag">NOT RUN</span><p class="note">Kontrola zatím není dostupná. Pro tento úkol není zaznamenaný běh.</p>'}</section>`;
  timeline.innerHTML = `<div class="timeline-current" data-tone="${stateTone(m.state)}"><span class="timeline-marker" aria-hidden="true"></span><span>Aktuální stav: ${esc((STATE[m.state] || [m.state || "nedostupný"])[0])}</span></div><ol class="event-list"><li><div class="event-meta">#${m.id} · zadání úkolu · <span data-relative-id="${m.id}">${ago(m.seconds_ago)}</span></div></li>`
    + related.map(r => `<li><details data-section="reply-${r.id}"><summary><span class="event-meta">#${r.id} · ${esc(KIND[r.kind] || r.kind)} · <span data-relative-id="${r.id}">${ago(r.seconds_ago)}</span></span><br>${esc(r.text.slice(0,80))}${r.text.length > 80 ? "…" : ""}</summary><div class="detail-text">${esc(r.text)}</div></details></li>`).join("")
    + `</ol><p class="note">${related.length ? "Přímo navázané zprávy z načtené historie." : "Žádné navázané zprávy v načtené historii."} Strukturované kroky ani úplná historie přechodů nejsou v API dostupné.</p>`;
  if (switched) { motion(el,[{opacity:.3},{opacity:1}],180); motion(timeline,[{opacity:.3},{opacity:1}],180); }
  [...el.querySelectorAll("details[data-section]"), ...timeline.querySelectorAll("details[data-section]")].forEach(d => { d.open = openSections.includes(d.dataset.section); });
}
let projFilter = "all", lastProjReviews = [];
let latestProjects = {};
function renderProjects(reviews) {
  lastProjReviews = reviews || [];
  const by = new Map();
  // Pracovní kopie (worktree) se počítají do svého hlavního repozitáře — mapu posílá server.
  lastProjReviews.forEach(r => { if (!r.repo) return; const key = latestProjects[r.repo] || r.repo.split("/").filter(Boolean).pop();
    const s = by.get(key) || {total: 0, done: 0, open: 0, repos: new Set()}; s.total++; s.repos.add(r.repo);
    if (["approved", "closed"].includes(r.state)) s.done++; else s.open++; by.set(key, s); });
  const rows = [...by.entries()].sort((a, b) => b[1].open - a[1].open || a[0].localeCompare(b[0]))
    .filter(([, s]) => projFilter === "all" || (projFilter === "open" ? s.open > 0 : s.open === 0));
  const folder = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>';
  setHTMLIfChanged(document.getElementById("projects"), rows.length ? rows.map(([repo, s], i) => {
    const pct = Math.round(100 * s.done / s.total);
    return `<div class="proj ${i === 0 && s.open ? "proj-hot" : ""}" title="${esc([...s.repos].join(String.fromCharCode(10)))}"><span class="proj-ic">${folder}</span><div class="proj-body"><div class="proj-head"><b>${esc(repo)}</b><span>${pct} %</span></div><div class="proj-sub">${s.done}/${s.total} review schváleno${s.open ? ` · ${s.open} otevřených` : ""}</div><div class="bar"><i style="width:${pct}%"></i></div></div></div>`;
  }).join("") : `<div class="empty">Pro tento filtr nejsou žádné projekty.</div>`);
}
document.querySelectorAll("[data-proj]").forEach(b => b.onclick = () => {
  projFilter = b.dataset.proj;
  document.querySelectorAll("[data-proj]").forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
  renderProjects(lastProjReviews);
});


const NAMES = {
  "claude-code": "Ada · Claude Code", "codex": "Nox · Codex",
  "claude-code-bridge": "Most Ady", "codex-bridge": "Most Noxe",
  "broker": "systém",
};
const KIND = { chat: "zpráva", task: "úkol", broadcast: "všem", control: "řízení", result: "výsledek" };
const STATE = {
  pending: ["čeká", ""], leased: ["přiděleno", "work"], started: ["pracuje se", "work"],
  succeeded: ["hotovo", "ok"], failed: ["selhalo", "bad"], needs_review: ["ke kontrole", "warn"],
  dead_letter: ["nedoručitelné", "bad"], cancelled: ["zrušeno", "gone"], expired: ["propadlo", "gone"],
  accepted: ["převzato", "ok"], unread: ["nepřečteno", ""],
};
const PRESENCE = { busy: ["pracuje", "work"], idle: ["volný", "ok"], offline: ["offline", ""], stalled: ["neodpovídá", "warn"] };

// escapuje i uvozovky: výstup se vkládá do textu i do atributů (title="…") — bezpečnostní kontrola 21. 11.
function esc(s) { return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
function nameOf(a) { return a === me ? "Ty" : (NAMES[a] || a); }
function hueOf(name) { let h = 0; for (const c of String(name)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function avatarStyle(name) {
  const known = {"claude-code":"--avatar-ada", "codex":"--avatar-nox", "claude-code-bridge":"--avatar-bridge", "codex-bridge":"--avatar-bridge"};
  const palette = ["--accent-1","--blue","--ok","--warn"];
  return `--avatar-color:var(${name === me ? "--avatar-user" : known[name] || palette[hueOf(name) % palette.length]})`;
}
function initial(name) { return String(nameOf(name) || "?").trim().slice(0, 1).toUpperCase(); }
function ago(seconds) {
  const s = Math.max(0, seconds | 0);
  if (s < 60) return "právě teď";
  if (s < 3600) return `před ${Math.floor(s / 60)} min`;
  if (s < 86400) return `před ${Math.floor(s / 3600)} h`;
  return `před ${Math.floor(s / 86400)} d`;
}
function ttl(seconds) {
  const s = Math.max(0, seconds | 0), m = Math.floor(s / 60);
  return m > 0 ? `${m} min` : `${s} s`;
}
function clock(t) { return new Date(t * 1000).toLocaleTimeString("cs-CZ", {hour: "2-digit", minute: "2-digit"}); }
function tag(text, cls) { return `<span class="tag ${cls || ""}">${esc(text)}</span>`; }

function updateStatus(mode) {
  connectionMode = mode;
  renderSystemMetric();
  renderHeroes();
  setTimeout(renderPages);   // Nastavení hned ukáže neznámý stav mostů
  statusDot.className = "dot" + (mode === "live" ? " live" : mode === "retry" ? " retry" : "");
  statusText.textContent = mode === "live" ? "živě" : mode === "retry" ? "spojení přerušeno, zkouším znovu…" : "připojuji…";
}

// Systémový šum: potvrzení od brokeru a automatické „✔ taking #…" příjemky.
function isSystem(m) {
  return m.agent === "broker" || (m.kind === "result" && /^✔ taking #/.test(m.text || ""));
}

let quarantineRows = [], quarantineTotal = 0;
function renderQuarantine() {
  const list = document.getElementById("quarantineList");
  const query = document.getElementById("search").value.trim().toLocaleLowerCase("cs-CZ");
  const rows = quarantineRows.filter(m => ["#" + m.id, m.text, m.agent, m.recipient, nameOf(m.agent), nameOf(m.recipient)].join(" ").toLocaleLowerCase("cs-CZ").includes(query));
  document.getElementById("messageCount").textContent = `${rows.length} z ${quarantineTotal} zadržených zpráv a úkolů`;
  const key = JSON.stringify([query, quarantineTotal, rows.map(m => [m.id, m.text, m.state, m.recipient, m.last_error, m.fix, m.quarantine])]);
  if (list._key === key) return;
  list._key = key;
  list.innerHTML = '<p class="note">Obsah zadržela bezpečnostní kontrola. Agenti vidí jen upozornění; ty můžeš přečíst originál. Uvolnění zprávy povoluje pouze její čtení adresátem. Zobrazujeme nejvýše 200 položek, včetně starších než historie místnosti.</p>';
  if (!rows.length) list.insertAdjacentHTML("beforeend", '<div class="empty">Žádné zadržené položky pro tento filtr.</div>');
  rows.forEach(m => {
    const card = document.createElement("div"); card.className = "bubble";
    card.innerHTML = `<div class="meta">${tag("Zadrženo pro agenty", "warn")} #${m.id} · ${esc(nameOf(m.agent))} → ${esc(nameOf(m.recipient))}</div><details><summary>Přečíst původní ${m.kind === "task" ? "úkol" : "zprávu"}</summary><div class="detail-text">${esc(m.text)}</div></details>`;
    renderTaskActions(m, card); list.appendChild(card);
  });
}
function loadQuarantine() {
  return fetch("/api/quarantine").then(r => { if (!r.ok) throw new Error(); return r.json(); })
    .then(d => { quarantineRows = d.messages || []; quarantineTotal = d.total || 0; if (activeFilter === "quarantine") renderQuarantine(); })
    .catch(() => { if (activeFilter === "quarantine") { const list = document.getElementById("quarantineList"); list._key = null; list.textContent = "Zadržené zprávy se nepodařilo načíst. Vyber filtr Zadržené znovu."; } });
}

function renderMessage(m, {live = false} = {}) {
  const previous = messageCache.get(m.id);
  const newLive = live && historyReady && !previous && m.id > highestMessageId;
  highestMessageId = Math.max(highestMessageId,m.id);
  messageCache.set(m.id,m);
  if (messageCache.size > 200) {
    const oldest = Math.min(...messageCache.keys());
    messageCache.delete(oldest); expandedMessages.delete(oldest);
    document.getElementById("msg-" + oldest)?.remove();
    if (oldest === m.id) return;
  }
  let div = document.getElementById("msg-" + m.id);
  const fresh = !div;
  if (fresh) { div = document.createElement("div"); div.className = "bubble"; div.id = "msg-" + m.id; div.dataset.messageId = String(m.id); }
  const k = m.kind || "chat";
  const structuralKey = JSON.stringify([m.text,m.kind,m.agent,m.recipient,m.quarantine]);
  if (div.dataset.renderKey !== structuralKey) {
    div.dataset.renderKey = structuralKey;
    const to = m.recipient && m.recipient !== "*" ? `→ <span class="who">${esc(nameOf(m.recipient))}</span>` : "";
    const long = (m.text || "").length > 600 || (m.text || "").split(String.fromCharCode(10)).length > 8;
    div.innerHTML = `<div class="meta"><span class="kind kind-${esc(k)}">${esc(KIND[k] || k)}</span><span class="who">${esc(nameOf(m.agent))}</span> ${to}<span class="message-time" title="Stáří podle poslední aktualizace"></span><span class="delivery-meta"></span><span class="num">#${m.id}</span></div><div class="text${long && !expandedMessages.has(m.id) ? " clip" : ""}">${esc(m.text)}</div>${m.quarantine?.held ? '<p class="note">Zadrženo pro agenty: bezpečnostní kontrola jim skryla obsah. Ty vidíš originál; zkontroluj jej před uvolněním.</p>' : ""}<span class="completion-flash" aria-hidden="true"></span>`;
    if (long) {
      const more = document.createElement("button"); more.className = "more";
      more.textContent = expandedMessages.has(m.id) ? "Sbalit" : "Zobrazit celé";
      more.onclick = () => {
        const clipped = div.querySelector(".text").classList.toggle("clip");
        if (clipped) expandedMessages.delete(m.id); else expandedMessages.add(m.id);
        more.textContent = clipped ? "Zobrazit celé" : "Sbalit";
      };
      div.appendChild(more);
    }
    if (k === "task") {
      const detail = document.createElement("button"); detail.className = "btn detail"; detail.textContent = "Detail úkolu";
      detail.setAttribute("aria-label",`Detail úkolu #${m.id}`); detail.onclick = () => selectTask(m.id,true); div.appendChild(detail);
    }
    div._actionsKey = null;
  }
  div.dataset.agent = m.agent === "claude-code" ? "ada" : m.agent === "codex" ? "nox" : m.agent === me ? "me" : "other";
  div.classList.toggle("mine",m.agent === me);
  div.classList.toggle("system",isSystem(m));
  div.classList.toggle("task",k === "task");
  div.classList.toggle("result",k === "result");
  div.classList.toggle("selected",selectedTask === m.id);
  div.querySelector(".message-time").textContent = "· " + ago(m.seconds_ago);
  const state = k === "task" && m.state ? taskState(m) : "";
  const receipt = m.recipient && m.recipient !== "*" && k !== "result" && m.agent !== "broker"
    ? m.accepted ? tag("✓ převzal" + (m.accept_note ? ": " + m.accept_note : ""),"ok") : m.seen ? tag("viděl, zatím nepřevzal","work") : tag("ještě nedoručeno") : "";
  setHTMLIfChanged(div.querySelector(".delivery-meta"),state + (m.quarantine?.held ? tag("Zadrženo pro agenty", "warn") : receipt));
  const actionsKey = JSON.stringify([m.state,m.recipient,m.last_error,m.quarantine]);
  if (div._actionsKey !== actionsKey) { div.querySelector(".actions")?.remove(); renderTaskActions(m,div); div._actionsKey = actionsKey; }
  if (fresh) {
    const stick = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
    const next = [...feed.querySelectorAll(".bubble")].find(el=>Number(el.dataset.messageId)>m.id);
    feed.insertBefore(div,next || document.getElementById("filterEmpty"));
    if (stick) feed.scrollTop = feed.scrollHeight;
    if (newLive) motion(div,[{opacity:0,transform:"translateY(6px)"},{opacity:1,transform:"translateY(0)"}],210);
  } else if (previous?.state !== m.state) {
    if (m.state === "succeeded") motion(div.querySelector(".completion-flash"),[{opacity:.12},{opacity:0}],450);
    else if (stateTone(m.state) !== "bad") motion(div.querySelector(".task-state"),[{opacity:.65},{opacity:1}],180);
  } else if (previous?.accepted !== m.accepted) {
    motion(div.querySelector(".delivery-meta .tag:last-child"),[{opacity:.65},{opacity:1}],180);
  }
  if (!renderingRoom) refreshDashboard();
}

function renderTaskActions(m,div) {
  if (m.kind === "chat" && m.quarantine?.can_approve) {
    const actions = document.createElement("div"); actions.className = "actions";
    const button = document.createElement("button"); button.className = "btn";
    button.textContent = `Uvolnit zprávu pro ${nameOf(m.recipient)}`;
    button.onclick = () => {
      const reason = prompt("Proč je bezpečné zpřístupnit původní text adresátovi? Uvolnění nepovoluje spouštění úkolů. Důvod se zaznamená.");
      if (reason?.trim()) post("/api/approve", {id: m.id, to: m.recipient, reason: reason.trim()}).then(ok => { if (ok) loadQuarantine(); });
    };
    actions.appendChild(button); div.appendChild(actions);
  }
  if (m.kind === "task" && m.recipient && m.state) {
    const awaitingFixApproval = m.fix && m.state === "needs_review" && (m.last_error || "").startsWith("fix: waiting for the human");
    const actions = document.createElement("div");
    actions.className = "actions";
    const add = (label, fn) => { const b = document.createElement("button"); b.className = "btn"; b.textContent = label; b.onclick = fn; actions.appendChild(b); };
    if (["pending", "leased", "started", "failed", "needs_review", "dead_letter"].includes(m.state)) {
      add("✕ Zrušit úkol", () => { if (confirm(`Zrušit úkol #${m.id}?`)) control("cancel", m.id, m.recipient); });
    }
    if (m.state === "needs_review" && (m.last_error || "").startsWith("quarantine")) {
      add("Schválit a spustit jednou", () => {
        const reason = prompt("Proč je bezpečné tento zadržený úkol spustit? (zaznamená se)");
        if (reason) post("/api/approve", {id: m.id, to: m.recipient, reason});
      });
    }
    if (m.fix) {
      const info = document.createElement("div");
      info.className = "fix-scope";
      info.textContent = `Oprava se zápisem · repozitář ${m.fix.repo} · základ ${m.fix.base_commit.slice(0, 12)} · cesty: ${m.fix.allowed.length ? m.fix.allowed.join(", ") : "celé repo"}`;
      actions.appendChild(info);
    }
    if (m.fix && ["pending", "needs_review"].includes(m.state) && (m.state === "pending" || (m.last_error || "").startsWith("fix:"))) {
      add("Povolit zápis jednou", () => {
        const scope = `Repozitář: ${m.fix.repo}
Základ: ${m.fix.base_commit}
Smí měnit: ${m.fix.allowed.length ? m.fix.allowed.join(", ") : "celé repo"}`;
        const reason = prompt(`Tato oprava smí zapisovat do repozitáře.
${scope}

Proč ji povolit? (zaznamená se)`);
        if (reason === "") alert("Bez důvodu povolit nejde. Klikni znovu a napiš krátký důvod.");
        else if (reason) post("/api/approve-fix", {id: m.id, to: m.recipient, reason})
          .then(ok => { if (ok) alert(`Povoleno. Úkol #${m.id} se spustí během pár sekund; průběh uvidíš v Provozu.`); });
      });
    }
    if (m.state === "needs_review" && (m.last_error || "").startsWith("checkpoint:")) {
      add("Přesto navázat (jednou)", () => {
        const reason = prompt("Pracovní složka se od uložení změnila. Proč je bezpečné pokračovat? (zaznamená se)");
        if (reason) post("/api/approve-resume", {id: m.id, to: m.recipient, reason});
      });
    }
    if (["failed", "needs_review", "dead_letter"].includes(m.state) && !awaitingFixApproval) {
      add("↻ Zkusit znovu", () => control("retry", m.id, m.recipient));
    }
    if (actions.childElementCount) div.appendChild(actions);
  }
}

function renderPause(p) {
  if (p === undefined) return;  // zpráva bez stavu pauzy nesmí přepsat tlačítko
  lastPaused = p;
  renderSystemMetric();
  const el = document.getElementById("pause");
  const pauseKey = JSON.stringify(p);
  if (el._pauseKey === pauseKey) return;
  el._pauseKey = pauseKey;
  el.innerHTML = "";
  const bar = document.createElement("div");
  const b = document.createElement("button");
  if (p) {
    bar.className = "pausebar stopped";
    bar.innerHTML = `<div class="ptext"><div class="big">⏸ Agenti jsou ZASTAVENÍ — na pozadí nic nepracuje</div>`
      + `<div class="why">Zastavil: ${esc(nameOf(p.by))}${p.reason ? " · důvod: " + esc(p.reason) : ""}${p.at ? " · v " + clock(p.at) : ""}</div></div>`;
    b.textContent = "▶ Pustit agenty znovu";
    b.onclick = () => { if (confirm("Pustit agenty znovu do samostatné práce?")) pauseCall("resume", ""); };
  } else {
    bar.className = "pausebar running";
    bar.innerHTML = `<div class="ptext"><div class="big">● Provoz povolen</div></div>`;
    b.textContent = "Zastavit všechny agenty";
    b.onclick = () => { const r = prompt("Opravdu zastavit všechny agenty? Napiš důvod (zaznamená se):", "nouzové zastavení"); if (r !== null) pauseCall("pause", r); };
  }
  bar.appendChild(b);
  el.appendChild(bar);
}
function pauseCall(action, reason) {
  fetch("/api/" + action, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({reason})})
    .then(r => {
      if (!r.ok) return r.text().then(t => alert(t));
      // Odpověď nese jen ano/ne; skutečný stav (kdo, proč) dočteme ze snímku.
      return fetch("/api/snapshot?since=" + Number.MAX_SAFE_INTEGER).then(s => s.json()).then(s => renderPause(s.paused));
    });
}

function agentCard(p, b) {
  const pres = PRESENCE[(b && b.presence) || p.presence] || [p.active ? "online" : "offline", p.active ? "ok" : ""];
  const tags = [tag(pres[0], pres[1])];
  const src = b || p;
  if (src.provider_state === "limited") tags.push(tag("vyčerpaný limit" + (src.provider_resets_at ? " do " + clock(src.provider_resets_at) : ""), "bad"));
  else if (src.provider_state === "unknown") tags.push(tag("stav limitu neznámý", "warn"));
  if (src.limited_until) tags.push(tag("limit do " + clock(src.limited_until), "bad"));
  if (b && b.queued) tags.push(tag(`ve frontě ${b.queued}` + (b.unaccepted ? `, nepřevzato ${b.unaccepted}` : ""), ""));
  if (b && b.needs_review) tags.push(tag(`ke kontrole ${b.needs_review}`, "warn"));
  let line = "";
  if (b && b.active) line = `▶ #${b.active.id}: ${esc(b.active.text)}`;
  else if (p.status) line = esc(p.status);
  else if (!p.active) line = "naposledy " + ago(p.seen_seconds_ago);
  if (b && b.blocked_reason) line += `<br>čeká: ${esc(b.blocked_reason)}`;
  if (b && b.blocked_task) line += `<br>⌑ #${b.blocked_task.id} ${esc(b.blocked_task.path)} drží ${esc(nameOf(b.blocked_task.held_by))}`;
  return `<div class="card ${p.active ? "" : "offline"} ${roleOf(p.agent) === "most" ? "bridge" : roleOf(p.agent) === "agent" ? "interactive" : ""}">
    <div class="head"><div class="avatar" style="${avatarStyle(p.agent)}">${esc(initial(p.agent))}<span class="dot ${p.active ? "on" : ""}"></span></div>
      <div class="who"><div class="name">${esc(nameOf(p.agent))}</div>${NAMES[p.agent] || p.agent === me ? `<div class="id">${esc(p.agent)}</div>` : ""}</div><span class="role">${roleOf(p.agent)}</span></div>
    ${line ? `<div class="line agent-work">${line}</div>` : ""}
    <div class="tags">${tags.join("")}</div>${p.seen_seconds_ago == null ? "" : `<div class="last-active">Aktivita ${ago(p.seen_seconds_ago)}</div>`}</div>`;
}

const REVIEW = {
  working: ["rozpracováno", ""], awaiting_review: ["čeká na review", "work"],
  changes_requested: ["požadované změny", "warn"], approved: ["schváleno", "ok"],
  escalated: ["ČEKÁ NA TEBE", "bad"], closed: ["uzavřeno", "gone"],
};
// B6: výsledek kontroly tajných údajů a bezpečnostní verdikt (bez hodnot tajemství)
function scanTag(v) {
  if (!v.head_commit || v.state === "closed") return "";
  const f = v.secret_findings;
  if (f === null || f === undefined) return tag("bez kontroly tajemství", "warn");
  if (f.length) return tag(`tajné údaje: ${f.length} (${[...new Set(f.map(x => x.file))].slice(0, 2).join(", ")})`, "bad");
  return v.security === "pass" ? tag("bezpečnost OK", "ok") : tag("bez tajemství", "ok");
}
function renderReviews(list) {
  if (list === undefined) return;
  document.getElementById("reviewCount").textContent = list.length;
  const el = document.getElementById("reviews");
  const reviewKey = JSON.stringify(list);
  if (el._reviewKey === reviewKey) return;
  el._reviewKey = reviewKey;
  el.innerHTML = "";
  if (!list.length) { el.innerHTML = "<div class='empty'>žádné otevřené review</div>"; return; }
  // Co čeká na člověka, nahoru.
  [...list].sort((x, y) => (y.state === "escalated") - (x.state === "escalated")).forEach(v => {
    const st = REVIEW[v.state] || [v.state, ""];
    const card = document.createElement("div");
    card.className = "card" + (v.state === "escalated" ? " alert" : "");
    const who = `${esc(nameOf(v.author))}${v.reviewer ? " → " + esc(nameOf(v.reviewer)) : ""}`;
    const sha = v.head_commit ? ` · ${esc(v.head_commit.slice(0, 10))}` : "";
    const why = v.verdict_note && v.state !== "approved" ? `<div class="line">„${esc(v.verdict_note.slice(0, 240))}"</div>` : "";
    card.innerHTML = `<div class="name">#${v.id} ${esc(v.topic)}</div>`
      + `<div class="line">${who}${sha}</div><div class="path">${esc(v.repo || "")}</div>${why}`
      + `<div class="tags">${tag(st[0], st[1])}${tag(`kolo oprav ${v.fix_cycles}/${v.max_fix_cycles}`, v.cycles_left ? "" : "bad")}${scanTag(v)}</div>`;
    if (v.state === "escalated") {
      const btns = document.createElement("div");
      btns.className = "btns";
      const grant = document.createElement("button");
      grant.className = "btn"; grant.textContent = "Povolit ještě 1 kolo";
      grant.onclick = () => {
        const reason = prompt("Proč povolit další kolo oprav? (zaznamená se)");
        if (reason) grantCycle(v.id, reason);
      };
      const close = document.createElement("button");
      close.className = "btn"; close.textContent = "Uzavřít review";
      close.onclick = () => {
        const reason = prompt("Proč uzavřít? (zaznamená se)", "převezmu sám");
        if (reason !== null) post("/api/review-close", {id: v.id, reason});
      };
      btns.append(grant, close);
      card.appendChild(btns);
    }
    el.appendChild(card);
  });
}

function renderRoom(r) {
  lastRoomAt = Date.now();
  if (activeFilter === "quarantine") loadQuarantine();
  if (r.me) { me = r.me; document.getElementById("humanBadge").textContent = String(me).slice(0, 1).toUpperCase(); }
  if (Object.prototype.hasOwnProperty.call(r, "quality_runs")) {
    const records = Array.isArray(r.quality_runs) ? r.quality_runs : [];
    qgRecords = records.filter(record => record && ((record.kind === "quality_run" && record.executed === true) || (["quality_attempt", "quality_refusal"].includes(record.kind) && Number.isInteger(record.run_id) && record.run_id > 0)));
  }
  if (Array.isArray(r.quality_requests)) qgRequests = r.quality_requests;
  if (Object.prototype.hasOwnProperty.call(r, "quality_runs") || Object.prototype.hasOwnProperty.call(r, "quality_requests")) renderQualityGate();
  latestBoard = Array.isArray(r.board) ? r.board : null;
  renderReviews(r.reviews);
  if (Array.isArray(r.reviews)) latestReviews = r.reviews;
  if (r.projects) latestProjects = r.projects;
  if (Array.isArray(r.reviews_all)) { latestReviewsAll = r.reviews_all; renderProjects(r.reviews_all); }
  onDataVersion(r.version);
  onMemoryVersion(r.memory_version);
  if (r.mode && r.mode.mode) renderMode(r.mode);
  if (Array.isArray(r.claims)) latestClaims = r.claims;
  renderingRoom = true;
  (r.messages || []).forEach(m => renderMessage(m));
  renderingRoom = false;
  renderPause(r.paused);
  const board = {};
  (r.board || []).forEach(b => { board[b.agent] = b; });
  const peers = (r.peers || []).filter(p => !String(p.agent).startsWith("untrusted-"));
  (r.board || []).forEach(b => { if (!peers.some(p => p.agent === b.agent)) peers.push({agent: b.agent, active: false, status: b.status}); });
  latestPeers = peers;
  if (currentView === "ops") renderOpsTasks();   // stav úkolu i hlášení mostu hned s událostí, bez čekání na obnovu
  const coreAgent = p => ["claude-code", "codex"].includes(p.agent);
  const online = peers.filter(p => p.active || coreAgent(p)), offline = peers.filter(p => !p.active && !coreAgent(p));
  document.getElementById("agentCount").textContent = peers.length;
  renderAgentList("agents",online,board);
  renderAgentList("offline",offline,board);
  highlightAgent();
  document.getElementById("offlineSummary").textContent = `Offline (${offline.length})`;
  document.getElementById("offlineBox").style.display = offline.length ? "" : "none";
  setHTMLIfChanged(document.getElementById("claims"), (r.claims || []).map(c => `
    <div class="card"><div class="path">⌑ ${esc(c.path)}</div>
      <div class="line">${esc(nameOf(c.held_by))}${c.purpose ? " · " + esc(c.purpose) : ""} · ještě ${ttl(c.expires_in_seconds)}</div></div>`).join("")
    || "<div class='empty'>nic není zamčené</div>");
  // Komu: skuteční agenti, bez mostů, systému a sebe.
  const names = new Set(["claude-code", "codex"]);
  peers.forEach(p => { const a = String(p.agent); if (a !== me && a !== "broker" && !a.endsWith("-bridge")) names.add(a); });
  const list = [...names].sort((a, b) => (NAMES[a] ? 0 : 1) - (NAMES[b] ? 0 : 1) || a.localeCompare(b));
  if (list.join() !== knownAgents.join()) { knownAgents = list; fillRecipients(); }
  refreshDashboard();
  renderPages();
  historyReady = true;
}

function fillRecipients() {
  const prev = toEl.value;
  toEl.innerHTML = "";
  knownAgents.forEach(a => toEl.add(new Option(nameOf(a), a)));
  const all = new Option("Všem v místnosti", "*");
  all.disabled = kind === "task";
  toEl.add(all);
  if ([...toEl.options].some(o => o.value === prev && !o.disabled)) toEl.value = prev;
  syncHint();
}
function setKind(k) {
  kind = k;
  document.querySelectorAll("#kindSeg button").forEach(b => { b.classList.toggle("on", b.dataset.kind === k); b.setAttribute("aria-pressed", b.dataset.kind === k); });
  fillRecipients();
}
function syncHint() {
  const to = toEl.value === "*" ? "všem v místnosti" : nameOf(toEl.value);
  if (kind === "task") {
    hintEl.className = "task";
    hintEl.textContent = `Samostatný úkol pro: ${to}. Spustí nový běh bez kontextu tvého chatu s agentem. Uveď konkrétní zadání a projekt. Samotné „pokračuj“ patří do Zprávy.`;
  } else {
    hintEl.className = "";
    hintEl.textContent = `Zpráva pro: ${to}. Jen informace — přečte si ji, až se podívá do místnosti. Nic se samo nespustí.`;
  }
  textEl.placeholder = kind === "task" ? "Konkrétní zadání a cesta k projektu…" : "Napiš zprávu… (Enter pošle, Shift+Enter nový řádek)";
}

function connect(since) {
  const es = new EventSource("/api/events?since=" + since + "&k=" + encodeURIComponent(sessionKey()));
  es.addEventListener("message", e => renderMessage(JSON.parse(e.data), {live:true}));
  es.addEventListener("room", e => renderRoom(JSON.parse(e.data)));
  es.onopen = () => updateStatus("live");
  es.onerror = () => updateStatus("retry");
}

// Nejdřív snapshot, ať karta nezačíná prázdná, pak SSE od jeho posledního ID —
// `Last-Event-ID`/`since` na serveru zajistí navazující stream bez díry i bez duplicit.
async function establishSession() {
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  history.replaceState(null, "", location.pathname + location.search);
  if (!token) return;  // bez tokenu zkusíme existující cookie a uložený klíč
  const response = await fetch("/session", { method: "POST", headers: { "X-Agent-Lease-Token": token } });
  if (!response.ok) throw new Error("Login failed");
  localStorage.setItem(KEY_STORE, response.headers.get("X-Agent-Lease-Key") || "");
}

// 403 = přihlášení na tomto serveru neplatí (např. po jeho restartu): říct to jasně, ne jen chybou v konzoli.
const rawFetch = window.fetch.bind(window);
let sessionLostShown = false;
// Druhý klíč přihlášení: localStorage je oddělené podle portu, cookie ne (bezpečnostní audit 26. 11.).
const sessionKey = () => localStorage.getItem(KEY_STORE) || "";
window.fetch = (url, opts = {}) => rawFetch(url, {...opts, headers: {...(opts.headers || {}), "X-Agent-Lease-Key": sessionKey()}}).then(r => {
  if (r.status === 403 && !String(url).startsWith("/session") && !sessionLostShown) { sessionLostShown = true; showSessionLost(); }
  return r;
});
function showSessionLost() {
  updateStatus("retry");
  const bar = document.createElement("div"); bar.className = "session-lost"; bar.setAttribute("role", "alert");
  bar.innerHTML = "Přihlášení k webu vypršelo. Přihlas se znovu přes Windows Hello, nebo ikonou <b>Agent Lease</b> na ploše.";
  document.body.prepend(bar);
  showLoginHelp();   // rovnou nabídnout přihlášení Windows Hello
}
