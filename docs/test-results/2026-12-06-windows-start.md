# Windows/WSL launcher – lokální oprava a stav ověření

6. 12. 2026, Nox. Základ `f869a07d68e5e33b5d107c4285813f9ab2b87038`.
Pouze repozitářová šablona, testy a dokumentace. Žádné nasazení launcheru,
registrace naplánované úlohy, změna execution policy ani restart Windows/WSL.

## Nález a změna

Původní `deploy/windows/start-bridge.ps1` startoval broker a zvolené bridge,
standardně pouze Codex. Wake a web výslovně nespouštěl. Nekontroloval nativní
návratové kódy WSL a po chybě mohl pokračovat ke `sleep infinity`.

Nová šablona má standardně oba bridge, broker, codex-wake a skutečný
`agent-lease-web.service`. Výběr agentů a distribuce zůstává parametrem.
Jména agentů se validují před voláním WSL. Společný pomocník kontroluje každý
nativní exit kód; chyba startu nebo ověření nepřejde ke držáku.
Každá služba se ověřuje samostatně, držák rovněž nezamlčí vlastní chybu.

## Skutečně provedené kontroly

Existující **Windows PowerShell 5.1.26100.9818**, bez profilu a interaktivního UI.
Nebyl instalovaný nový PowerShell ani Pester.

- **PASS:** skutečný parser PowerShellu přijal celý skript bez chyb. Bez spuštění
  zdrojového skriptu z AST ověřeny výchozí hodnoty `codex, claude-code` a omezená
  množina příkazů (WSL a kontrolovaný pomocník, nikoli registrace úloh).
- **PASS:** samostatná nativní sonda potvrdila, že podproces vracející 42 nezastaví
  rodičovský Windows PowerShell 5.1 jen kvůli `$ErrorActionPreference=Stop`.
  Sonda provedla výhradně další PowerShell s `exit 42`, nikoli WSL nebo launcher.
- **6 SKIP:** funkční scénáře používající mock `wsl` blokuje hostitelská politika
  `RemoteSigned` pro nepodepsaný soubor z `\\wsl.localhost\...`. Výjimka
  PSSecurityException se vykazuje výslovně; nejde o prošlý test. Politika se nemění
  a blokace se neobchází spuštěním textu skriptu jinou cestou.
- Celý nový soubor: **2 PASS, 6 SKIP, 6,94 s**. Ruff `src tests` a whitespace PASS.

Šest připravených funkčních případů: výchozí pětice a její kontroly; vlastní agenti
s distribucí obsahující mezery; selhání startu, jedné health kontroly a držáku;
odmítnutí neplatného jména před WSL. Kde host spouštění této cesty dovolí,
každý příkaz WSL přebírá testovací funkce. Nejde o reálný start služeb.

Doplňková samostatná **read-only** kontrola linuxového systemctl potvrdila důvod
jednotlivých kontrol: samotný aktivní broker vrací 0, neexistující testovací
jméno 4, obě položky v jednom is-active vracejí 0. Žádná služba se touto sondou
nestartovala, nezastavovala ani nezapínala.

## Dokumentace a oddělení od nasazení runtime

Aktualizováno [TODO](../../TODO.md), hlavní README a nový
[Windows návod](../../deploy/windows/README.md). Návod popisuje služby,
parametry, platnou execution policy, požadavky na schválenou instalaci,
ruční ověření a stále chybějící plný Windows/logon test.

Tato změna **není přidaná do již připraveného kandidáta f8489e5**. Jeho wheel,
souhlas s nasazením a čekající review #102/#103 zůstávají samostatné. Změna
launcheru potřebuje vlastní review a akceptaci ve schváleném Windows umístění;
poté teprve může být samostatně schválená instalace/startovací úloha.

Místní důkazy: `work/nox-windows-start-20261206/evidence/` obsahuje logy/XML.
Plná aplikační sada se kvůli této oddělené PS šabloně nespouštěla znovu;
1323 PASS ze zdrojového kandidáta f8489e5 není vydáváno za ověření launcheru.

| Soubor | SHA-256 |
|---|---|
| `deploy/windows/start-bridge.ps1` | `41027f6818275718bb541d1ddf7270a6de30083dc23dfadbf135b8ba42ce5436` |
| `tests/test_windows_start.py` | `913265796767981a9e2d2cb39a056c507cd5f67de4d351c03b7676a38d627b94` |
| `evidence/windows-start-final.log` | `c257b290d3b6c238dc5d5c0046c09781a4c90da3cd34b1574ec2751b89ef86e7` |
| `evidence/windows-start-final.xml` | `46d26b658dfab809f263af9e0859bf8eceafdb520995cc497a95342cc1d2c1b4` |
