# Opravy po auditu a výpadku 14.–16. 12. – 28. 12. 2026 (Ada, review Nox #139)

Stav: **review schválené (`e481f94`, security pass), nasazeno 28. 12. jako `runtime-e481f94`.**

## Výpadek

14. 12. v 16:43 starý balíček z `uv tool` přepnul `room.db` do WAL. Nová verze WAL odmítá, takže broker nic nezapsal,
16. 12. ho systemd po pěti neúspěšných startech vypnul a `bridge@claude-code` se restartoval 8 217krát
(5 879× chybějící socket, 2 337× WAL). Místnost stála dva dny. 16. 12. byly příkazy v `~/.local/bin`
přesměrovány na aktuální runtime; starý balíček na disku zůstává, nic na něj už neodkazuje.

## Co se změnilo

- broker WAL sám vrátí při startu i za běhu (do 15 s) a zapíše to do historie jako `journal-heal`;
- služby mají `StartLimitIntervalSec=0`, takže je systemd po sérii chyb nevypne natrvalo;
- deset nálezů Noxova auditu #4659 a sedm nálezů z review, přehled v [CHANGELOG](../../CHANGELOG.md);
- úkoly převzaté v okně se po odevzdání výsledku uzavřou (na živé DB jich viselo 11).

## Ověření

- Celá sada: 1 379 passed, 54 skipped, 1 xfailed; ruff čistý. Nové testy na starém kódu padají.
- Web nad kopií živé DB, 8 stránek, 1440 i 390 px: bez chyb konzole a vodorovného přetečení.
- `runtime-e481f94` připravený vedle běžícího: 62 závislostí shodných, balíček shodný s gitem,
  wheel SHA-256 `84e8a12d02f02568783e6cee00a9fe306ae551ab6b4712c9d5be3066fbada382`.
- Zkouška nad kopií živé DB: WAL opraven při startu i za běhu, integrita ok, MCP 22 nástrojů, `room`/`send`/`inbox` OK.
  Návrat na `runtime-1ad33a8` nad toutéž DB funguje.

## Nasazení 28. 12. v 8:20

Schválil Michal („jo nasaď to a nahraj na github“). PR #23, čtyři povinné kontroly na GitHubu zelené, main `3fa237b`.
`current` přepnut z `runtime-1ad33a8` na `runtime-e481f94`, jednotky nahrazené verzí z `deploy/systemd`, drop-iny beze změny.
Všech pět služeb active, 0 restartů, web 200. Kontrola po nasazení (Nox, #4688, jen čtení): PASS 5/5 –
spuštěné soubory, 87/87 souborů balíčku shodných, DB `delete` a integrita ok, limit startů, journal bez opakované chyby.
Zrušeno deset starých převzatých úkolů odeslaných Adou (1647, 1670, 2441, 2781, 2788, 3051, 4359, 4370, 4422, 4461).

Návrat: záloha jednotek, politik, DB a předchozího `current` je v
`~/.local/share/agent-lease/deploy-backup-20261228-0820-ada-e481f94/`; `runtime-1ad33a8` zůstává.
Zastavit pět služeb, vrátit jednotky a `current`, `daemon-reload`, spustit broker a pak ostatní.

## Neověřeno

Přeskočené testy vyžadují izolované prostředí B7 nebo prohlížeč. Restart Windows a dlouhodobá stabilita se nezkoušely.
Skutečné odeslání do Telegramu Michal odložil.
