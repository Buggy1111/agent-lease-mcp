// ── Provoz: spotřeba tokenů a historie akcí ──
const fmtTok = n => n == null ? "—" : n >= 1e6 ? (n / 1e6).toLocaleString("cs-CZ", {maximumFractionDigits: 1}) + " mil." : n >= 1e3 ? Math.round(n / 1e3).toLocaleString("cs-CZ") + " tis." : String(n);
const ACTION = {"claim": ["Zamkl(a) cestu", ""], "release": ["Uvolnil(a) cestu", ""], "claim-refused": ["Zámek odmítnut", "bad"], "accept": ["Převzal(a) zprávu", ""],
  "expire": ["Nájem vypršel", ""], "blocked": ["Úkol zablokován", "bad"], "failover": ["Převzetí úkolů jiným agentem", ""], "limit": ["Nahlášený limit", "bad"],
  "review-open": ["Otevřel(a) review", ""], "review-submit": ["Poslal(a) do review", ""], "review-verdict": ["Verdikt review", "ok"], "review-close": ["Uzavřel(a) review", "ok"], "review-grant-cycle": ["Povolil(a) další kolo", ""],
  "quality-run": ["Kontrola kvality", ""], "quality-request": ["Požadavek na kontrolu", ""], "quality-request-unavailable": ["Kontrola nedostupná", "bad"],
  "pause": ["Zastavil(a) agenty", "bad"], "resume": ["Pustil(a) agenty", "ok"], "mode": ["Přepnul(a) režim", ""], "provider-state": ["Stav poskytovatele", ""],
  "web-login-passkey": ["Přihlášení Windows Hello", "ok"], "web-login-passkey-failed": ["Neúspěšné přihlášení", "bad"], "web-passkey-added": ["Přidán klíč Windows Hello", ""], "web-passkey-removed": ["Odebrán klíč Windows Hello", ""]};
const HIST_GROUPS = [["main", "Důležité", a => !(a.startsWith("claim") || ["release", "accept", "expire", "provider-state"].includes(a))], ["all", "Vše", () => true], ["review", "Review", a => a.startsWith("review")], ["control", "Řízení a přihlášení", a => ["pause", "resume", "mode"].includes(a) || a.startsWith("web-")],
  ["quality", "Kvalita", a => a.startsWith("quality")], ["tasks", "Úkoly", a => ["accept", "expire", "blocked", "failover", "limit"].includes(a)], ["leases", "Zámky cest", a => a.startsWith("claim") || a === "release"]];
let histEvents = [], histGroup = "main", histTimer = null, opsData = null;
let histEnd = false;
function mergeHistory(current, fresh) {
  const byId = new Map(current.map(e => [e.id, e]));
  fresh.forEach(e => byId.set(e.id, e));
  return [...byId.values()].sort((a, b) => b.id - a.id);
}
function loadOps(mode = "reset") {   // "reset" = nové hledání/otevření, "more" = starší, "live" = sloučit nové
  const q = document.getElementById("histQuery").value.trim();
  const more = mode === "more" || mode === true;
  const before = more && histEvents.length ? histEvents[histEvents.length - 1].id : 0;
  fetch("/api/history?" + new URLSearchParams({limit: "200", ...(q ? {q} : {}), ...(before ? {before: String(before)} : {})}))
    .then(r => r.ok ? r.json() : Promise.reject(r)).then(d => {
      if (more) { histEvents = mergeHistory(histEvents, d.events); histEnd = d.events.length < 200; }
      else if (mode === "live" && histEvents.length) histEvents = mergeHistory(histEvents, d.events);
      else { histEvents = d.events; histEnd = d.events.length < 200; }
      renderHistory(histEnd);
    })
    .catch(() => { document.getElementById("histList").textContent = "Historii se nepodařilo načíst."; });
  if (!more) fetch("/api/usage").then(r => r.ok ? r.json() : null).then(d => { if (d) { opsData = d; renderUsage(); } }).catch(() => {});
  if (!more) fetch("/api/jobs").then(r => r.ok ? r.json() : null).then(d => { if (d) { opsJobs = d.jobs; opsCoord = d.coordinator || []; renderOpsTasks(); renderCoordinator(); } }).catch(() => {});
}
// Úkoly na pozadí: stav ze SSE (messageCache, okamžitě) má přednost; /api/jobs doplní starší otevřené úkoly.
let opsJobs = [], opsCoord = null;
const COORD_STEP = {waiting: ["Čeká na předchozí krok", ""], running: ["Agent pracuje", "work"], checking: ["Čeká na review nebo kontrolu kvality", ""],
  needs_review: ["Potřebuje tvůj zásah", "warn"], done: ["Hotovo", "ok"]};
