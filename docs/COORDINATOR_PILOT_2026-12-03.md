# Izolovaný pilot koordinátora

3. 12. 2026, Nox. Testovaný kód `c375d7003e2bb46f47dc52175c7c769c43a0ebac`,
základ `f8cddae28683c8a43e7108ad448563619faaa1b9` (schválené kroky 1+2).
Michal přímo potvrdil souhlas s dočasnou omezenou uživatelskou scope.
Živá místnost, její identity, politiky ani služby nebyly změněny.

## Výsledek

**2 PASS, 36 deselected, 7,91 s.** Vybrány oba scénáře `test_coordinator_broker_pilot`;
stávající kompletní sada B7 E2E nebyla tímto příkazem spouštěna.

Navazující regrese: **240 PASS, 1 SKIP, 63,19 s** (`test_coordinator_pilot`, `test_coordinator_dispatch`,
`test_coordinator`, `test_fix_loop`, `test_broker`, `test_quality_queue`, `test_store`, `test_source_size`).
SKIP je pozitivní pilot mimo výslovně zapnutou E2E scope; jeho skutečný výsledek je uveden výše.
Ruff `check src tests` a `git diff --check`: PASS.

Negativní scénář bez operátorské politiky B7 nevytvoří kontrolu ani druhý úkol a neoznačí plán za hotový.
Pozitivní scénář používá umělé Git repo, samostatnou SQLite DB, skutečný privátní Unix socket,
broker RPC a běžný quality worker. Dva kroky dokončí skutečné B7 příkazy v bwrap sandboxu;
žádný collector, výsledek příkazu ani PASS se nenahrazuje nebo neimportuje.

| Krok | Commit v umělém repu | B7 žádanka / review | Stav |
|---|---|---|---|
| 1 | `01a2a7986c480ee607c3080a719b9109718d2700` | 1 / 1 | executed, completed, PASS |
| 2 | `279bf8ace376a89e0ace8970794b5d16174b61bb` | 2 / 2 | executed, completed, PASS |

Oba běhy: unittest, syntax/bytecode kontrola a build PASS, security PASS;
typecheck, coverage a CRAP jsou NA, nikoli naměřený PASS.
Hash B7 politiky: `42bafcc131a70ff2065e4770ca3a4ec76258dae43567149cf3a7b4fd7e4baae4`.
Skutečné limity: 2 GiB, 256 procesů, 1 CPU; síť pouze loopback.

Broker se mezi kroky řádně zastaví a znovu vytvoří nad stejnou DB. Druhý implementační úkol
vychází z prvního přijatého commitu; review/B7 zůstávají kumulativní proti původnímu základu.
Po dokončení nový Store a sweep najdou `done`, přesně dvě B7 žádanky a žádný nový krok.
Read-only review po převzetí nezíská nájem repozitáře; opraven nit z #87.

Pilot běžel v `agent-lease-quality-e2e-coordinator-nox-20261203-0552.scope`.
Po skončení: `LoadState=not-found`, `ActiveState=inactive`, `SubState=dead`.

## Opakování

Z kořene repozitáře, s interpreterem obsahujícím testovací závislosti a po souhlasu s testovací scope:

```sh
systemd-run --user --scope --unit=agent-lease-quality-e2e-coordinator-pilot \
  -p Delegate=yes -p MemoryMax=2G -p TasksMax=256 -p CPUQuota=100% \
  env PYTHONPATH="$PWD/src" \
  /home/buggy1111/.local/share/agent-lease/testvenv313/bin/python \
  scripts/quality_e2e_scope.py tests/test_coordinator_pilot.py -k coordinator -p no:cacheprovider
```

Předchozí pokus správně vykázal B7 FAIL kvůli importu v umělém unittest projektu.
Fixture nyní výslovně přidává kořen projektu do `sys.path`, stejně jako stávající B7 E2E.
Opraven byl pouze testovací projekt; sandbox ani rozhodování o výsledku se nezměnily.

## Meze důkazu

Autor, recenzent a lidské povolení jsou role hrané testem. Git změnu provede deterministická fixture,
nikoli model nebo fix runner. Sweep volá test přímo; restart je restart serveru a workeru v testovacím
procesu, nikoli SIGKILL produkčního brokeru. Pilot nepředstavuje nezávislé review tohoto kódu,
modelovou akceptaci obou klientů ani 24h soak. Živé zapnutí zůstává samostatně schvalovaným krokem.
