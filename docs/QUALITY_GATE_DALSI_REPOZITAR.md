# Quality Gate (B7) pro další repozitář – návod

Stav 2. 12. 2026: B7 běží automaticky jen pro `agent-lease-mcp`. Tento návod popisuje, jak připojit další
repozitář (Earth Pulse, LILI, Silikon Manager…). **Kroky 2 a 5 mění konfiguraci operátora, takže je
schvaluje Michal.** Technické podrobnosti a bezpečnostní model jsou v [B7.2 runner](PHASE_B7_2_RUNNER.md).

## 1. Zjistit, co B7 o repozitáři ví (nic se nespouští)

```
agent-lease quality inspect --repo /cesta/k/repu
```

Čte jen commitnuté soubory přesného commitu. Python pozná z `pyproject.toml`, TS/JS z `package.json`
(skripty `test`, `lint`, `typecheck`, `build`, `coverage`). Co nepozná, hlásí jako **SETUP REQUIRED**:
nic nehádá a nic nestahuje.

## 2. Případně commitnout `.agent-lease/quality.toml` do repa

```toml
version = 1
language = "typescript"        # python | typescript | javascript
enabled = true                 # false = repo se z B7 odhlásí
[checks.tests]
command = ["pnpm", "test"]
[checks.lint]
command = ["pnpm", "lint"]
[checks.typecheck]
command = ["pnpm", "typecheck"]
[checks.build]
command = ["pnpm", "build"]
```

Povolené kontroly jsou `tests`, `lint`, `typecheck`, `build` a `coverage`. Povinné jsou tests, lint, build
a security, u TypeScriptu navíc `typecheck`; bez něj vyjde SETUP REQUIRED. Security a CRAP si projekt nastavit nemůže. Příkazy jako `npx`, `bunx`, `npm exec` nebo
`pnpm dlx` jsou zakázané, protože by stahovaly balíčky. Soubor je chráněná cesta: jeho změna vyžaduje
lidské schválení.

## 3. Operátor povolí repozitář (Michal)

V `~/.agent-lease/quality-runner.toml` (0600):

- přidat kanonickou cestu do `repositories`;
- do `[policy_bases]` zapsat plný SHA commitu, který člověk zrevidoval;
- připnout nástroje (`[tools.NAME]` s `path` a `sha256`) a mounty (`python`, `site`, `typescript`,
  `node_modules` s `tree_sha256`). Všechno je jen ke čtení a nic se neinstaluje.

Bez toho `quality check` odmítne běh (fail-closed).

Přijatý dluh se dá nastavit pro každý repozitář zvlášť; tabulka má přednost před společnou hodnotou nahoře.
Nový projekt má začínat na nule, jinak zdědí dluh Agent Lease:

```toml
[repository_limits."/cesta/k/repu"]
crap_accepted_review = 0
sast_accepted_review = 0
```

## 4. Ruční kontrola

```
agent-lease quality check --repo /cesta --commit <plný SHA> --base <plný SHA>
```

Výsledek: 0 = PASS, 1 = FAIL, 2 = REVIEW / SETUP REQUIRED. Uvidíš ho i na stránce **Kvalita** ve webu.

## 5. Automaticky

Při `automatic = true` hooky Stop/release obou agentů po skončení práce zařadí čistý HEAD repozitáře
z `repositories`.

## Poznámky k jednotlivým projektům (odhad, neověřeno během)

| Projekt | Jazyk | Co hlídat |
|---|---|---|
| Silikon Manager | React + Vite + Express (JS/TS) | `node_modules` jako připnutý mount; e2e Playwright v offline sandboxu nepoběží, zůstane mimo B7 |
| Earth Pulse | TS / three.js | limit snímku 2 000 souborů / 64 MiB: velké GLB a textury mohou export odmítnout |
| LILI | Godot / GDScript | adaptér neexistuje, takže výsledek bude SETUP REQUIRED / N/A; nepřipojovat bez nového adaptéru |

## Když něco selže

- **SETUP REQUIRED:** doplnit `quality.toml` nebo piny nástrojů (krok 2 nebo 3).
- **REVIEW u security:** commit nemá vlastní schválené review B6. Je to správně, ne chyba.
- **Vypnutí:** `enabled = false` v repu, nebo odebrat repo z `repositories`. Rollback je odebrání řádku.
