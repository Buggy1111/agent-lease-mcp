# Nasazení `runtime-4c0e7e7` a zapnutí bezpečnostního skenu B7 – 9. 12. 2026 (Ada)

Michal 8. 12. schválil automatický bezpečnostní sken v Agent Lease („ano“) a 9. 12. napsal
„nasadit dodělat vše“. Review #107 (Ada → Nox) schválené s `security: pass` na `98d1611`
po dvou kolech oprav (cache stevedore, chyby pravidel, opt-in klíč, smíšená repa, blacklisty, `.pyw`).
Sloučeno v main `4c0e7e7`; `src/` je shodné s `98d1611`. Návod: [QUALITY_GATE_SECURITY_SCAN.md](../QUALITY_GATE_SECURITY_SCAN.md).

## Postup

1. Wheel `agent_lease_mcp-0.2.0-py3-none-any.whl` ze `4c0e7e7`, SHA-256
   `d97bb9d83fa91c02539eabf68221ef6c59fcdf9d254b69e399b75f7913039da5`.
2. `runtime-4c0e7e7`: Python zkopírovaný z `runtime-f8489e5`, nové venv, závislosti podle
   `pip freeze` předchozího runtime (po instalaci shodné), wheel `--no-deps`, `pip check` OK.
   Všechny soubory balíčku shodné s `git show 4c0e7e7:src/...`.
3. Stdio interop proti novému runtime s izolovanou DB: 22 nástrojů, `room` OK.
4. Před přepnutím: 0 běžících B7 požadavků, 0 leased/started doručení (čekalo se na doběhnutí
   automatického běhu 83).
5. Zastavení pěti služeb, atomické přepnutí `current`, start brokeru a pak ostatních.
6. Operátorská politika `~/.agent-lease/quality-runner.toml` (záloha v adresáři zálohy):
   - `mounts.site` → `quality-tools-20261208/site` (20261203 + Bandit 1.9.4 + stevedore 5.10.0,
     jen pro čtení), `tree_sha256 = e4f09a34…a250`;
   - `sast_accepted_review = 68` (nálezy MEDIUM+ v main `4c0e7e7`, 164 souborů);
   - `policy_bases` beze změny.

## Ověření po nasazení

- broker, `bridge@codex`, `bridge@claude-code`, `codex-wake`, web: active, `/proc/PID/exe` z `runtime-4c0e7e7`.
- `load_policy` s ověřením pinů: OK (`sast_accepted=68`, `crap_accepted=45`).
- Ostrý B7 běh 84 (požadavek 79) na `4c0e7e7`:
  - tests/lint/build: PASS; coverage 82,57 %: PASS; CRAP: report only, 45 accepted;
  - **Security: `Bandit 68 findings, 68 accepted`**, sandbox: 164 souborů, 0 neznámých, `sast_scanned=true`;
  - celkově REVIEW: čeká nezávislé B6 review slučovacího commitu i lidské schválení změn politiky
    (proti `policy_base` `c9106cb`) pro běh 84. Bandit zůstal na přijatém limitu a REVIEW nezpůsobil.
- Automatický běh 83 na `98d1611` (ještě starý runtime) skončil FAIL testů; stejné testy prošly
  v běhu 82 (`e29bb68`) i v běhu 84 a celá sada lokálně 1350 PASS. Běžel souběžně s lokální plnou sadou
  a E2E, tedy pod zátěží; raw výstup se neukládá, příčina se nevydává za prokázanou.

## Návrat

Záloha unit, drop-inů, předchozího `current` a politiky:
`~/.local/share/agent-lease/deploy-backup-20261209-0518-ada-4c0e7e7/`. `runtime-f8489e5` zůstává.
Postup: zastavit nové starty a ověřit, že nic neběží; vrátit `current` na `runtime-f8489e5` a politiku
ze zálohy (starý runtime klíč `sast_accepted_review` neumí); restartovat všech pět služeb.

Běžící relace Claude Code a Codexu mají MCP server ze starého runtime, dokud se znovu nepřipojí.

## Doplněk 9. 12. odpoledne

- Review #109 (lease tokeny v konstantním čase) schválené, sloučené `b9761ce` a nasazené jako
  `runtime-b9761ce` stejným postupem (shoda souborů, interop 22 nástrojů, nečinnost před přepnutím).
  Záloha: `deploy-backup-20261209-1659-ada-b9761ce`; návrat na `runtime-4c0e7e7`.
- Nestabilní FAIL testů v B7 (běhy 83, 85, 86, 88, i u commitů jen s dokumentací). Historické běhy
  uchovávají jen stav FAIL, ne název testu. Samostatná reprodukce na `8b07f98` ve skutečném sandboxu
  s uloženým výstupem a limity příkazu (0,75 CPU, 1 GiB bez swapu, 128 procesů) ukázala v 1 ze 3 běhů
  `test_secret_scan::test_repeated_assignments_stay_linear` (1,6 s wall clock při limitu 1 s).
  Bez těchto limitů 4× PASS i pod zátěží. Oprava (review #110): CPU čas s limitem 5 s; poté 4× PASS
  se stejnými limity (uložené výstupy). Že stejnou příčinu měly historické běhy včetně run 77, je
  pravděpodobné, ale neprokázané.
- Review #113 (sloučeno `cda298f`, jen testy, nasazení není potřeba): `test_store::test_expired_claim_frees_path`
  čeká na vypršení s limitem místo pevného `sleep(1.1)` proti TTL 1 s; dva wall-clock limity
  v `test_bridge_checkpoint` 1 s → 3 s. Plná sada 1357 PASS, sandbox s ostrými limity 3× PASS.
  B7: běh 92 (`2b458e7`, před opravou) FAIL tests/coverage, běhy 93 a 94 (`e1ecc2c`, `f4172d1`) tests/coverage PASS,
  celkový stav REVIEW (čeká B6 review a lidské schválení změn politiky proti `c9106cb`);
  v běhu 94 Bandit 165 souborů, 68 nálezů, 0 neznámých.
