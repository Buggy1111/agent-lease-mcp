# Stav TODO a samostatná práce Noxe

6. 12. 2026. Michal zadal pokračovat v práci podle TODO, kterou lze provést bez
Ady; její limit trvá do úterý 8. 12. Nezávislé review vlastních změn se neobchází.

## Ověřené skutečnosti

- Místní i vzdálený main je `c9106cb295315c531f2b1819f328edd9b62420a9`.
  Živý `current` míří na `runtime-c9106cb`; všech 70 Python souborů balíčku je
  bajtově shodných s místním main. Statické webové soubory tímto porovnáním ověřené nejsou.
- Broker, bridge pro oba agenty, codex-wake a `agent-lease-web.service` jsou
  active/running. U prvních čtyř služeb NRestarts=0. `agent-lease-webui.service`
  je jiné, nepoužívané jméno; jeho inactive/dead není pád skutečného webu.
- SQLite 3.53.1, journal DELETE, integrity_check=ok. Foreign key check není čistý:
  35 osiřelých task_metadata + 22 task_paths. Příčina opravena lokálně a ověřena
  na soukromé kopii, provozní data nezměněna; viz [retence](2026-12-06-retention-integrity.md).
- `~/.agent-lease/coordinator.toml` chybí. Funkce koordinátoru a testovací piloty
  neznamenají automaticky zapnuté živé plány.
- [GitHub branch API](https://api.github.com/repos/Buggy1111/agent-lease-mcp/branches/main)
  vrací protected=true a enforcement_level=non_admins pro čtyři required contexts:
  `Quality sandbox E2E`, `Lint & test (Python 3.11)`, `Lint & test (Python 3.12)`,
  `Lint & test (Python 3.13)`. Detailní administrační endpoint `/protection`
  vrací integraci 403, proto zde netvrdíme jeho další nastavení. Nejde o nové
  nastavení ochrany ani o důkaz CI nových lokálních commitů.
- Review #15 je closed jako nahrazené, #16 approved/closed, #19 approved Adou/closed
  Michalem. Commit `056f5b9` je předek main. Staré work-state položky z listopadu
  byly proto uzavřeny; oprava nebyla znovu implementovaná ani znovu nasazená.
- Doklad 24h chaosu čeká na review #98. Persistovaný log má původní SHA,
  ale raw finální DB a effects.log v /tmp již nejsou dostupné. Tato mezera je
  přiznaná v [doplněném záznamu](2026-12-04-chaos-24h.md); historický PASS není
  nový SQL přepočet ani důkaz pro dnešní změněný build.

Kontrola byla pouze čtecí. Žádné restarty služeb, změny agentních oprávnění,
push, merge, nové instalace, placené modely ani změny produkčních dat.

## Nově dokončeno lokálně

1. `200027a`: [karanténa ve webu](2026-12-06-web-quarantine.md), včetně starších
   zpráv a lidského uvolnění přesně daného chatu adresátovi.
2. `1e5879c`: [retence](2026-12-06-retention-integrity.md), úklid priorit/cest
   mazaných úkolů a zachování workflow evidence. Návrh úklidu starých FK je ověřený
   pouze na kopii; soukromá kopie po ověření odstraněná.
3. `0515cf8`: [„pokračuj“ z formuláře](2026-12-06-web-continuation.md) se posílá
   jako zpráva; nespustí nový izolovaný úkol bez kontextu.
4. TODO a staré přehledy mají aktualizovaný stav; nové checkboxy neznamenají
   nezávislé schválení ani nasazení.

## Co bez dalšího vstupu nelze uzavřít

- Adino nezávislé review #97–101 a nových lokálních změn.
- Nasazení, údržba živých osiřelých indexů a aktivace konkrétních plánů koordinátoru:
  vyžadují zvláštní schválení Michala.
- Plný restart Windows/logon a reálná společná klientská akceptace.
- Příčina run 77 bez uloženého tracebacku. Vyšetření bez reprodukce je dokončené;
  další oprava vyžaduje konkrétní nové selhání, ne další opakování stejných sad.
- Odložené větší piloty D12/D13, další projekty/jazyky, Graphify/skills,
  CLI-Anything a desktop; jejich samostatné rozpočty, schválení a akceptace
  nejsou nahrazeny obecným pokynem pokračovat.

## Závěrečné ověření

- Kompletní pytest: **1323 PASS, 46 SKIP, 1 očekávaný XFAIL, 543,47 s**.
  SKIP zahrnuje opt-in privilegované E2E a prohlížeč bez nastaveného modulu;
  neprezentujeme je jako prošlé. XFAIL je stávající známý test dohledu bez cgroup.
  Varování Authlib o deprecaci zůstává.
- Skutečný prohlížeč mimo tuto sadu: **3 PASS, 11,47 s**; finální doplnění
  přesměrování „pokračuj“: **1 PASS, 4,32 s**. Jde o lokální syntetické HTTP.
- Cílené sady: karanténa/web/bridge/MCP **361 PASS**, retence **85 PASS**;
  závěrečná úzká kontrola karantény **8 PASS**. Testy se překrývají, nesčítají se
  jako další unikátní testy ke kompletní sadě.
- Ruff `src tests`, syntaxe JS, původní Node test akcí a kontrola relativních
  odkazů upravené dokumentace: PASS. Nové JS chování je ověřené zvlášť skutečným
  prohlížečem; produkční Python kód se po startu kompletní sady neměnil.
- Logy, JUnit XML, mobilní screenshot a souhrn s hashi:
  `work/nox-todo-ui-20261206/evidence/final-summary.json` a sousední soubory.
  Soukromá kopie živé DB v evidence nezůstala. Raw evidence není v commitu.

| Doklad | SHA-256 |
|---|---|
| `evidence/full-suite.log` | `08f55e680f8fa1c4952cb4cf760d89672428289aaa1b943fdb0c992edf1ac9f4` |
| `evidence/full-suite.xml` | `e23f647ae1e88dd3b76efda84456ee953f23a204df9927e8cdcb84c8f0bd3095` |
| `evidence/browser-all.log` | `74d27a67a6c283e3f955893a8a76258d9c07e7ce651a835a6925b113e9adddc7` |
| `evidence/continuation-browser.log` | `aad5aa93fce2c366dcec7c85f5912913f39829c473b5d9039698e07cf59af070` |
| `evidence/retention-repair-copy.json` | `c2ec5cc6b9dab4a3ffe47af8fecfe0808fc7bd1d4b56ab06f2dea6b1c832d47c` |
