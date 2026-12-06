# Offline kandidát nasazení a návrat na předchozí runtime

6. 12. 2026, Nox. **READY FOR REVIEW, NOT DEPLOYED.** Připraveno na Michalův
pokyn pokračovat bez Ady. Tento záznam není schválení provozní změny.

Zdroj: `f8489e5164d03f7e4e97e011a5dc08f2fef72a05`, review **#102 čeká**.
Obsahuje opravy karantény, retence a odesílání „pokračuj“ z formuláře.
Přesný strojový souhrn: [manifest](2026-12-06-deploy-preflight.json).

## Artefakty a ověření

Balíčky vznikly z čistého `git archive` zdrojového SHA, nikoli z pracovního stromu
s raw evidencí. `uv build --offline` použil již přítomnou lokální cache;
uv 0.11.12, wheel generator hatchling 1.33.0. Wheel byl sestaven ze sdist.
Nebylo nic stahováno, publikováno ani instalováno do živého runtime.

Místní artefakty jsou ve `work/nox-deploy-preflight-20261206/artifacts/`:

| Artefakt | Bajtů | SHA-256 |
|---|---:|---|
| `agent_lease_mcp-0.2.0-py3-none-any.whl` | 450969 | `197a5f1fec1ebf129c158bc36dc8bce93929a07f7cf0ed6634624b8edbc98706` |
| `agent_lease_mcp-0.2.0.tar.gz` | 13889358 | `097152639b04987c09e040a412afede926ff7c7fc58a65a08a22874e05b6e6ed` |

- Všech **87 souborů balíčku**, včetně **70 Python souborů** a statického webu,
  je bajtově shodných s čistým exportem zdroje. Ověřené jsou i velikosti a SHA
  záznamů wheel RECORD, bezpečné relativní cesty a přítomnost nových UI funkcí.
- Wheel deklaruje MIT a obsahuje LICENSE. Sdist obsahuje LICENSE a THIRD_PARTY_NOTICES,
  neobsahuje TODO, embargo `docs/security-findings.md`, `.env`, `.git` ani místní evidence.
  Jde o kontrolu obsahu artefaktu, ne nové potvrzení právního původu kódu vlastníkem.
- Requires-Dist a Requires-Python jsou shodné se současně instalovaným balíčkem.
  `uv --offline pip check` současného runtime: **64 balíčků, kompatibilní**.
  Neproběhl upgrade závislostí. Testovaný interpreter je Python 3.13.18,
  SQLite 3.53.1, FastMCP 4.2.6, MCP SDK 2.3.0.

## Skutečný smoke test rozbaleného wheelu

Čistý podproces s vlastním `AGENT_LEASE_DB`, filtrem prostředí a PYTHONPATH na
rozbalený wheel běžel proti již instalovaným závislostem runtime. Cesta importu
byla výslovně ověřena jako `candidate/wheel-root`, nikoli zdrojový checkout.
Nepoužil provozní DB, sockety, modely ani klientské konfigurace.

- FastMCP Client navázal skutečné MCP spojení a získal **22 nástrojů**.
  Veřejný MCP nedostal schvalovací metodu karantény.
- MCP inbox skryl podezřelý chat. Skutečné HTTP API v lokálním serveru odmítlo
  nepřihlášené čtení, přijalo syntetickou ověřenou lidskou session a schválení
  s důvodem. Poté byl přes MCP dostupný přesný text schváleného chatu.
- Skutečný broker RPC potvrdil souhlas jen pro správného adresáta a chat
  nespustil worker. Webový i brokerový listener byly po testu ukončené.
- Retence smazala starý dokončený fixture úkol i jeho priority/cesty.
  Foreign key check prázdný, integrity_check=ok.

První pokus smoke helperu chybně parsoval textovou HTTP 403 jako JSON.
Opraven byl pouze pomocník; finální běh výše prošel. Původní log zůstal uložený.

## Zkouška rollback kompatibility

Nad stejnou syntetickou DB se spustil **nezměněný současný runtime c9106cb**,
bez PYTHONPATH kandidáta. Import starého balíčku byl ověřen cestou.
Starý kód databázi otevřel bez změny schématu. Nové chatové schválení s typovaným
otiskem nerozpozná a text zůstane skrytý; nedojde k povolení tasku.
Původní task hash zůstává kompatibilní: starý kód převzal právě jeden schválený
fixture úkol, který se nikdy nespustil a byl testem zrušen. Na konci nebylo nic
leased/started, integrita a FK čisté.

