# Start Agent Lease po přihlášení do Windows

Šablona pro Windows 11 + WSL se systemd, aktualizováno 6. 12. 2026.
**Není automaticky nainstalovaná ani naplánovaná.** Nasazení tohoto launcheru
je samostatný krok: souhlas s nasazením runtime f8489e5 jej automaticky neprovádí.

## Co skript dělá

`start-bridge.ps1` standardně spustí v distribuci `Ubuntu`:

1. `agent-lease-broker.service`
2. `agent-lease-bridge@codex.service`
3. `agent-lease-bridge@claude-code.service`
4. `agent-lease-codex-wake.service`
5. `agent-lease-web.service`

Po startu ověří každou službu zvlášť. Hromadné `systemctl is-active` by mohlo
uspět už při jediné aktivní službě. Skript proto nevyhodnocuje celou skupinu
jedním výsledkem. Návratové kódy WSL kontroluje výslovně; samotné
`$ErrorActionPreference = "Stop"` ve Windows PowerShellu 5.1 chybu nativního
programu nezachytí jako výjimku.

Při chybě startu nebo ověření skončí výjimkou a nepřejde do držáku.
Po úspěšném ověření ponechá `wsl ... sleep infinity` jako držák životnosti WSL;
chybu tohoto příkazu rovněž nezamlčí. Nejde o nový dohled, automatické retry
ani instalátor. Skript nemění provider state, schvalování práce nebo zásady brokeru.

## Parametry a ruční zkouška po schválení

V PowerShellu nad schválenou kopií skriptu:

```powershell
& 'C:\cesta\start-bridge.ps1' -Distro 'Ubuntu'
```

Příklad s jinou distribucí a jediným bridge:

```powershell
& 'C:\cesta\start-bridge.ps1' -Distro 'Ubuntu-24.04' -Agents @('codex')
```

Volba `Agents` určuje bridge instance; broker, wake a web se spouštějí i tehdy.
Vlastní jména agentů zůstávají podporovaná, ale musí být platná jména instancí
(písmena, číslice, tečka, podtržítko nebo pomlčka, délka 1–64). Účelově prázdné
pole nespustí žádný bridge. Skript neověřuje konfiguraci vlastních modelů.

V cílové distribuci musí již existovat schválený runtime a uvedené user služby.
Název distribuce, Linuxový uživatel a přístup ke správci `systemctl --user`
jsou součástí reálné Windows akceptace. Skript nic z toho nezřizuje.

## Execution policy a umístění

Platnou PowerShell execution policy respektovat. Při kontrole 6. 12. byla
`RemoteSigned` a odmítla nepodepsaný skript z `\\wsl.localhost\...`.
Nejde o chybu brokeru ani důkaz funkčního launcheru.

Pro instalaci je nutné schválené umístění/kopie nebo podpis vyhovující platné
politice. Tato příprava nic nekopíruje na disk Windows, nepodepisuje, neodblokovává
soubory a nemění execution policy. Nepřidávat automaticky `Bypass` ani měnit
politiku kvůli průchodu testu.

## Naplánování až po ručním ověření

Michal schvaluje vytvoření konkrétní úlohy v Plánovači úloh a její uživatelský
kontext. Akce může volat `powershell.exe -NoProfile -File` se schválenou cestou
skriptu a správným `-Distro`. Skript sám `schtasks` ani registraci úlohy nevolá.

Nastavení musí počítat s dlouhodobým držákem a zabránit paralelním instancím;
nevytvářet bez kontroly další supervisor nebo restartovací smyčku. Záznam úlohy
musí umožnit ověřit neúspěšný start, ne jen to, že proces PowerShell existuje.
Žádná taková úloha při této práci nevznikla.

## Akceptace, která ještě zbývá

- Ze schváleného umístění ověřit běh se skutečným WSL a správným uživatelem.
- Zkontrolovat všech pět služeb, interpreter skutečných procesů, doctor, DB
  integritu/FK a nezměněnou frontu. Historických 57 FK odlišit od nové závady.
- Ověřit, že selhání jedné služby je viditelné a neschová ho držák.
- Po výslovně dohodnutém plném restartu Windows ověřit logon spuštění WSL,
  služeb a webu. Starý PASS restartu WSL není totéž co tento test.
- Bez samostatného souhlasu tím nespouštět placené modelové úkoly.

[Testovací záznam a meze](../../docs/test-results/2026-12-06-windows-start.md).
Tato šablona ještě nebyla nasazená; změny runtime #102/#103 jsou samostatný kandidát.
