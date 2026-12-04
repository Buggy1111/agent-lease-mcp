# Nasazení MCP 2 a aktualizace politiky B7 – 4. 12. 2026

Michal přímo v této relaci schválil operátorské kroky předané Adou. Nox provedl nasazení
schváleného `main` na commitu `c9106cb295315c531f2b1819f328edd9b62420a9`.
Závislosti MCP byly schválené v review #94, navazující opravy v #95 a #96.

## Runtime a provedené kroky

Původní `current`: `~/.local/share/agent-lease/runtime-80a932c`.
Nový `current`: `~/.local/share/agent-lease/runtime-c9106cb`.

Předaný kandidát `runtime-3cfdde1` měl správné nové závislosti, ale ještě neobsahoval
opravu koordinátora z #96. Proto nebyl nasazen beze změny. Z aktuálního schváleného main
vznikl offline wheel `agent_lease_mcp-0.2.0-py3-none-any.whl`:

`f0701abd5e5a6b99ad8b8d953af93ad656e3785f04250af523ba052866214815` (SHA-256).

Obsah wheelu odpovídá zdrojům main, žádný zdrojový soubor nechybí a jeho závislosti odpovídají
existujícímu připravenému prostředí. Nový runtime vznikl odděleně z tohoto prostředí,
s vlastními cestami Pythonu/venv a novou instalací aktuálního wheelu bez sítě a bez změn závislostí.
`pip check`: PASS. Verze: FastMCP **4.2.6**, Python SDK `mcp` **2.3.0**.
Import nových `_review_matches` a `_b7_matches` potvrzen z nového runtime.

Přepnutí začalo v **03:35:49 UTC / 04:35:49 CET**. Existující `launch_gate` zabránil
novým startům; kontrola DB potvrdila nula rozpracovaných deliveries a nula queued/running B7.
Potom byly zastaveny obě bridge služby, wake, web a broker, atomicky přepnut `current`
a služby znovu spuštěny. Po ověření startu byla brána uvolněna. Trvalá pauza nebyla nastavena.

Ověřeno `active` a `/proc/PID/exe` z nového runtime pro všech pět služeb:

- `agent-lease-broker.service`
- `agent-lease-bridge@codex.service`
- `agent-lease-bridge@claude-code.service`
- `agent-lease-codex-wake.service`
- `agent-lease-web.service`

Web na `http://127.0.0.1:8765/`: HTTP 200. Samostatná jednotka `agent-lease-soak-24h`
nebyla restartována a po nasazení zůstala active/running.

## Politika B7

Změnily se pouze dvě schválené hodnoty v `~/.agent-lease/quality-runner.toml`:

- `crap_accepted_review`: **40 → 45**; jde o přijetí naměřeného výchozího dluhu, nikoli opravu funkcí.
- `policy_bases` pro hlavní repo: `80a932cb678de3ea3d127e0fc2a16d9fc4eb317d`
  → `c9106cb295315c531f2b1819f328edd9b62420a9`.

Soukromá záloha: `quality-runner.toml.bak-nox-20261204-c9106cb` vedle politiky.
SHA-256 původní politiky: `3fdb52b784925835c01bc7cf1b08b4233f60b151e491ccbf3d4bdb89229752e9`.
SHA-256 nové politiky: `89b09f33a930dd5ea08080faa5a32b0f78a6a138f87d14c70e77e54c02e6bf5a`.
`load_policy` s ověřením pinů: PASS; ostatní hodnoty beze změny.
Číselný limit CRAP stále nehlídá identitu funkcí ani každé zhoršení při stejném počtu varování.

## Komunikace a rozsah ověření

Před přepnutím i po něm proběhly čerstvé stdio relace proti novému serveru:

| Klient SDK | Výsledek |
|---|---|
| `mcp 1.30.0` | 22 nástrojů, `room` PASS, `inbox` PASS |
| `mcp 2.3.0` | 22 nástrojů, `room` PASS, `inbox` PASS |

Jde o skutečná volání přes SDK, nikoli o nové relace samotných aplikací Claude Code/Codex.
Již otevřený MCP proces může mít staré moduly v paměti; aplikace potřebují znovu připojit MCP.
Nebyl spouštěn placený modelový úkol.