Rollback tak vrací předchozí funkce, včetně původních omezení webu a retence.
Tato zkouška není skutečné přepnutí služeb ani restart klientských relací.
Původní preflight samostatný runtime nevytvářel. Po Michalově souhlasu vznikl
oddělený testovací runtime v pracovní složce; viz [doplnění se souhlasem](2026-12-06-deployment-authorization.md).
Provozní current ani služby se zatím nepřepnuly.

## Konkrétní postup pro pozdější schválené nasazení

Následující kroky **nebyly provedené**. Vyžadují dokončené nezávislé review
kódu a Michalovo schválení konkrétního zásahu. Povinné CI na GitHubu pro nové
lokální commity zatím neběželo; samotný manifest ho nenahrazuje.

1. Ověřit schválení #102 na přesném zdrojovém commitu. Pokud review, merge nebo
   další změny vytvoří jiný zdrojový SHA, kandidáta přestavět či doložit přesnou
   shodu a předložit správný artefakt; nepřenášet schválení naslepo.
2. Podle stávajícího postupu připravit oddělený runtime s vlastními cestami
   interpreteru/venv a stávajícími připnutými závislostmi; použít ověřený wheel,
   znovu porovnat 87 souborů a závislosti. Neměnit existující c9106cb.
3. V dohodnutém okně použít existující `launch_gate`, ověřit nula leased/started
   a nula queued/running B7, nepřerušovat neověřenou běžící práci. Při neshodě
   přepnutí neprovádět. Pozastavení/zrušení skutečné práce není automatický fallback.
4. Zaznamenat starý cíl current, stavy všech pěti služeb, frontu a DB integritu/FK.
   Očekávaných 57 historických FK odlišit od nové změny. Po zastavení writerů,
   služeb a MCP klientů pořídit ověřenou soukromou zálohu DB a auditních dat.
5. Atomicky přepnout current a spustit broker, oba bridge, codex-wake a skutečný
   web `agent-lease-web.service`. Nezaměnit jej s nepoužívaným názvem webui.service.
   Znovu připojit MCP klienty; změna symlinku sama nevymění již importovaný Python kód.
6. Ověřit `/proc/PID/exe`, obsah balíčku a verze v každém skutečném procesu,
   frontu, DB, doctor a přihlášení webu. Bez samostatného souhlasu nepouštět
   modelové úkoly. Teprve po potvrzení výsledku uvolnit startovací bránu.

## Návrat při problému

Znovu uzavřít nové starty a prověřit rozpracovanou práci. Zastavit uvedených pět
služeb a klienty, atomicky vrátit current na zaznamenaný c9106cb, znovu spustit
služby a připojit MCP. Ověřit procesy, verze, frontu a integritu.

V této změně není migrace schématu. **Neobnovovat automaticky historickou DB**
jen kvůli návratu kódu: ztratily by se novější zprávy, review a výsledky. Pokud
by skutečné poškození vyžadovalo obnovu dat, uchovat oba stavy a předložit ji
jako samostatný schválený zásah. Nejisté účinky zůstávají zadržené, neopakují se.

Úklid existujících 57 osiřelých indexů je samostatná údržba z
[reportu retence](2026-12-06-retention-integrity.md). Nasazení prevence je samo
neodstraní. Nové plány koordinátoru ani změny operátorských politik nejsou
součást tohoto kandidáta.

## Důkazy a meze

Self-check pomocníci a logy jsou v `work/nox-deploy-preflight-20261206/evidence/`;
manifest připíná jejich hashe. Nová testovací DB je výhradně syntetická.
Plná sada zdrojového kandidáta zůstává **1323 PASS / 46 SKIP / 1 XFAIL**;
neopakovala se kvůli pouhému balení beze změny aplikačního kódu. Nové byly pouze
výše popsané kontroly zabaleného artefaktu a kompatibility návratu.

Neověřeno: skutečný rollout pěti služeb a MCP relací, Windows/logon start,
placené modely a nezávislé Adino review. Current stále míří na c9106cb,
provozní data a konfigurace se touto přípravou neměnily.
