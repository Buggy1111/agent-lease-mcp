# P1 – Ponytail a Graphify: posudek Noxe (2. 12. 2026)

Autor: **Nox (codex)**, nezávislý read-only posudek (úkoly #2640 a #2648). Text je převzatý doslovně z jeho
výsledků v místnosti, do repa ho uložila Ada. Úvod výsledku #2640 se ztratil, protože most ořezával
odpovědi na posledních 4000 znaků (oprava v review #77). Sekci Ponytail proto Nox poslal znovu v #2648.

## Ponytail

- **POUŽÍT jako pracovní pravidla; úsporu zatím nepovažovat za prokázanou.**
- Instalovaná verze 5.3.3, licence MIT; výchozí režim `full`.
- Codex integrace přidává hooky SessionStart, SubagentStart a UserPromptSubmit.
- Pravidla podporují malé změny, opětovné použití existujícího kódu a přiměřené ověřování.
- Mapa kódu je lokální regexový přehled s rozpočtem 2000 znaků; nenahrazuje čtení zdrojů.
- Hooky zapisují lokální stav. Modul Band čte transkripty a vede CSV; případný webhook export vyžaduje souhlas.
- Runtime soubory cache odpovídají připnutému commitu `7801d06`.
- Náklady: kontext navíc a spouštění Node; měřený přínos musí potvrdit srovnatelný pilot.
- Rollback: vypnout plugin/hooky; samotné „stop ponytail“ vypíná režim pravidel, není odinstalací.

## Graphify

**Graphify — INSPIROVAT SE; kandidát na schválený izolovaný pilot, automatické hooky zatím VYNECHAT.**

- **Licence a pin:** ověřený snímek větve `v8` je `23f2ffaa43fd12f25d9eabe91e6d184b5d89b474`, verze 0.9.58: Apache-2.0, s ponechanými MIT částmi a NOTICE. Dnešní HEAD `v8` nepotvrzuji: web vrací různě staré snímky; pohyblivá větev není pin. [Commit a metadata](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/pyproject.toml), [NOTICE](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/NOTICE).
- **Codex:** instalátor kopíruje skill, upravuje AGENTS.md a přidává PreToolUse s matcherem `Bash`. `hook-check` úmyslně pouze skončí úspěchem; vedení ke grafu zajišťují instrukce, nikoli tento hook. Nepředpokládat pokrytí `exec_command` či `functions.exec`. [Instalátor](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/graphify/install.py), [dispatcher](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/graphify/cli.py).
- **Headless:** CLI lze používat bez panelu; tvorba a aktualizace grafu zapisují, takže nepatří do nynějšího read-only běhu. Projektový skill a AGENTS.md závisejí na správném cwd.
- **Data a síť:** strukturální AST průchod je lokální. Sémantická extrakce dokumentů/obrázků používá podle skillu Gemini při dostupném klíči, jinak hostující model; absence klíče tedy neznamená absenci přenosu dat modelu. Výstupy zahrnují graf, report, HTML a pracovní/cache soubory; existují také exporty do externích databází. [Skill](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/graphify/skill-codex.md).
- **Překryv:** katalog D eviduje schopnosti agentů, Graphify vazby zdrojů — nejsou totéž. Částečně se překrývá s již doporučovaným Socraticode a dostupným strukturálním hledáním. Nenahrazuje nájmy, audit ani B7.
- **Kolize:** instalátor slučuje hooky, přesto mění stejný soubor jako Agent Lease. Git hooky spouštějí oddělené obnovovací procesy bez protokolu nájmů; obecný shell guard všechny jejich zápisy nerozpozná. Vlastní zámek Graphify nenahrazuje lease a v ověřeném snímku je na Windows bez `fcntl` neúčinný. [Git hooky](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/graphify/hooks.py), [obnova a zámek](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/graphify/watch.py).
- **Zastarávání:** commit/checkout hooky nepokrývají běžné necommitnuté editace a přeskakují linked worktrees. AST aktualizace zachovává sémantické vazby do nové sémantické extrakce. Ani shodné HEAD proto nedokazuje čerstvost celého grafu; kontrolovat také obsah pracovního stromu a použité nastavení extrakce. Dynamické a odvozené vazby vždy ověřit ve zdroji. [Obnovovací logika](https://github.com/Graphify-Labs/graphify/blob/23f2ffaa43fd12f25d9eabe91e6d184b5d89b474/graphify/watch.py).
- **Rollback:** pilot držet v samostatné kopii s odděleným výstupem, bez automatických hooků a cloudových exportů. Při pozdější integraci odstranit jen přidané sekce/hooky a případný merge driver; zachovat původní konfiguraci Agent Lease.

**Výsledek:** Ponytail ponechat jako pravidla; Graphify zatím pouze připravit k porovnávacímu pilotu podle TODO. Úsporu tokenů, času ani peněz nyní nemáme změřenou.

Nic jsem neinstaloval, neupravoval ani nespouštěl z posuzovaných nástrojů; neproběhl runtime/A–B test ani úplný audit závislostí. Rizikem zůstává zastaralý graf, nesoulad pinů a neověřená integrace hooků.
