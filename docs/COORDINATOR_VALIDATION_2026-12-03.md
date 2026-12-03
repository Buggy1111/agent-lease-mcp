# Koordinátor – důkazy implementace a syntetické akceptace

3. 12. 2026, Nox. Finální testovaný kód `8565804fc28dd0bf555bd07a8057c28e979c905d`, základ
`b6e3653f32bbc361843ebf4aa30ca319a6a89bd6` (aktuální main včetně schválených #83, #85 a #86).
Následný commit této zprávy mění pouze dokumentaci.

## Výsledky

- Finální integrace: **356 PASS v 158,72 s** na `8565804`, CPython 3.13. Všechny níže uvedené sady
  plus `test_bridge_release.py`; zahrnuje odmítnutí identity `coordinator` v delegovaných rolích.
- Před integrací: 352 PASS v 174,67 s na `6d317076d72fb2b36ff8a63eb989b2306835f690`.
- Původní dispatch kód `f1a41208ea5dcccf18263073a65ec33040446464`: 302 PASS v sadách
  `test_coordinator_dispatch.py`, `test_coordinator.py`, `test_fix_loop.py`, `test_fix_tasks.py`,
  `test_cli.py`, `test_broker.py`, `test_quality_queue.py`, `test_quality_runs.py`, `test_source_size.py`.
  Délka 123,93 s, CPython 3.13; pro izolované Unix sockety brokeru povolen běh mimo omezení sandboxu Codexu.
- Dalších 49 PASS na původním dispatch kódu: `test_store.py` a `test_store_snapshot.py`, 29,42 s;
  ověřují také dosavadní retenci.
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