function renderCoordinator() {
  const el = document.getElementById("opsCoord"); if (!el || opsCoord === null) return;
  setHTMLIfChanged(el, opsCoord.length ? opsCoord.map(p => `<div class="coord-plan"><div class="coord-head"><b>Plán #${p.id}</b> ${p.state === "done" ? '<span class="tag ok">dokončeno</span>' : p.state === "active" ? '<span class="tag ok">zapnutý</span>' : '<span class="tag">vypnutý (jen náhled)</span>'}<span class="h-sub">${esc(String(p.repo).split("/").pop())}</span></div><ol class="coord-steps">${p.steps.map(s => {
    const m = s.task_id && (messageCache.get(s.task_id) || opsJobs.find(j => j.id === s.task_id));
    const [label, tone] = COORD_STEP[s.state] || [s.state, ""];
    const why = s.state === "needs_review" && m ? TASK_ERROR(m.last_error) : "";
    return `<li data-tone="${tone}"><span>${whoBadge(s.agent)} → review ${esc(nameOf(s.reviewer))}</span> <b>${esc(label)}</b>${s.task_id ? ` · úkol #${s.task_id}` : ""}${s.review_id ? ` · review #${s.review_id}` : ""}${s.run_id ? ` · kontrola ${s.run_id}` : ""}<div class="det">${esc(s.text)}</div>${why ? `<div class="det bad">${esc(why)} Najdeš ho výš v Úkolech na pozadí nebo na Přehledu v „Čeká na tebe“.</div>` : ""}</li>`; }).join("")}</ol></div>`).join("")
    : "<div class='empty'>Žádný plán. Koordinátor se zapíná souborem coordinator.toml u databáze, ne ve webu.</div>");
}
const OPS_OPEN = ["pending", "leased", "started", "failed", "needs_review", "dead_letter"];
function runProgress(m) {   // TODO 5: průběžné hlášení mostu u běžícího úkolu (stav se obnovuje při prodloužení nájmu)
  if (m.state !== "started") return "";
  const p = (latestPeers || []).find(x => x.agent === `${m.recipient}-bridge`);
  const r = p && new RegExp(`task #${m.id}, running (\\d+) s(?:, last activity (\\d+) s ago)?`).exec(p.status || "");
  if (!r) return "";
  const seen = p.seen_seconds_ago || 0;
  return `Běží ${ttl(+r[1] + seen)}${r[2] != null ? ` · naposledy aktivní ${ago(+r[2] + seen)}` : ""} · most se ozval ${ago(seen)}`;
}
function openTasks(states) {
  const byId = new Map(opsJobs.map(j => [j.id, j]));
  historyMessages().filter(m => m.kind === "task" && m.recipient && m.state).forEach(m => byId.set(m.id, m));
  return [...byId.values()].filter(m => states.includes(m.state)).sort((a, b) => b.id - a.id);
}
function renderOpsTasks() {
  const el = document.getElementById("opsTasks"); if (!el) return;
  const rows = openTasks(OPS_OPEN);
  document.getElementById("opsTasksCount").textContent = `(${rows.length})`;
  const key = JSON.stringify(rows.map(m => [m.id, m.state, m.window_accepted_at, m.attempts, m.last_error, !!m.fix, runProgress(m)]));
  if (el._key === key) { el.querySelectorAll("time[data-ago]").forEach(t => t.textContent = when(Number(t.dataset.ago))); return; }   // jen čas, tlačítka zůstanou pod kurzorem
  el._key = key; el.innerHTML = "";
  if (!rows.length) { el.innerHTML = "<div class='empty'>Nic neběží a nic nečeká. Nový úkol se tu objeví hned, jak vznikne.</div>"; return; }
  const now = Date.now() / 1000;
  rows.forEach(m => {
    const row = document.createElement("div"); row.className = "hist-row ops-task"; row.dataset.tone = stateTone(m.state);
    const at = now - (m.seconds_ago || 0);
    row.innerHTML = `<time data-ago="${at}" title="${esc(new Date(at * 1000).toLocaleString("cs-CZ"))}">${esc(when(at))}</time>${whoBadge(m.recipient)}<div><b>Úkol #${m.id}</b> ${taskState(m)}${m.attempts > 1 ? ` <span class="tag">pokus ${m.attempts}</span>` : ""}<div class="det">${esc((m.text || "").split(String.fromCharCode(10))[0].slice(0, 220))}</div>${runProgress(m) ? `<div class="det run-progress">${esc(runProgress(m))}</div>` : ""}${m.last_error ? `<div class="det bad">${esc(TASK_ERROR(m.last_error).slice(0, 240))}</div>` : ""}</div>`;
    renderTaskActions(m, row.lastElementChild);
    el.appendChild(row);
  });
}
function renderHistory(end) {
  const g = HIST_GROUPS.find(x => x[0] === histGroup), rows = histEvents.filter(e => g[2](e.action));
  setHTMLIfChanged(document.getElementById("histChips"), chipsHTML(HIST_GROUPS.map(([id, l, f]) => [id, `${l} (${histEvents.filter(e => f(e.action)).length})`]), histGroup, "data-hist"));
  document.querySelectorAll("[data-hist]").forEach(b => b.onclick = () => { histGroup = b.dataset.hist; renderHistory(end); });
  document.getElementById("histCount").textContent = `(${rows.length})`;
  setHTMLIfChanged(document.getElementById("histList"), rows.length ? rows.map(e => { const [label, tone] = ACTION[e.action] || [e.action, ""];
    return `<div class="hist-row" data-tone="${tone}"><time title="${esc(new Date(e.at * 1000).toLocaleString("cs-CZ"))}">${esc(when(e.at))}</time>${whoBadge(e.agent)}<div><b>${esc(label)}</b>${e.path || e.detail ? `<div class="det">${esc([e.path, e.detail].filter(Boolean).join(" · ").slice(0, 300))}</div>` : ""}</div></div>`; }).join("")
    : "<div class='empty'>Žádné akce pro tento filtr.</div>");
  document.getElementById("histMore").hidden = !!end;
}
function renderUsage() {
  const d = opsData; if (!d) return;
  const tok = x => x.tokens ?? null;   // stejný součet jako vynucovaný strop (backend _TOKENS)
  const day = Object.values(d.agents).reduce((s, a) => s + tok(a.day), 0), week = Object.values(d.agents).reduce((s, a) => s + tok(a.week), 0);
  const cost = Object.values(d.agents).reduce((s, a) => s + (a.week.cost_usd || 0), 0);
  metricsRow("opsMetrics", [
    ["Tokeny za 24 h", fmtTok(day), "bars", "cyan", "Vstup + výstup + mezipaměť, stejně jako denní strop"],
    ["Tokeny za 7 dní", fmtTok(week), "layers", "purple"],
    ["Běhy za 24 h", Object.values(d.agents).reduce((s, a) => s + (a.day.attempts || 0), 0), "flask", "orange"],
    ["Cena za 7 dní", cost ? "$" + cost.toFixed(2) : "neuvedena", "star", "green", "Poskytovatel cenu u předplatného nehlásí"],
    ["Denní strop", d.caps.daily_tokens ? fmtTok(d.caps.daily_tokens) : "bez stropu", "shield", "purple"],
    ["Akce v historii", histEvents.length >= 200 ? "200+" : histEvents.length, "clock", "cyan"],
  ]);
  document.getElementById("opsCaps").textContent = d.caps.task_tokens ? `strop na úkol ${fmtTok(d.caps.task_tokens)}` : "";
  setHTMLIfChanged(document.getElementById("opsUsage"), Object.entries(d.agents).map(([a, u]) => { const k = agentKey(a), cap = d.caps.daily_tokens, used = tok(u.day);
    const total = w => !w.attempts ? "žádný běh" : w.tokens_unknown === w.attempts ? "neznámá" : fmtTok(tok(w)) + (w.tokens_unknown ? ` + ${w.tokens_unknown}× neznámá` : "");
    return `<div class="use-agent"><div class="who"><img src="/assets/${k}.webp" alt=""><b>${k === "ada" ? "Ada" : "Nox"}</b></div>${cap && used != null ? `<div class="bar" title="${esc(fmtTok(used))} z ${esc(fmtTok(cap))}"><i style="width:${Math.min(100, Math.round(100 * used / cap))}%"></i></div>` : ""}<dl><dt>24 h celkem (jako strop)</dt><dd>${esc(total(u.day))}</dd><dt>z toho vstup / výstup</dt><dd>${esc(fmtTok(u.day.input_tokens))} / ${esc(fmtTok(u.day.output_tokens))}</dd><dt>z toho mezipaměť (čtení / zápis)</dt><dd>${esc(fmtTok(u.day.cache_read_tokens))} / ${esc(fmtTok(u.day.cache_creation_tokens))}</dd><dt>7 dní celkem</dt><dd>${esc(total(u.week))}</dd><dt>Běhy 24 h / 7 dní</dt><dd>${u.day.attempts || 0} / ${u.week.attempts || 0}</dd><dt>Poslední běh na pozadí</dt><dd>${u.last_at ? esc(when(u.last_at)) : "zatím žádný"}</dd></dl></div>`; }).join("")
    + '<p class="note">Počítají se jen běhy na pozadí přes mosty. Tvoje interaktivní relace s Adou a Noxem tu nejsou.</p>');
  setHTMLIfChanged(document.getElementById("opsRuns"), d.recent.length ? d.recent.map(r => `<div class="hist-row"><time>${esc(when(r.at))}</time>${whoBadge(r.recipient)}<div><b>Úkol #${r.message_id}${r.attempt > 1 ? ` · pokus ${r.attempt}` : ""}</b><div class="det">${r.tokens_known ? esc(fmtTok(r.tokens)) + " tokenů" : "spotřeba neznámá"}${r.model || r.requested_model ? " · " + esc(r.model || r.requested_model) : ""}</div></div></div>`).join("")
    : "<div class='empty'>Zatím žádný zaznamenaný běh.</div>");
}
document.getElementById("histQuery").addEventListener("input", () => { clearTimeout(histTimer); histTimer = setTimeout(() => loadOps(), 300); });
document.getElementById("histMore").onclick = () => loadOps("more");
