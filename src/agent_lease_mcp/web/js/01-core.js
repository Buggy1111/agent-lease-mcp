
const KEY_STORE = "agentLeaseKey";
const feed = document.getElementById("feed");
const statusDot = document.querySelector("#status .dot");
const statusText = document.getElementById("statusText");
const toEl = document.getElementById("to");
const textEl = document.getElementById("text");
const hintEl = document.getElementById("hint");
const showSystemEl = document.getElementById("showSystem");
let me = "";
let kind = "chat";
let knownAgents = ["claude-code", "codex"];
// Pouze prezentace existujících dat; žádné nové endpointy nebo odvozování fází.
const messageCache = new Map();
const expandedMessages = new Set();
let activeFilter = "all";
let selectedTask = null;
let renderingRoom = false;
let latestPeers = [];
let latestBoard = null; // null = autoritativní přehled není dostupný
let latestReviews = null;
let lastPaused; // undefined = stav dosud neznáme, null = provoz povolen
let connectionMode = "loading";

const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
let highestMessageId = 0;
let historyReady = false;
function motion(el, frames, duration) {
  if (!el || reducedMotion.matches || document.hidden || !el.getClientRects().length) return;
  el.animate(frames, {duration, easing:"cubic-bezier(0.22,1,0.36,1)"});
}
function setMetric(id, value) {
  const el = document.getElementById(id), next = String(value);
  if (el.textContent === next) return;
  const known = !["—", "Načítání…", "Připojování…"].includes(el.textContent);
  el.textContent = next;
  if (known) motion(el, [{opacity:.65,transform:"translateY(2px)"},{opacity:1,transform:"translateY(0)"}],240);
}
function setHTMLIfChanged(el, html) {
  if (el._renderHTML !== html) { el.innerHTML = html; el._renderHTML = html; }
}
function stateTone(state) {
  return state === "succeeded" ? "ok" : ["started","leased"].includes(state) ? "work"
    : ["failed","dead_letter"].includes(state) ? "bad" : state === "needs_review" ? "warn" : "muted";
}

