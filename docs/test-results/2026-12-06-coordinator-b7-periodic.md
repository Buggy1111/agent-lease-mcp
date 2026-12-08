# Periodická obnova koordinátoru a B7 při SIGKILL brokeru

6. 12. 2026, Nox. Základ testu `c2ba1d1ffa83be6e16d92c59b764a121719d6544` (review #100).
Produkční zdroj odpovídá `c9106cb295315c531f2b1819f328edd9b62420a9`.
Změna přidává opt-in test a parametr existujícího testovacího helperu; produkční kód nemění.

## Rozsah

Skutečný `python -m agent_lease_mcp.broker` běží s nezměněným 15s periodickým
sweeperem, RPC a quality workerem. Test nevolá `_coordinator_sweep()`.
Pro Python a TypeScript používá po jedné vlastní DB a dva navazující cykly.
Každý cyklus má dva implementační kroky a dva kontrolní plány.

1. Automatický sweep vytvoří první implementační úkol. Fixture výslovně schválí
   jeho zápis, dokončí ho a zadá syntetický commit-bound review verdikt.
2. Test počká na skutečný běh B7 a jeho potomka se setsid, zabije vlastní broker
   pomocí SIGKILL a ověří ukončení potomka.
3. Po restartu se žádanka změní na interrupted. Dva postupně založené kontrolní
   plány vynutí průchod dalšími periodickými sweepy. Původní žádanka se sama
   neopakuje, nevznikne run ani druhý implementační krok.
4. Teprve explicitní opakování read-only B7 použije stejné ID žádanky.
   Skutečný PASS umožní automatický dispatch druhého kroku nad prvním commitem.
5. Po výslovném fixture schválení druhého zápisu a review se na chvíli vypne
   pouze syntetická politika koordinátoru, aby B7 stihl uložit PASS před převzetím.
   Následuje další SIGKILL, opětovné povolení fixture plánů a restart.
6. Periodický sweep převezme původní run a plán je done. Počty žádánek, runů,
   implementačních úkolů a jejich pokusů nesmějí narůst duplicitním opakováním.

Každý cyklus ověřuje SQLite integrity_check a foreign_key_check. Hotové plány
se ověří i přes novou instanci Store. Kontrolní úkoly se nespouštějí: čekají na
lidské povolení zápisu, attempts=0. Review oznámení zůstávají syntetickými chaty;
fixture zadává verdikt přímo, žádný model je nečte.

## Výsledek

Finální běh 6. 12. 2026 přibližně 06:14–06:24 CET: **2 PASS, 36 deselected,
598,29 s**. Dvě parametrizace obsahují čtyři stavové cykly a osm vynucených
SIGKILL brokeru (čtyři během B7, čtyři po uloženém PASS).

| Jazyk | Cykly | Vynucené pády | Žádanky / uložené runy | Doba scénáře |
|---|---:|---:|---:|---:|
| python | 2 | 4 | 4 / 4 | 261.75 s |
| typescript | 2 | 4 | 4 / 4 | 334.80 s |

Každá finální DB obsahuje čtyři implementační úkoly succeeded, každý s jediným
pokusem; čtyři kontrolní úkoly needs_review bez pokusu o spuštění (čekají na
lidské povolení zápisu); osm nepřečtených syntetických review chatů pending.
Nejde o ztracené implementace: tyto kontrolní plány jsou záměrně nedokončené.
Všech osm B7 žádánek je completed, všechny uložené příkazové výsledky mají exit 0,
bez timeoutu nebo interrupted. SQLite integrity_check=ok a foreign_key_check
prázdný v obou DB. Čtyři hlavní plány jsou done a test kontroluje shodu run_id.

- Původní SIGKILL scénáře po změně helperu: **4 PASS, 36 deselected, 29,02 s**.
- Cílené regrese koordinátoru/fronty/brokeru/source-size: **187 PASS, 1 SKIP, 84,04 s**;
  SKIP je stávající pilot vyžadující opt-in E2E scope.
- Ruff, diff whitespace a lokální secret scan zamýšleného diffu: PASS.
- Všechny čtyři dočasné testovací scope z 6. 12.: inactive/dead;
  žádný potomek s testovacími markery nezůstal běžet.

Soukromé místní důkazy v `work/nox-coordinator-soak-20261204/evidence/`:
`soak-r3.log/xml`, `summary-20261206.json`, `soak-r3-db/{python,typescript}/`
(obsahují SQLite snapshot, broker log a seznam cyklů), `crash-regression.log/xml`,
`regressions-20261206.log/xml`. Zachovány i neúspěšné pokusy a jejich DB;
raw důkazy nejsou součástí commitu ani balíčku. Peak RSS se samostatně neměřil;
před startem se ověřily výše uvedené cgroup limity. Tento řízený test nemá náhodný seed.

| Doklad | SHA-256 |
|---|---|
| `tests/test_coordinator_crash.py` | `48580c041e018a1919097f3851ce452287b75fae59d3af569d9418f58d8eef08` |
| `tests/test_coordinator_soak.py` | `28e5d40d5e76f30ed5c2f71465c8c04e9ce40bb9852d38f271c6b7bd64cbb584` |
| `evidence/soak-r3.log` | `5b1a73b7fec66ae772ce4a367dab0e919014410957a3eba197d25690a8a02e50` |
| `evidence/soak-r3.xml` | `fd3e2b43ba6dd37aedf6a92a592f9fbb162d6b0322882fd58e97592f06f6fc84` |
| `evidence/crash-regression.log` | `edf0b3c453119d4ea41d1cada651587e7a1b0100640117c2b3aead6e46e940ae` |
| `evidence/regressions-20261206.log` | `b0e6f8553966d98a94df0b759849c43cbf19bb7fcb0ebd9bb8de82f5a6717a20` |
| `evidence/soak-r3-db/python/room.db` | `8073a14a1a3a4d4de7fe2ce41476199865776d546954e113898666a6ba58cfc0` |
| `evidence/soak-r3-db/typescript/room.db` | `a92f230db1ed35323e55ca10e0c60f3966de1a34e98f8943d068ae26043ffc25` |

## Izolace a opakování

Použit existující CPython 3.13 a místní TypeScript 5.9.3; bez instalací či sítě.
Dočasná delegovaná scope má 2 GiB RAM, 256 procesů a 1 CPU. Každý příkaz B7 má
vlastní namespace, cgroup, watchdog a limity runneru. Nejde o změnu živých služeb.

```sh
systemd-run --user --scope --unit=agent-lease-quality-e2e-periodic-example \
  -p Delegate=yes -p MemoryMax=2G -p MemorySwapMax=0 -p TasksMax=256 -p CPUQuota=100% \
  env PYTHONPATH="$PWD/src" AGENT_LEASE_COORDINATOR_SOAK=1 \
  AGENT_LEASE_E2E_TYPESCRIPT=/absolute/path/to/typescript \
  /path/to/test/python scripts/quality_e2e_scope.py tests/test_coordinator_soak.py \
  -k periodic_coordinator_soak -p no:cacheprovider -s --basetemp=/tmp/al-periodic \
  --junitxml=/absolute/path/to/results.xml
```

Krátký basetemp je důležitý kvůli limitu délky Unix socketu. První pokus z 6. 12.
s basetemp uvnitř hlubokého worktree skončil 2 FAIL při startu brokeru s
`AF_UNIX path too long`; jeho log a XML jsou zachovány. Nebyla provedena změna
produkčního kódu ani změna časových limitů runneru.

Druhý pokus: Python prošel, TypeScript dokončil B7 s PASS, ale test vypršel
při čekání na další úkol. Čekání spojovalo B7 a dva následné 15s kroky
(převzetí runu, dispatch); společných 40 s nestačilo. Finální test čeká zvlášť
na completed/PASS a zvlášť na dispatch, každý checkpoint s původním 40s limitem.
Výsledek B7 i shoda převzatého run_id se výslovně ověřují. Žádné automatické
retry testu ani prodloužení příkazových limitů se nepřidalo.

Původní log ze 4. 12. končí po dvou Python cyklech a startu TypeScriptu.
Nemá závěrečný výsledek, proto se nepočítá jako dokončené ověření.

## Meze

Jde o opakované řízené pády skutečného periodického brokeru a skutečného B7 nad
syntetickými projekty. Není to dlouhý náhodný společný chaos ani ověření skutečných
modelů, kvót či placených API. Coverage a CRAP fixture projektů jsou NA.
Bod 16 zůstává částečný a autorské ověření nenahrazuje nezávislé review.
