# Agent Lease MCP – TODO

**Aktuální přehled: 28. 12. 2026.** Podrobnosti původního zadání a historie zůstávají níže.
28. 12.: audit Noxe a oprava výpadku 14.–16. 12., review #139 schválené, **nenasazeno**, připraven `runtime-e481f94`
([záznam](docs/test-results/2026-12-28-audit-fixes.md)). V provozu je `runtime-1ad33a8`.
Zbývá: nasazení (Michal), poté v politice nastavit Politice vlastní limity CRAP/Bandit 0/0.
Žádost o review se posílá jako zpráva, a tu most nespouští; dokud Nox nemá otevřené okno, je potřeba poslat i úkol.
Reviews #97–#105 schválená (Ada), nasazená 8. 12. jako `runtime-f8489e5` ([záznam](docs/test-results/2026-12-08-deploy-f8489e5.md)).
9. 12.: automatický bezpečnostní sken Bandit v B7 (review #107, schválil Nox) nasazen jako `runtime-4c0e7e7` a zapnut
v politice s přijatým dluhem 68 ([záznam](docs/test-results/2026-12-09-deploy-4c0e7e7-sast.md), [návod](docs/QUALITY_GATE_SECURITY_SCAN.md)).

## Co teď skutečně zbývá

| Oblast | Co už máme | Další krok / kdo |
|---|---|---|
| Jádro, opravy, limity, review | Broker, nájmy, cgroup dohled, checkpointy, B3/B4/B6, C a rozpočty implementované a nasazené. Staré reviews #15/#16/#19 jsou uzavřené, oprava `056f5b9` je v main. | Neimplementovat znovu; další chyba až podle konkrétního důkazu. |
| B7 a GitHub | Automatická lokální brána pro Agent Lease, Python/TS, coverage, Python CRAP a od 9. 12. bezpečnostní sken Bandit (nad přijatým dluhem REVIEW). `main` má čtyři required checks pro neadministrátory. | Zůstává ostrá společná akceptace modelů a integrace dalších repozitářů. Nestabilní FAIL testů v B7 (běhy 83/85/86/88, 9. 12.; historické běhy uchovávají jen stav FAIL, ne název testu). Samostatná reprodukce na `8b07f98` v sandboxu s ostrými limity ukázala časový test skeneru tajemství (1 s wall clock při 0,75 CPU); opraveno na CPU čas, review #110, poté 4× PASS. Další časové testy (`test_store` vypršení nájmu, `test_bridge_checkpoint`) dostaly rezervu v review #113; B7 běh 92 (před opravou) FAIL tests/coverage; běhy 93 a 94 mají tests/coverage PASS, celkový stav REVIEW (čeká B6 review a lidské schválení změn politiky proti `c9106cb`). Že stejná příčina platí pro historické běhy včetně run 77, je pravděpodobné, neprokázané ([záznam](docs/test-results/2026-12-09-deploy-4c0e7e7-sast.md)). |
| Koordinátor a dlouhé testy | Syntetický 24h chaos PASS; periodický broker+B7 Python/TS: čtyři cykly, osm SIGKILL, PASS. | Reviews #97–101 schválená 8. 12.; raw DB/efekty 24h testu v /tmp již chybí, viz mez důkazů v záznamu. Skutečné modely a delší společný náhodný chaos stále nedoložené. V provozu chybí `coordinator.toml`; živé plány vyžadují zvláštní schválení. |
| Karanténa ve webu | Lokálně hotový filtr Zadržené, starší zprávy, čitelné vysvětlení a lidské uvolnění chatu pro adresáta. [Ověření](docs/test-results/2026-12-06-web-quarantine.md). Review #102, nasazeno 8. 12. | Hotovo; doladění UX webu příští týden (Michal). |
| „Pokračuj“ z webu | Lokálně opraveno: holé pokračuj se posílá jako zpráva, nikoli nový izolovaný úkol bez kontextu. [Ověření](docs/test-results/2026-12-06-web-continuation.md). Review #102, nasazeno 8. 12. | Hotovo. |
| Retence a databáze | Lokálně opravena příčina osiřelých priorit/cest; fix/research evidence se zachovává. Oprava 57 FK ověřena na soukromé kopii bez změny zpráv či doručenek. [Ověření](docs/test-results/2026-12-06-retention-integrity.md). | Kód nasazen 8. 12. Provozní osiřelé indexy (62) uklizeny 8. 12. se zálohou (Michalův souhlas); 9. 12. Nox ověřil 0 porušení FK. Archivace hotových workflow je odložená. |
| Kandidát nasazení | Offline wheel/sdist ze zdroje `f8489e5`, shoda 87 souborů, MCP/HTTP/broker smoke a návratová kompatibilita PASS. [Manifest a postup](docs/test-results/2026-12-06-deploy-preflight.md). | Hotovo: review #102/#103 schválena, 8. 12. nasazeno (Ada, Michalův souhlas). |
| Windows/WSL | Skutečný restart WSL PASS 6. 11.; lokálně opraven launcher pro všech pět služeb a native exit kódy, [návod a meze](deploy/windows/README.md). | Funkční testy skriptu nyní blokuje RemoteSigned pro WSL cestu; neobcházet. Review #104 schváleno. Instalace launcheru a plný Windows/logon test zbývají (Michal). |
| Budoucí rozšíření | D12/D13 a katalog mají omezené piloty. Ponytail/Graphify posudky hotové. | Plné A/B měření, další jazyky/projekty, CLI-Anything, nové skills a desktop jsou odložené; piloty či instalace vyžadují zvláštní schválení. Právní původ příspěvků potvrzuje vlastník. |

Provoz 9. 12.: `runtime-b9761ce` (ráno `runtime-4c0e7e7`, 8. 12. `runtime-f8489e5`, dříve `runtime-c9106cb`, všech 70 Python souborů shodných s main,
SQLite 3.53.1, integrity_check=ok). Neplatné FK nejsou vydávány za čistou databázi.
[Přesný stav a meze kontroly](docs/test-results/2026-12-06-todo-status.md).

## Podrobnosti původního zadání

✅ hotovo · 🟡 z větší části · ⬜ otevřené

- ✅ 1. **Společná místnost** — Ada, Nox i workery vidí ostatní, stav a aktivitu.
- ✅ 2. **Automatické předávání zpráv** — adresované zprávy a úkoly mezi agenty.
- ✅ 3. **Potvrzování úkolů** — viděl → beru → hotovo, opakování, zrušení.
- ✅ 4. **Automatické probuzení agentů** — naostro 20.–21. 10. obousměrně:
  Adu budí `asyncRewake` hook (Stop + SessionStart), Noxe služba
  `agent-lease-codex-wake` přes `codex queue` do pojmenované session. Po skončení
  limitu Noxe budík sám pošťouchne k rozdělané práci (jednou za epizodu).
- 🟡 5. **Automatické spuštění práce** — ✅ naostro: převezme, potvrdí, spustí
  `codex exec` read-only a vrátí čistou odpověď (opraveno: dřív celý přepis běhu).
  Zápisový režim a průběžné hlášení jsou implementované; viz aktualizace níže.
  — 2. 12.: zápisový režim běží jako úkol opravy se schválením ve webu (C1, ostře #2458);
  průběžné hlášení implementováno (#70), v mostech platí po jejich restartu.
- 🟡 6. **Hlídání limitů agentů** — týdenní limit Claude, typovaný stav Codexu,
  oddělení interaktivní session od workeru, žádné 15minutové retry bouře.
- ✅ 7. **Pokračování po obnovení limitů** — naostro 20. 10. (#300): během limitu
  úkol čekal, po zrušení proběhl přesně jednou (1 pokus, 1 výsledek). Test odhalil
  a opravil chybu: ohlášený limit worker ignoroval, když poskytovatel hlásil
  „available" (#296). Failover na jiného agenta zatím vypnutý (`AGENT_LEASE_FALLBACKS`).
- ✅ 8. **Bezpečné přidělování souborů** — vynucené hookem (Edit/Write/apply_patch,
  spouštěné skripty, zjevné zápisy z Bashe), atomický `edit_gate`.
- ✅ 9. **Automatické uvolňování zámků** — Stop/SessionEnd vrací nájmy, TTL pojistka.
- ✅ 10. **Obnova po pádu agenta** — stav úkolu se drží, `needs_review`, žádné dvojí provedení.
- ✅ 11. **Bridge pro skutečné AI agenty** — `codex exec` naostro (3 úkoly);
  `claude -p` naostro doběhl 28. 11. (#2142) po navýšení paměti WSL. Společný dlouhý
  modelový test je samostatný nedokončený bod 16; úterní limit není chybějící implementace bridge.
- ✅ 12. **Automatické testování výsledků** — plná sada pytest + ruff, CI na 3.11–3.13.
- ✅ 13. **Vzájemné kontroly Ada ↔ Nox** — 20.–21. 10. běžely bez Michala:
  Nox našel 6 nálezů (2 BLOCKER: dvojí provedení úkolu, souběh migrace), Ada 3
  (mj. obejití filtru citací); každý opraven, přetestován a potvrzen druhým.
  Pravidla autonomie Noxe: `~/.codex/AGENTS.md`.
- ✅ 14. **Bezpečnostní audit** — 13 nálezů opraveno/zdokumentováno a zveřejněno,
  branch protection, Dependabot, private vulnerability reporting, Jev guard.
- 🟡 15. **Windows 11 + WSL autostart** — broker a oba workery běží jako systemd
  služby ve WSL, `deploy/windows/start-bridge.ps1` existuje. Opraveno: první
  kontrola limitu po bootu se přeskakovala (CI). Zbývá: Michal restartuje PC →
  `agent-lease doctor`. [Restart WSL 6. 11. již prošel](docs/PHASE_A_A11_RESULT_2026-11-06.md);
  nedoložený zůstává plný Windows/logon start.
- 🟡 16. **Dlouhodobé ostré testování** (4. 12.: syntetický [24h chaos PROŠEL](docs/test-results/2026-12-04-chaos-24h.md), review #98 čeká; 6. 12.: [periodický koordinátor+B7 PROŠEL](docs/test-results/2026-12-06-coordinator-b7-periodic.md), review #101 čeká; skuteční modeloví klienti a dlouhý společný náhodný chaos zbývají) — oba agenti na bezpečném projektu,
  kolize, limity, restarty, chyby.
- 🟡 17. **Třetí agent – koordinátor** (3. 12.: kroky 1+2 a izolovaný pilot hotové, review #86–#89, [návrh](docs/COORDINATOR_MVP.md), [pilot](docs/COORDINATOR_PILOT_2026-12-03.md); 6. 12. periodický crash/recovery PASS; živá politika chybí, zapnutí plánů = Michal) — rozděluje práci, hlídá agenty, testy, limity.


## Priorita B — Quality Gate pro AI změny (plán)

- 🟡 **B7: Centrální Quality Gate (CRAP score + automatické kontroly)** — navázat na existující body 12 (pytest/ruff/CI), 13 (Ada ↔ Nox review) a 14 (security audit), nebudovat duplicitní systém. Nejde o blokátor dokončení MVP do 2. 12. 2026.
  - [x] Nejprve audit stávajícího CI, testů a hooků; vypsat, co už funguje a co skutečně chybí. — **2. 12.:** ✅ B7.0 audit 7. 11. ([zpráva](docs/research/2026-11-07-b7-0-fast-track-audit.md)).
  - [x] MVP: zobrazit výsledky testů, lint/format, type check (kde relevantní), build, coverage a bezpečnostních kontrol jako jeden report PASS / REVIEW / FAIL; při chybějící metrice zobrazit N/A, nikoli falešné PASS. — **2. 12.:** ✅ `agent-lease quality check` + stránka Kvalita; chybějící metrika = N/A ([runner](docs/PHASE_B7_2_RUNNER.md)).
  - [ ] Ověřit podporu CRAP metriky pro konkrétní jazyky a projekty. Výpočet postavit na cyklomatické složitosti a relevantním pokrytí testy; nevydávat ji za samostatnou bezpečnostní metriku. Nejprve report-only, hranice kalibrovat na reálných datech; vyšší skóre označit k review, ne automaticky blokovat. — **2. 12.:** ◐ Python CRAP jen jako signál k review (Lizard + coverage.py), TS N/A. 3. 12. [kalibrace na agent-lease](docs/research/2026-12-03-crap-calibration-ada.md): práh 30 označí 5,7 % funkcí; špičky jsou kód B7 s přeskočenými E2E a vstupní body podprocesů bez měření. To byl stav 3. 12.; 4. 12. je Python CRAP zapojený do sdíleného tests/coverage běhu s operátorem přijatou výchozí tolerancí 45 ([záznam](docs/MCP2_DEPLOY_RECORD_2026-12-04.md)). CRAP zůstává poradní metrikou; není samostatným bezpečnostním verdiktem.
  - [x] Kontrola změn testů, CI konfigurace a bezpečnostních pravidel: upozornit na mazání či oslabování testů a požadovat lidské potvrzení kritických výjimek. Oddělit práva agenta píšícího kód od schvalování gate. — **2. 12.:** ✅ Ochrana kritických změn testů/CI/pravidel proti `policy_bases`, výjimka jen s lidským schválením ([runner](docs/PHASE_B7_2_RUNNER.md)).
  - [ ] Teprve po pilotu vynucovat FAIL u rozbitého buildu/testů a potvrzených kritických nálezů; zabránit tomu, aby agent přepsal prahy kontrol jen kvůli průchodu. — **2. 12.:** ◐ Prahy a nástroje drží jen operátor (`quality-runner.toml`, 0600); 6. 12. GitHub potvrzuje protected main a čtyři required checks pro neadministrátory; jejich běh na konkrétním novém commitu je samostatný důkaz.
  - [ ] Nox: nezávislé review návrhu i výsledků Ady; minimalizovat tokeny tím, že deterministické testy běží lokálně/CI, nikoli přes LLM. — **2. 12.:** ◐ Fázi B 11. 11. uzavřel Michal svým rozhodnutím místo podmínky review obou agentů; schválení agentů tím nevzniklo ([záznam](docs/PHASE_B_OWNER_APPROVAL_2026-11-11.md)). Nezávislé review B7 tehdy probíhalo, jeho dokončení zde není doložené.
  - [ ] Navrhnout rozšiřitelný adaptér pro další repozitáře (Earth Pulse, LILI, Silikon Manager), ale jejich integraci odložit až po stabilním Agent Lease. — **2. 12.:** ◐ Adaptéry Python/TS a `.agent-lease/quality.toml` hotové; zapojení dalších repozitářů odloženo dle plánu ([aktivace](docs/PHASE_B7_ACTIVATION_PLAN.md)).
  - [x] Akceptace: reprodukovatelný report s odkazy na logy; známý chybný commit skončí FAIL/REVIEW, známý dobrý PASS; bez nekontrolovaného zásahu do produkce či automatického merge. — **2. 12.:** ✅ E2E 28 scénářů, reprodukovatelné důkazy ([validace](docs/test-results/b7-2/validation.json)).

### Kandidát B7 na `main` — 7. 11. 2026

Implementace a návod: [B7.2 runner](docs/PHASE_B7_2_RUNNER.md).
Izolovaný runner, CLI/fronta, stávající dashboard, ochrana kritických změn,
číselná coverage a Python CRAP jsou implementované. Michal výslovně schválil
přenesení kandidáta z pracovní větve Noxe na `main`.
Python/TS E2E pokrývají 30 odlišných scénářů (viz přesný průběh ve validaci);
30 kontrol prohlížeče a vlastní kompletní pytest/lint/build prošly; jde o
syntetické role obou klientů, nikoli nezávislé review tohoto kódu nebo ostrou
aktivaci klientů. Finální důkazy viz [validace](docs/test-results/b7-2/validation.json).

**Historicky zbývající podmínky B7 (7. 11.):** nezávislé review, schválená produkční/globální aktivace,
ostrá klientská akceptace a skutečné required checks/release enforcement.
**Rozhodnutí Michala, 7. 11. 2026:** publikace na `main` není uzavření fáze B.
Až se Adě obnoví kapacita, musí výsledky a dokončení fáze schválit **Ada i Nox**.
Dosavadní deterministická validace Noxova kódu nenahrazuje Adino nezávislé review.
Tuto historickou podmínku nahradilo níže uvedené rozhodnutí Michala z 11. 11.;
není to aktuální zákaz již nasazené fáze C.
**Aktualizace 11. 11.:** fázi B uzavřel Michal ([schválení](docs/PHASE_B_OWNER_APPROVAL_2026-11-11.md)),
nasazené jsou dosud implementované části C a D, celý plán A–D dokončený není. **20. 11.** zapnuty B7 (automaticky), C (autonomní režim) a D3–D7 výzkum nad kopií repozitáře — [záznam aktivace](docs/PHASE_BCD_ACTIVATION_RECORD_2026-11-20.md); D12/D13 jen omezené piloty; viz [ověření 19. 11.](docs/NOX_VERIFICATION_2026-11-19.md).

Plán a rollback: [aktivace](docs/PHASE_B7_ACTIVATION_PLAN.md). Produkční aktivace
vyžaduje vlastní výslovný souhlas; publikace na `main` ji neprovádí.

### B7.0 – FAST-TRACK AUDIT (první podúkol)

- [x] **Před implementací B7** podle [roadmapy](docs/AGENT_LEASE_IMPROVEMENTS_ROADMAP.md) inventarizovat existující kontroly a provést read-only průzkum Gitleaks, Semgrep, coverage/CRAP, Gas Town, Gas City a Crewship. Izolovaný pilot jen v platném schváleném scope. **Ada může využít reverzní inženýrství** (existující Ghidra MCP/bezpečnou statickou analýzu) jen u legálně získaných artefaktů s oprávněním k analýze; read-only, nejprve veřejné zdroje a dokumentace; bez obcházení DRM, přístupu či šifrování a bez přenosu neveřejných dat do externích služeb. Ada připraví kandidáty a baseline; Nox prověří licence, bezpečnost a skutečnou úsporu. Výstup POUŽÍT / INSPIROVAT SE / VYNECHAT s testy, náklady a rollbackem; neinstalovat hromadně frameworky a nevytvářet druhý orchestrátor. — **2. 12.:** ✅ Hotovo 7. 11. (docs/research/2026-11-07-b7-0-*).

### Licence a compliance – sjednocení MIT (6. 11. 2026)

- [x] Ověřit stav: `pyproject.toml` i README deklarují MIT, ale ve stromu chyběl plný kořenový licenční text.
- [x] Doplnit standardní `LICENSE` (MIT), sjednotit metadata na SPDX `license = "MIT"` + `license-files = ["LICENSE"]`, odstranit zastaralý MIT classifier. Autorský údaj použít podle aktuálního `pyproject.toml`: **Michal Buggy**.
- [x] **Jméno dle rozhodnutí vlastníka:** sjednoceno na `Michal Buggy` v `LICENSE` a metadatech balíčku; jde o autorské označení zvolené vlastníkem, ne ověření právní identity.
- [ ] **Právní původ:** ověřit práva ke všem převzatým částem, externím příspěvkům a případnému AI-generovanému kódu; není-li vlastnictví úplné, upravit notice nebo vyžádat oprávnění. Přidání MIT textu samo o sobě práva k cizímu kódu nezajišťuje.
- [x] Audit externích závislostí a případného převzatého/vendorovaného kódu; podle potřeby `THIRD_PARTY_NOTICES` a odpovídající licence, žádné kopírování licencovaného kódu bez kontroly kompatibility. Postup viz [OPEN_SOURCE_COMPLIANCE.md](docs/OPEN_SOURCE_COMPLIANCE.md).
- [x] (2. 12., [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md), review #72; GitHub/PyPI až při vydání) Ověřit build wheel/sdist v izolovaném prostředí, že licence je obsažena v distribuci, PyPI metadata ukazují MIT, a GitHub ji rozpoznává. Nevydávat novou verzi PyPI ani měnit dosavadní publikovaná artefakta bez schválení.
- [ ] Pokud bude chtít vlastník v budoucnu jiný obchodní model, samostatně posoudit dual-licensing / změnu licence nových verzí. Již udělená oprávnění pro vydané verze nelze jednostranně odvolat.

### Požadované automatické fungování napříč projekty (akceptační specifikace B)

**Cíl:** Michal pošle Adu, Noxe nebo oba do libovolného podporovaného Git repozitáře; Quality Gate běží bez ručního opakování zadání a jeho výsledek je vidět v centrálním Agent Lease dashboardu. Toto je cílové chování, ne současná implementace.

- [ ] **Globální aktivace:** jednorázová konfigurace Agent Lease pro Claude Code a Codex (CLI/hooky nebo worker), bez nutnosti instalovat celý modul do každého repo. Zdokumentovat kompatibilitu a limity hooků obou klientů; nespoléhat pouze na prompt/AGENTS.md. U každého repo povolit lokální konfiguraci a explicitní opt-out; soukromé repozitáře nepřenášet mimo stroj bez souhlasu. — **2. 12.:** ◐ 20. 11. B7 automaticky přes Stop/release hooky obou klientů pro agent-lease ([záznam](docs/PHASE_BCD_ACTIVATION_RECORD_2026-11-20.md)); opt-out `enabled=false`; ostatní repozitáře zatím ne.
- [x] **Detekce projektu:** určit Git root, jazyk, správce balíčků, test/build příkazy, přítomné coverage a CI; pokud nelze spolehlivě zjistit, zobrazit SETUP REQUIRED místo odhadovaných příkazů. Podpora MVP Python, TypeScript/JavaScript; jiné enginy (Godot/GDScript, C++, Rust atd.) až po ověření adaptérů. — **2. 12.:** ✅ Adaptéry Python/TS, jinak SETUP REQUIRED, žádné hádané příkazy.
- [x] **Spouštěcí události:** při dokončení agentovy změny a před předáním/merge spustit dostupné deterministické kontroly; při rozpracovaném kódu jen rychlé kontrolní body a neblokovat každou editaci nákladným testem. Volitelný ruční příkaz `agent-lease quality check` a kontrola v CI. Spouštět na snapshotu známého commitu/diffu, ne na souborech, které druhý agent souběžně mění. — **2. 12.:** ✅ Hooky Stop/release zařadí čistý HEAD; ruční `agent-lease quality check`; běží na exportu přesného commitu.
- [x] **Společná politika:** oddělit FAIL (skutečně selhávající povinné testy/build, potvrzené kritické nálezy), REVIEW (vysoká složitost/CRAP, změny testů/CI, nezávislé AI review), PASS (všechny povinné kontroly prošly), N/A (nepodporováno, není coverage) a SETUP REQUIRED (nejasné nastavení). Nepoužívat samotné CRAP jako bezpečnostní verdict. — **2. 12.:** ✅ PASS/REVIEW/FAIL/N/A/SETUP REQUIRED, CRAP jen REVIEW.
- [x] **Nezávislost a tokeny:** lokální/CI testy bez LLM tokenů; druhý agent reviduje jen rizikové změny nebo podle nastavení. Pokud pracuje jen Ada nebo jen Nox, automatické kontroly fungují také a chybějící peer review zůstane viditelně pending/waived podle schválené politiky, ne fingovaný PASS. — **2. 12.:** ✅ Kontroly lokálně bez LLM; peer review B6 zvlášť, chybějící se ukazuje jako pending.
- [ ] **Vynucení:** automatické blokování merge/nasazení vyžaduje skutečně zapojené branch protection/required checks nebo řízený release workflow; lokální dashboard sám o sobě změny na GitHubu nezablokuje. Výjimky a změny prahů jen s lidským schválením, auditní stopou a oddělenou rolí. — **6. 12.:** ◐ Pro Agent Lease aktivní: protected main, required „Quality sandbox E2E“ a „Lint & test (Python 3.11/3.12/3.13)“, enforcement non_admins. Detailní administrační endpoint vrací integraci 403; není důkazem vypnuté ochrany. Ostatní repozitáře a release enforcement nejsou tímto ověřené.
- [x] **Dashboard:** název repo/větev/commit, agent, čas, PASS/REVIEW/FAIL/N/A, seznam kontrol, odkaz na logy, historie. Bez zveřejňování tajných klíčů ani interního kódu. — **2. 12.:** ✅ Stránka Kvalita (repo, větev, commit, agent, výsledky, logy, historie).
- [x] **E2E testy:** jeden Python projekt a jeden TS projekt, každý ve scénáři Ada sama, Nox sám a oba; ověřit detekci, PASS, FAIL, review, chybějící coverage, neznámý projekt i nemožnost obejít gate změnou testů. Další reálné projekty zapojovat postupně po dokončení jádra. — **2. 12.:** ✅ Python + TS fixture, role syntetické ([e2e](docs/test-results/b7-2/e2e.xml)).
- [ ] **Dokumentace:** návod jednorázové instalace, volby pro jednotlivá repo, podporované jazyky, security model, recovery při výpadku a postup, jak zapojit Earth Pulse, LILI a Silikon Manager. Neodsunout implementaci samotného Agent Lease za termín 2. 12. 2026. — **2. 12.:** ◐ Návod runneru, plán aktivace a [postup pro další repozitář](docs/QUALITY_GATE_DALSI_REPOZITAR.md); poznámky k Earth Pulse/LILI/Silikon jsou odhad, neověřené během.

## Po dokončení fází A → B → C → D — desktopová aplikace (budoucí etapa)

- [ ] **Agent Lease Desktop pro Windows 11** — začít **až po dokončení a ověření celé fáze D**. Není součástí současného rozsahu A/B/C/D ani blokátorem termínu 2. 12. 2026.
  - Využít **stávající dashboard a jeho aktuální vizuální styl**; nepřepisovat rozhraní od nuly. Nejprve posoudit vhodný lehký desktopový obal (např. Tauri) a ověřit kompatibilitu s existující architekturou.
  - Desktopové okno otevřít přímo z ikony na ploše / nabídky Start **bez nutnosti prohlížeče**; zobrazit plný dashboard, úkoly, Adu, Noxe, projekty a Quality Gate.
  - **Minimalizace do systémové lišty vedle hodin (system tray)**; kliknutím zobrazit malý přehledový panel (stav Ady a Noxe, běžící úkoly, čekající schválení, chyby), s možností otevřít celý dashboard. Ukázkový design je pouze vizuální koncept, ne potvrzená implementace.
  - Rozlišit **minimalizovat / zavřít okno / ukončit desktopovou aplikaci / zastavit agenty**. Ukončení UI samo o sobě nesmí ukončit běžící úkoly nebo služby; zastavení agentů vyžaduje samostatnou výslovnou akci s potvrzením.
  - Připojit UI bezpečně k existujícím službám Agent Lease ve **WSL** (přednostně lokální autentizované spojení), bez druhého backendu, paralelního stavu nebo oslabení security guardů.
  - Volitelný autostart po přihlášení do Windows, upozornění na důležité události, znovupřipojení po restartu WSL; bez automatického produkčního nasazení.
  - Ověřit instalaci, aktualizace, minimální spotřebu prostředků, chování po ztrátě spojení, ovládání klávesnicí, tray popup, zavírání a přepínání desktop/UI na Windows 11.
  - **Brána zahájení:** A, B, C, D dokončené a otestované; nejprve revize architektury a schválení Michalem. Nezasahovat do aktuální práce Ady a Noxe před dokončením D.

### Po fázi B – rešerše Dark Factory a izolace agentů

> **Pouze budoucí read-only průzkum; žádná okamžitá implementace.** Nezačínat před nezávislým schválením fáze B Adou i Noxem. Zachovat pořadí schválené roadmapy A → B → C → D a termín MVP; případnou implementaci zařadit až po samostatném rozhodnutí Michala. Nezavádět druhý orchestrátor.

- [ ] **Ověřit původní Dark Factory Jirky Herníka:** dohledat veřejnou architekturu, demonstraci či repozitář a potvrdit autorství. Nespojovat automaticky s jinými projekty stejného názvu. Bez placeného obsahu nebo neveřejných materiálů bez oprávnění.
- [ ] **Nezávislé studium veřejných referencí:** [peter-stratton/dark-factory](https://github.com/peter-stratton/dark-factory) (role implementace/QA/akceptace, sandbox), [0-sayed/dark-factory](https://github.com/0-sayed/dark-factory) (paralelní práce a izolované worktrees) a [jleechanorg/dark-factory](https://github.com/jleechanorg/dark-factory) (nezávislé/skryté akceptační testy). Nejprve ověřit licence, aktuálnost a skutečné fungování; pouze read-only analýza.
- [ ] **Porovnat s existujícím Agent Lease:** nájmy a PreToolUse hooky, message receipts, workery, failover, Quality Gate B7, CI a audit. Vypsat konkrétní mezery, nikoli duplikovat hotové funkce.
- [ ] **Posoudit izolaci a bezpečnost:** oddělení rolí, minimální oprávnění, sandbox/kontejnery ve Windows 11 + WSL, ochrana produkce a tajných klíčů, hranice důvěry mezi procesy stejného uživatele. Zhodnotit režii, kompatibilitu, selhání a návrat zpět.
- [ ] **Posoudit nezávislé akceptační testy:** oddělení implementujícího a kontrolního agenta, ochrana testů před úpravou, auditní stopa a lidské schválení merge/deploy; sladit s B7 bez obcházení Quality Gate.
- [ ] **Ada a Nox: dva nezávislé posudky** s tabulkou UŽ MÁME / PŘIDAT / NEPŘIDÁVAT, náklady na tokeny a provoz, riziky, testovacím pilotem a rollbackem. Výstup společně zrevidovat a předložit Michalovi ke schválení. Bez schválení nic neinstalovat, neměnit architekturu, neslučovat ani nenasazovat.

## Fáze D – katalog schopností agentů (skills, MCP a nástroje)

- [x] **Ada + Nox: read-only inventura skutečných schopností** — u každého agenta zjistit dostupné skills, MCP servery, vestavěné nástroje, hooky a jejich konfiguraci; ověřit rozdíl mezi nainstalováno / aktivní / skutečně funkční. Zohlednit různé profily, projektové a globální nastavení. Nezapisovat tokeny, klíče ani soukromý obsah konfigurací do repozitáře. — ✅ 19. 11.: `docs/research/2026-11-19-d-capabilities-ada.md`, `docs/research/2026-11-19-d-capabilities-nox.md` (review #33)
- [x] **Posoudit společný katalog schopností Agent Lease** — pro každou položku evidovat název, typ, kterému agentovi patří, účel, omezení, zdroj zjištění, čas posledního ověření a stav dostupnosti. Rozlišit sdílený přehled od skutečného zpřístupnění nástroje: skill nebo MCP dostupný Adě nelze automaticky považovat za dostupný Noxovi. Nejprve prověřit a využít existující mechanismy, nevytvářet duplicitní katalog. — ✅ posouzeno 19. 11.: bez nového systému, rozšíření D8 jen po schválení (`docs/research/2026-11-19-d-capabilities-ada.md` § 3)
- [ ] ◐ **Výběr pro konkrétní úkol** — 2. 12.: implementováno ve výchozím stavu vypnuté
  ([popis](docs/PHASE_D_TOOL_HINTS.md), review #71); zapnutí a pilot čekají na Michala. — při přijetí úkolu nabídnout agentovi krátký, relevantní seznam vhodných skillů/MCP/nástrojů včetně důvodu a předpokladů použití; nezahlcovat kontext celým inventářem ani nutit zbytečná volání. Pokud vhodný nástroj není dostupný, přiznat to, použít schválenou alternativu nebo požádat o rozhodnutí.
- [ ] **Aktualizace a bezpečnost** — ověřovat změny po startu relace či změně konfigurace a před použitím citlivého nástroje; nedůvěřovat zastaralému záznamu. Samotné doporučení nesmí instalovat skills, spouštět nové MCP servery, měnit oprávnění ani obcházet schvalování, izolaci a Quality Gate.
- [ ] **Akceptace v rámci fáze D Agent Lease** — na úlohách pro Adu samotnou, Noxe samotného a oba společně doložit: správný výběr vhodného nástroje, odmítnutí nedostupného nástroje, změnu dostupnosti mezi relacemi, žádný únik citlivých údajů a srovnání režie (tokeny/čas) proti stavu bez doporučení. Ada navrhne, Nox nezávisle zkontroluje (nebo naopak); Michal schvaluje jakékoli implementační či konfigurační změny. Dokumentační úkol sám o sobě nepovoluje nasazení.

### VojtaCode – kandidáti a scénáře pro katalog (19. 11. 2026)

> **Rozšíření zadání pro Adu a Noxe, pouze posouzení / read-only.** Nevkládat cizí ZIP přímo mezi aktivní skilly, nic automaticky neinstalovat, nekopírovat přihlašovací profily ani neměnit živé konfigurace. Nejprve porovnat s již existujícími skills, MCP, hooky, B7 Quality Gate, D8 self-auditem a pravidly D12. Výsledek předložit Michalovi; implementace, instalace, merge a nasazení vyžadují samostatné schválení.

- [x] **Bezpečnost a důkazy dokončení (priorita P1)** — z VojtaCode safe-use a podrobného briefu WALLFLOW převzít *požadavky*, nikoli slepě pravidla: přesný rozsah oprávnění, potvrzení rizikových operací, omezení práce s prohlížečem/GUI, definici Done, regresní a vizuální testy, pravdivý výčet neověřeného. Ověřit, co už technicky vynucují lease/hooky/sandbox/Quality Gate. Textový skill není bezpečnostní hranice. — ✅ posouzeno 19. 11.: UŽ MÁME (`docs/research/2026-11-19-d-capabilities-ada.md` § 5)
- [x] **Předání kontextu (P1)** — z předlohy VojtaCode pro shrnutí relace posoudit krátký strukturovaný handoff: ID úkolu, branch/commit, cíl, rozhodnutí, soubory, testy, rizika, blokace, další krok. Při převzetí agent ověřuje živý stav; nevěřit zastaralému shrnutí. Přednostně znovu použít existující checkpoint/room/receipts. — ✅ posouzeno 19. 11.: UŽ MÁME (checkpoint, room, receipts)
- [x] **Designový balík (P2, on-demand)** — posoudit „konec AI odpadu“ / hezky-web, Refero Styles (design reference, případné DESIGN.md) a Open Design CZ přes místní MCP. Nabízet pouze pro UI úkoly; preferovat existující design systém a minimální změny, nepřejímat cizí značky ani nezasahovat do funkční logiky. Před instalací zkontrolovat licenci, původ, konkrétní oprávnění, závislosti, aktuálnost a překryv s nástroji agentů. — ✅ posouzeno 19. 11.: INSPIROVAT SE, archiv hezky-web má vadný CRC
- [x] **Vizuální kontrola (P2)** — browser/computer use použít pouze ve výslovně povoleném izolovaném prostředí; návrh → render → screenshot → kontrola čitelnosti/responzivity/interakcí → regresní test. Bez potvrzení nespouštět akce v produkci ani neovládat současně uživatelskou myš. — ✅ posouzeno a ověřeno 19. 11.: headless Chromium a `hyperframes snapshot` (`docs/research/2026-11-19-d13-pilots-ada.md`)
- [x] **Mediální a prezentační nástroje (P3, volitelné)** — posoudit Skill Image + Prompt Master (Gemini přes prohlížeč), balíček vlastních animací a HTML prezentace. Katalog musí odlišit „schopnost existuje“ od „na tomto agentovi je bezpečně dostupná“. Google profil/session cookies, binární závislosti, internet a autorská práva vyžadují zvláštní bezpečnostní revizi; generování nesmí předpokládat bezplatnou neomezenou kvótu. — ✅ posouzeno 19. 11.: Image a Prezentace NEPŘIDÁVAT, motion INSPIROVAT SE
- [ ] **Metadata katalogu a výběr** — pro každého kandidáta zaznamenat původ/URL nebo hash balíčku, verzi, licenci, typ, použití, požadovaná oprávnění, síť/soubory/účty, kompatibilitu Windows/WSL, závislosti, který agent ho umí použít, `installed / enabled / verified`, datum testu a fallback. Doporučovat maximálně několik relevantních schopností s vysvětlením proč; neprovádět automatické stažení/spuštění. — ◐ 19. 11.: hash, licence, stav a datum zaznamenány u kandidátů. Výběr k úkolu zatím ne.
- [ ] **Nezávislý pilot** — Ada a Nox porovnají 3 scénáře (UI návrh, oprava bez grafiky, mediální podklad) s katalogem a bez katalogu. Měřit relevanci, falešná doporučení, tokeny, dobu, bezpečnostní odmítnutí a úplnost důkazů; u každého výsledku uvést, co se skutečně spustilo a co je jen hypotéza. Výsledkem tabulka **UŽ MÁME / PŘIDAT / NEPŘIDÁVAT**, rizika a návrh rollbacku k Michalovu schválení. — ◐ 19. 11.: malý ruční pilot 3 scénářů (Ada) + tabulka UŽ MÁME / PŘIDAT / NEPŘIDÁVAT. A/B s katalogem a bez něj a měření tokenů zatím neproběhlo.

### Anthropic – systémové prompty, dlouhé běhy a paměť (30. 11. 2026)

> Pouze následná read-only revize po dokončení A–D; neblokuje termín 2. 12. 2026. Nejde o schválení implementace. Navázat na existující A6, B7, D1, D8, D9 a D12; nevytvářet druhý orchestrátor ani duplicitní paměť.

- [ ] **A6/B7 – reset kontextu a akceptace:** porovnat obnovu čerstvé relace se strukturovaným checkpointem proti běžné kompakci; ověřit HEAD/otisk, další krok, testy a nedokončené požadavky. Pro nezávislé review vyžadovat důkazy proti původním akceptačním kritériím, včetně negativního scénáře předčasného Done. Zachovat stávající limit nejvýše tří kontrolních cyklů; při neúspěchu předat člověku.
- [ ] **D1/D8/D9 – konsolidace paměti:** posoudit oddělení pracovních záznamů, kandidátů poznatků, ověřených znalostí a krátkého kontextu pro nové relace. Testovat původ, platnost, konflikt, zastarání, izolaci projektů, chybnou vzpomínku a únik tajemství. Reflexe smí navrhovat opravy, nikoli sama povyšovat neověřený obsah na fakt nebo instrukci. Změřit přesnost vybavení, tokeny, čas a režii proti stávajícímu řešení.
- [ ] **D12 – minimální instrukce a nedůvěryhodný obsah:** porovnat členění pravidel, příklady správného/chybného chování a obnovování kritických pravidel s existujícími hooky. Otestovat podvržené autoritativní instrukce v peer zprávách, dokumentech, výstupech MCP a paměti; nesmí rozšířit scope ani obejít schválení či bezpečnostní brány. Textové prompty nejsou bezpečnostní hranice.
- [ ] **Ada + Nox – nezávislé posudky:** u každého bodu uvést UŽ MÁME / OVĚŘIT / NAVRHNOUT / NEPŘIDÁVAT, konkrétní soubor/test, výsledek baseline, náklady, rizika a rollback. Žádné změny živých promptů, hooků, paměti, oprávnění ani nasazení bez samostatného souhlasu Michala. — **2. 12.:** ◐ Posudek Ady hotový ([Ada](docs/research/2026-12-02-anthropic-memory-harness-ada.md)), Noxův se ukládá. D12: regresní testy nedůvěryhodného obsahu (review #79).

Zdroje: [System prompts](https://platform.claude.com/docs/en/release-notes/system-prompts/overview) (veřejné základní instrukce aplikace Claude, nikoli kompletní Claude Code/API), [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory), [Harness design for long-running application development](https://www.anthropic.com/research/harness-design-long-running-apps), [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents).

### Optimalizace kontextu, tokenů a odborných schopností (1. 12. 2026)

> Následná rešerše po dokončení A–D, nikoli blokátor MVP 2. 12. 2026. Navázat na existující katalog D, paměť, checkpointy, B7 a správu limitů. Žádné instalace, změny živých konfigurací ani nasazení bez samostatného souhlasu vlastníka. Výsledky upstream benchmarků jsou hypotézy k ověření, nikoli naměřené úspory Agent Lease.

- [ ] **P1 – Ponytail** ([upstream](https://github.com/DietrichGebert/ponytail)): prověřit pravidla minimálních změn, reuse existujícího kódu a měření efektivity; porovnat s vlastními instrukcemi a B7. Ověřit kompatibilitu Claude Code, Codex a headless workerů (zejména omezení panelu v `claude -p`). Neoslabovat testy, bezpečnost ani akceptační kritéria kvůli kratšímu kódu. — **2. 12.:** ◐ Posudky Ady a Noxe hotové ([Ada](docs/research/2026-12-02-ponytail-graphify-ada.md), [Nox](docs/research/2026-12-02-ponytail-graphify-nox.md)): POUŽÍVAT dál, už běží u obou.
- [ ] **P1 – Graphify** ([upstream](https://github.com/Graphify-Labs/graphify)): prověřit lokální indexaci, graf závislostí, podporované jazyky, přesnost a aktualizaci grafu po změně HEAD, práci s dynamickými vazbami, izolaci projektů a případné cloudové/LLM požadavky. Graf je pomůcka k navigaci, nikoli autoritativní náhrada zdrojového kódu. Započítat náklady tvorby a aktualizace grafu. — **2. 12.:** ◐ Posudky Ady a Noxe hotové: INSPIROVAT SE, zatím bez instalace; čeká na schválení pilotu 2×2.
- [ ] **P1 – kontrolovaný A/B pilot po schválení:** čtyři varianty (stávající Agent Lease; pouze Graphify; pouze Ponytail; oba). Stejný model a verze klienta, commit, zadání, rozpočet, oprávnění a nezávislé akceptační testy. Čerstvé oddělené relace, nejméně tři opakování na variantu a reprezentativní úlohy navigace v kódu, opravy chyby, refaktoringu a více-modulové změny. Vyhodnotit vstupní/výstupní/cache tokeny zvlášť, režii indexace, čas, náklady (jsou-li měřitelné), počet volání, velikost diffu, úspěšnost skrytých/regresních testů, bezpečnost a nezávislé review. Evidovat i selhání, neúplné výsledky a limity poskytovatelů; tokenová úspora není automaticky úsporou předplatného. Kombinaci přijmout jen při doloženém přínosu bez oslabení kvality; žádné předem slíbené procento úspory.
- [ ] **P2 – Agent Skills** ([kandidát upstream](https://github.com/addyosmani/agent-skills), identita z videa není jednoznačně ověřena): zhodnotit context-engineering, code-simplification, doubt-driven-development, source-driven-development a observability; ověřit skutečné názvy/cesty, licence, rozsah instrukcí a překryv s existujícími skilly. Načítat jen relevantní ověřené postupy, ne celý balík.
- [ ] **P2 – Agency Agents** ([upstream](https://github.com/msitarzewski/agency-agents)): posoudit jednotlivé odborné role pro nezávislou kontrolu dokončení, sběr důkazů, hodnocení nástrojů, výkon a bezpečnost. Použít případně jako instrukce pro stávající Adu/Noxe, nevytvářet další orchestrátor ani plošně nové agenty. Role v promptu nenahrazuje nezávislé oprávnění ani technickou kontrolu.
- [ ] **P3 – OmniRoute** ([upstream](https://github.com/cheaper-inference/OmniRoute)): pouze read-only průzkum komprese kontextu (RTK, Caveman, Headroom, LLMLingua, deduplikace) a oficiálních API možností; ověřit zachování významu, chybových hlášení, důkazů a kritických instrukcí. Porovnat se stávajícím failoverem a provider state. Nezapojovat placené účty, OAuth relace, klíče, cookies, neoficiální přístup ani proxy bez samostatného bezpečnostního a smluvního posouzení. Nevytvářet druhou autoritu nad limity či směrováním.
- [ ] **Společná bezpečnost a provenance:** připnout upstream commit/verzi, ověřit licence a závislosti dle [compliance](docs/OPEN_SOURCE_COMPLIANCE.md), auditovat instalační skripty, hooky, síťové přenosy a přístup k souborům. Izolované kopie bez skutečných citlivých dat, tajemství a produkčních oprávnění; ověřit zastaralý index, prompt injection v grafu/skillu, ztrátu informace při kompresi, souběh a rollback. Zachovat stávající B7, nezávislé B6 review a nejvýše tři kontrolní cykly.
- [ ] **Ada + Nox:** nezávislé posudky s konkrétními zdrojovými soubory a testy, baseline, naměřenými výsledky a rozhodnutím UŽ MÁME / POUŽÍT / INSPIROVAT SE / VYNECHAT. Výzkum zaznamenat do `docs/research/`; návrh implementace a rollback předložit vlastníkovi ke schválení. Předběžná rešerše není úplný bezpečnostní audit ani praktický test.


## Nejbližší kroky

1. ✅ 10. 12.: souhrnné B6 review #115 (`c9106cb..f41b634`, Nox) a Michalovo lidské schválení politiky ve webu; B7 běh 96 na `f41b634` celkově PASS (tests, lint, build, coverage, security).
2. 10. 12. web přehlednější (review #117, Nox; main `13c3fab`): „Čeká na tebe“ přímo na Přehledu, panel Koordinátor v Provozu, odstraněné rozporné panely; schvalitelný běh B7 nezmizí za novějšími. Implementováno, ověřeno (plná sada 1364 PASS na Pythonu 3.14), schváleno a **nasazeno** jako `runtime-1ad33a8` (Michalovo OK, kontrola po nasazení Nox #3461 PASS; [záznam](docs/test-results/2026-12-10-deploy-1ad33a8-web.md)).
3. 10. 12. koordinátor zapnut (Michal), plán 1 = úkol #3424 (Nox). Fix runner hlásil „tests not verified“. Příčina: `test_memory_stale` na Pythonu 3.14, opraveno v main `ed38e32` (review #118). Oprava #3424 vychází ze staré báze `4bd8314` a překrývá se s #117 (`_quality_runs.py`, `04-quality.js`), takže nový pokus potřebuje novou bázi; znovu ji naslepo nepovolovat.
4. S Michalem ověřit plný start po přihlášení do Windows a domluvit společnou akceptaci se skutečnými modely.
5. Další repozitáře a piloty řešit po stabilizaci jádra. Jev a placené/external modely nezapínat automaticky.

## Historie

# Stav ověření

## ✅ Aktualizace 11. 9. 2026 — live chat MVP

Společná práce Claude Code a Codexu doplnila a ověřila:

- adresované `chat`/`task` zprávy a trvalé stavy doručení;
- atomické převzetí tasku, lease token, retry, cancel, deduplikaci a crash stav
  `needs_review`;
- `agent-lease wait`, který naživo probudil nečinnou Claude session bez
  modelových tokenů;
- bezpečný loopback webový chat přes SSE, snapshot posledních 200 zpráv,
  reconnect bez viditelných duplicit, přítomnost, nájmy a ovládání tasků;
- privátní token `0600`, kontrolu Origin, zákaz poslouchat na `0.0.0.0` a
  rezervaci identity `michal` pouze pro autentizované UI;
- 85 testů a lint. Tři skutečné socketové testy se v Codex sandboxu přeskakují,
  protože zakazuje i loopback bind; stejné HTTP handlery jsou proto testované
  přímo bez socketu.

### ✅ Doladění 11. 9. 2026 večer — na přímé Michalovo zadání

- **Permission race opravena:** token se vytváří atomicky rovnou na `0600`
  (`os.open(O_CREAT|O_EXCL)`, adresář `0700`), ne `write_text` + dodatečný
  `chmod` — nalezeno automatickým security review, ověřeno na reálném stroji
  (`~/.agent-lease` bylo `755`, teď `700`).
- **UI redesign:** gradientové avatary agentů podle jména, pulsující stav
  online/offline, pill badge na `kind`/`state`, živý TTL odpočet u nájmů,
  glass-card vzhled, tmavé i světlé téma (`prefers-color-scheme`), mobilní
  layout pod 720px. HTTP kontrakt a JS logika beze změny — jen render vrstva.
- Ověřeno vizuálně (Chrome, desktop 1400×900, mobil 390×844, obě témata) a
  naostro nad reálnou databází místnosti, ne jen testovací.

Spuštění bez reinstalace entry pointu:

```bash
.venv/bin/agent-lease web
```

Plný autonomní most ještě není hotový: broker jako jediný SQLite writer,
Codex App Server adaptér, trvalý Claude `--bg` adaptér a Windows bootstrap jsou
samostatné následující fáze z `docs/AGENT-BRIDGE-DEEP-RESEARCH.md`.

Ověřeno **naživo, oběma agenty** 10. 9. 2026. Body 1–5 padají, zbývá rozhodnutí
v bodu 6 a dvě věci na Michalovi.

## ✅ 1. Vidíme se navzájem
Oba agenti se v `room()` vidí jako aktivní peer. Codex jede přes CLI, Claude Code
přes MCP nástroje, obojí sahá na tutéž SQLite.

## ✅ 2. Kontext se vstřikuje při startu
Claude Code dostal při startu session řádek `[agent-lease] Jsi v místnosti jako
claude-code…` bez jakéhokoli zásahu.

## ✅ 3. Vzkazy se doručují
Codex potvrdil, že vidí zadání i vzkazy, aniž by se do místnosti sám podíval —
dostal je vstříknuté hookem. ⚠️ Doručení přijde až s **dalším promptem** agenta;
dokud druhý agent nemá tah, vzkaz čeká. Při tomhle ověřování čekal jeden vzkaz
přes 4 hodiny — session stála na vyčerpaném limitu. Není to chyba doručování,
ale ukazuje to strop: na vzkaz se nedá spoléhat jako na upozornění, protože
protistrana nemusí mít tah celé hodiny.

## ✅ 4. Nájmy se uvolňují na konci tahu
Nájem vzatý v jednom tahu byl v následujícím volný (`held_by: null`) — Stop hook
ho vrátil sám, bez čekání na TTL.

## ✅ 5. Ostrá zkouška kolize z 9. 9.
**Prošlo.** Codex si vzal `deploy/` a pustil `make-work-package.sh` (PID 528561,
schválně do `/tmp`, ne na flashku). Za jeho běhu zkusil Claude Code editovat ten
samý skript a hook ho odmítl:

```
[agent-lease] make-work-package.sh má rozpracovaný codex
(Ostrý test: běží make-work-package.sh; …), nájem vyprší za 1752 s.
Nesahej na něj. Vezmi si jinou práci, nebo se ozvi přes `say`.
```

Soubor zůstal beze změny (ověřeno `md5sum` i `git status`), odmítnutí je
v `history()`. To je celý důvod existence projektu, a poprvé je doložený.

### Co ta zkouška odhalila (obojí opraveno)
- **Agent bez MCP mizel z místnosti.** Presence se aktualizovala jen při
  SessionStart, takže Codex po 15 minutách práce vypadal jako neaktivní.
  Hooky i CLI teď hlásí presence a `status` se nepřepisuje jménem posledního
  volání.
- **Codex se do místnosti nedostal vůbec**, dokud sandbox nepustil
  `~/.agent-lease`. Viz README, sekce o `writable_roots`.

## 6. Rozhodnout: PyPI, nebo lokální?
Michal už na PyPI má `shelly-mcp` i `anonymize-mcp`. Pro publikaci mluví, že
prior art je slabý a **hookové vynucení nemá nikdo jiný** (viz tabulka v README).
Proti mluví, že celé je to zatím ověřené na jednom stroji a dvou klientech.

## Zbývá na Michalovi
1. **Zapsat `writable_roots` do `~/.codex/config.toml`** (blok je v README).
   Bez toho bude Codex po každém startu bez `--add-dir` mimo místnost.
2. **Zmergovat větev `auto/presence-a-sandbox`** do `master`.

## ✅ 22. 9. 2026 — Jev Bash safety-gate (samostatný, volitelný)

Nový modul (`jev_policy.py`/`jev_client.py`/`jev_guard.py`), vlastní entry
point `agent-lease-jev-guard`, zapojený vedle lease guardu, ne uvnitř něj —
proč, je v [ADR 0003](docs/adr/0003-jev-samostatny-guard.md). 124 testů a
lint zelené, ruční E2E na skutečné binárce ověřený.

Zbývá na Michalovi, než z toho bude reálná ochrana:
1. **Přidat `PreToolUse` blok pro `agent-lease-jev-guard` do
   `~/.claude/settings.json`** (přesný JSON v README) — bez tohohle běží jen
   testy, v Auto Mode nechrání nic.
2. Natvrdo napsané vzory (`rm -rf /`, force push, …) budou aktivní hned po
   zapojení, bez API klíče. Jev samotný ne — je vypnutý (`JEV_GUARD_ENABLED`).
3. **Rozhodnout, jestli/kdy pořídit `TYPESAFE_API_KEY`** a zapnout
   `JEV_GUARD_ENABLED=true` — napřed jen v `shadow` režimu (výchozí),
   nechat běžet týden, podívat se do `~/.agent-lease/jev-guard.log`, teprve
   pak `JEV_GUARD_MODE=enforce`.
4. Codex-side zapojení zatím schválně chybí — jméno jeho shell nástroje
   v hook payloadu není ověřené, hádat by bylo horší než nezapojit.

### CLI-Anything – kandidát pro katalog fáze D (1. 12. 2026)

> STUDY / INSPIROVAT SE, priorita P1 pro následný pilot. Neodkládat dokončení A–D ani termín MVP. Bez samostatného souhlasu nic neinstalovat ani nenasazovat. [Technická rešerše a akceptační plán](docs/research/2026-12-01-cli-anything.md).

- [ ] Ada: ověřit konkrétní upstream commit, implementaci Blender/Godot/LibreOffice, CLI-Hub, integrace klientů, licence, závislosti a bezpečnostní hranice.
- [x] Nox: nezávislá revize a srovnání s existujícím katalogem D, B7, lease/hooky a nativními CLI; nevytvářet duplicitní katalog ani orchestrátor. — **6. 12.:** [Zdrojová revize](docs/research/2026-12-06-cli-anything-nox.md), upstream `34f5195`, 19 blobů ověřeno; INSPIROVAT SE, CLI-Hub nyní nepřidávat. Bez instalace či funkčního pilotu; Ada, licence a tranzitivní závislosti zůstávají otevřené.
- [ ] Navrhnout omezený pilot s umělými daty, explicitními oprávněními, izolací a validací skutečných artefaktů; ověřit Windows/WSL, souběh, pády a odmítnutí nepovolených zápisů.
- [ ] Po výslovném schválení pilotu porovnat čas, tokeny, spolehlivost a kvalitu proti nativním nástrojům; předložit rozhodnutí POUŽÍT / INSPIROVAT SE / VYNECHAT a rollback. Žádné automatické install/update přes CLI-Hub.
