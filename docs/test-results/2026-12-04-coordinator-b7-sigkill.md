# Koordinátor a B7 při SIGKILL brokeru

4. 12. 2026, Nox. Základ `c9106cb295315c531f2b1819f328edd9b62420a9`.
Změna přidává pouze regresní test a tento záznam; produkční kód ani živé nastavení nemění.

## Rozsah

`tests/test_coordinator_crash.py` používá existující Python/TypeScript E2E fixture,
pomocníka dokončení implementačního úkolu a skutečný `serve()` s běžným quality workerem.
Broker běží v samostatném procesu nad vlastní DB a Unix socketem. Je skutečně ukončen
`SIGKILL` a znovu spuštěn nad zachovanými daty. Výsledky runneru se nenahrazují ani neimportují.

| Okamžik pádu | Očekávaný výsledek po restartu | Python | TypeScript |
|---|---|---|---|
| B7 běží, jeho potomek se setsid je prokazatelně spuštěný | Potomek skončí, žádanka přejde na interrupted, nevznikne run ani další implementační úkol | PASS | PASS |
| B7 dokončen s PASS, koordinátor ještě run nepřevzal | Zachová se právě jeden run a jedna žádanka, první krok je done, další úkol vznikne právě jednou a čeká na lidské povolení zápisu | PASS | PASS |

Každý scénář ověřuje integritu DB a cizí klíče, identitu původní žádanky a přesný počet
uložených runů. Opakované sweepy nesmějí vytvořit novou B7 žádanku nebo opakovat první úkol.
Při přerušení se netvrdí PASS; při dokončení musí skutečný veřejný B7 výsledek být PASS.

Plán, implementace a review mají syntetické role. Git změnu a verdikt zadává fixture,
nikoli model. Sweepy koordinátora řídí test přes `_coordinator_sweep()` kvůli přesnému
umístění pádu; neověřuje se periodický sweeper `broker.main()` ani pád uvnitř sweep transakce.
Testovaný broker používá skutečný socket, RPC, obnovu fronty a quality worker.

## Ověření

- První úplný E2E běh: **4 PASS, 36 deselected, 43,13 s**.
- Finální podoba testu: **4 PASS, 36 deselected, 46,59 s**. Změna mezi běhy pouze
  zpřehlednila očekávaný počet runů z booleovské hodnoty na explicitní 0/1.
- Navazující regrese: **187 PASS, 1 SKIP, 88,94 s** – `test_coordinator`,
  `test_coordinator_dispatch`, `test_coordinator_pilot`, `test_quality_queue`, `test_broker`,
  `test_source_size`. SKIP je dřívější pozitivní pilot vyžadující opt-in scope.
- Ruff nad novým testem a `git diff --check`: PASS.

První pokus nového testu správně odhalil chybějící `viewer` v jeho RPC `jobs()`;
opraveno volání testu, pravidla brokeru beze změny. První regresní běh uvnitř pracovního
sandboxu skončil 10 FAIL a 16 ERROR při zakázaném bind Unix socketů (`EPERM`). Stejná sada
pak výše uvedeným výsledkem prošla mimo tento sandbox. Nejde o diagnostiku příčiny starého run 77.

E2E běží v dočasné delegované scope: 2 GiB RAM, 256 procesů, 1 CPU;
runner samostatně omezuje každou namespace na 1 GiB, 128 procesů a 75 % CPU.
Toolchain je místní, bez instalací či sítě: CPython 3.13, systémový Python/Node/npm,
existující TypeScript 5.9.3 s operátorským pinem v každé syntetické politice.
Coverage a CRAP těchto umělých projektů jsou NA; TypeScript typecheck je skutečný PASS.

## Opakování

Z kořene pracovního stromu, s existujícími testovacími závislostmi a TypeScriptem:

```sh
systemd-run --user --scope --unit=agent-lease-quality-e2e-coordinator-crash \
  -p Delegate=yes -p MemoryMax=2G -p MemorySwapMax=0 -p TasksMax=256 -p CPUQuota=100% \
  env PYTHONPATH="$PWD/src" AGENT_LEASE_E2E_TYPESCRIPT=/absolute/path/to/typescript \
  /path/to/test/python scripts/quality_e2e_scope.py tests/test_coordinator_crash.py \
  -k coordinator_sigkill -p no:cacheprovider
```

Místní důkazy jsou v `work/nox-coordinator-crash-20261204/evidence/`:
`e2e.log/xml`, `e2e-final.log/xml`, `cases.json`, `regressions-host.log/xml`;
neúspěšné počáteční pokusy zůstávají v `python.log/xml` a `regressions.log/xml`.
`summary.json` připíná finální výsledky a kontrolu čtyř zachovaných DB. Každá má právě
jednu žádanku; přerušené případy 0 runů, dokončené právě 1. Integrita a cizí klíče jsou v pořádku.
Všechny dočasné E2E scope po skončení ověřeny inactive/dead.

| Doklad | SHA-256 |
|---|---|
| `tests/test_coordinator_crash.py` | `5ef17b7ffb89c1e4f635830d7539b5814d83c9e899aa2acb3bbbac2b61456833` |
| `evidence/e2e-final.log` | `ca41f81e20a44399a6a4253503e8e482dfbeb66a6b12204e16c7f6e18da86a2b` |
| `evidence/regressions-host.log` | `af11f0dd19cab786615c3a642b3c2907d9fcaaaf807dabce712d3428cf0cb42e` |

## Meze

Jsou to čtyři řízené scénáře pádu, nikoli dlouhý náhodný společný chaos koordinátora a B7.
Neověřují skutečné modely Ada/Nox, jejich kvóty ani automatický periodický dispatch.
Bod 16 zůstává částečný. Nové testy samy nenahrazují nezávislé review této změny.