Skutečná kontrola přes nový broker nad přesným main: **run 77, executed=true, celkově FAIL**.
Tests a coverage sdílely jeden skutečný běh (313,371 s), který skončil exit 1 bez timeoutu,
přerušení nebo překročení limitu výstupu. Lint a build PASS, typecheck NA,
CRAP NA (nepřevzatá metrika při selhání příkazu), security REVIEW (chybí B6 pro přesný merge commit).
Zvýšení přijatého dluhu neschovalo selhání testů a kontrola nebyla označena za úspěšnou.
Oddělená diagnostika stejného zdrojového commitu:

- Připnutý Python/site, lokální snapshot: 1314 PASS, 39 SKIP, 1 XFAIL v 521,39 s.
- Samostatná namespace a stejné command limity jako B7: 1276 PASS, 77 SKIP, 1 XFAIL v 243,27 s.
  Úklid cgroup a watchdogu potvrzen; testovací scope skončila inactive/dead.
- Cílené procesové scénáře prošly lokálně i v namespace (3 PASS).

Skutečné opakované ověření dokončené v **14:34:07 UTC / 15:34:07 CET**: **run 78,
executed=true, celkově REVIEW**. Tests, lint, build a coverage PASS; pokrytí **82,57 %
(8458/10243 řádků)**. Sdílený příkaz tests/coverage skončil exit 0 po 358,624 s, bez timeoutu,
přerušení či překročení limitu výstupu. CRAP naměřil 725 funkcí, maximum 889,097,
45 varování při přijatém limitu 45 a 17 N/A; veřejný stav je **NA**, poradní metrika
nevynucuje další review nad přijatý dluh. Nejde o stav PASS ani odstranění tohoto dluhu.
Security zůstává REVIEW, protože přesný merge commit nemá nezávislé B6 schválení;
policy_paths je prázdné a další schválení politiky se nevyžaduje. Typecheck NA.

Příčina prvního selhání zůstává nepotvrzená. Úspěšné opakování dokládá tento jednotlivý běh,
nikoli odstranění případné nestability. Původní run 77 FAIL zůstává zachovaný.

B7 používá oddělené připnuté testovací nástroje: pytest 9.1.1, coverage 7.17.2, Lizard 1.25.0,
FastMCP 3.4.10 a `mcp` 1.30.0. Tyto piny se při nasazení neměnily. Diagnostická sada tedy
nenahrazuje testy nových závislostí MCP 4/SDK 2 z review #94; při tomto nasazení byly nové
závislosti ověřené přes `pip check` a skutečné stdio relace, nikoli novým úplným testem aplikací.

## Doklady a návrat zpět

Místní doklady: `~/dev/work/nox-handoff-20261204/` – `readiness.json`, `deployment.json`,
`postdeploy-old-client.json`, `postdeploy-new-client.json` a `quality-check.json`.
SHA-256 uloženého výsledku `quality-check.json` (run 77):
`346f053daf1feaa48ba4caa4d0dcca3a763cdf211a138bf07b0fb866b7e2b687`.
Opakování `quality-recheck.json` (run 78):
`dad21ded3d6379a30c73e4461fae4601d81093f13ef84f34b551bd5a9b89b8b7`.
Diagnostický stdout `namespace-diagnostic/pytest-full.log`:
`14f5dc8b8d2390b41d81fb52565bf9b7b17f7390100e5dbbe1681556856bc516`.
Starý runtime zůstal zachovaný. Při návratu nejprve zastavit nové starty a ověřit, že neběží úkoly,
vrátit `current`, restartovat všech pět uvedených služeb a znovu připojit MCP klienty.
Případný návrat politiky použije uvedenou zálohu; samotný návrat symlinku politiku nemění.

Tento záznam neuzavírá 24h akceptaci. Výsledek běhu má být vyhodnocen až po jeho dojezdu
4. 12. po 17:10 CET, s cestou a hashem raw stdout. Eskalované review #92 zůstává
k uzavření Michalovi ve webu; Nox jeho lidskou bránu neobcházel.
