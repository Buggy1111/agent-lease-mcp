// ── Katalog: živá inventura z nastavení Ady a Noxe (1. 12.), ověření připojení na požádání ──
let catalog = null, catAgent = "ada", catStatus = "all", catChecking = false;
const CAT_KIND = {mcp: "MCP servery", plugin: "Pluginy", skill: "Skills"};
const CAT_ST = {connected: ["funguje", "ok"], needs_auth: ["čeká na přihlášení", "warn"], failed: ["nefunguje", "bad"],
  not_configured: ["nenastaveno", "muted"], enabled: ["zapnuto", "on"], disabled: ["vypnuto", "muted"], unchecked: ["neověřeno", "muted"]};
function catItems(agent) {   // inventura + stav připojení (u Ady); MCP z pluginů a konektory claude.ai zná jen ověření
  if (!catalog) return [];
  const health = agent === "ada" ? catalog.health.ada : {};
  const checked = i => i.scope === "globálně" || i.scope === "~";   // `claude mcp list` běží v ~ (review #66)
  const items = catalog.agents[agent].map(i => ({...i, st: i.kind === "mcp" && agent === "ada" && catalog.health.at
    ? (checked(i) ? health[i.name] || "unchecked" : "unchecked") : i.enabled ? "enabled" : "disabled"}));
  if (agent === "ada") Object.entries(health).forEach(([name, st]) => { if (!items.some(i => i.kind === "mcp" && i.name === name))
    items.push({name, kind: "mcp", scope: name.startsWith("claude.ai") ? "konektor claude.ai" : name.startsWith("plugin:") ? "z pluginu" : "jinde", st}); });
  return items;
}
function loadCatalog() {
  if (catalog) renderCatalog();
  return fetch("/api/catalog").then(r => r.ok ? r.json() : Promise.reject(r)).then(d => { catalog = d; renderCatalog(); return d; })
    .catch(() => { document.getElementById("catBody").textContent = "Katalog se nepodařilo načíst."; });
}
function renderCatalog() {
  const ada = catItems("ada"), nox = catItems("nox"), n = (list, st) => list.filter(i => i.st === st).length;
  const at = catalog.health.at;
  metricsRow("catMetrics", [["Nástrojů u Ady", ada.length, "users", "orange"], ["Nástrojů u Noxe", nox.length, "users", "green"],
    ["Funguje", at ? n(ada, "connected") : "neověřeno", "check", "green", "Ověřené připojení MCP serverů Ady"],
    ["Čeká na přihlášení", at ? n(ada, "needs_auth") : "—", "shield", "cyan"], ["Nefunguje", at ? n(ada, "failed") : "—", "alert", "orange"],
    ["Ověřeno", at ? when(at) : "nikdy", "clock", "purple"]]);
  const agents = [["ada", "Ada · Claude Code", `${ada.length} nástrojů${at ? ` · ${n(ada, "connected")} funguje` : ""}`, "ada"],
    ["nox", "Nox · Codex", `${nox.length} nástrojů`, "nox"], ["both", "Porovnání Ada × Nox", "Co má jen jeden, co oba", ""]];
  setHTMLIfChanged(document.getElementById("catAgents"), agents.map(([id, t, sub, img]) => `<button type="button" class="pg-item${id === catAgent ? " on" : ""}" data-cat-agent="${id}">${img ? `<img class="act-portrait" src="/assets/${img}.webp" alt="">` : `<span class="pg-ic">${icon("layers")}</span>`}<span class="pg-item-body"><span class="pg-item-title">${t}</span><span class="pg-item-sub">${esc(sub)}</span></span></button>`).join("")
    + `<div class="cat-check"><button class="btn" type="button" id="catCheck"${catChecking ? " disabled" : ""}>${catChecking ? "Ověřuji… (asi minuta)" : "Ověřit připojení"}</button><p class="note">${at ? `Naposledy ${esc(when(at))}, trvalo ${esc(catalog.health.took)} s${catalog.health.error ? ", chyba " + esc(catalog.health.error) : ""}.` : "Připojení zatím nikdo neověřil."} Ověří MCP servery Ady (spustí je, ~1 min). Codex stav připojení nehlásí, u Noxe je vidět nastavení.</p></div>`);
  document.querySelectorAll("[data-cat-agent]").forEach(b => b.onclick = () => { catAgent = b.dataset.catAgent; catStatus = "all"; renderCatalog(); });
  document.getElementById("catCheck").onclick = catalogCheck;
  document.getElementById("catSource").textContent = "Živě z nastavení: ~/.claude.json, ~/.claude/settings.json a skills Ady, ~/.codex/config.toml Noxe. Jen názvy a stav, žádné klíče.";
  const q = document.getElementById("catQuery").value.trim().toLowerCase(), body = document.getElementById("catBody");
  if (catAgent === "both") {
    const key = i => i.kind + ":" + i.name.toLowerCase(), names = new Map();
    [["ada", ada], ["nox", nox]].forEach(([a, list]) => list.forEach(i => { const k = key(i); const r = names.get(k) || {name: i.name, kind: i.kind}; (r[a] = r[a] || []).push(i); names.set(k, r); }));
    const rows = [...names.values()], who = r => r.ada && r.nox ? "both" : r.ada ? "ada" : "nox";
    document.getElementById("catTitle").textContent = "Porovnání Ada × Nox";
    setHTMLIfChanged(document.getElementById("catChips"), chipsHTML([["all", `Vše (${rows.length})`], ["both", `Mají oba (${rows.filter(r => who(r) === "both").length})`], ["ada", `Jen Ada (${rows.filter(r => who(r) === "ada").length})`], ["nox", `Jen Nox (${rows.filter(r => who(r) === "nox").length})`]], catStatus, "data-cat-st"));
    const mark = list => { if (!list) return '<span class="cat-none">–</span>';   // víc rozsahů = všechny, ne jen poslední
      return list.map(i => `<span class="st-pill ${CAT_ST[i.st][1]}" title="${esc(i.scope || "")}">${CAT_ST[i.st][0]}${list.length > 1 ? " · " + esc(i.scope || "") : ""}</span>`).join(" "); };
    const list = rows.filter(r => (catStatus === "all" || who(r) === catStatus) && (!q || r.name.toLowerCase().includes(q)));
    setHTMLIfChanged(body, Object.keys(CAT_KIND).map(k => { const part = list.filter(r => r.kind === k).sort((a, b) => a.name.localeCompare(b.name));
      return part.length ? `<section class="cat-section"><h3>${CAT_KIND[k]} <span class="h-count">(${part.length})</span></h3><table class="cat-table"><thead><tr><th scope="col">Název</th><th scope="col">Ada</th><th scope="col">Nox</th></tr></thead><tbody>${part.map(r => `<tr><td>${esc(r.name)}</td><td>${mark(r.ada)}</td><td>${mark(r.nox)}</td></tr>`).join("")}</tbody></table></section>` : ""; }).join("") || "<div class='empty'>Nic neodpovídá filtru.</div>");
  } else {
    const items = catAgent === "ada" ? ada : nox, sts = Object.keys(CAT_ST).filter(st => n(items, st));
    document.getElementById("catTitle").textContent = catAgent === "ada" ? "Nástroje Ady" : "Nástroje Noxe";
    setHTMLIfChanged(document.getElementById("catChips"), chipsHTML([["all", `Vše (${items.length})`], ...sts.map(st => [st, `${CAT_ST[st][0]} (${n(items, st)})`])], catStatus, "data-cat-st"));
    const list = items.filter(i => (catStatus === "all" || i.st === catStatus) && (!q || (i.name + " " + (i.scope || "")).toLowerCase().includes(q)));
    setHTMLIfChanged(body, Object.keys(CAT_KIND).map(k => { const part = list.filter(i => i.kind === k).sort((a, b) => a.name.localeCompare(b.name));
      return part.length ? `<section class="cat-section"><h3>${CAT_KIND[k]} <span class="h-count">(${part.length})</span></h3><table class="cat-table"><thead><tr><th scope="col">Název</th><th scope="col">Kde</th><th scope="col">Stav</th><th scope="col">Pozn.</th></tr></thead><tbody>${part.map(i => `<tr><td>${esc(i.name)}</td><td>${esc(i.scope || "")}</td><td><span class="st-pill ${CAT_ST[i.st][1]}">${CAT_ST[i.st][0]}</span></td><td>${esc([i.version, i.transport === "http" ? "vzdálený" : ""].filter(Boolean).join(" · "))}</td></tr>`).join("")}</tbody></table></section>` : ""; }).join("") || "<div class='empty'>Nic neodpovídá filtru.</div>");
  }
  document.querySelectorAll("[data-cat-st]").forEach(b => b.onclick = () => { catStatus = b.dataset.catSt; renderCatalog(); });
}
function catalogCheck() {
  const before = catalog && catalog.health.at;
  catChecking = true; renderCatalog();
  fetch("/api/catalog-check", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"})
    .then(r => r.ok ? null : r.text().then(t => Promise.reject(t)))
    .then(() => new Promise(done => { let left = 60; const t = setInterval(() => loadCatalog().then(d => {   // ~1 min, max 5 min
      if ((d && d.health.at !== before) || --left <= 0) { clearInterval(t); done(); } }), 5000); }))
    .catch(e => alert(String(e || "Ověření se nespustilo.")))
    .finally(() => { catChecking = false; renderCatalog(); });
}
document.getElementById("catQuery").addEventListener("input", () => { if (catalog) renderCatalog(); });

function showView(view,{focus=true}={}) {
  if(view==="ops")loadOps();
  if(view==="catalog")loadCatalog();
  if(view==="settings"){loadMode();loadSettingsData();}
  if(view==="research")loadResearch();
  if(view==="memory")loadKnowledge();
  if(view==="overview")loadDashData();
  if(drawer.open){drawer.close();restorePanels();}
  currentView=view;
  const panelView=view==="room"?"overview":view;   // Místnost agentů = stejná místnost přes celou plochu
  document.body.classList.toggle("room-focus",view==="room");
  document.querySelectorAll("[data-view-panel]").forEach(el=>{el.hidden=el.dataset.viewPanel!==panelView;});
  document.querySelectorAll(".primary-nav [data-view]").forEach(b=>{const on=b.dataset.view===view;b.classList.toggle("current",on);if(on)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
  if(view==="room"){if(focus)document.getElementById("text").focus({preventScroll:true});feed.scrollTop=feed.scrollHeight;}
  else if(focus)document.querySelector(`[data-view-panel="${panelView}"] .view-title`)?.focus({preventScroll:true});
  motion(document.querySelector(`[data-view-panel="${panelView}"]`),[{opacity:.5},{opacity:1}],180);
  renderPages();
}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
renderQualityGate();

