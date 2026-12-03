# Doplnění deterministických akceptačních scénářů

Testovaný kód `729cea426cfa9c098a3dc0d1a084ebfdd1de78ee`, základ `801c9dc`.
**175 PASS v 35,69 s**, CPython 3.13; Ruff `check src tests`, diffcheck a secret scan čisté.
[Strojový výsledek](2026-12-03-acceptance-scenarios.json).

Nový `tests/test_acceptance_scenarios.py` vynucuje tři mezery z plánu bodu 16:

- Skutečný syntetický child vytvoří FIFO místo checkpointu. Samostatný marker potvrdí injekci;
  dohled běhu přesto ukončí příkaz timeoutem, úkol zůstane `needs_review` a pozdní efekt nevznikne.
- Skutečný child si vezme session nájem `bridge-run-ID`. Po potvrzeném konci most uvolní tento
  nájem a ponechá jiný interaktivní nájem stejného agenta. Marker potvrzuje, že child opravdu běžel.
- Dvoukrokový plán má pro první SHA zaznamenaný B7 PASS. Po navázání téhož runu na jiné SHA
  druhého kroku inspekce hlásí `needs_review`, také po obnovení Store; původní krok zůstává hotový.

Procesové scénáře běží každý ve vlastním subprocessu s pevným limitem 15 s, vlastní DB,
syntetickou identitou a minimálním prostředím bez děděných účtů či konfigurace agentů.
Třetí scénář znovu používá interní syntetický collector existujících regresí, nikoli skutečný B7 runner.
Jeho cílem je ověřit vazbu důkazu, ne znovu měřit kontroly.

Opakování:

```sh
/home/buggy1111/.local/share/agent-lease/testvenv313/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_acceptance_scenarios.py tests/test_bridge_checkpoint.py tests/test_bridge_release.py \
  tests/test_coordinator_dispatch.py tests/test_quality_runs.py tests/test_source_size.py
```

Jde o cílené regrese, ne smíšený dlouhý chaos běh. Nebyl měřen peak RSS ani dedikovaný cgroup limit;
nebyly měněny služby ani použita živá místnost. Pro nejistý konec procesu a sdílení session nájmu
zůstávají samostatné dosavadní regrese v `test_bridge_release.py`. Výsledek neuzavírá bod 16,
neprokazuje hodinovou nebo 24h stabilitu a není modelovou akceptací.
