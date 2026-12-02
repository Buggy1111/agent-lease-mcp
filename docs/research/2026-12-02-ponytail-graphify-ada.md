# P1 – Ponytail a Graphify: posudek Ady (2. 12. 2026)

Jen čtení. Nic se neinstalovalo, neměnilo ani nespouštělo proti živému stavu. Nezávislý posudek Noxe
teprve přijde. Čísla výrobců jsou **jejich tvrzení**: neověřila jsem je, a TODO výslovně zakazuje slibovat
procento úspory předem.

## Ponytail – UŽ MÁME

| Bod | Zjištění |
|---|---|
| Původ | `DietrichGebert/ponytail`, v Claude Code 5.3.3 @ `96608e078b2d5ea607c5c3b8b5a54d1c1fba6846` (nainstalováno 8. 11.); v Codexu `ponytail@ponytail` zapnutý |
| Licence | MIT (Copyright 2026 DietrichGebert) |
| Co dělá | Hooky `SessionStart`, `SubagentStart` a `UserPromptSubmit` (node) vkládají pravidla „nejmenší úplná změna“ a mapu kódu; level full/lite/ultra |
| Data | Po každém tahu zapisuje řádek do `~/.config/ponytail/band/<projekt>.csv`: cena, tahy, tokeny, testy **a název úkolu, tedy první prompt**. Webhook je prázdný, nic neodchází ze stroje. |
| Headless | Hooky jsou obyčejné příkazy, takže v `claude -p` běží taky. Panel (band) je jen v UI. Mosty tedy Ponytail mají už dnes, bez jakékoli změny. |
| Vlastní benchmark | −53 % řádků, −45 % výstupních tokenů, −26 % ceny, 97 % skrytých kontrol (README benchmarks, 2026-10-07). Nezávislé reprodukce v README hlásí i opak: vyšší procesní náklady u velkých úkolů. |

**Shoda s pravidly Agent Lease:** pravidlo D12 „diff co nejmenší“, Michalovo „do hloubky = ověřit, ne
zvětšovat“ i 800 řádků na soubor jdou stejným směrem. Ponytail výslovně neškrtá validaci, bezpečnost ani testy.
Riziko je jediné: „lazy“ odpovědi se nesmí plést s „neověřeno“. To hlídá B7 a nezávislé review, ne prompt.

**Doporučení:** POUŽÍVAT dál (už běží), nic nepřidávat. Michal by měl vědět, že CSV v
`~/.config/ponytail/band/` obsahuje začátky jeho zadání. Je lokální, ale nepatří do záloh sdílených ven.

## Graphify – INSPIROVAT SE / zatím VYNECHAT

| Bod | Zjištění |
|---|---|
| Původ | `Graphify-Labs/graphify`, větev `v8` @ `d249de367088771edfe9acbc9613583899cafc89` (push 30. 11. 2026); balíček `graphifyy` |
| Licence | Apache-2.0 (kompatibilní s MIT, při převzetí kódu notice; integrace jako CLI nic nepřebírá) |
| Kód | tree-sitter AST, ~40 jazyků, lokálně, bez LLM; hrany `EXTRACTED` / `INFERRED`; `graph.json`, dotazy `query/path/explain` |
| Mimo kód | Dokumenty, PDF a média jdou přes model asistenta nebo API klíč: to už je odesílání obsahu ven |
| Aktualizace | `--update` jen změněné soubory, `graphify watch`; `graphify hook install` dává git hooky post-commit, post-checkout, post-merge a post-rewrite, takže pull s merge i rebase graf obnoví. Mezery zůstávají: necommitnuté editace a linked worktrees (hooky je přeskakují). |
| Hooky v klientech (konfigurace, ne runtime ověření) | Claude Code / CodeBuddy: `hook-guard` před Read/Grep; `GRAPHIFY_HOOK_STRICT=1` umí jednou za relaci **odmítnout** čtení souboru (fail-open, timeout 10 s v install.py). Codex: PreToolUse s matcherem `Bash` volá `hook-check`, který je no-op; ke grafu vedou jen instrukce. Jak se to chová v headless bězích mostů, neověřeno. |
| Komerce | README opakovaně odkazuje na placenou „always-on“ verzi (app.graphify.com). OSS CLI uvádí „no telemetry“. |

**Proč zatím ne:**
1. **Překryv:** Ada má SocratiCode (sémantické hledání + graf závislostí) a Ponytail mapu kódu na startu
   relace. Graphify by byl třetí index téhož.
2. **Kolize hooků:** Agent Lease má PreToolUse hook na nájmy. U Ady by druhý PreToolUse (`hook-guard`)
   Read/Grep přesměroval nebo odmítl; u Noxe je `hook-check` no-op, ale instalátor mění stejný soubor hooků.
   Obojí je změna živých hooků, a ta potřebuje Michalův souhlas.
3. **Zápisy do repa:** git hooky a `graphify-out/` v pracovním stromu. U sdíleného repa s nájmy by se to muselo
   nárokovat a držet mimo commity.
4. **Zastarání:** bez git hooků je po každé změně potřeba `graphify update .`; s hooky zůstávají mezery
   u necommitnuté práce a ve worktrees. Zastaralý graf v kontextu je horší než žádný.

**Co si vzít (INSPIROVAT SE):** značení `EXTRACTED` / `INFERRED` u každé vazby. Stejná myšlenka se hodí
do katalogu D a do paměti: odlišit, co je přečtené, od toho, co je odvozené.

## A/B pilot (TODO P1) – návrh, nespouštět bez schválení

Plný návrh 2×2 podle TODO: bez obou / jen Graphify / jen Ponytail (dnešní stav) / oba. Bez varianty
„jen Graphify“ nejde oddělit vliv Graphify od jeho souhry s Ponytailem. Graphify vždy v izolované kopii
repa (`graphify install --project`, bez git hooků, bez semantic pass). Úlohy: navigace, oprava chyby, refaktoring, více-modulová
změna v kopii agent-lease. 3 opakování, stejný model, metriky ze `task_usage` (tokeny po druzích) a z
Ponytail CSV, plus skryté testy. Rollback: smazat kopii, `uv tool uninstall graphifyy`.
Odhad nákladů: 4 varianty × 4 úlohy × 3 opakování = 48 headless běhů na jednoho agenta, řádově jednotky
hodin agentního času. Nic z toho se nespouští bez Michalova schválení.
