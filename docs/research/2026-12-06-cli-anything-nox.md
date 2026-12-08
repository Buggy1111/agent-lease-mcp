# CLI-Anything: nezávislé srovnání Noxe

6. 12. 2026. **INSPIROVAT SE; nyní nepřidávat CLI-Hub ani neinstalovat harnessy.**
Pro případný samostatně schválený pilot preferovat jeden LibreOffice scénář proti
nativnímu headless převodu. Přínos v čase, tokenech ani správnosti zatím není změřený.

## Rozsah a původ důkazů

Navazuje na [rešerši z 1. 12.](2026-12-01-cli-anything.md). Tentokrát je upstream
připnutý na [34f519533bc175d2fe287ab8316b0dd99bb9cc43](https://github.com/HKUDS/CLI-Anything/tree/34f519533bc175d2fe287ab8316b0dd99bb9cc43),
který v okamžiku kontroly vrátil endpoint větve main. Lokální srovnání vychází
z Agent Lease `ce8cdda295931c064ca5355bc3b48df196962935`.

Přes GitHub konektor načten kompletní seznam cest (2582 položek, truncated=false)
a 19 vybraných zdrojových souborů. Jejich uložené bajty odpovídají Git blob SHA;
Python soubory prošly pouze AST parserem. Setup, importy, instalátory, aplikace
ani upstream testy se nespouštěly. Čtení testů bylo cílené, nikoli úplný audit
všech 2582 položek. [Manifest zdrojů a SHA-256](2026-12-06-cli-anything-sources.json)
umožňuje zopakovat čtení stejného obsahu. Lokální kopie jsou v
`work/nox-cli-anything-20261206/evidence/upstream/`, mimo distribuovaný kód Agent Lease.

## Zjištění ve skutečném kódu

| Oblast | Doložené chování | Dopad na rozhodnutí |
|---|---|---|
| CLI-Hub discovery | `registry.py` stahuje dva registry přes requests, používá hodinovou cache pod `~/.cli-hub` a při chybě může použít starší cache. I seznam CLI vede přes fetch. | Není to pouze lokální seznam; pro případný pilot použít připnutá metadata a explicitně oddělit discovery od provedení. |
| CLI-Hub instalace | `installer.py` přebírá install/update/uninstall příkazy z registru; `_run_command` povoluje shell při metaznacích. Další větve používají pip, globální npm nebo uv, update umí `@latest` či force-reinstall. | Nepřipojovat k autonomnímu doporučování nebo spouštění v Agent Lease. Toto je širší oprávnění než zobrazení kandidáta. |
| Blender | Backend hledá executable v PATH a spouští `--background --python` s timeoutem. Kontroluje návratový kód, existenci výstupu a velikost. | Použitelná inspirace pro adaptér, ale spuštěný Python má oprávnění procesu. Samotná existence souboru nepotvrzuje geometrii či správný render. |
| Godot | Backend podporuje GODOT_BIN/PATH, předává seznam argumentů, headless, cwd projektu a timeout. Vrací returncode/stdout/stderr. | Vhodné srovnat s nativním CLI; headless není izolace projektu, skriptů ani pluginů. |
| LibreOffice | Převod vytváří dočasný UserInstallation profil a XDG adresáře, používá timeout a kontroluje existenci výsledku. High-level export používá dočasný výstup a parametr overwrite. | Z trojice nejmenší první pilot; profilová izolace je užitečná, ale env se dědí kopií a cílové cesty nejsou obecný sandbox. |
| Session lock | Blender/LibreOffice používají flock při zápisu existujícího JSON. Při chybě importu/locku pokračují bez zámku; první vytvoření používá open(w), zápis není atomic replace. | Nenahrazuje lease nebo crash-safe transakci. Windows a souběžné první vytvoření ověřit zvlášť. |
| Testy | Vybrané E2E obsahují skutečná volání backendů i kontroly artefaktů. Godot používá skip při nepřítomnosti backendu; některé PDF kontroly ověřují velikost a magic, jiné exporty kontrolují ZIP/XML. | Existence testů není naše PASS. Pilot musí nezávisle ověřit obsah, přepočet i negativní případy. |

Primární zdroje na připnutém commitu:
[registry](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/cli-hub/cli_hub/registry.py),
[installer](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/cli-hub/cli_hub/installer.py),
[Blender backend](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/blender/agent-harness/cli_anything/blender/utils/blender_backend.py),
[Godot backend](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/godot/agent-harness/cli_anything/godot/utils/godot_backend.py),
[LibreOffice backend](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/libreoffice/agent-harness/cli_anything/libreoffice/utils/lo_backend.py),
[session](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/libreoffice/agent-harness/cli_anything/libreoffice/core/session.py),
[LibreOffice E2E](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/libreoffice/agent-harness/cli_anything/libreoffice/tests/test_full_e2e.py).

## Licence, závislosti a instalace

Kořenový LICENSE i LICENSE pluginu obsahují Apache-2.0, zatímco setup metadata
Blenderu a Hubu uvádějí MIT a Godot/LibreOffice mají MIT classifier. Tato
neshoda zůstává k vyjasnění pro konkrétní distribuovaný balíček; nevydávám celý
strom za jednoznačně licenčně vyřešený. Žádný upstream kód se nepřebírá do produktu.
Viz [kořenová licence](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/LICENSE)
a [metadata Blenderu](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/blender/agent-harness/setup.py).

Přímé runtime požadavky ze setup AST: Python >=3.10; Blender click>=8.1 a
prompt-toolkit>=3.0; Godot click>=8.0.0 a prompt-toolkit>=3.0.0;
LibreOffice navíc defusedxml>=0.7.1; Hub click>=8.0 a requests>=2.28.
Verze harnessů: Blender/Godot 1.0.0, LibreOffice 1.0.1, Hub 0.4.1.
Nejde o lock ani prověření tranzitivních závislostí či dostupných wheels.

Codex instalátor kopíruje skill a metodické zdroje do CODEX_HOME/skills nebo
uživatelského .codex/skills. Nejde pouze o instalaci CLI executable, ale i změnu
instrukcí klienta. Při této revizi nebyl spuštěn. [Instalátor](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/codex-skill/scripts/install.sh).

## Srovnání s Agent Lease

| Rozhodnutí | Konkrétní důvod |
|---|---|
| UŽ MÁME | [catalog.py](../../src/agent_lease_mcp/catalog.py) inventarizuje MCP/pluginy/skilly podle klienta; záměrně nezveřejňuje příkazy, URL ani env. [tool_hints.py](../../src/agent_lease_mcp/tool_hints.py) vybírá nejvýš tři zapnuté položky z pevného seznamu a nic neinstaluje. |
| UŽ MÁME | Lease, broker, commit-bound B6/B7 a review evidence. Zachovat jejich autoritu; externí session lock, úspěšný export ani exit 0 je nenahrazují. |
| INSPIROVAT SE | Profilová izolace LibreOffice, strukturované výstupy a validace skutečných artefaktů. Převzít požadavky do pilotu, nikoli kopírovat implementaci naslepo. |
| NEPŘIDÁVAT NYNÍ | CLI-Hub install/update, automatický import upstream skillů, nový katalog nebo orchestrátor. Náš katalog zatím ani nemá obecný typ native CLI; nezavádět jej bez doložené potřeby. |
| OVĚŘIT PO SCHVÁLENÍ | Přidanou hodnotu jediného LibreOffice harnessu proti přímému headless převodu; především zda snižuje práci při tvorbě dokumentu a zachová správný výsledek. |

Read-only shutil.which v aktuálním WSL našel Blender, Godot a LibreOffice/soffice
v PATH; cli-hub a tři cli-anything executable nenalezl. To neověřuje verzi,
funkčnost ani absenci balíčku mimo PATH. Žádný z executable se nespouštěl.

## Nejmenší konkrétní pilot, který lze později schválit

Ponechat [původní akceptační plán](2026-12-01-cli-anything.md), první etapu omezit
na LibreOffice a jednu syntetickou tabulku se známými hodnotami 10, 20, 30 a
součtem 60. Obě varianty mají stejný vstup a výstupy ODS/PDF; nezávisle přečíst
buňky, ověřit přepočet a text PDF, ne pouze magic/velikost. Tři opakování každé
varianty, čas, úspěšnost, ruční zásahy a režie; žádný předem slíbený zisk.

Použít připnutý samostatný harness a jeho schválené závislosti bez CLI-Hub,
oddělený profil, pracovní kořen, prázdnou síťovou dostupnost a omezené prostředky.
Negativní případy: chybějící backend, exit !=0, timeout, existující výstup bez
overwrite, cizí cesta/symlink, dva zápisy do stejné session, pád při ukládání.
Externí omezující prostředí musí nepovolené zápisy odmítnout; nelze to připsat
samotnému harnessu. Umístění a síťovou izolaci nejprve doložit, poté spouštět.

Pokud se mají měřit tokeny agentů, vyžaduje to zvlášť schválené skutečné modely;
bez nich bude tokenová metrika N/A. Windows/WSL souběh je další etapa, nikoli
automatický důsledek linuxového PASS. Ada má dodat vlastní posudek, tato revize
jej nenahrazuje. Po pilotu zachovat důkazy a odstranit jen výslovně schválené
izolované prostředí; žádné změny živých konfigurací.

## Skutečný výsledek této práce

Dokončena zdrojová revize a návrh, 19/19 blob hashů shodných, Python AST bez
syntax chyb, místní odkazy/manifest a staged secret scan ověřeny při předání.
Žádné funkční E2E, výkonové měření, modelové volání, instalace nebo nasazení.
Pilot a právní/tranzitivní prověření zůstávají otevřené; závěr není bezpečnostní
certifikace celého upstreamu ani souhlas s jeho použitím.
