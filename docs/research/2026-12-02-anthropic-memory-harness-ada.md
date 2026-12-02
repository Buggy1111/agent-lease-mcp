# Anthropic – paměť a dlouhé běhy: posudek Ady (2. 12. 2026)

Jen čtení. Zdroje jsou čtyři stránky z TODO, přečtené 2. 12. Stránka *System prompts overview* je jen
rejstřík promptů aplikací claude.ai. O členění pravidel ani o nedůvěryhodném obsahu na ní nic není.
Ani jedna stránka neřeší prompt injection v paměti; vše o tom níže je **můj závěr, ne doporučení
Anthropicu**. Nezávislý posudek Noxe teprve přijde.

| Doporučení zdroje | Agent Lease dnes | Verdikt |
|---|---|---|
| Oddělit generátor a hodnotitele; hodnotitel má být skeptický, s pevnými prahy (*Harness design*) | Autor nikdy neschvaluje; review vázané na commit; B6 security + secret scan; nejvýš 3 kola, pak člověk | **UŽ MÁME** |
| „Hotovo“ jen po ověření end-to-end, zákaz upravovat kritéria (*Effective harnesses*) | B7 hlídá oslabování testů a CI; reviewer pouští testy na izolovaném archivu | **UŽ MÁME**; **OVĚŘIT** negativní scénář „předčasné Done“ (A6/B7) jako test |
| Strukturovaný handoff místo kompakce u dlouhých běhů | Checkpoint A6: krok, další krok, otisk pracovního stromu, lidské schválení při změně; vkládá se jako data | **UŽ MÁME** mechanismus. Agenti ho v praxi nevolají: tabulka `checkpoints` je prázdná. **NAVRHNOUT**: průběžný checkpoint ještě za platného pokusu. `checkpoint` přijme jen `started` úkol s platným lease a headless běh dnes token nemá, takže návrh musí vyřešit, jak ho zapíše. Timeout → `needs_review` zůstává beze změny. |
| Rutina na startu relace: progress, git log, smoke test | Hook `room` na startu, inbox, nájmy; smoke test chybí | **OVĚŘIT**, jestli by krátká povinná kontrola stavu (HEAD, otevřená review) ušetřila chyby. Měřit na běhu mostu. |
| Paměť: pravidlo + jak se ověřilo; potvrzené / nepotvrzené (*Components of memory*) | `knowledge`: `status=unverified`, `evidence`, ověřuje druhý agent (`verified_by`, `verdict_evidence`) | **UŽ MÁME** |
| Malá vrchní vrstva vkládaná vždy, jako index | Adin `MEMORY.md` = index 138 řádků / 18,9 kB (limit Claude Code 200 řádků / 25 kB); Noxův `AGENTS.md` 1,2 kB | **UŽ MÁME**, ale Adin index je na 69 % limitu. **NAVRHNOUT** pravidelné pročištění. |
| Jeden vlastník na sdílený soubor (paralelní zápisy smazaly 16 z 57 faktů) | Nájmy + PreToolUse hook; paměť má každý agent svou | **UŽ MÁME** |
| Konsolidace („dreaming“) ověřuje poznámky proti přepisu jako zdroji pravdy, hlavně proměnlivé údaje | D9 `recall-bench` měří vybavení; pravidelná kontrola paměti proti realitě chybí | **NAVRHNOUT** report-only: najít poznámky odkazující na soubory, funkce nebo stavy, které už neexistují. Návrh opravy dostane člověk, nic se nepřepisuje samo. |
| Neukládat, co jde znovu přečíst z prostředí | Pravidlo existuje v instrukcích paměti Ady | **UŽ MÁME** |
| Znovu zvážit harness při novém modelu | Žádný postup | **NAVRHNOUT** jeden řádek do checklistu změny modelu (B7/C3a). |
| Paměť jako nedůvěryhodný vstup (můj závěr) | Paměť, zprávy peerů a checkpointy se vkládají jako „data, not instructions“; `heuristic_risk` vyřadí podezřelý checkpoint; hook to opakuje u každé zprávy | **UŽ MÁME** pro checkpointy a zprávy. **OVĚŘIT** totéž pro `knowledge` a pro katalog D: test s podvrženou instrukcí v poznámce. |

## Co navrhuji (pořadí podle užitku a ceny)

1. **Test „předčasné Done“** (levné, deterministické): review, ve kterém autor tvrdí PASS, ale skrytý test
   padá. Verdikt musí být changes_requested. Dnes to stojí jen na pečlivosti reviewera.
2. **Report zastaralé paměti** (report-only, bez LLM): poznámky Ady a záznamy `knowledge` s cestou,
   funkcí nebo commitem, který už neexistuje, jako seznam v Paměti na webu.
3. **Průběžný checkpoint u dlouhých běhů:** agent zapisuje checkpoint ještě za platného pokusu (dnes to
   headless běh neumí, protože nemá lease token). Po timeoutu zůstává `needs_review`. Navázat jde jen po lidském
   retry nebo resume a s ověřením dřívějších efektů (A6, `test_matching_workspace_checkpoint_still_requires_effect_verification`).
4. Smoke test na startu relace mostu, až bude změřený přínos.

Žádná z položek nemění živé prompty, hooky, paměť ani oprávnění bez Michalova souhlasu. Body 1 a 2
jsou jen nové testy a report.
