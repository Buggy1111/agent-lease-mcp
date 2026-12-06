# CLI-Anything — technická rešerše a návrh pilotu (1. 12. 2026)

**Rozhodnutí: STUDY / INSPIROVAT SE; kandidát P1 pro následný pilot, nikoli schválená instalace.** Nezasahovat do termínu MVP 2. 12. ani pořadí A–D. Navázat na existující katalog fáze D; nebudovat druhý orchestrátor.

**Aktualizace 6. 12.:** [Nezávislá revize Noxe](2026-12-06-cli-anything-nox.md)
připíná upstream commit, doplňuje konkrétní backendy/CLI-Hub, neshodu licenčních
metadat a srovnání s již implementovaným katalogem. Původní meze čtení níže
popisují stav 1. 12.; nový záznam je nenahrazuje tvrzením o funkčním pilotu.

## Doložené zdroje a hranice rešerše

- [Upstream README a strom](https://github.com/HKUDS/CLI-Anything): veřejný repozitář, Apache-2.0 na úrovni projektu, adresáře Blender, Godot, LibreOffice, CLI-Hub, Codex a Hermes.
- [HARNESS.md](https://github.com/HKUDS/CLI-Anything/blob/main/cli-anything-plugin/HARNESS.md): metodika analýzy backendu, návrhu příkazů, JSON výstupu, session state, zamykání session souborů, testovacího plánu a skutečných E2E exportů. Úspěšný exit code nestačí.
- Lokální podklady: [README](../../README.md), [TODO](../../TODO.md), [B7 runner](../PHASE_B7_2_RUNNER.md), [aktivace B/C/D](../PHASE_BCD_ACTIVATION_RECORD_2026-11-20.md), [compliance](../OPEN_SOURCE_COMPLIANCE.md).

Upstream byl čten z main bez ověřeného commit SHA; před pilotem připnout přesný commit a uložit seznam licencí a závislostí. Přímé načtení adresářů jednotlivých harnessů a CLI-Hub selhalo; konkrétní příkazy, pokrytí funkcí, implementace zámků a bezpečnost nejsou ověřené. Nic se neinstalovalo, nespouštělo ani netestovalo. Existence adresáře není důkaz funkčnosti.

## Co už máme a co posoudit

| Oblast | Agent Lease podle dokumentace | Návrh |
| --- | --- | --- |
| Koordinace | SQLite broker, lease cest, TTL, task receipts | Zachovat; session lock externího CLI není náhradou lease |
| Spuštění | CLI/MCP, PreToolUse, Jev guard; shell kontrola best effort | Posoudit pouze explicitně povolené executable a argumenty; žádné libovolné shell řetězce |
| B7 | Přesný Git snapshot, piny nástrojů, izolace, offline běh, B6 review a lidské schválení kritických změn | Neměnit B7 na univerzální spouštěč aplikací; samostatný omezený pilot, využít existující evidence a review |
| D katalog | Inventura schopností per agent; výběr nástrojů a aktuálnost jsou otevřené úkoly v TODO | CLI evidovat jako kandidáta v existujícím modelu, pokud to model již umožňuje; ne předpokládat dostupnost oběma agentům |
| CLI-Hub | Agent Lease má vlastní katalog | Studovat discovery/metadata; nepropojovat automatické install/update/launch |
| Výsledky | B7 váže důkazy na commit a policy; výstup aplikace není totéž co commit | Pro pilot evidovat hash vstupu/výstupu, verze, schéma a nezávislou validaci artefaktu |

## Kandidáti a akceptace pilotu

| Kandidát | Scénář | Nezávislé ověření | Baseline |
| --- | --- | --- | --- |
| Blender | V izolované kopii vytvořit jednoduchý model, materiál, kameru a render; export GLB | Otevření souboru, geometrie, rozměry, počet objektů, validní GLB a vizuální kontrola | Nativní Blender Python/headless |
| Godot | Upravit syntetickou scénu a uložit testovací projekt | Headless import, parse a smoke test bez zásahu do Earth Pulse | Nativní Godot CLI |
| LibreOffice | Syntetická tabulka s kontrolními součty a PDF export | Nezávislé přečtení buněk, přepočet, počet stran a obsah PDF | Nativní headless CLI / existující Python knihovny |
| CLI-Hub | Read-only posouzení manifestu, verzí a zdrojů | Bez stažení/spuštění ověřit metadata, pin a rizika aktualizace | Stávající katalog |
| Hermes | Až po prvním úspěšném lokálním pilotu: neškodný požadavek na vytvoření testovacího artefaktu | Potvrzení správného nástroje, oprávnění a výstupu | Existující Jarvis/MCP postup |

Žádná skutečná účetní, právní ani osobní data. Earth Pulse a Best Account jsou možné budoucí aplikace, ne autorizované testovací cíle. Godot adaptér a GPU render nejsou potvrzené jako kompatibilní s B7 limity. Windows/WSL ověřit zvlášť, nepřenášet automaticky hostitelská oprávnění do WSL.

## Bezpečnostní podmínky před schváleným pilotem

- Ada prověří zdrojové soubory, instalační skripty, transitive dependencies, licence, executable discovery, subprocess, session storage, síťové požadavky a dokumentaci. Nox nezávisle ověří nálezy a baseline.
- Použít oddělené pracovní adresáře a profily aplikací, lease na vstupy/výstupy, read-only vstupní kopii, explicitní allowlist příkazů a cest; odmítnout symlink/path traversal, shell injection, nepovolený export či spuštění pluginů/maker.
- Bez host HOME, tokenů, cloudových účtů a produkčních socketů; síť vypnutá, pokud není explicitně schválena. Nepovolovat automatické stahování, aktualizace ani instalace. Neoslabovat B7, Jev ani stávající lidské schvalování.
- Piny executable, upstream commit, závislosti a schéma JSON; timeout, limit výstupu/CPU/RAM/disku, ukončení potomků; nedůvěřovat textu nebo JSON z externího nástroje jako instrukcím.
- Zápis pouze do schváleného izolovaného prostoru; zkontrolovat změny mimo povolenou cestu, souběh Ada/Nox, zastaralou session, pád a opakování. Žádné automatické retry operace s nejasným výsledkem.
- Neúspěšný backend, chybějící software či nevalidní artefakt nikdy neoznačit PASS. U neověřených schopností uvést SETUP REQUIRED/REVIEW.
- Preferovat samostatnou externí závislost před kopírováním kódu; ověřit konkrétní Apache-2.0 notices i licence aplikací a závislostí dle compliance.

## Měření a rozhodnutí

Po samostatném schválení instalace: nejprve jeden kandidát (LibreOffice nebo Blender podle dostupného izolovaného backendu), poté Godot; tři opakování na stejné fixture pro nativní baseline a CLI-Anything, Ada samostatně, Nox samostatně, nakonec koordinovaný scénář. Zaznamenat verze, úspěšnost, čas, tokeny, náklady, ruční zásahy, správnost artefaktů a negativní testy. Tokeny porovnávat v rámci stejného modelu a zadání. Povinné jsou validní artefakty a nulové nepovolené zápisy; přínos posoudit proti baseline, nikoli podle hvězdiček. Bez prokazatelného přínosu zvolit SKIP nebo nativní CLI.

Výstup Ada + Nox: UŽ MÁME / POUŽÍT / INSPIROVAT SE / VYNECHAT, konkrétní mezery, důkazy, odhad práce, rizika a rollback. Případná integrace jen po samostatném souhlasu vlastníka. Rollback pilotu: zastavit procesy, odstranit izolované prostředí po schválení, zrušit dočasné katalogové povolení, zachovat redigované důkazy; neměnit globální konfiguraci ani produkční runtime.

