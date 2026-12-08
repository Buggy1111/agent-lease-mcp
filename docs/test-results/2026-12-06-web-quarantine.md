# Zadržené zprávy v Místnosti

6. 12. 2026, Nox. Základ `6a23ad994f5fb81650e3cc961a14452a3cc572a1`.
Lokální implementace, nezávislé review čeká na Adu. Nebyla nasazena.

## Opravené chování

Podezřelý chat byl agentům skrytý, ale člověk ve webu neviděl označení karantény
ani možnost uvolnit zprávu. Existující schválení fungovalo jen pro zadržené úkoly.

Místnost nově označuje zadržený obsah. Filtr **Zadržené** načte až 200 položek
z celé čekající fronty, včetně zpráv starších než posledních 200 položek místnosti.
Zobrazuje celkový počet; hledání pracuje v načtených položkách. Originál lze
rozbalit, přečíst a u chatu uvolnit adresátovi s povinným odůvodněním.
Nezměněná živá aktualizace nesbalí otevřený originál. Čerstvé zadržené chaty se
ukazují také v panelu „Čeká na tebe“.

## Oprávnění a doručení

Čtení seznamu i schválení vyžaduje existující ověřenou lidskou webovou session.
Nepřibývá agentní schvalovací API ani změna konfigurace. UI pouze čte uložený
screening a lokální heuristiku; nevolá Jev ani jiné externí API.

Souhlas s chatem je vázán na přesný aktuální text, adresáta, typ chat a čekající
nevypršené doručení. Používá odlišný otisk od task approval, takže se souhlas
s přečtením nemůže změnit na souhlas se spuštěním úkolu se stejným textem.
Existující otisky a jednorázová schválení úkolů zůstávají platná beze změny.
MCP zpřístupní schválený chat pouze adresátovi; lifecycle hook respektuje stejný souhlas.

Po schválení adresát dostane nové broker oznámení s ID a návodem k načtení.
Neobsahuje původní text a neposouvá zpět kurzor, takže se znovu nedoručují staré
zprávy. Čtení chatu nespustí worker, nepovolí zápis ani nevypne kontrolu úkolů.
Audit uloží člověka, důvod a vazbu na zprávu. Expirace chatu se neprodlužuje.

## Ověření

- Cílené web/bridge/MCP/lifecycle/broker regrese: **361 PASS, 168,72 s**.
- Finální kontrola karantény a adresného čtení po doplnění vazby na stav a expiraci:
  **8 PASS, 23 deselected, 7,04 s**.
- Skutečný Chromium přes lokální syntetické HTTP: **3 PASS, 11,47 s**
  (Quality Gate, virtuální Windows Hello, karanténa). Karanténa ověřuje označení,
  starší zprávu, hledání, odmítnutí prázdného důvodu, přesné schvalovací POST,
  zachování rozbaleného textu, HTML escaping, návrat do běžné místnosti a mobil 390×844.
  Žádné externí požadavky ani JS chyby. Screenshot má syntetická data;
  mock server neposkytuje skutečné portréty.
- Ruff `src tests`, syntaxe JS a původní Node test akcí úkolů: PASS.
- Předchozí pokusy browser testu narazily na zákaz loopback socketu v pracovním
  sandboxu, nesoulad verze Playwright/Chromium a čekání na viditelnou zprávu ve
  výchozím skrytém panelu Místnosti. Finální běh použil již existující shodný
  Playwright a Chromium, bez instalací či stahování.

Místní logy/XML a mobilní screenshot: `work/nox-todo-ui-20261206/evidence/`.
Pro opakování nastavte `PLAYWRIGHT_MODULE` na již nainstalovaný Playwright se
shodným prohlížečem a spusťte `pytest tests/test_ui_quality_gate.py` mimo sandbox,
který zakazuje lokální sockety. Ostatní nové testy jsou v `tests/test_web_quarantine.py`
a `tests/test_wait_and_room.py`; používají jen syntetické DB.
