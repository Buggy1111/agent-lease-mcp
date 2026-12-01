// ── Nastavení ──
const MODES = [
  {id: "basic", name: "Základní", items: ["Bridge sám nepřebírá žádné úkoly", "Pracuje jen session, kterou spustíš", "Sdílená paměť vypnutá pro agenty", "Minimální spotřeba tokenů"]},
  {id: "intelligent", name: "Inteligentní", items: ["Bridge přebírá read-only úkoly", "Review mezi agenty (max 3 kola)", "Sdílená paměť zapnutá"]},
  {id: "autonomous", name: "Autonomní", items: ["Opravy v izolovaném worktree", "Povinné review, rozpočtové stropy", "Eskalace na tebe po 3 pokusech"]},
];
const MODE_NAME = {basic: "Základní", intelligent: "Inteligentní", autonomous: "Autonomní"};
let lastMode = null, latestClaims = [];
function renderMode(m) {
  if (!m) return;
  lastMode = m;
  document.getElementById("modeText").textContent = "Režim: " + (MODE_NAME[m.mode] || m.mode);
  if (currentView === "settings") renderSettings();
}
function loadMode() { fetch("/api/snapshot?since=" + Number.MAX_SAFE_INTEGER).then(r => r.json()).then(s => { renderMode(s.mode); renderSettings(); }).catch(() => {}); }
// ── Nastavení: seznam kategorií vlevo, jedna kategorie vpravo; potvrzení přímo v kartě (žádné prompt()) ──
const ST = {
  agents: ["users", "Agenti", "Kdo pro tebe pracuje, v jakém je stavu a jestli ho něco brzdí."],
  mode: ["sliders", "Provozní režim", "Kolik samostatnosti mají Ada a Nox. Přepnout smí jen člověk tady na webu."],
  stop: ["stop", "Nouzové zastavení", "Jedním tlačítkem zastavíš všechnu práci na pozadí. Nic se nezahodí."],
  access: ["lock", "Přihlášení a zabezpečení", "Jak se do webu dostaneš ty a proč se nedostane nikdo jiný."],
  about: ["cube", "O systému", "Co přesně běží a kde."],
};
const MODE_INFO = {
  basic: ["Pracuje jen ten, koho sám spustíš.", ["Mosty na pozadí nepřebírají úkoly", "Sdílená paměť je pro agenty vypnutá", "Nejmenší spotřeba tokenů"]],
  intelligent: ["Agenti si pomáhají, ale nic nemění sami.", ["Mosty přebírají úkoly jen ke čtení", "Review mezi agenty, nejvýš 3 kola", "Sdílená paměť zapnutá"]],
  autonomous: ["Agenti pracují samostatně, ty jen schvaluješ.", ["Opravy v izolované pracovní kopii", "Povinné review a stropy spotřeby", "Po 3 neúspěšných kolech rozhoduješ ty"]],
};
let stTab = localStorage.getItem("agentLeaseSettingsTab") || "agents", stConfirm = null, stAbout = null, stLogins = null;
const stRow = (label, hint, right) => `<div class="st-row"><div class="st-l"><b>${label}</b>${hint ? `<span>${hint}</span>` : ""}</div><div class="st-r">${right}</div></div>`;
const stPill = (text, tone) => `<span class="st-pill ${tone}">${esc(text)}</span>`;
function stBusy() { const a = document.activeElement, pane = document.getElementById("stPane"); return a && pane.contains(a) && /TEXTAREA|INPUT/.test(a.tagName); }
function renderSettings() {
  if (currentView !== "settings" || stBusy()) return;
  document.querySelectorAll("[data-st]").forEach(b => { const on = b.dataset.st === stTab; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; });
  const [ic, title, desc] = ST[stTab];
  const head = `<div class="st-head"><i data-ic="${ic}"></i><div><h3 id="stPaneTitle" tabindex="-1">${title}</h3><p>${desc}</p></div></div>`;
  const pane = document.getElementById("stPane");
  setHTMLIfChanged(pane, head + ({agents: stAgents, mode: stModes, stop: stStop, access: stAccess, about: stAboutPane}[stTab])());
  paintIcons(pane);
  bindSettings();
}
function stAgents() {
  const peer = a => latestPeers.find(p => p.agent === a);
  const stale = connectionMode !== "live" || !lastRoomAt || Date.now() - lastRoomAt > STALE_MS;
  const bridgeOn = a => { const p = peer(a); return !stale && !!(p && p.active && p.seen_seconds_ago != null && p.seen_seconds_ago < ONLINE_S); };
  const TONE = {working: "work", idle: "ok", limited: "bad", error: "warn", offline: "muted", unknown: "warn"};
  const INFO = {ada: ["Ada", "Anthropic · Claude", "Analýza, výzkum a návrhy", "claude-code"], nox: ["Nox", "OpenAI · GPT", "Implementace, testy a ověření", "codex"]};
  return `<div class="st-group"><h4>Agenti</h4>${["ada", "nox"].map(k => { const [name, vendor, role, id] = INFO[k], st = agentStatus(k), br = bridgeOn(id + "-bridge");
    return `<div class="st-agent" data-agent="${k}"><img src="/assets/${k}.webp" alt=""><div><h5>${name}<small>${vendor}</small></h5><p>${role}</p>${st.detail ? `<p title="${esc(st.detail)}">${esc(st.detail.slice(0, 140))}</p>` : ""}
      <div class="st-facts">${stPill(st.label, TONE[st.state] || "muted")}${stPill(stale ? "most: stav neznámý" : br ? "most připraven" : "most nedostupný", stale ? "warn" : br ? "ok" : "muted")}</div></div>
      <button class="st-btn" data-st-msg="${id}">Napsat ${name === "Ada" ? "Adě" : "Noxovi"}</button></div>`; }).join("")}</div>
    <div class="st-group"><h4>Co to znamená</h4>
      ${stRow("Most na pozadí", "Převezme úkol, i když zrovna nesedíš u počítače. Bez mostu pracuje agent jen v otevřené relaci.", "")}
      ${stRow("Limit poskytovatele", "Když agent vyčerpá limit, úkoly počkají nebo je převezme ten druhý (failover).", "")}</div>`;
}
function stModes() {
  const m = lastMode;
  if (!m) return '<p class="st-note">Načítám…</p>';
  return `<div class="st-modes" role="radiogroup" aria-label="Provozní režim">${MODES.map(x => { const on = m.mode === x.id, lock = m.locked && m.locked[x.id], [lead, items] = MODE_INFO[x.id];
    const confirm = stConfirm && stConfirm.kind === "mode" && stConfirm.mode === x.id
      ? `<div class="st-confirm" data-stop-prop><label for="stReason">Proč přepínáš? (zapíše se do historie, nepovinné)</label><textarea id="stReason" maxlength="500">${esc(stConfirm.reason || "")}</textarea><div class="st-btns"><button class="st-btn" data-st-cancel>Zrušit</button><button class="st-btn primary" data-st-do-mode="${x.id}">Přepnout na ${x.name}</button></div></div>` : "";
    return `<div class="st-mode" role="radio" tabindex="0" aria-checked="${on}" aria-disabled="${!!lock}" data-st-mode="${x.id}"><div class="st-mode-h"><span class="mode-dot ${x.id}" aria-hidden="true"></span><b>${x.name}</b>${on ? stPill("Aktivní", "work") : lock ? stPill("Zamčeno", "muted") : ""}</div><p>${lead}</p><ul>${items.map(i => `<li>${esc(i)}</li>`).join("")}</ul>${lock ? `<p class="st-note">🔒 ${esc(lock)}</p>` : ""}${confirm}</div>`; }).join("")}</div>
    <p class="st-note">${m.by ? `Naposledy přepnul ${esc(nameOf(m.by))} · ${esc(when(m.at))}${m.reason ? " · „" + esc(m.reason) + "“" : ""}` : "Výchozí režim, zatím nikdo nepřepínal."}</p>`;
}
function stStop() {
  const p = lastPaused;
  if (p === undefined) return '<p class="st-note">Stav není známý.</p>';
  // Potvrzení platí jen pro stav, ve kterém bylo otevřené (review #61): změna přes SSE ho zruší.
  if (stConfirm && stConfirm.kind === "stop" && stConfirm.action !== (p ? "resume" : "pause")) stConfirm = null;
  const confirm = stConfirm && stConfirm.kind === "stop"
    ? `<div class="st-confirm ${p ? "" : "danger"}"><label for="stReason">${p ? "Proč pouštíš agenty znovu? (nepovinné)" : "Proč zastavuješ? (zapíše se do historie)"}</label><textarea id="stReason" maxlength="500">${esc(stConfirm.reason ?? (p ? "" : "nouzové zastavení"))}</textarea><div class="st-btns"><button class="st-btn" data-st-cancel>Zrušit</button><button class="st-btn ${p ? "go" : "danger"}" data-st-do-stop>${p ? "Pustit agenty" : "Opravdu zastavit"}</button></div></div>` : "";
  return `<div class="st-hero ${p ? "bad" : "ok"}"><div><div class="big">${p ? "⏸ Agenti jsou zastavení" : "● Provoz povolen"}</div><p>${p ? `Zastavil ${esc(nameOf(p.by))}${p.at ? " · " + esc(when(p.at)) : ""}${p.reason ? " · „" + esc(p.reason) + "“" : ""}` : "Agenti pracují samostatně podle zvoleného režimu."}</p></div>${confirm ? "" : `<button class="st-btn ${p ? "go" : "danger"}" data-st-stop>${p ? "Pustit agenty znovu" : "Zastavit všechny agenty"}</button>`}</div>${confirm}
    <div class="st-group"><h4>Co se stane po zastavení</h4>
      ${stRow("Práce na pozadí", "Mosty okamžitě přestanou přebírat a spouštět úkoly.", stPill("zastaví se", "warn"))}
      ${stRow("Rozpracované úkoly", "Nic se nezahodí. Po obnovení pokračují nebo čekají na tvou kontrolu.", stPill("zůstanou", "ok"))}
      ${stRow("Kdo smí obnovit", "Jen člověk tady na webu. Agent se sám znovu nespustí.", stPill("jen ty", "work"))}</div>`;
}
function stAccess() {
  const keys = stKeys;
  const keyRows = keys === null ? stRow("Načítám…", "", "") : keys.length
    ? keys.map(k => stRow(esc(k.name), `přidáno ${esc(when(k.created_at))}${k.last_used ? " · naposledy použito " + esc(when(k.last_used)) : " · zatím nepoužito"}`, `<button class="st-btn" data-pk-remove="${esc(k.id)}">Odebrat</button>`)).join("")
    : stRow("Zatím žádný klíč", "Přidej Windows Hello a příště se přihlásíš jen PINem.", "");
  const logins = stLogins === null ? stRow("Načítám…", "", "") : stLogins.length
    ? stLogins.map(e => stRow(e.action === "web-login-passkey" ? "Přihlášení Windows Hello" : e.action === "web-logout" ? "Odhlášení" : "Neúspěšný pokus", esc(new Date(e.at * 1000).toLocaleString("cs-CZ")), stPill(e.action === "web-login-passkey-failed" ? "odmítnuto" : "v pořádku", e.action === "web-login-passkey-failed" ? "bad" : "ok"))).join("")
    : stRow("Zatím žádné přihlášení přes Windows Hello", "", "");
  return `<div class="st-group"><h4>Windows Hello</h4>${keyRows}<div class="st-row"><div class="st-l"><b>Přidat zařízení</b><span>Windows se zeptá na PIN. Funguje jen na adrese http://localhost:8765.</span></div><div class="st-r"><button class="st-btn primary" id="pkAdd">Přidat Windows Hello (PIN)</button></div></div><p class="st-note" id="pkStatus" role="status" style="padding:0 20px 14px">${esc(stPkStatus)}</p></div>
    <div class="st-group"><h4>Toto přihlášení</h4>${stRow("Platnost", "Po vypršení se přihlásíš znovu PINem.", `${SESSION_DAYS} dní`)}${stRow("Odhlásit se", "Ukončí přihlášení v tomto prohlížeči.", '<button class="st-btn" id="stLogout">Odhlásit se</button>')}</div>
    <div class="st-group"><h4>Poslední přihlášení</h4>${logins}</div>
    <div class="st-group"><h4>Záložní přihlášení</h4>${stRow("Ikona Agent Lease na ploše", "Otevře web rovnou přihlášený jednorázovým kódem.", stPill("vždy funguje", "ok"))}${stRow("Terminál", "<code>agent-lease web-login</code>", "")}</div>
    <div class="st-group"><h4>Ochrana</h4>
      ${stRow("Jen tento počítač", "Web poslouchá jen na localhost, zvenku není dostupný.", stPill("zapnuto", "ok"))}
      ${stRow("Přihlášení vázané na prohlížeč", "Odcizená cookie sama nestačí, je potřeba i klíč uložený jen pro tuto adresu.", stPill("zapnuto", "ok"))}
      ${stRow("Žádné hlavní heslo v adrese", "Ikona i web-login posílají jen jednorázový kód platný 2 minuty.", stPill("zapnuto", "ok"))}
      ${stRow("Vše se zapisuje", "Každé přihlášení i řídicí akce je v historii (Provoz → Historie akcí).", stPill("zapnuto", "ok"))}</div>`;
}
function stAboutPane() {
  const a = stAbout;
  if (!a) return '<p class="st-note">Načítám…</p>';
  return `<div class="st-group"><h4>Web</h4>${stRow("Adresa", "", `<code>${esc(a.address)}</code>`)}${stRow("Spojení", "Data se obnovují okamžitě po každé změně.", stPill(connectionMode === "live" ? "Živě" : "přerušeno", connectionMode === "live" ? "ok" : "bad"))}${stRow("Přihlášený člověk", "", esc(me || "—"))}</div>
    <div class="st-group"><h4>Verze</h4>${stRow("Agent Lease", "", esc(a.version))}${stRow("Nasazený runtime", "Složka v ~/.local/share/agent-lease", `<code>${esc(a.runtime)}</code>`)}${stRow("Python", "", esc(a.python))}</div>
    <div class="st-group"><h4>Databáze</h4>${stRow("Soubor", "", `<code>${esc(a.db)}</code>`)}${stRow("Režim deníku", "Musí být delete; jiný režim by sdílenou místnost rozbil.", stPill(a.journal, a.journal === "delete" ? "ok" : "bad"))}${stRow("Zpráv v místnosti", "", esc(a.messages.toLocaleString("cs-CZ")))}</div>`;
}
let stKeys = null, stPkStatus = "";
const SESSION_DAYS = 7;
function loadSettingsData() {
  fetch("/api/passkey").then(r => r.ok ? r.json() : null).then(d => { if (d) { stKeys = d.keys; renderSettings(); } }).catch(() => {});
  fetch("/api/about").then(r => r.ok ? r.json() : null).then(d => { if (d) { stAbout = d; renderSettings(); } }).catch(() => {});
  Promise.all(["web-login-passkey", "web-login-passkey-failed", "web-logout"].map(a => fetch("/api/history?" + new URLSearchParams({action: a, limit: "5"})).then(r => r.ok ? r.json() : {events: []})))
    .then(rs => { stLogins = rs.flatMap(r => r.events).sort((x, y) => y.at - x.at).slice(0, 6); renderSettings(); }).catch(() => {});
}
function loadPasskeys() { loadSettingsData(); }
function bindSettings() {
  const pane = document.getElementById("stPane");
  const ta = document.getElementById("stReason");
  if (ta && stConfirm) ta.oninput = () => { stConfirm.reason = ta.value; };
  pane.querySelectorAll("[data-st-msg]").forEach(b => b.onclick = () => { showView("room", {focus: false}); setKind("chat"); toEl.value = b.dataset.stMsg; syncHint(); textEl.focus(); });
  pane.querySelectorAll("[data-st-mode]").forEach(c => {
    const open = () => { if (c.getAttribute("aria-checked") === "true" || c.getAttribute("aria-disabled") === "true") return; stConfirm = {kind: "mode", mode: c.dataset.stMode}; renderSettings(); document.getElementById("stReason")?.focus(); };
    c.onclick = e => { if (!e.target.closest(".st-confirm")) open(); };
    c.onkeydown = e => { if ((e.key === "Enter" || e.key === " ") && e.target === c) { e.preventDefault(); open(); } };
  });
  pane.querySelectorAll("[data-st-cancel]").forEach(b => b.onclick = e => { e.stopPropagation(); stConfirm = null; renderSettings(); });
  const doMode = pane.querySelector("[data-st-do-mode]");
  if (doMode) doMode.onclick = e => { e.stopPropagation(); doMode.disabled = true;
    fetch("/api/mode", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode: doMode.dataset.stDoMode, reason: document.getElementById("stReason").value})})
      .then(r => r.ok ? r.json().then(m => { stConfirm = null; document.activeElement.blur(); renderMode(m); }) : r.text().then(t => { doMode.disabled = false; alert(t); }))
      .catch(() => { doMode.disabled = false; alert("Spojení se nezdařilo. Zkontroluj režim před opakováním."); }); };
  const stop = pane.querySelector("[data-st-stop]");
  if (stop) stop.onclick = () => { stConfirm = {kind: "stop", action: lastPaused ? "resume" : "pause"}; renderSettings(); document.getElementById("stReason")?.focus(); };
  const doStop = pane.querySelector("[data-st-do-stop]");
  if (doStop) doStop.onclick = () => { doStop.disabled = true; const reason = document.getElementById("stReason").value, action = stConfirm.action;
    stConfirm = null; document.activeElement.blur(); pauseCall(action, reason); setTimeout(renderSettings, 400); };
  pane.querySelectorAll("[data-pk-remove]").forEach(b => b.onclick = () => { if (confirm("Odebrat tento klíč Windows Hello?")) post("/api/passkey/remove", {id: b.dataset.pkRemove}).then(loadSettingsData); });
  const add = document.getElementById("pkAdd");
  if (add) add.onclick = addPasskey;
  const out = document.getElementById("stLogout");
  if (out) out.onclick = () => { if (!confirm("Odhlásit se z webu v tomto prohlížeči?")) return;
    fetch("/api/logout", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}).finally(() => { localStorage.removeItem(KEY_STORE); location.reload(); }); };
}
function selectSettingsTab(tab, focusTitle) {
  stTab = tab; stConfirm = null; localStorage.setItem("agentLeaseSettingsTab", stTab); renderSettings();
  if (focusTitle) document.getElementById("stPaneTitle")?.focus({preventScroll: true});
}
document.querySelectorAll("[data-st]").forEach(b => {
  b.onclick = () => selectSettingsTab(b.dataset.st, true);
  b.onkeydown = e => { const tabs = [...document.querySelectorAll("[data-st]")], i = tabs.indexOf(b);
    const go = j => { e.preventDefault(); const t = tabs[(j + tabs.length) % tabs.length]; selectSettingsTab(t.dataset.st, false); t.focus(); };   // fokus zůstává na záložce (review #61)
    if (e.key === "ArrowDown" || e.key === "ArrowRight") go(i + 1);
    if (e.key === "ArrowUp" || e.key === "ArrowLeft") go(i - 1); };
});
// Stránky se obnovují i bez nové zprávy: stáří dat (Nastavení) a průběh výzkumu/paměti (review #54).
setInterval(() => { if (!document.hidden) renderPages(); }, 5000);
// Server pošle „room“ hned po každém zápisu do DB; při změně verze se obnoví i výzkum, paměť a provoz.
let lastDataVersion = null, versionReloadAt = 0, refreshPending = false, refreshTimer = null;
function refreshCurrentView() {
  refreshPending = false; versionReloadAt = Date.now();
  if (currentView === "research") loadResearch(); else if (currentView === "memory") loadKnowledge();
  else if (currentView === "ops") loadOps("live"); else if (currentView === "overview") loadDashData();
}
function scheduleRefresh() {
  // Nejvýš jednou za 1,5 s, ale poslední změna se nikdy nezahodí (dobíhající obnova, review #60).
  if (!refreshPending || document.hidden || refreshTimer) return;
  refreshTimer = setTimeout(() => { refreshTimer = null; if (document.hidden) return; refreshCurrentView(); },
    Math.max(0, 1500 - (Date.now() - versionReloadAt)));
}
function onDataVersion(v) {
  if (v === undefined || v === lastDataVersion) return;
  const first = lastDataVersion === null;
  lastDataVersion = v;
  if (first) return;
  refreshPending = true;
  scheduleRefresh();
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) scheduleRefresh(); });
setInterval(() => { if (document.hidden) return; if (currentView === "research") loadResearch(); else if (currentView === "memory") loadKnowledge(); }, 30000);
