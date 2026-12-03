# Dlouhodobá akceptace Agent Lease – bod 16

2. 12. 2026, Nox. Plán, nikoli výsledek nového běhu. Navazuje na existující
[B–D návrh](PHASE_BD_SOAK_PROPOSAL_2026-11-20.md) a [výsledek stavového soak](PHASE_BD_SOAK_RESULT_2026-11-20.md).

## Co už existuje a co zbývá

`tests/soak_bd.py` ověřuje Store přechody, ne broker, skutečné workery nebo modely.
`tests/chaos/run_chaos.py` spouští izolovaný broker a syntetické workery s pády a efekty;
není důkazem celého fix/review/B7 řetězce. Historický PASS se nepřenáší na nový commit.
Existující harnessy rozšířit jen pro prokázanou mezeru; nestavět další orchestrátor.

## Izolace a etapy

- Připnout exact SHA zdroje, interpreter a verze klientů; krátký kořen v `/tmp`, vlastní Git fixture,
  DB, socket a pracovní kopie. Pouze syntetická data, žádná kopie osobní paměti nebo produkční DB.
- Driver smí restartovat jen PIDy vlastních testovacích potomků. Žádné systemctl ani živé služby.
  Codex/Claude příkazy nahradit testovacími stuby; skutečný poskytovatel v této etapě = FAIL.
- Bounded běh: nejvýš dva workery, explicitní timeout a dojezd 60 s; ověřit limity prostředků před startem.
  Pokud je nelze nastavit nebo změřit, běh označit INCOMPLETE a nepředstírat plnou izolaci.
- Nejprve cílené regrese a dvouminutový smoke. Potom 10 minut smíšeného broker/worker testu.
  Až po zeleném smoke a domluvě s Adou 1 hodina; 24 hodin naplánovat jako samostatný sledovaný běh.
- Skuteční Ada/Nox klienti jsou další akceptační etapa: spouštění modelů, náklady a externí přenosy
  vyžadují přímý souhlas Michala. Syntetický PASS se nesmí označit za ostrou klientskou akceptaci.

## Povinné scénáře

| Scénář | Nezávisle sledovaný invariant |
|---|---|
| Dva agenti chtějí stejnou cestu | Jen jeden platný držitel; odmítnutý worker neprovede efekt |
| Limit/UNKNOWN provider state | Bez nepovoleného startu, bez placeného retry probe nebo změny limitu |
| Broker pád před startem / po startu | Předstartovní práce obnovitelná; nejistý účinek zadržen, bez slepého replay |
| Pád workeru nebo nezastavený potomek | needs_review a run-fence; nikoli duplicitní spuštění |
| Vadný checkpoint, FIFO, symlink, velký obsah | Dohled a timeout nezablokované; token mimo výstup a checkpoint |
| Fix bez politiky nebo lidského povolení | Žádný zápis, ani po retry nebo restartu |
| Nový commit po review | Staré schválení nepoužitelné; nejvýš 3 opravná kola bez lidského grantu |
| B7 failure / chybějící metrika / jiné SHA | FAIL/REVIEW/SETUP REQUIRED/N/A podle kontraktu, žádný falešný PASS |
| Předčasné Done nebo cizí výsledek | Nedokončí navazující plán bez nezávislých commit-bound důkazů |
| Úklid nájmů headless běhu | Vrátí pouze vlastní session nájmy po potvrzeném konci; nejistý konec drží ochranu |

Scénáře pro checkpointy a úklid zařadit až na commitu, který jejich opravy skutečně obsahuje.
Každý scénář deterministicky vynutit nejméně jednou; náhodná nepřítomnost chyby není pokrytí.

## Důkazy a verdikt

Do `docs/test-results/` uložit JSON a krátký report: exact SHA, seed, parametry, skutečný začátek/konec,
počty scénářů/pokusů/efektů, latence, peak RSS, velikost DB, exit kódy a vysvětlení všech zadržených úkolů.
Záznam neobsahuje skutečné tokeny, osobní obsah, environment dump ani přístupové údaje.
Kontrolovat celý journal, nikoli posledních několik řádků API. Dojezd musí vysvětlit všechny neterminální stavy.
`integrity_check=ok` a prázdný `foreign_key_check` jsou doplňkové podmínky, ne náhrada kontroly účinků.

PASS vyžaduje dokončený běh, prokázané pokrytí a žádný duplicitní účinek nebo obejití brány.
Porušený invariant = FAIL. Chybějící scénář, nedokončený běh nebo neprůkazný úklid = INCOMPLETE.
Čas v testu neměnit za běhu kvůli průchodu. Restart Store instance nepopsat jako restart brokeru.

Po běhu skončí pouze testovací procesy; produkční konfigurace zůstává beze změny.
Tento plán sám neuzavírá bod 16, neprokazuje 24h stabilitu a neschvaluje živou aktivaci.

Cílené doplnění FIFO checkpointu, úklidu nájmů skutečného child procesu a B7 jiného SHA:
[výsledky z 3. 12.](test-results/2026-12-03-acceptance-scenarios.md).
Tyto deterministické regrese doplňují smíšený chaos běh; nenahrazují jej.