// One native modal reuses the original panels and emergency control; no duplicate actions.
const drawer = document.getElementById("workspaceDrawer");
const panelPlacements = {};
for (const id of ["side","inspector","pause"]) {
  const node = document.getElementById(id), marker = document.createComment(id + " home");
  node.before(marker); panelPlacements[id] = {node, marker};
}
let drawerOpener = null;
function restorePanels() {
  for (const {node,marker} of Object.values(panelPlacements)) marker.after(node);
  document.body.classList.remove("drawer-open");
  document.querySelectorAll("[data-panel]").forEach(b => b.setAttribute("aria-expanded","false"));
  if (drawerOpener?.isConnected) drawerOpener.focus({preventScroll:true});
}
function openPanel(id, trigger = document.activeElement) {
  const narrow = id === "side" ? matchMedia("(max-width:899px)").matches : true;   // detail úkolu vždy ve vysouvacím panelu
  if (!narrow) { document.getElementById(id).scrollIntoView({block:"start"}); return; }
  if (drawer.open) { drawer.close(); restorePanels(); }
  drawerOpener = trigger;
  document.getElementById("drawerContent").appendChild(panelPlacements[id].node);
  document.getElementById("drawerPause").appendChild(panelPlacements.pause.node);
  document.getElementById("drawerTitle").textContent = id === "side" ? "Agenti a pracovní prostor" : "Detail a záznamy úkolu";
  document.body.classList.add("drawer-open");
  drawer.showModal();
  document.querySelectorAll(`[data-panel="${id}"]`).forEach(b => b.setAttribute("aria-expanded","true"));
  motion(document.getElementById("drawerContent"),[{opacity:0},{opacity:1}],180);
}
drawer.addEventListener("close", () => { if (!drawer.open) restorePanels(); });
drawer.addEventListener("keydown", e => {
  if (e.key !== "Tab") return;
  const focusable = [...drawer.querySelectorAll('button,a[href],input,select,textarea,summary,[tabindex]')].filter(el => !el.disabled && el.tabIndex >= 0 && el.getClientRects().length);
  const first = focusable[0], last = focusable[focusable.length - 1];
  if (!first) { e.preventDefault(); return; }
  if (e.shiftKey && (document.activeElement === first || !drawer.contains(document.activeElement))) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && (document.activeElement === last || !drawer.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
});
document.getElementById("drawerClose").onclick = () => drawer.close();
document.querySelectorAll("[data-panel]").forEach(b => b.onclick = () => openPanel(b.dataset.panel,b));
for (const query of ["(max-width:899px)","(max-width:1280px)"]) matchMedia(query).addEventListener("change",()=>{ if(drawer.open) drawer.close(); });
document.addEventListener("visibilitychange",()=>document.body.classList.toggle("page-hidden",document.hidden));
reducedMotion.addEventListener("change",()=>{ if(reducedMotion.matches) document.getAnimations().forEach(a=>a.cancel()); });

function renderAgentList(id, peers, board) {
  const el = document.getElementById(id);
  const old = new Map([...el.children].filter(c=>c.dataset.agent).map(c=>[c.dataset.agent,c]));
  el.querySelectorAll(":scope > .empty").forEach(n=>n.remove());
  peers.forEach((p,i)=>{
    const html = agentCard(p,board[p.agent]);
    let card = old.get(p.agent);
    if (!card || card._renderHTML !== html) {
      const template = document.createElement("template"); template.innerHTML = html;
      const next = template.content.firstElementChild;
      next._renderHTML = html; next.dataset.agent = p.agent;
      const work = next.querySelector(".agent-work"); if (work) work.title = work.textContent;
      if (card) card.replaceWith(next);
      card = next;
    }
    if (el.children[i] !== card) el.insertBefore(card,el.children[i] || null);
    old.delete(p.agent);
  });
  old.forEach(card=>card.remove());
  if (!peers.length && id === "agents") el.innerHTML = "<div class='empty'>nikdo není online</div>";
}

function historyMessages() { return [...messageCache.values()].sort((a, b) => a.id - b.id); }
function taskState(m) { const s = STATE[m.state] || [m.state || "stav není dostupný", ""]; return `<span class="tag task-state ${s[1]}">${esc(s[0])}</span>`; }
function roleOf(agent) { return agent === me ? "operátor" : agent === "broker" ? "systém" : String(agent).endsWith("-bridge") ? "most" : "agent"; }
function applyFilters() {
  feed.hidden = activeFilter === "quarantine";
  document.getElementById("quarantineList").hidden = activeFilter !== "quarantine";
  if (activeFilter === "quarantine") { renderQuarantine(); return; }
  const query = document.getElementById("search").value.trim().toLocaleLowerCase("cs-CZ");
  let visible = 0;
  for (const m of messageCache.values()) {
    const div = document.getElementById("msg-" + m.id);
    if (!div) continue;
    const system = isSystem(m);
    const matchesKind = activeFilter === "all" ? (!system || showSystemEl.checked)
      : activeFilter === "system" ? system : !system && m.kind === activeFilter;
    const haystack = ["#" + m.id, m.text, m.agent, m.recipient, nameOf(m.agent), nameOf(m.recipient)].join(" ").toLocaleLowerCase("cs-CZ");
    const show = matchesKind && (!query || haystack.includes(query));
    div.classList.toggle("hidden", !show);
    if (show) visible++;
  }
  document.getElementById("messageCount").textContent = `${visible} z ${messageCache.size} načtených zpráv`;
  let empty = document.getElementById("filterEmpty");
  if (!empty) { empty = document.createElement("div"); empty.id = "filterEmpty"; empty.className = "empty"; feed.appendChild(empty); }
  empty.textContent = messageCache.size ? "Tomuto filtru neodpovídají žádné zprávy." : "Místnost zatím nemá žádné zprávy.";
  empty.hidden = visible > 0;
}
// Pruh „Teď“: jedna věta, co se děje, a co potřebuje člověka (s tlačítkem rovnou na to).
function renderNowBar() {
  const el = document.getElementById("nowBar"); if (!el) return;
  const items = attentionItems(), n = items.reduce((s, i) => s + (i.kind === "more" ? i.n : 1), 0);
  const st = {ada: agentStatus("ada"), nox: agentStatus("nox")};
  const down = connectionMode !== "live";
  const main = down ? "Spojení s místností je přerušené — data se neobnovují." : lastPaused ? "Agenti jsou zastavení. Nic na pozadí nepracuje."
    : n ? `Na tebe čeká ${n} ${n === 1 ? "věc" : n < 5 ? "věci" : "věcí"}.` : "Vše v pořádku — agenti pracují sami.";
  el.dataset.tone = down || lastPaused ? "down" : n ? "attn" : "ok";
  const agent = k => `<span class="now-agent"><img src="/assets/${k}.webp" alt=""><b>${k === "ada" ? "Ada" : "Nox"}</b> ${esc(st[k].label)}${st[k].detail && st[k].state === "working" ? " · " + esc(st[k].detail.slice(0, 60)) : ""}</span>`;
  setHTMLIfChanged(el, `<span class="now-main">${esc(main)}</span>${agent("ada")}${agent("nox")}${n ? '<button type="button" class="btn-new" id="nowAttn">Ukázat</button>' : ""}`);
  const b = document.getElementById("nowAttn");
  if (b) b.onclick = () => document.getElementById("attnPanel").scrollIntoView({behavior: "smooth", block: "center"});
}
function refreshDashboard() {
  renderNowBar();
  renderAttention(document.getElementById("attnInline"));
  const all = historyMessages();
  const tasks = all.filter(m => m.kind === "task");
  // Board pokrývá celou frontu; historie zpráv je omezena na 200 položek.
  // API poskytuje nejvýše jeden aktivní úkol na agenta (leased nebo started).
  setMetric("metricDone", tasks.filter(m => m.state === "succeeded").length);
  renderSystemMetric();
  renderHeroes();
  renderActivity();
  renderWork();
  renderDash();
  const picker = document.getElementById("taskPicker");
  const optionsKey = JSON.stringify(tasks.map(m => [m.id, m.state, m.text.slice(0, 65)]));
  if (picker.dataset.optionsKey !== optionsKey) {
    picker.dataset.optionsKey = optionsKey;
    picker.replaceChildren(new Option("Vyber úkol z místnosti", ""));
    [...tasks].reverse().forEach(m => picker.add(new Option(`#${m.id} · ${(STATE[m.state] || [m.state || "?"])[0]} · ${m.text.slice(0, 65)}`, String(m.id))));
  }
  picker.value = selectedTask === null ? "" : String(selectedTask);
  renderTaskDetail();
  const events = all.filter(m => m.kind === "result" || m.kind === "control").slice(-5).reverse();
  setHTMLIfChanged(document.getElementById("recentEvents"), events.length ? `<ol class="event-list">${events.map(m => `<li><div class="event-meta">#${m.id} · ${esc(nameOf(m.agent))} · ${ago(m.seconds_ago)}</div><p>${esc(m.text.slice(0, 170))}${m.text.length > 170 ? "…" : ""}</p></li>`).join("")}</ol><p class="note">Původní záznamy z načtené historie. Celý text je v místnosti.</p>` : "<div class='empty'>V načtené historii nejsou žádné události.</div>");
  applyFilters();
}
// Stav Ady a Noxe jen ze skutečných dat (peers + board), každý zvlášť; nikdy nezůstane „Pracuje“ při výpadku spojení.
const HERO = { ada: ["claude-code", "claude-code-bridge"], nox: ["codex", "codex-bridge"] };
const ONLINE_S = 120, STALE_MS = 60000;   // stav místnosti chodí po SSE každé 2 s; 60 s bez něj = data neplatí
let lastRoomAt = 0;
function agentStatus(key) {
  if (connectionMode !== "live") return {state: "unknown", label: "Spojení přerušeno", detail: ""};
  if (!lastRoomAt || Date.now() - lastRoomAt > STALE_MS) return {state: "unknown", label: "Neznámý stav", detail: "data nejsou aktuální"};
  const [main, bridge] = HERO[key];
  const peer = a => latestPeers.find(p => p.agent === a);
  const card = a => (latestBoard || []).find(b => b.agent === a);
  const pm = peer(main), pb = peer(bridge), bm = card(main), bb = card(bridge);
  const fresh = p => p && p.active && p.seen_seconds_ago != null && p.seen_seconds_ago < ONLINE_S;
  // limit hlášený poskytovatelem i ručně (`limit` → presence rate-limited + limited_until)
  const nowS = Date.now() / 1000;
  const limited = [pm, pb, bm, bb].find(x => x && (x.provider_state === "limited" || x.presence === "rate-limited"
    || (x.limited_until && x.limited_until > nowS)));
  const active = (bb && bb.active) || (bm && bm.active);
  if (active) return {state: "working", label: "Pracuje", detail: `#${active.id} ${active.text || ""}`};
  if (limited) { const until = limited.provider_resets_at || limited.limited_until;
    return {state: "limited", label: "Limit" + (until ? " do " + clock(until) : ""), detail: limited.provider_reason || ""}; }
  if (fresh(pm) && pm.presence === "busy" && pm.status && pm.status !== "start session") return {state: "working", label: "Pracuje", detail: pm.status};
  const problem = (bm && bm.needs_review) ? `ke kontrole ${bm.needs_review}`
    : (bm && bm.blocked_reason && fresh(pm)) ? bm.blocked_reason
    : (bb && bb.blocked_reason && fresh(pb)) ? "most: " + bb.blocked_reason : "";
  if (problem) return {state: "error", label: "Vyžaduje pozornost", detail: problem};
  const unknownLimit = [pm, pb, bm, bb].some(x => x && x.provider_state === "unknown");
  if (fresh(pm) || fresh(pb)) return {state: "idle", label: "Čeká", detail: unknownLimit ? "stav limitu poskytovatele neznámý"
    : fresh(pm) ? (pm.status || "") : "most připraven převzít úkol"};
  return {state: "offline", label: "Offline", detail: pm && pm.seen_seconds_ago != null ? "naposledy " + ago(pm.seen_seconds_ago) : ""};
}
function renderHeroes() {
  for (const key of ["ada", "nox"]) {
    const el = document.querySelector(`.agent-hero[data-agent="${key}"]`); if (!el) continue;
    const s = agentStatus(key);
    if (el.dataset.state !== s.state) el.dataset.state = s.state;
    el.querySelector(".state-text").textContent = s.label;
    const task = el.querySelector(".agent-task"); task.textContent = s.detail.slice(0, 90); task.title = s.detail;
    el.title = s.label + (s.detail ? ": " + s.detail : "");
  }
}
setInterval(() => { if (!document.hidden) renderHeroes(); }, 5000);
function renderWork() {
  const tasks = historyMessages().filter(m => m.kind === "task");
  const board = latestBoard || [];
  const attention = attentionItems().reduce((s, i) => s + (i.kind === "more" ? i.n : 1), 0);
  const rows = [["ok", "Dokončeno", tasks.filter(m => m.state === "succeeded").length, "úkoly v načtené historii"],
                ["work", "Probíhá", board.filter(b => b.active).length, "právě běžící úkoly"],
                ["wait", "Nepřečteno agenty", board.reduce((s, b) => s + (b.queued || 0), 0), "nepřevzaté doručenky ve frontě agentů (zprávy i úkoly)"],
                ["warn", "Vyžaduje pozornost", attention, "ke kontrole a review čekající na tebe"]];
  setHTMLIfChanged(document.getElementById("workList"), rows.map(([cls, label, n, hint]) =>
    `<li class="work work-${cls}" title="${esc(hint)}"><span class="work-ic" aria-hidden="true"></span><span>${label}</span><b>${latestBoard === null && cls !== "ok" ? "—" : n}</b></li>`).join(""));
  const bell = document.getElementById("bellCount");
  bell.hidden = !attention; bell.textContent = attention;
  setMetric("metricAttn", attention);
}
function openRoomTasks() { showView("room", {focus: false}); document.querySelector('[data-filter="task"]').click(); }
// ── „Čeká na tebe“: jedno místo pro všechno, co potřebuje člověka ──
const TASK_ERROR = e => !e ? "" : e === "worker lease expired after start" ? "Běh na pozadí nedoběhl (most přestal hlásit průběh). Výsledek není jistý, proto se sám neopakuje."
  : e.startsWith("fix: waiting for the human") ? "Oprava čeká na tvé povolení zápisu. Použij tlačítko „Povolit zápis jednou“; „Zkusit znovu“ zápis nepovoluje."
  : e === "fix: tests not verified" ? "Oprava proběhla, ale testy se s ní nepodařilo ověřit (neprošly, nebo chybí testovací příkaz). Další pokus povol jen vědomě, nejdřív ať ji agent prověří."
  : e.startsWith("quarantine") ? "Úkol zadržela bezpečnostní kontrola." : e.startsWith("fix:") ? "Oprava se zápisem do repozitáře čeká na tvé povolení."
  : e.startsWith("checkpoint:") ? "Pracovní složka se od uložení změnila." : e;
function attentionItems() {
  const items = [];
  (latestReviewsAll || latestReviews || []).filter(r => r.state === "escalated").forEach(r => items.push({kind: "review", r}));
  const tasks = historyMessages().filter(m => (m.kind === "task" && ["needs_review", "failed", "dead_letter"].includes(m.state)) || (m.kind === "chat" && m.quarantine?.can_approve));
  tasks.forEach(m => items.push({kind: "task", m}));
  // Jeden běh na repo a větev: přednost má schvalitelný (policy_approvable ze serveru), pak nejnovější.
  const newest = new Map(), rank = r => [r.policy_approvable ? 1 : 0, r.run_id];
  (qgRecords || []).filter(r => r.policy_review_required && r.policy_review_status !== "approved" && r.run_id).forEach(r => {
    const k = r.repository + "@" + (r.branch || r.commit_sha), o = newest.get(k);
    if (!o || rank(r)[0] > rank(o)[0] || (rank(r)[0] === rank(o)[0] && r.run_id > o.run_id)) newest.set(k, r); });
  newest.forEach(r => items.push({kind: "policy", r}));
  const hidden = (latestBoard || []).reduce((s, b) => s + (b.needs_review || 0), 0) - tasks.filter(m => m.state === "needs_review").length;
  if (hidden > 0) items.push({kind: "more", n: hidden});
  return items;
}
function renderAttention(list = document.getElementById("attnList")) {
  const items = attentionItems();
  // Klíč nese vše, co se v panelu zobrazuje nebo určuje tlačítka (review #57: last_error, fix, stav review/kvality).
  const key = JSON.stringify(items.map(i => [i.kind, i.n, i.m && [i.m.id, i.m.state, i.m.last_error, i.m.fix, i.m.recipient, i.m.quarantine],
    i.r && [i.r.id, i.r.run_id, i.r.state, i.r.policy_review_status, i.r.policy_approvable, i.r.topic]]));
  if (list._key === key) return;
  list._key = key;
  list.innerHTML = items.length ? "" : '<div class="attn-empty">✓ Nic nečeká. Agenti si poradí sami.</div>';
  items.forEach(it => {
    const div = document.createElement("div");
    div.className = "attn-item"; div.dataset.kind = it.kind;
    if (it.kind === "review") {
      const v = it.r;
      div.innerHTML = `<h3>Review #${v.id}: ${esc(v.topic.slice(0, 140))}</h3><p>${esc(nameOf(v.author))} → ${esc(nameOf(v.reviewer))} · vyčerpaná 3 kola oprav, rozhoduješ ty.</p><div class="btns"><button class="btn" data-a="grant">Povolit ještě 1 kolo</button><button class="btn" data-a="close">Uzavřít review</button></div>`;
      div.querySelector('[data-a="grant"]').onclick = () => { const reason = prompt("Proč povolit další kolo oprav? (zapíše se)"); if (reason && reason.trim()) grantCycle(v.id, reason); };
      div.querySelector('[data-a="close"]').onclick = () => { const reason = prompt("Proč uzavřít? (zapíše se)", "převezmu sám"); if (reason && reason.trim()) post("/api/review-close", {id: v.id, reason}); };
    } else if (it.kind === "task") {
      const m = it.m;
      div.innerHTML = `<h3>${m.kind === "chat" ? "Zadržená zpráva" : "Úkol"} #${m.id} pro ${esc(nameOf(m.recipient))}: ${esc((m.text || "").split(String.fromCharCode(10))[0].slice(0, 120))}</h3><p class="why">${esc(m.quarantine?.held ? "Bezpečnostní kontrola zadržela obsah před agentem. Originál si můžeš přečíst v Místnosti → Zadržené." : TASK_ERROR(m.last_error) || (STATE[m.state] || [m.state])[0])}</p>`;
      renderTaskActions(m, div);
    } else if (it.kind === "policy") {
      const r = it.r;
      div.innerHTML = `<h3>Kontrola kvality: ${esc(String(r.repository).split("/").pop())} · ${esc(r.branch || (r.commit_sha || "").slice(0, 10))}</h3><p>Commit mění testy nebo pravidla. ${r.policy_approvable ? "Review i povinné kontroly prošly, čeká jen tvé schválení." : r.review_status === "approved" ? "Review je schválené, ale povinné kontroly neprošly: schválit zatím nejde." : "Nejdřív ho musí schválit nezávislé review, tlačítko schválení se pak ukáže v Kvalitě."}</p><div class="btns"><button class="btn${r.policy_approvable ? " btn-primary" : ""}">Otevřít v Kvalitě</button></div>`;
      div.querySelector("button").onclick = () => { document.getElementById("attnDialog").close(); qgSelected = r.run_id; showView("quality"); };
    } else {
      div.innerHTML = `<h3>Dalších ${it.n} úkolů ke kontrole</h3><p>Jsou starší než načtená historie místnosti.</p><div class="btns"><button class="btn">Ukázat v místnosti</button></div>`;
      div.querySelector("button").onclick = () => { document.getElementById("attnDialog").close(); openRoomTasks(); };
    }
    list.appendChild(div);
  });
}
document.getElementById("bellBtn").onclick = () => { renderAttention(); document.getElementById("attnDialog").showModal(); };
const attnCard = document.getElementById("metricAttnCard");
attnCard.onclick = () => { showView("overview"); document.getElementById("attnPanel").scrollIntoView({behavior: "smooth", block: "center"}); };
attnCard.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); attnCard.onclick(); } };
document.getElementById("attnClose").onclick = () => document.getElementById("attnDialog").close();
// ── Živá data: kdy přišla poslední aktualizace ──
let lastLiveTick = 0;
setInterval(() => {
  const pill = document.getElementById("livePill"), txt = document.getElementById("liveText");
  const age = lastRoomAt ? Math.max(0, Math.round((Date.now() - lastRoomAt) / 1000)) : null;
  const state = connectionMode !== "live" ? "down" : age === null || age > 15 ? "stale" : "live";
  pill.dataset.state = state;
  txt.textContent = state === "down" ? "Spojení přerušeno" : age === null ? "Připojuji…" : state === "stale" ? `Data stará ${age} s` : "Živě";
  if (lastRoomAt && lastRoomAt !== lastLiveTick) { lastLiveTick = lastRoomAt; pill.classList.remove("tick"); void pill.offsetWidth; pill.classList.add("tick"); }
  if (document.getElementById("attnDialog").open) renderAttention();
  if (currentView === "overview") renderAttention(document.getElementById("attnInline"));
}, 1000);
document.querySelectorAll("[data-goto]").forEach(b => { b.onclick = () => b.dataset.goto === "room-tasks" ? openRoomTasks() : showView(b.dataset.goto);
  if (b.getAttribute("role") === "link") b.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); b.onclick(); } }; });
document.querySelectorAll("[data-qa]").forEach(b => b.onclick = () => {
  const qa = b.dataset.qa;
  if (qa === "research") return showView("research");
  showView("room", {focus: false});
  setKind("task"); toEl.value = "claude-code"; syncHint(); textEl.focus();
});
