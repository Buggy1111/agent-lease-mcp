# Jarvis (Eric Tech) — kandidát na výzkum

Datum: 2026-12-02. Stav: dokumentační průzkum, nikoliv schválená implementace.
Určeno pro Adu a Noxe.

## Zdroje
- https://github.com/EricTechPro/jarvis/blob/main/README.md
- https://github.com/EricTechPro/jarvis/blob/main/PRIVACY.md
- https://github.com/EricTechPro/jarvis/blob/main/docs/settings.live.example.json
- https://github.com/KenKaiii/Roamies
- https://github.com/KenKaiii/gg-framework
- https://youtu.be/VOmHhN6hBoQ (demo; popis videa, nikoliv ověřený přepis)

## Zjištění
README uvádí desktopové platformy Windows, macOS a Linux, Tauri/Rust/Node.js, Gemini, Claude, ChatGPT a lokální modely (Ollama, LM Studio). Projekt je odvozen z Roamies a gg-framework; Eric uvádí úpravy z 22.11.2026. Licence AGPL-3.0.
Popis videa deklaruje Gemini Live s přerušováním odpovědi a vizuálním ovládáním aplikací; prakticky neověřeno.
Second Brain: AGENTS.md, _context/, _raw/ (pouze čtení), _research/, projects/, .agents/. Privacy.md popisuje oddělené memory.json, jobs.json, mcp.json, usage.jsonl, Skills/, Agents/, sessions/ a logs/. Klasické rozpoznávání řeči na Windows/Linux používá Parakeet; wake word je dokumentován pro macOS. Šifrovaná synchronizace vybraných paměťových dat AES-256-GCM je volitelná a vypnutá ve výchozím stavu. README deklaruje allowActions=false, skipAllow=false, rawReadOnly=true, telemetry=false; nejde o ověřenou bezpečnostní garanci. Poskytovatel modelu může dostávat kontext a snímky obrazovky.

## Zadání pro výzkum (bez implementace)
- [ ] Ada: ověřit zdrojový kód Live transportu, duplexní audio, přerušení přehrávání, VAD, latenci, reconnect a náklady; porovnat s alternativami a naším hlasovým rozhraním včetně iPhone a Windows/WSL.
- [ ] Nox: nezávisle ověřit oprávnění Computer Use, potvrzování operací, odolnost proti prompt injection z obrazovky/webu, ochranu tokenů, instalátory a závislosti.
- [ ] Ada + Nox: porovnat MCP lifecycle, plánování a paměť se stávajícím Hermesem, Agent Lease, Shelly MCP a anonymizérem. Zjistit, zda se funkce nepřekrývají.
- [ ] Prověřit přenositelnost lokálního STT, šifrování paměti, oddělení raw dat a výsledků, auditní logy a správu skillů.
- [ ] Ověřit licenci všech případně využitých komponent; bez schválení nepřebírat kód AGPL.
- [ ] Výstup: odkazy na konkrétní soubory a revize, srovnávací matice, rizika, návrh izolovaného pilotu s měřitelnými kritérii (latence, přerušení, chybovost, náklady, bezpečnost). Oddělit ověřené chování od tvrzení dokumentace.

## Omezení
Neměnit architekturu, roadmapu ani běžící úlohy. Neinstalovat ani nespouštět cizí kód bez schválení. Nepoužívat produkční data, klíče ani skutečná zařízení při pilotu. iOS podpora není doložena. Výzkum není pokyn k implementaci; případné změny vyžadují samostatné schválení.
