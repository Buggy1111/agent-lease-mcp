// ── Windows Hello (WebAuthn): base64url ↔ ArrayBuffer ──
const b64uToBuf = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), c => c.charCodeAt(0)).buffer;
const bufToB64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/[+]/g, "-").replace(/[/]/g, "_").replace(/=+$/, "");
const helloSupported = () => !!window.PublicKeyCredential && location.hostname === "localhost";
async function helloLogin() {
  const btn = document.getElementById("loginHello"), st = document.getElementById("loginStatus");
  btn.disabled = true; st.className = "login-status"; st.textContent = "Potvrď přihlášení PINem ve Windows…";
  try {
    const opt = await rawFetch("/session/passkey-options", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
    if (!opt.ok) throw new Error(opt.status === 429 ? "Příliš mnoho pokusů. Zkus to za 5 minut, nebo použij ikonu na ploše." : "Přihlášení teď nejde.");
    const o = await opt.json();
    if (!o.allowCredentials.length) throw new Error("Windows Hello zatím není nastavené. Přihlas se ikonou na ploše a v Nastavení → Přihlášení klikni na „Přidat Windows Hello“.");
    const cred = await navigator.credentials.get({publicKey: {challenge: b64uToBuf(o.challenge), rpId: o.rpId, userVerification: "required", timeout: o.timeout,
      allowCredentials: o.allowCredentials.map(c => ({type: "public-key", id: b64uToBuf(c.id)}))}});
    const r = cred.response;
    const res = await rawFetch("/session/passkey", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
      id: cred.id, clientDataJSON: bufToB64u(r.clientDataJSON), authenticatorData: bufToB64u(r.authenticatorData), signature: bufToB64u(r.signature)})});
    if (!res.ok) throw new Error(res.status === 429 ? "Příliš mnoho pokusů. Zkus to za 5 minut." : "Ověření se nepovedlo.");
    localStorage.setItem(KEY_STORE, res.headers.get("X-Agent-Lease-Key") || "");
    st.className = "login-status ok"; st.textContent = "Přihlášeno.";
    location.reload();
  } catch (e) {
    st.textContent = e && e.name === "NotAllowedError" ? "Přihlášení bylo zrušeno nebo vypršelo." : (e && e.message) || "Přihlášení se nepovedlo.";
    btn.disabled = false;
  }
}
document.getElementById("loginHello").onclick = helloLogin;
async function addPasskey() {
  const st = document.getElementById("pkStatus");
  if (!helloSupported()) { st.textContent = stPkStatus = "Windows Hello funguje jen na adrese http://localhost:8765 v prohlížeči s WebAuthn."; return; }
  try {
    st.textContent = stPkStatus = "Potvrď přidání PINem ve Windows…";
    const o = await (await fetch("/api/passkey/register-options", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"})).json();
    const cred = await navigator.credentials.create({publicKey: {...o, challenge: b64uToBuf(o.challenge), user: {...o.user, id: b64uToBuf(o.user.id)},
      excludeCredentials: o.excludeCredentials.map(c => ({type: "public-key", id: b64uToBuf(c.id)}))}});
    const ok = await post("/api/passkey/register", {id: cred.id, clientDataJSON: bufToB64u(cred.response.clientDataJSON),
      attestationObject: bufToB64u(cred.response.attestationObject), name: "Windows Hello · " + new Date().toLocaleDateString("cs-CZ")});
    st.textContent = stPkStatus = ok ? "Hotovo. Příště se přihlásíš PINem přímo na stránce." : "";
    loadPasskeys();
  } catch (e) { st.textContent = stPkStatus = e && e.name === "NotAllowedError" ? "Přidání bylo zrušeno." : "Přidání se nepovedlo."; }
}

function showLoginHelp() {
  // Bez přihlášení: přihlašovací obrazovka s Windows Hello; ikona na ploše zůstává jako záloha.
  const screen = document.getElementById("loginScreen");
  screen.hidden = false;
  const btn = document.getElementById("loginHello");
  if (!helloSupported()) { btn.hidden = true; document.getElementById("loginStatus").textContent = location.hostname === "localhost" ? "Tento prohlížeč neumí Windows Hello." : "Windows Hello funguje na adrese http://localhost:8765."; }
  else btn.focus();
  // Bez platného přihlášení by horní pruh navždy ukazoval „Načítám…“ (review #17).
  const help = "Nejsi přihlášený. Klikni na ikonu <b>Agent Lease</b> na ploše, nebo v terminálu spusť <b>agent-lease web-login</b>.";
  document.getElementById("pause").innerHTML = `<div class="pausebar"><div class="big">${help}</div></div>`;
  feed.innerHTML = `<div class="bubble"><div class="text">${help}</div></div>`;
}

establishSession()
  .then(() => fetch("/api/snapshot?since=0"))
  .then(r => { if (!r.ok) throw new Error("auth"); return r.json(); })
  .then(s => {
    if (s.me) me = s.me;
    renderRoom(s);
    feed.scrollTop = feed.scrollHeight;
    connect(s.messages.length ? s.messages[s.messages.length - 1].id : 0);
    loadDashData();
  })
  .catch(() => { updateStatus("retry"); showLoginHelp(); });

// Další kolo = úkol opravy pro autora (Michal 28. 11.: „ať to jde, když to zadám“); řekne, co se stalo a kde dál.
function grantCycle(id, reason) {
  return fetch("/api/review-grant", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({id, reason}) })
    .then(r => r.ok ? r.json().then(d => {
      alert(d.fix_task ? `Hotovo. Úkol opravy #${d.fix_task} je v Provozu → Úkoly na pozadí. Klikni u něj „Povolit zápis jednou“ a agent se pustí do práce; oprava se sama vrátí do review #${id}.`
        : `Kolo je povolené, ale opravu nejde spustit: repozitář tohoto review už neexistuje (přesunutý). Review #${id} zavři.`);
      return true; }) : r.text().then(t => { alert(t); return false; }))
    .catch(() => { alert("Spojení se nezdařilo. Zkontroluj stav v Kvalitě před opakováním."); return false; });
}
function post(url, body) {
  return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .then(r => { if (!r.ok) r.text().then(t => alert(t)); return r.ok; })
    .catch(() => { alert("Spojení se nezdařilo. Zkontroluj stav v místnosti před opakováním akce."); return false; });
}
function send() {
  const text = textEl.value;
  if (!text.trim()) return;
  if (!toEl.value) { alert("Vyber, komu to je."); return; }
  const continuation = kind === "task" && /^(pokračuj|pokracuj|continue)[.!?…]*$/i.test(text.trim());
  if (continuation) setKind("chat");
  const broadcast = toEl.value === "*";
  if (broadcast && kind === "task") { alert("Úkol musí mít jednoho adresáta."); return; }
  const btn = document.getElementById("sendBtn");
  btn.disabled = true;
  post("/api/send", { text, kind: broadcast ? "broadcast" : kind, to: broadcast ? "" : toEl.value })
    .then(ok => { if (ok) { textEl.value = ""; setKind("chat"); if (continuation) hintEl.textContent = '„Pokračuj“ bylo odesláno jako zpráva. Agent si ji přečte v místnosti; nový izolovaný úkol se nespustil.'; } })
    .finally(() => { btn.disabled = false; textEl.focus(); });
}
function control(action, id, to) { post("/api/" + action, { id, to }); }

document.querySelectorAll("#kindSeg button").forEach(b => b.onclick = () => setKind(b.dataset.kind));
toEl.addEventListener("change", syncHint);
showSystemEl.addEventListener("change", applyFilters);
document.getElementById("search").addEventListener("input", applyFilters);
document.getElementById("taskPicker").addEventListener("change", e => selectTask(e.target.value));
document.querySelectorAll("[data-filter]").forEach(b => b.onclick = () => {
  activeFilter = b.dataset.filter;
  if (activeFilter === "quarantine") loadQuarantine();
  document.querySelectorAll("[data-filter]").forEach(el => { el.classList.toggle("on", el === b); el.setAttribute("aria-pressed", el === b); });
  applyFilters();
});
document.getElementById("sendBtn").onclick = send;
textEl.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
fillRecipients();
// Read-only presentation of server-derived runs. Demo never enters the live data.
const QG_STATUS = {
  PASS:{label:"PASS",tone:"ok",icon:"✓",meaning:"Všechny povinné kontroly prošly."},
  REVIEW:{label:"REVIEW",tone:"warn",icon:"◇",meaning:"Vyžaduje kontrolu."},
  FAIL:{label:"FAIL",tone:"bad",icon:"✕",meaning:"Povinná kontrola selhala."},
  NA:{label:"N/A",tone:"muted",icon:"—",meaning:"Kontrola není použitelná nebo chybí metriky."},
  SETUP_REQUIRED:{label:"SETUP REQUIRED",tone:"work",icon:"⚙",meaning:"Projekt nemá nastavené povinné kontroly."},
  NOT_RUN:{label:"NOT RUN",tone:"muted",icon:"○",meaning:"Kontrola dosud neproběhla."},
};
const QG_CHECKS = [["tests","Testy"],["lint","Lint"],["typecheck","Type check"],["build","Build"],["coverage","Coverage"],["security","Security"],["crap","CRAP score"]];
const QG_SUMMARY = ["PASS","REVIEW","FAIL","NA","SETUP_REQUIRED"];
let qgDemo = false;
let qgRecords = null;
let qgRequests = [];
let qgSelected = null;
let currentView = "overview";
function qgBadge(status) {
  const s = QG_STATUS[status] || QG_STATUS.NOT_RUN;
  return `<span class="tag qg-badge ${s.tone}"><span aria-hidden="true">${s.icon}</span> ${s.label}</span>`;
}
function qgSummary(records) {
  return QG_SUMMARY.map(status=>{const s=QG_STATUS[status];return `<div class="qg-stat" data-qg-state="${status}" data-tone="${s.tone}"><span aria-hidden="true">${s.icon}</span><span class="qg-stat-name">${s.label}</span><strong>${qgDemo || qgRecords !== null ? records.filter(r=>r.overall_status===status).length : "—"}</strong></div>`;}).join("");
}
function qgLogs(record) {
  const logs = Array.isArray(record.logs) ? record.logs : [];
  const safe = logs.filter(log => /^[/]api[/]quality-log[?]run_id=[1-9][0-9]*&check=(tests|lint|typecheck|build|coverage)$/.test(log.url || ""));
  return safe.length ? `<ul>${safe.map(log => `<li><a href="${esc(log.url + "&k=" + encodeURIComponent(sessionKey()))}" target="_blank" rel="noopener noreferrer">${esc(log.check)} · procesní protokol</a></li>`).join("")}</ul>` : "";
}
function qgDate(value) { return value ? new Date(value).toLocaleString("cs-CZ") : "Není známá"; }
function qgTable(records,{compact=false}={}) {
  const headers = compact ? ["Repozitář",...QG_CHECKS.map(c=>c[1]),"Stav"] : ["Repozitář / větev","Commit","Agent","Kontrola",...QG_CHECKS.map(c=>c[1]),"Stav"];
  return `<div class="qg-scroll" tabindex="0" role="region" aria-label="Výsledky kontrol repozitářů; tabulku lze posouvat vodorovně"><table class="qg-table"><caption class="sr-only">${qgDemo ? "DEMO — ukázkové výsledky, ne skutečné kontroly" : records.length ? "Zaznamenané výsledky kontrol" : "Quality Gate dosud nemá výsledky"}</caption><thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>`
    + (records.length ? records.map((r,i)=>`<tr><th scope="row"><button type="button" class="qg-repo" data-qg-project="${i}">${esc(r.repository)}</button>${compact ? "" : `<span class="qg-branch">${esc(r.branch || "Větev není uvedená")}</span>`}</th>${compact ? "" : `<td class="path">${esc(r.commit_sha ? r.commit_sha.slice(0,10) : "Neuveden")}</td><td>${esc(r.agent || "Neuveden")}</td><td>${esc(qgDate(r.timestamp))}</td>`}${QG_CHECKS.map(([key])=>`<td>${qgBadge(r.checks?.[key]?.status || "NOT_RUN")}</td>`).join("")}<td>${qgBadge(r.overall_status)}</td></tr>`).join("") : `<tr><td colspan="${headers.length}" class="qg-empty">Dosud bez výsledků. Pro tyto repozitáře není zaznamenaný běh kontrol.</td></tr>`)
    + `</tbody></table></div>`;
}
