# Řízení vývoje A → B → C → D (bezpečný základ)

**Stav k 6. 12. 2026:** tento soubor popisuje původní ruční pomocný gate
`scripts/phase_gate.py`, nikoli aktuální provozní scheduler. Implementované části
A–D jsou nasazené, B uzavřel Michal 11. 11. a broker má koordinátor plánů.
To neznamená úplné dokončení roadmapy: plný Windows restart, společná modelová
akceptace a rozšířené piloty zbývají. Přesný aktuální seznam je v [TODO](../TODO.md).
Tento dokument neuděluje oprávnění k nasazení ani změně provozních politik.

## Pořadí a podmínky

Použij [roadmapu](AGENT_LEASE_IMPROVEMENTS_ROADMAP.md) jako specifikaci úkolů.
Existující záznamy o testech jsou důkazy pouze v rozsahu, který skutečně pokrývají.
Nepřepisuj historický audit novým tvrzením o dokončení.

- **A:** `phase_a_review` (nezávislá kontrola), `chaos_8h` (aktuální build),
  `windows_wsl_restart` (reálný test na uživatelově PC),
  `process_supervision` (pád bridge + dohled + oddělení potomci),
  `sqlite_fastmcp` (konzistence a migrace), `security` (karanténa, stop,
  izolace oprávnění).
- **B:** `review_state_machine`, `retry_budget`, `diff_security_scan`,
  `routing_and_locks`, následně **B7 `quality_gate_cross_project`** (E2E Python/TS, globální připojení, CRAP pilot, dashboard). Navázání B6 → B7 jen v již schváleném pracovním běhu; dokument není autonomní scheduler.
- **C:** `isolated_worktree`, `repair_loop`, `budget_enforcement`,
  `write_mode_human_approval`. Poslední bod vyžaduje **výslovné schválení**
  uživatele, nikoli domnělé schválení ze samotné roadmapy.
- **D:** `shared_memory`, `operation_modes`, `research_agents`,
  `verified_sources`, `research_budget`. Podrobnosti D1–D7 v roadmapě.

## Použití lokálního gate

```bash
python scripts/phase_gate.py --state .agent-lease-phase.json init
python scripts/phase_gate.py --state .agent-lease-phase.json status
python scripts/phase_gate.py --state .agent-lease-phase.json record chaos_8h docs/test-report.md
# --verified zadat až po skutečném nezávislém ověření
python scripts/phase_gate.py --state .agent-lease-phase.json record chaos_8h docs/test-report.md --verified
python scripts/phase_gate.py --state .agent-lease-phase.json advance
# Jen explicitní rozhodnutí člověka a pouze po ověření všech bran:
python scripts/phase_gate.py --state .agent-lease-phase.json advance --confirm
```

`record` zaznamenává **prohlášení** o ověření; program sám důkaz nečte,
neověřuje GitHub status, nespouští testy a nezná identitu zapisující osoby.
`--confirm` není technicky chráněný lidský podpis. Nejde proto o
bezpečnostní hranici proti agentovi se shellovým přístupem; pouze o
konzervativní mechanismus plánování. Neuděluj agentům pravomoc spustit
`--verified` nebo `--confirm` místo tebe.

Při chybějícím souboru, poškozeném schématu nebo chybějících důkazech postup
selže uzavřeně. Přechod nemění kód, nespouští službu ani neuvolňuje sandbox.

## Co tento pomocný gate neřídí

`phase_gate.py` není propojen s provozní frontou a automaticky neověřuje důkazy
ani nescheduluje práci podle roadmapy. Broker a bridge už mají task leases,
checkpointy, review, smyčky oprav a opt-in koordinátor; není správné je znovu
uvádět jako neimplementované. Viz [koordinátor](COORDINATOR_MVP.md) a
[periodická crash/recovery validace](test-results/2026-12-06-coordinator-b7-periodic.md).
V aktuální místnosti chybí `coordinator.toml`; testované fixture politiky samy
nezapínají živé plány. Zapnutí konkrétních plánů a nasazení patří Michalovi.

Existující broker, nájmy a emergency stop se znovu používají. Nevzniká druhý scheduler.
