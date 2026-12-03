# Koordinátor – důkazy implementace a syntetické akceptace

3. 12. 2026, Nox. Testovaný kód `f1a41208ea5dcccf18263073a65ec33040446464`, základ
`1095361dcee6d29ab337bc52742ff2ef093931bd` (krok 1, review #86). Následný commit této zprávy mění pouze dokumentaci.

## Výsledky

- 302 PASS: `test_coordinator_dispatch.py`, `test_coordinator.py`, `test_fix_loop.py`, `test_fix_tasks.py`,
  `test_cli.py`, `test_broker.py`, `test_quality_queue.py`, `test_quality_runs.py`, `test_source_size.py`.
  Délka 123,93 s, CPython 3.13; pro izolované Unix sockety brokeru povolen běh mimo omezení sandboxu Codexu.
- 49 PASS: původní `test_store.py` a `test_store_snapshot.py`, 29,42 s; ověřují také dosavadní retenci.
- Ruff `check src tests`: PASS. `git diff --check`: PASS. Nezávislý secret scan základ..testovaný kód: prázdný.

Nová dispatch sada má 16 scénářů. Dvoukrokový test použije reálné Store metody, vlastní SQLite a Git repo:
koordinátor zařadí fix → bez lidského povolení se nepřevezme → test povolí jeden pokus → autor uloží commit
a vytvoří review skutečnému recenzentovi → vznikne read-only review task → recenzent schválí přesný commit
→ vznikne B7 žádanka → syntetický interní collector vloží důkazy → druhý fix vychází z prvního commitu
→ po druhém review a B7 je plán hotový. Kontroly se v tomto testu fyzicky nespouštějí;
interní collector je fixture, nikoli nová veřejná možnost importovat PASS.

Další scénáře vynutí dva souběžné sweeps, pád po send před uložením ID, retenci během této mezery,
pád po zařazení B7 před uložením vazby a přerušenou žádanku po obnovení Store. Žádný nový task/replay
nevznikne. Chybějící zaznamenané odeslání se zadrží místo vytvoření náhrady.
Ověřeno zastavení při missing/disabled/public/bad-hash politice, nepovolené identitě, pauze, limitu
a UNKNOWN provider state; policy uvnitř cílového projektu nic neaktivuje.

## Ověřené hranice

- Výchozí stav je vypnuto. Aktivace potřebuje explicitní `coordinator` v task_senders a soukromou
  operátorskou politiku mimo cílové repo s přesným hashem neměnného plánu.
- Koordinátor nepřebírá práci za agentem, nedostává lease token a nepovoluje zápis. Původní fix,
  karanténa, checkpoint, review a B7 brány zůstávají rozhodující.
- Odesílá pouze pod pevnou identitou `coordinator`; autor zakládá review sám, recenzent je jiný agent.
- B7 a review musí odpovídat commitu, rozsahu, konkrétní smyčce opravy a aktuální politice.
  Text výsledku ani succeeded samy nestačí. Retence explicitně chrání intent/dedupe vazby bez spoléhání na FK.

## Co důkazy neprokazují

Nejde o ostrou akceptaci obou modelových klientů, skutečný zápisový běh bwrap ani 24h soak.
Obnova Store v dispatch regresích není SIGKILL běžícího produkčního brokeru. Skutečné sandboxové B7
runner E2E mají svou existující samostatnou sadu; zde je kontrolována koordinace jejich fronty a důkazů.
Celý pytest nebyl Noxem opakován. Živý broker, identity, soubory politik ani služby nebyly změněny.

Návod, formát politiky a rollback jsou v [návrhu a implementaci koordinátora](COORDINATOR_MVP.md).
Review tohoto kódu ani tento report nepředstavují souhlas vlastníka s nasazením nebo živou aktivací.
