# Agent Lease MCP – roadmapa vylepšení

**Datum:** 29. 10. 2026 · Podklady: [audit 1–10](AGENT_LEASE_IMPROVEMENTS_TODO.md) (Nox #535),
[analýza konkurence](AGENT_LEASE_COMPETITOR_ANALYSIS.md). Navazuje na `docs/ROADMAP-P0-P3.md`
(doručení a diagnostika – hotovo), nenahrazuje ji.

**Pořadí priorit (Michal):** bezpečnost → stabilita → automatizace → inteligentní spolupráce.
**Nic z toho se neimplementuje bez Michalova schválení.** Každá fáze = samostatné commity s testy,
review druhým agentem, nasazení až po zelených testech.

> **Aktuální stav (6. 12. 2026):** nasazený runtime `c9106cb`, 70 Python souborů
> shodných s main. Celá roadmapa dokončená není. B uzavřel Michal 11. 11.,
> B7 a C mají pozdější aktivaci; staré podmínky níže jsou historie návrhu.
> GitHub main má protected=true a čtyři required checks pro neadministrátory.
> Koordinátor je implementovaný a periodický Python/TS crash/recovery prošel,
> ale v živé místnosti není `coordinator.toml`. Syntetický 24h chaos prošel na
> starším snapshotu; skutečná společná modelová akceptace a delší společný
> náhodný chaos koordinátoru+B7 zbývají. Nové lokální opravy webu a retence
> čekají na review a schválené nasazení. Plný Windows/logon start zůstává otevřený.
> D12/D13 a katalog mají omezené piloty, ne úplné A/B měření. Detailní aktuální
> fronta a [meze provozního ověření](test-results/2026-12-06-todo-status.md) jsou
> v kořenovém [TODO](../TODO.md); tímto záznamem se nezapínají žádné funkce.

---

## Fáze A – P0: „nikdy dvakrát, bezpečně hodiny bez dozoru“

| # | Změna | Řeší | Složitost | Riziko | Testy |
|---|---|---|---|---|---|
| A1 | **Execution owner**: jeden vlastník provedení s tokenem pro interaktivní i bridge cestu; `accept` jen příjem, ne oprávnění spustit | audit 2a, 2e | střední | změna sémantiky `accept` → kompatibilita budíků | závod 2 session + bridge + failover, 1 vítěz |
| A2 | **Deadline v `ack`/`extend_lease`**; neúspěšné prodloužení → zastavit proces, výsledek nepřijmout | 2b | nízká | — | prošlý token bez sweepu selže |
| A3 | **Žádné slepé opakování po limitu**: `started` + 429 → `needs_review` (do A6 checkpointu) | 2c | nízká | víc úkolů čeká na člověka | 429 po efektu → efekt se neopakuje |
| A4 | **Atomické dokončení**: stav + výsledek v jedné transakci s tokenem, idempotentní odeslání | 2d | střední | migrace schématu | kill mezi send/ack → konzistentní |
| A5 | **Životnost procesů**: process group, `finally`, zabití potomků, cancel zastaví běh | 1, 10 | střední | Linux/WSL specifika signálů | SIGKILL ve 4 fázích, žádný sirotek |
| A6 | **Checkpoint** vázaný na pokus: hotový krok, další krok, git HEAD + otisk, výsledky testů; obnova jen při shodě pracovní kopie | 3 | vyšší | rozsah dat v DB | restart po každém kroku, hotový krok se neopakuje |
| A7 | **Reconciliace v brokeru**: periodická expirace úkolů i při limitu adresáta | 1 | nízká | — | expirace bez `lease_next` |
| A8 | **Opravená SQLite** (≥ 3.50.7 / 3.51.3) pro služby i MCP server + integrity test | 1 | nízká | změna Pythonu služeb | `PRAGMA integrity_check` po crash testu |
| A9 | **Karanténa i pro bridge** (povinný screening před spuštěním) | 6 | nízká | false positive zdrží úkol | rizikový úkol nespustí runner ani bez Jev |
| A10 | **Globální pauza / nouzové zastavení** kontrolované v transakci převzetí | 10 | střední | — | pauza vs. start: po potvrzení nic nového |
| A11 | **Windows/WSL start** ověřený naostro (logon, `wsl --shutdown`) | 1 | nízká | jen ruční test u Michala | akceptační checklist |

**Upřesnění A1 a A6 (3. 11. 2026, rozhodnutí Michala):**
- **A1:** `accept` je jen příjem a stav úkolu nemění. Spustit smí jen držitel platného lease tokenu;
  start je samostatný přechod `leased → started` (`ack(STARTED)` v bridge, `next_task` interaktivně).
- **A6:** úplnou záruku „hotový krok se nikdy nezopakuje“ nelze u agenta dát, systém nevidí vnější
  účinky. Platí proto přísné pravidlo: přerušený rozběhnutý úkol vždy končí v `needs_review`; další pokus
  s checkpointem se spustí jen při shodě pracovní kopie (HEAD + otisk obsahu), jinak zůstane zadržen,
  dokud člověk ve webu jednorázově neschválí navázání. Agent dostane hotové kroky jako data a ověřuje je.

**Hotovo, když:** 8hodinový běh v izolované kopii s náhodnými pády (broker, bridge, limit) → žádný úkol
proveden 2×, žádný osiřelý proces, každý přerušený úkol buď obnoven z checkpointu, nebo `needs_review`.

## Fáze B – P1: spolehlivá spolupráce

| # | Změna | Odkud myšlenka | Testy |
|---|---|---|---|
| B1 | Rezervace `task_paths` v `lease_next` + úklid prošlých nájmů | audit 4 | souběžné překryvy → 1 vítěz |
| B2 | Směrování bez servisních identit, minimální popis schopností agentů | audit 4, Omux | `auto` nikdy na bridge/wake |
| B3 | **Review stavový automat** `working → awaiting_review → changes_requested → approved`, verdikt vázaný na commit | Multiagents, Orka | autor neschválí sám sebe; starý verdikt ≠ nový diff |
| B4 | **Max. 3 opravné cykly**, trvale, pak člověk | Orka (max 2) | 4. pokus se nespustí ani po restartu |
| B5 | **Progress-aware detekce zaseknutí**: výstup/milník resetuje nečinnost + absolutní strop | Orka | dlouhý ale aktivní úkol ≠ zaseknutý |
| B6 | Povinný bezpečnostní verdikt nad diffem + secret scan (před autonomními zápisy) | Orka security-review | podvržené tajemství zablokuje |
| B7 | **Centrální Quality Gate pro všechny podporované projekty**: automatická detekce repo/jazyka, testy, build, lint, coverage, CRAP pilot, bezpečnost a PASS/REVIEW/FAIL v dashboardu; plná specifikace v kořenovém [TODO](../TODO.md) | Michal, 6. 11. 2026 | Ada i Nox samostatně; Python + TS E2E PASS/FAIL/REVIEW; neznámé projekty SETUP REQUIRED; kritické změny vyžadují člověka |

Kandidát B7 na `main` (7. 11. 2026): [runner a kontrakt](PHASE_B7_2_RUNNER.md),
[validace](test-results/b7-2/validation.json), [aktivace a rollback](PHASE_B7_ACTIVATION_PLAN.md).
Michal výslovně schválil přenesení kandidáta na `main`; produkční aktivace tím
neprobíhá. **Fáze B zůstává otevřená** *(historické — 11. 11. ji uzavřel Michal)*. Po obnovení Adiny kapacity musí dokončení
schválit **Ada i Nox** podle pravidel nezávislého review a ověřených bran, včetně
schválené ostré akceptace/enforcement. Teprve po řádném uzavření B navazuje C.

### B7.0 – FAST-TRACK AUDIT před implementací B7 (bezpečné urychlení)

**Rozhodnutí vlastníka, 6. 11. 2026:** začlenit jako první podúkol B7, bez změny pořadí A → B → C → D. Po dokončení B6 provést nejprve **read-only průzkum a malý izolovaný pilot**, teprve potom implementaci vybraných komponent B7. Žádný automatický přechod do C, produkční nasazení ani změny oprávnění.

- [ ] Ada: inventura aktuálního CI, nástrojů, hooků, review, zabezpečení a checkpointů. Vypíše pro každý kandidát existující ekvivalent a riziko duplicity. **Volitelně reverzní inženýrství**: pokud je analýza opravdu potřebná a oprávněná, využít dostupné read-only nástroje včetně Ghidra MCP pro autorizované lokální binárky/protokoly; nejprve zkusit zdrojový kód, testy, dokumentaci a veřejná API. Nevydávat analýzu za právo převzít kód.
- [ ] B7: porovnat **Gitleaks** (detekce tajemství), **Semgrep** (pravidla SAST), stávající Ruff/pytest/coverage, TypeScript typecheck/build a dostupné nástroje pro cyklomatickou složitost + CRAP. Ověřit konkrétní verze, licence, možnosti offline provozu, čas běhu, false positives a reálný přínos. Nic neinstalovat do globálního prostředí bez schválení.
- [ ] C: pouze read-only srovnat Git worktree, stavové přechody a opravné smyčky s **Gas Town/Gas City**; nenahrazovat stávající broker, lease ani checkpoint systém.
- [ ] D: pouze read-only zmapovat **Crewship/Gas Town** z hlediska memory, cost budget, audit trail, research orchestration; nepřipojovat cizí orchestrátor vedle Agent Lease.
- [ ] Nox: nezávisle ověřit technická tvrzení na konkrétních souborech/commitech, licence a sublicenční povinnosti, dodavatelská rizika, náklady, testy a kompatibilitu. Nezaměňovat screenshot/marketing za implementaci; u reverse engineeringu ověřit původ artefaktu, rozsah oprávnění a že výstupy neobsahují převzaté chráněné části.
- [ ] Rozhodovací tabulka: **POUŽÍT / INSPIROVAT SE / VYNECHAT** s odkazy, baseline vs pilot (čas, tokeny, testy, rizika), odhadem práce a rollbackem; jakmile přínos není prokazatelný, ponechat existující architekturu.
- [ ] Výsledek uložit do `docs/research/` s datem, odkazy, hashi analyzovaných artefaktů (pokud relevantní), licenčními podmínkami a rozhodnutím POUŽÍT / INSPIROVAT SE / VYNECHAT; následný implementační úkol B7 má používat jen schválené nástroje. Pilot nesmí porušit fázi B6 nebo human approval. Dodržet [OPEN_SOURCE_COMPLIANCE.md](OPEN_SOURCE_COMPLIANCE.md).

### B6 → B7: návaznost při noční práci bez dozoru (6. 11. 2026)

**Po dokončení a nezávislém ověření B6 automaticky pokračovat úkolem B7 v rámci již existujícího oprávněného pracovního běhu a platných scope/lease.** Neznamená to nový souhlas k rozšíření oprávnění, obejití pause/stop, novému běhu workeru ani spuštění externích služeb. Pokud existující automatika na další úkol navázat neumí, uložit checkpoint, přehled dokončeného a připravený následný úkol; netvrdit, že dokument sám agenty probouzí.

**Rozdělení:** Ada nejprve přečte existující Quality Gate zadání z kořenového TODO, zkontroluje CI/hooky a připraví minimální implementační návrh a kód v izolovaném rozsahu. Nox nezávisle ověřuje testy, rizika, kompatibilitu a neobcházení pravidel. Pokud je jeden agent v limitu, deterministické kontroly a bezpečné pokračování v již schválené práci mohou běžet, ale neprovedené nezávislé review se nesmí vykazovat jako PASS.

**Noční hranice:** povolené jsou pouze změny v již schváleném rozsahu, lokální testy, bezpečné commity na pracovních větvích, dokumentace a reporty. Bez lidského schválení se **nesmí**: merge do chráněné větve, produkční deploy, změnit globální hooks/politiky či oprávnění, přidat externí placenou službu, zapnout autonomní zápisový režim, obejít security check nebo zvýšit limity/opravné cykly. Nejasnosti, kritické chyby a vyžadovaná schválení → `needs_review` a pokračovat pouze na jiných bezpečných úkolech.

**Po B7:** zaznamenat výsledky, testy, logy a otevřená rizika; **nepřecházet do C bez ověřených bran a výslovného rozhodnutí Michala**. Neprohlašovat B7 za hotový jen podle implementace, dokud neproběhnou E2E scénáře z TODO.

## Fáze C – P1/P2: automatizace (až po A + B)

| # | Změna | Testy |
|---|---|---|
| C1 | Typ úkolu „oprava“ v **izolovaném git worktree** se zápisovým režimem bridge (se schválením) | hlavní kopie beze změny |
| C2 | Smyčka: najdi chybu → regresní test → oprava → testy → review (B3) → max 3 (B4) → člověk | neopravitelné → eskalace po 3 |
| C3 | Sledování spotřeby tokenů (kde ji CLI hlásí) a rozpočtové stropy | strop zastaví další pokus |

## Fáze D – P2: inteligence

| # | Změna | Testy |
|---|---|---|
| D1 | Sdílená paměť „příznak → příčina → ověřené řešení“ (SQLite FTS, nebo napojení claude-mem) | hledání dřívějšího řešení; neověřené ≠ fakt |
| D2 | Modulární režimy Základní / Inteligentní / Autonomní + webový panel | viz [modulární systém](AGENT_LEASE_MODULAR_SYSTEM.md) |
| D3 | **Výzkumný tým subagentů**: paralelní rešerše dostupnými agenty, rozdělení témat, deduplikace výsledků a syntéza | jeden souhrn s odkazy a jasně oddělenými fakty od návrhů |
| D4 | **Průzkum konkurence a známých problémů** před většími změnami (přiměřený počet relevantních zdrojů; u velkých úloh například 20) | doložené časté chyby a doporučení, jak je neopakovat |
| D5 | **Ověřování a archivace výzkumu** v `docs/research/` se zdroji, datem, mírou jistoty a vazbou na D1 | každý závěr dohledatelný; neověřené poznatky nejsou automaticky považované za fakta |
| D6 | **Porovnání algoritmů, architektury a technologií** ještě před programováním; varianty s riziky, náklady a měřitelnými kritérii | doložené rozhodnutí bez automatického zásahu do kódu |

| D7 | **Rozpočet výzkumu**: limity tokenů, počtu subagentů, času a souběhu; malá zadání bez zbytečného výzkumu | limity vynucené a bezpečné zastavení při vyčerpání |

## Inspirace z rozboru Davida Strejce (5. 11. 2026) – návrhy pro fázi D

**Status (19. 11. 2026):** D8–D11 implementovány a nasazeny (`fcef18d`, review #31), D12 inventura a jedna věta v instrukcích Ady, RE akceptační test hotov (`docs/PHASE_D8_D12_DESIGN_PROPOSAL.md`). Původně: pouze inspirace a backlog. Navazuje na D1–D7; neopakovat již plánované sdílené znalosti (D1), výzkumné agenty (D3), ověřování zdrojů (D5) ani rozpočtové limity (C3/D7). Pořadí **A → B → C → D** zůstává beze změny.

| # | Návrh | Vztah ke stávajícím úkolům | Ověření / akceptační kritéria |
|---|---|---|---|
| D8 | **Agent sleep / řízený self-audit harnessu**: po úkolu nebo v plánovaném intervalu zkontrolovat stav memory, MCP, skills, hooks, dostupnosti nástrojů, chyb a zbytečných volání; vytvořit návrhy optimalizací | Rozšíření D1, D2 a C3; nejde o skutečný „spánek“ modelu | V izolovaném testu odhalí záměrně rozbité nastavení, doloží příčinu a vytvoří audit report; bez schválení nemění hooks, oprávnění, systémové instrukce, produkční služby ani bezpečnostní pravidla |
| D9 | **Memory recall benchmark**: měřit přesnost vyhledání projektových informací (ověřené řešení, původní zdroj, platnost a identita projektu), ne jen množství uloženého textu | Rozšíření D1 a D5 | Sada kontrolních dotazů s očekávanými odpověďmi; precision/recall, chybné vybavení a zastaralé informace; neověřená paměť se nepovyšuje na instrukci ani fakt; porovnání před/po |
| D10 | **Adaptivní effort / kontext a měření efektivity**: pro různé typy práce porovnat dostupné modely a úrovně úsilí; volbu zdůvodnit podle složitosti, rizika a rozpočtu | Rozšíření C3, D2 a D7 | Na stejných úlohách porovnat úspěšnost testů, opravy, dobu, tokeny a cenu *za správně dokončený úkol*; žádná univerzální hodnota 450k ani automatické tvrzení, že Medium vždy stačí; respektovat aktuální možnosti poskytovatele |
| D11 | **Codebase health / graf závislostí a AI-slop audit**: odhalovat duplicitní implementace, mrtvý kód, nekonzistentní názvy a rizikové vazby mezi moduly; prozkoumat GitNexus či obdobný nástroj jen jako volitelný pilot | Doplňuje B3/B6 a C2; neinstalovat další systém naslepo | Pilot v izolované kopii nad známými nálezy, vyhodnocení false positives a nákladů; pouze návrhy a diffy, žádné hromadné mazání bez testů, nezávislého review a lidského souhlasu s rizikovými zásahy |
| D12 | **Karpathy-inspired coding discipline pro Adu (Claude Code) a Noxe (Codex)**: čtyři zásady Think Before Coding, Simplicity First, Surgical Changes a Goal-Driven Execution aplikovat konzistentně, bez ztráty současných instrukcí | Rozšíření D2 a kontrol B3/B6; nejprve porovnat existující `CLAUDE.md`, `AGENTS.md`, skills a hooks, neduplikovat pravidla | Pilot s baseline na shodných úlohách; sledovat nesouvisející změny, počet oprav, úspěšnost testů, čas a tokeny; dokumentovat konflikty a výsledky review druhým agentem |

### D12 – Podrobné zadání: Karpathy-inspired pravidla pro Adu a Noxe

**Zdroj inspirace:** komunitní repozitář [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills), inspirovaný postřehy Andreje Karpathyho. **Není to oficiální Karpathyho plugin** a jeho popularita není důkazem účinnosti. Není třeba automaticky instalovat balíček; podstatné je otestovat konkrétní pracovní zásady.

**Pravidla chování (pro oba agenty):**

1. **Think Before Coding / Nejdřív porozumět:** přečíst relevantní kód, zjistit existující řešení a souvislosti, nepředstírat jistotu; u podstatné nejasnosti formulovat předpoklady, rizika a potřebné ověření. Respektovat již schválený rozsah úkolu; u běžných, jasných změn nezdržovat zbytečnými otázkami.
2. **Simplicity First / Nejjednodušší dostačující řešení:** bez důvodu nepřidávat nové vrstvy, konfigurace, abstrakce, závislosti či duplikované pomocné funkce. Jednoduchost nesmí obejít bezpečnost, robustnost, testovatelnost ani stávající architektonické smlouvy.
3. **Surgical Changes / Jen relevantní změny:** před zásahem identifikovat dotčené soubory a funkce; neupravovat nesouvisející části a nedělat plošný refaktoring jen „při příležitosti“. Když je širší změna skutečně nutná, zdůvodnit ji a řešit podle existujících pravidel schvalování a rezervací Agent Lease.
4. **Goal-Driven Execution / Doložený výsledek:** před úpravou určit pozorovatelná kritéria dokončení; po úpravě spustit přiměřené testy, lint a relevantní regresní scénáře, uvést přesně co prošlo, co nešlo ověřit a proč. Nepopisovat neotestovanou opravu jako potvrzeně funkční. U mobilních/GUI chyb nenahrazovat skutečné testy zařízení jen zeleným unit testem.

**Postup pro Adu a Noxe, až bude fáze D schválena:**

1. **Read-only inventura:** prohlédnout projektové i uživatelské instrukce `CLAUDE.md` a `AGENTS.md` (včetně relevantních nadřazených souborů), aktivní skills, hooky a pravidla Agent Lease. Sepsat co už existuje, co se překrývá, co je v konfliktu a co opravdu chybí. Nezveřejňovat soukromé instrukce nebo tajemství v commitech.
2. **Jednotný minimální návrh:** připravit krátké, modelově neutrální zásady; navrhnout jejich minimální adaptaci pro Adu a Noxe, bez vytváření další konkurenční autority. Explicitně zachovat lease/claim/edit-gate, lidská schválení, sandbox, karanténu, emergency stop, checkpointy a nezávislý review.
3. **Pilot v izolované pracovní kopii:** zvolit několik reprezentativních oprav (malá, střední, rizikovější) se stejnými vstupy a kritérii. Porovnat baseline bez změn instrukcí s variantou s pravidly, při stejných dostupných limitech a nástrojích.
4. **Vyhodnocení:** měřit úspěšnost testů, nesouvisející změněné řádky/soubory, duplicity, počet opravných kol, dodržení bezpečnostních bran, čas a spotřebu tokenů, pokud ji poskytovatel zpřístupní. Nox kontroluje návrh Ady a naopak; autor neschvaluje sám sebe.
5. **Rozhodnutí:** připravit diff, důkazy, rizika a rollback; teprve po výslovném souhlasu Michala aplikovat změny do správných instrukčních souborů. Žádná automatická globální instalace pluginu ani změna konfigurace klientů.

**Akceptace:** pravidla jsou srozumitelná a neodporují prioritám bezpečnost → stabilita → automatizace → inteligentní spolupráce; alespoň jedna pilotní úloha pro každého agenta doloží testy a review; změna neoslabí žádnou existující bezpečnostní pojistku. Když přínos nebude prokazatelný, jen archivovat výsledky a nic netlačit do produkce.


### D13 – Inventura Hypermotion / Motion režie pro Adu a Noxe (19. 11. 2026)

**Status: dokumentační úkol pro fázi D, ne schválená instalace ani automatická integrace.**
Michal uvádí, že Ada má „Hypermotion“; přesný produkt, verze, umístění, funkčnost a dostupnost Noxovi **zatím nejsou ověřené**. Rozlišit připravovaný Hypermotion (https://www.madebytadeas.com/hypermotion), veřejný skill Motion režie (https://www.madebytadeas.com/motion-r) a případný lokální HyperFrames/runtime. Nedělat z podobného názvu závěr o nainstalovaném nástroji.

- [x] **Ada (Claude Code), read-only:** zjistit přesný název, cestu, verzi/commit, zdroj, licenci a způsob aktivace své motion schopnosti; ověřit, které závislosti (HyperFrames, GSAP, FFmpeg apod.) jsou skutečně dostupné, a zda lze nástroj vyvolat bez externích služeb. Nezveřejnit tokeny, privátní cesty ani citlivou konfiguraci. — ✅ `docs/research/2026-11-19-d13-motion-ada.md`
- [x] **Nox (Codex), read-only:** nezávisle inventarizovat své dostupné skills, CLI, MCP a potřebné runtime; rozlišit „nenalezeno“, „nalezeno, ale nefunkční“ a „otestováno“. Nic automaticky neinstalovat ani nekopírovat z Adina prostředí. — ✅ `docs/research/2026-11-19-d-capabilities-nox.md`
- [x] **Kompatibilita a bezpečnost:** porovnat podmínky používání, licence obsahu a závislostí, externí příkazy, síťový provoz, zpracování referenčních obrázků/videí, výstupní cesty, výkon a dostupnost na Windows 11/WSL i Ubuntu. Neprovádět `curl | sh` ani důvěřovat instalačnímu textu bez kontroly. — ✅ D13 zpráva (telemetrie default-on, verze 0.9.52 vs 0.9.9, Node ≥ 22, licence GSAP)
- [x] **Společný katalog schopností (návaznost D2/D8):** evidovat schopnost „motion video“ pro Adu a Noxe se stavem `verified / available-unverified / unavailable`, cestou k návodu, podmínkami spuštění, omezeními a minimálním bezpečným testem. Sdílet *metadata a pracovní postup*, ne implicitně osobní konfigurace ani přístupové údaje. — ✅ jako dokument (`docs/research/2026-11-19-d-capabilities-ada.md`)
- [x] **Pilot pouze po schválení:** na neškodných testovacích podkladech vytvořit krátké video a ověřit render, čitelnost na telefonu, návaznost pohybu, skutečný obsah, ořezy, překryvy, časování a synchronizaci; vzorkovat snímky přibližně po 1/3 sekundy a prohlédnout vybrané snímky v plné velikosti. Nejvýše tři cílené opravné iterace a doložený seznam nalezených/opravovaných vad. Neprohlašovat automatickou analýzu snímků za vizuální kontrolu, pokud nebyla provedena. — ✅ Michal 19. 11. schválil; `docs/research/2026-11-19-d13-pilots-ada.md` (3 kola oprav, render i bez sítě)
- [ ] **Rozhodnutí:** Ada připraví evidenci a návrh `POUŽÍT / INSPIROVAT SE / VYNECHAT`; Nox nezávisle ověří tvrzení a náklady. Michal rozhodne, zda Nox něco potřebuje a zda se má schopnost integrovat do Agent Lease.

**Podklady:** uživatelsky dodaný archiv `motion-rezie.zip` (`SKILL.md`, `README.md`, `prompty/prompts-en.md`, `prompty/prompty-cs.md`) a sedm iterativních zadání k videu Makoedit. Archiv není součástí repozitáře a neznamená instalaci. Klíčový přenositelný princip: agent zkontroluje *vlastní skutečný výstup*, sepíše vady, opraví je a znovu ověří. Uplatnit jako doplněk existujícího Quality Gate, nikoli jeho náhradu.

**Akceptace D13:** doložená inventura obou agentů, jasně vyznačený neověřený stav, bezpečnostní/ licenční srovnání, návrh minimálního pilotu a nezávislé review. Žádná změna hooks, globálních skills, konfigurace, produkčních služeb či oprávnění bez výslovného souhlasu. Úkol nezmění pořadí ani dokončenost fází A → B → C → D.

**Bezpečnostní podmínky:** Self-audit není self-approval. Agent smí sbírat důkazy a navrhovat změny, ale nesmí si sám rozšiřovat oprávnění, měnit bezpečnostní brány, mazat auditní historii či automaticky označit fázi jako schválenou. Zachovat existující lease/owner, karanténu, emergency stop, worktree izolaci, testy, rollback a lidské schvalování. Měřit přínos proti baseline a vyřadit funkce, které zvyšují náklady nebo složitost bez doloženého užitku.

**Poznámka k podkladu:** Jde o inspiraci z uživatelsky dodaného přepisu, nikoli o nezávisle ověřené výsledky Davida Strejce. Údaje typu „450 000 tokenů je nejlepší nastavení“, „bez subagentů je to vždy rychlejší“ nebo „10× více práce“ nepovažovat za obecná fakta.

**Rozšíření D3–D6 – reverzní inženýrství (plánované, bez nové fáze):** Pokud úkol vyžaduje porozumět existujícímu softwaru, firmwaru nebo protokolu bez zdrojových kódů, výzkumný tým může využít již dostupné nástroje agenta, např. Ada (Claude Code) → Ghidra přes MCP, pokud propojení projde ověřením dostupnosti a oprávnění. Ada provede nejprve pouze čtecí/statickou analýzu dodaných souborů a dokumentace, zaznamená použitou verzi a hashe artefaktů, funkce, rozhraní, důkazy, nejistoty a možnosti úprav. Nox nezávisle zkontroluje závěry, výstupy se archivují v `docs/research/` a ověřené poznatky navazují na D1. **Fail-closed:** bez oprávnění k analýze či dostupného nástroje se úloha eskaluje, neobcházejí se omezení. Zápis či flash firmwaru, zásah do fyzického zařízení a další rizikové změny vyžadují výslovné schválení uživatele, zálohu a plán obnovy; žádná automatická destruktivní akce. **Akceptační test:** na neškodném testovacím binárním souboru agent rozpozná dostupnost Ghidra MCP, provede čtecí analýzu, doloží závěry, druhý agent je zreviduje; bez schválení je zápis/flash zablokován. Toto rozšíření se řeší až ve fázi D po A → B → C.

---

## Open-source inspirace pro urychlení vývoje (průzkum 1. 11. 2026)

**Status:** návrhy k ověření, nikoliv schválené nové závislosti nebo implementace. Neměnit pořadí **A → B → C → D**. Použít jen po revizi licence, bezpečnosti, kompatibility, údržby a měřitelném pilotu v izolované kopii. Zatím neproběhl audit zdrojového kódu třetích stran ani benchmark přímo na Agent Lease.

| Fáze | Open-source projekt | Doporučený konkrétní pilot a kontrola | Rozhodnutí |
|---|---|---|---|
| A1–A7 | [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Stateful/property-based testy stavů úkolu, claim/lease/expiry, souběhu, failoveru a restartu; invarianta jediného oprávněného vlastníka a žádné duplicitní nevratné účinky; skutečné pády ověřit i integračně | **Priorita 1** — pilot |
| A / postupy vývoje | [Superpowers](https://github.com/obra/superpowers) | Na jedné malé opravě vyzkoušet TDD, systematický debugging, nezávislé review zadání a kvality; sledovat čas a regrese, neporušit existující instrukce Ady/Noxe | **Priorita 2** — volitelné pracovní postupy |
| A / test suite | [pytest-xdist](https://github.com/pytest-dev/pytest-xdist) | Izolovat SQLite soubory a temp adresáře, porovnat sériový/paralelní čas a flakiness | Jen při doloženém zrychlení |
| B3–B5, C2 | [Gas Town](https://github.com/gastownhall/gastown) | Porovnat dohled nad zaseknutými agenty, předávky, code review a merge frontu; sepsat gap analýzu vůči Agent Lease | **Priorita 3** — inspirace, nepřebírat celé jádro |
| B | [Beads](https://github.com/steveyegge/beads) | Porovnat model závislostí úkolů; posoudit duplicitu existující SQLite fronty | Zatím neinstalovat |
| A6, C | [LangGraph](https://github.com/langchain-ai/langgraph) | Studovat persistence/interrupt/resume a vedlejší účinky při obnově; checkpoint **nezajišťuje** přesně-jednou automaticky | Pouze inspirace |
| A–C | [Testcontainers Python](https://github.com/testcontainers/testcontainers-python) | Izolované testy externích služeb, jen pokud je projekt opravdu potřebuje; běžné SQLite scénáře zvládne temp DB | Volitelné dle potřeby |

**Rozhodovací brána pro každý pilot:** nejdříve baseline, izolovaná větev nebo kopie, reprodukovatelný test, srovnání času a spolehlivosti; teprve potom návrh závislosti, samostatné review druhým agentem a explicitní souhlas vlastníka. Žádné nekontrolované stahování a spouštění cizích skriptů. Fáze A zůstává prioritou, odklad B/C/D trvá.

## Doporučené pořadí

1. **A2, A3, A7, A8, A9** – malé, levné, výrazně sníží riziko (1–2 dny).
2. **A1, A4, A5** – jádro „přesně jednou“ (3–5 dní, každé se samostatným review Noxe).
3. **A10, A6, A11** – nouzové zastavení, checkpoint, ověření Windows.
4. 8hodinový chaos test (hotovo Fáze A).
5. B1–B6, pak C, pak D.

## Rizika celé roadmapy

- **Kompatibilita:** změny `accept`/`ack` se týkají budíků i bridge → nasazovat najednou, s testem
  `doctor --json` a živým úkolem Ada ↔ Nox.
- **Rozsah:** fáze C a D jsou velké; bez dokončené A by zvětšily, ne zmenšily, riziko dvojího spuštění.
- **Zápisový režim bridge** (C1) je bezpečnostní změna oprávnění → výslovné Michalovo schválení.
