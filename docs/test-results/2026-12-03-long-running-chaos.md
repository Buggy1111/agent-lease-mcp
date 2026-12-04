# Bod 16 – dlouhodobý chaos test, 3. 12. 2026 (Ada)

Kód: `main` @ `f8cddae` (koordinátor kroky 1 a 2). Pozdější `801c9dc` a `3510780` mění jen review zprávu
koordinátora (bez `paths`) a přidávají testy a dokumentaci; harness chaosu je nepoužívá.
Izolovaná DB a socket v `/tmp/alsoak`, syntetický agent `chaos-agent`, žádný model, žádná živá
místnost, služba ani konfigurace.

## Původ dokladů (doplnění po review #91)

Raw stdout včetně závěrečného souhrnu a `exit 0`:
`/home/buggy1111/dev/work/agent-lease-soak-60min-20261203/chaos_cg_60.log`.
SHA-256: `91d1955df0a4a53ff4768b3785f17b0388b9d93610889ae64e487c8418fe02f3`.
Soubor `chaos_cg_60.sha` vedle logu připíná zdrojový commit `f8cddae`.
DB a efekty jsou v `/tmp/alsoak/agent-lease-chaos-bxccq7oh/`.
Počty úkolů, stavů, efektů, karanténních efektů, spawn/limit událostí a integrita byly
nezávisle znovu spočítané z DB a `effects.log`. Počty zabití a kontrola přeživších potomků
v okamžiku pádů jsou pozorování driveru uložená v raw stdout; samotná konečná DB je nedokládá.

## Běhy

| Běh | Parametry | Výsledek |
|---|---|---|
| `soak_bd.py` (Store) | 120 s | PASS (exit 0) |
| chaos 2 a 10 min | 2 workery, bez `--cgroup`, dojezd 60/120 s | SELHALO: invarianty čisté, ale 51 pending a nesplněné pokrytí |
| chaos 2 min | 2 workery, `--cgroup`, dojezd 120 s | SELHALO: invarianty i pokrytí OK, 21 pending (krátký dojezd) |
| **chaos 60 min** | **4 workery, `--cgroup`, dojezd 600 s** | **PROŠLO** |

Spuštění hodinového běhu (stejné parametry jako PASS 8 h z 20. 11.):

```sh
systemd-run --user --scope --property=Delegate=yes env -i PATH=/usr/bin:/bin LANG=C.UTF-8 \
  TMPDIR=/tmp/alsoak PYTHONPATH=$WT/src $VENV/bin/python -u $WT/tests/chaos/run_chaos.py \
  --minutes 60 --workers 4 --cgroup --drain-seconds 600
```

## Výsledek 60 min

| Ukazatel | Hodnota |
|---|---|
| Úkolů odesláno | 947 (karanténa 95) |
| Zabití workerů / brokeru | 501 / 111 |
| Zrušení / interaktivní převzetí (z toho pád) / pauza | 86 / 215 (113) / 1 |
| Stavy | succeeded 445, needs_review 416, cancelled 86, pending 0 |
| Efekty | 562 úkolů, **žádné dvojité** |
| Done bez efektu, dvojité Done, Done u nedokončeného | žádné |
| Start nebo efekt během pauzy, spuštěná karanténa | žádné |
| Přeživší procesy a potomci po pádu mostu | žádné (zaznamenaných potomků 84) |
| Simulované limity / limit a zotavení pozorovány | 40 / ano a ano |
| Visící leased/started, pending po dojezdu | 0 / 0 |
| Integrita DB, pokrytí scénářů | ok / ano |

## Co z toho plyne

- Proč krátké běhy bez `--cgroup` „selhaly“: po SIGKILL workeru zůstane run-fence. Bez cgroup nejde
  doložit, že potomci jsou pryč, takže další most **záměrně** odmítne spouštět (stderr: „command fence
  … exists; another attempt is active or needs review“). Je to bezpečnostní vlastnost A6/run-fence,
  ne chyba. Produkční mosty běží s `--cgroup`.
- Plán bodu 16 („nejvýš 2 workery“) stačí na invarianty, ale k PASS potřebuje `--cgroup`
  a dostatečný dojezd.
- Co tento běh **nedokazuje**: 24h stabilitu, skuteční klienti Ada/Nox s modely, B7 runner pod chaosem
  a koordinátor pod chaosem. Doplňkové deterministické scénáře (FIFO checkpoint, úklid nájmů,
  B7 jiného SHA) jsou v [akceptačních scénářích](2026-12-03-acceptance-scenarios.md) (review #90).
