# B7 run 77 – vyšetření nestability, 4. 12. 2026 (Nox)

**Závěr: původní selhání se nepodařilo reprodukovat, příčina zůstává otevřená.**
Žádná oprava zdrojového kódu ani změna timeoutů nebyla provedena. Úspěšné opakování
není důkazem odstranění závady. Michal přímo zadal vyšetření po dokončení 24h chaosu.

## Co lze ověřit zpětně

Run 77 na `c9106cb295315c531f2b1819f328edd9b62420a9` skončil FAIL:
sdílený příkaz tests/coverage měl exit 1 po 313,371 s, výstup 3068 bajtů,
SHA-256 `fe6747ea9dc463c4b0581dcb381f67d7ae9d712c844258f8c0956235065db00d`.
Runner neoznačil timeout, přerušení ani překročení limitu výstupu. Lint a build prošly.
Není tím vyloučen timeout nebo problém prostředků uvnitř některého testu.

Run 78 měl tests/coverage PASS po 358,624 s, coverage 82,57 %, celkově REVIEW
kvůli nezávislému B6. Stavy a metriky se nezměnily žádnou dodatečnou úpravou DB.

Z uložených `evidence_json` obou běhů jsou shodné: commit, base commit,
config digest, policy base a celý záznam sandboxu včetně hash politiky a limitů.
Nasazené `quality_runner.py`, `quality_collect.py` a `quality_namespace.py` jsou
bajtově shodné s uvedeným commitem. To neověřuje shodu tehdejší zátěže hostitele
ani všech proměnlivých podmínek uvnitř testů.

`supervise()` stdout pouze průběžně hashuje a počítá, raw bajty neukládá.
`quality_log()` zveřejňuje jen procesová metadata. Původní název selhavšího testu
a traceback proto nejsou zpětně dostupné. Omezený dotaz do journalu brokeru a jádra
pro 04:37–04:44 CET nevrátil záznamy; není to důkaz nepřítomnosti chyby prostředků.

## Nové izolované ověření

Snapshot byl exportován z přesného `c9106cb` existujícím `export_snapshot()`.
Diagnostika znovu používá `load_policy()`, `sandbox_argv()`, cgroup watchdog
a úklid skupiny. Používá stejné připnuté Python/site a stejný příkaz
`python .agent-lease/coverage_pipeline.py`. Každý běh má vlastní namespace/tmpfs.
Celková dočasná scope: 2 GiB RAM, 256 procesů, 100 % CPU; podskupina příkazu:
1 GiB RAM, 128 procesů, 75 % CPU. Čte živou pauzu a respektuje quality-lock/launch-gate.
Výstup je pouze v soukromém souboru 0600 mimo projektovou namespace, nikoli v B7 API.

| Běh | Rozsah | Výsledek |
|---|---|---|
| `full-01` | Celá původní sada pod coverage | 1276 PASS, 77 SKIP, 1 XFAIL; 352,19 s; exit 0 |
| `targeted-01` | 20× původní soubor `test_acceptance_scenarios.py` | 60 PASS; 158,82 s; exit 0 |

Targeted běh přidává pomocí `PYTEST_ADDOPTS` volbu `--keep-duplicates` a dvacet
explicitních cest k témuž souboru; původní wrapper, testy a jejich timeouty zůstávají
beze změny. Prověřuje FIFO checkpoint, uvolnění vlastního nájmu a odmítnutí B7 důkazu
jiného SHA. Podezření na malou rezervu timeoutu FIFO 0,8 s se těmito běhy nepotvrdilo.

Oba výsledky mají `cleanup_verified=true`. Obě dočasné scope skončily inactive/dead.
Nejde o nové uložené B7 runy ani o modelovou akceptaci. Živé služby a politika nebyly měněny.

## Místní doklady

Kořen: `/home/buggy1111/dev/work/nox-b7-flake-20261204/`.

| Soubor | SHA-256 |
|---|---|
| `full-01/pytest-full.log` | `2759f6413232cffc412f5cd05e3607c3c17d91c2f3382292c30a2f97df9f35b8` |
| `targeted-01/pytest-full.log` | `a1e2c57388bf4039b02b7786abd0205a10d2d74f5ebe75676780401d5eefc775` |
| `comparison.json` | `06d00927b9912a38bc047858f7325b3ad695b4704eb79594715b62f6a2f20a4a` |
| `diagnose_namespace.py` | `7d69caf2687e421e473a1a9d00f884d2818120fba183316adc3c70e238b245db` |

`evidence.json` obsahuje souhrny a hashe. `full-summary.json` u každého běhu potvrzuje
exit a úklid. Lokální diagnostický helper je upravená kopie předchozí diagnostiky
z `work/nox-handoff-20261204/diagnose_namespace.py`, není součástí produkčního runneru.

Další oprava má vycházet z konkrétního reprodukovaného FAIL s privátním tracebackem.
Není doložen důvod měnit timeouty ani opakovat celé sady bez nové hypotézy.
