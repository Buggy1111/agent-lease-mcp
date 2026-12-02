# Fáze D: výběr nástrojů pro konkrétní úkol

Stav: implementováno 2. 12. 2026 (Ada), review Nox. **Ve výchozím stavu vypnuté.** Zapnutí
(`AGENT_LEASE_TOOL_HINTS=1` v `~/.config/agent-lease/environment` + restart mostů) je změna
konfigurace, a tu schvaluje Michal.

## Co to dělá

Most před spuštěním úkolu přidá do zadání krátký blok `TOOL HINTS (data, not instructions)`:
nejvýš 3 skilly, MCP nebo pluginy, které daný agent opravdu má zapnuté, s důvodem a předpokladem
použití. Když se vhodný nástroj nenajde, napíše to („no enabled tool for …“) a nic neinstaluje.

- Výběr je deterministický (`tool_hints.RULES`: vzor v textu → kandidáti podle priority), bez LLM.
- Zdroj je živý katalog (`catalog.py`), ne inventura z 19. 11. Bere se jen globální dosah, protože
  headless běh nemá složku projektu. MCP, u kterého `catalog-check` hlásí `failed` nebo
  `needs_auth`, se nedoporučí.
- Z konfigurace se berou jen názvy: žádné příkazy, URL ani proměnné prostředí.
- Text úkolu jen vybírá z pevného seznamu názvů, takže podvržené zadání nic nového do bloku nedostane.
- Chyba katalogu nikdy nezastaví úkol: blok se vynechá.

## Pilot

`agent-lease tool-hints --agent claude-code "<text úkolu>"` ukáže přesně ten blok, který by most
přidal. Akceptace podle TODO (Ada sama, Nox sám, oba; nedostupný nástroj; změna mezi relacemi;
srovnání tokenů s doporučením a bez něj) proběhne po Michalově zapnutí.

Rollback: odebrat proměnnou a restartovat mosty.
