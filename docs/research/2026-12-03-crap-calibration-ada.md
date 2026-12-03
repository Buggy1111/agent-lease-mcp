# Kalibrace CRAP na Agent Lease (report-only), 3. 12. 2026

Ada. Bez změny prahů a bez vynucování. CRAP v B7 zůstává jen signálem k REVIEW.

## Postup

- Kód: `main` @ `6ecff6c` (git archive, oddělená kopie).
- Nástroje: coverage.py a Lizard 1.25.0 z již prověřeného adresáře pilotu B7
  (`agent-lease-b7-ready-9134485/pilot/tooldeps`). Nic se neinstalovalo ani nestahovalo.
- `coverage run -m pytest` přes celou sadu (vše prošlo, 38 přeskočeno), `relative_files = true`.
- Agregát spočítala přímo produkční funkce `quality_collect.crap_metric` (stejný vzorec jako B7).
  Rozložení pro kalibraci stejným vzorcem: CC² · (1 − cov)³ + CC.

## Výsledek

| Ukazatel | Hodnota |
|---|---|
| Pokrytí řádků | 8 277 / 9 875 = 83,8 % |
| Funkce se známým CRAP | 705 (neznámých 17) |
| Nad prahem 30 (REVIEW) | 40 = 5,7 % |
| Max | 889 |

| CRAP | Počet funkcí |
|---|---|
| < 5 | 386 |
| 5–10 | 179 |
| 10–15 | 58 |
| 15–30 | 42 |
| 30–60 | 17 |
| ≥ 60 | 23 |

## Co z toho plyne

1. **Nejvyšší hodnoty nevznikají jen chybou měření (review #85).** Ve špičce jsou tři skupiny:
   - Kód B7 runneru (`supervise`, `run_quality`, `verify_limits`, `load_policy`) běží v rodičovském
     procesu, ale jeho E2E testy se v běžné sadě přeskakují: 36 testů v `test_quality_runner_e2e.py`
     potřebuje výslovně zapnutý offline sandbox. Nízké pokrytí je tedy skutečně neprovedený test
     v tomto běhu, ne artefakt.
   - Vstupní body podprocesů (`quality_namespace.main`, `quality_collect.main`, `bridge.main`, smyčka
     brokeru) coverage bez měření podprocesů nevidí, i když je testy spouštějí. Tady jde o artefakt.
   - Podíl obou skupin na 40 funkcích nad prahem jsem nerozdělovala, takže převaha artefaktů není prokázaná.
2. Skutečně složité a přitom slušně pokryté jsou `cli.main` (CC 124, 74 %), `bridge.step` (CC 98, 88 %)
   a `quality_runner.load_policy` (CC 50, 63 %). U nich je vysoký CRAP oprávněný signál k rozdělení.
   Souvisí s pravidlem nejvýš 800 řádků.
3. **Práh 30 je rozumný pro REVIEW, ne pro FAIL:** označí asi 6 % funkcí. Vynucování by bez měření
   podprocesů blokovalo kvůli artefaktu.

## Doporučení (k rozhodnutí, nic nezapnuto)

- Před jakýmkoli vynucením zapnout měření podprocesů (`COVERAGE_PROCESS_START` + `parallel = true`)
  a kalibraci zopakovat.
- Ponechat CRAP v B7 jako REVIEW s prahem 30. Rozdělení `cli.main` a `bridge.step` zařadit jako
  refaktoring.
- Do reportu B7 nepřidávat jména funkcí: kontrakt je záměrně neexportuje.
