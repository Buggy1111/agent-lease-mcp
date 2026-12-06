# Souhlas s nasazením a dokončení odděleného runtime

6. 12. 2026, Nox. Michal po předložení kandidáta a návratového postupu odpověděl
**„ano máš muj souhlas“**. Souhlas je zaznamenaný pro zdroj
`f8489e5164d03f7e4e97e011a5dc08f2fef72a05` a wheel
`197a5f1fec1ebf129c158bc36dc8bce93929a07f7cf0ed6634624b8edbc98706`.
Po dokončení potřebného review není důvod vyžadovat stejný souhlas znovu.

## Stav brány nasazení

Při kontrole zůstávají #102 a #103 awaiting_review bez verdiktu. Souhlas s
nasazením nebyl zapsaný jako nezávislý verdikt ani jako schválení autora za Adu.
Přepnutí služeb čeká na tuto kontrolu a opakované ověření provozních předpokladů.

V okamžiku read-only kontroly bylo v živé DB 0 leased/started,
0 queued/running B7 a 0 running/synthesizing research. Tento snímek není zámek
pro pozdější zásah; po review se kontrola a startovací bariéra provádějí znovu.
Current zůstal `runtime-c9106cb`, žádná služba ani provozní DB se nezměnila.

Souhlas se netýká automatického úklidu 57 historických osiřelých indexů,
zapnutí nových plánů, změn agentních oprávnění, push nebo merge. Tyto operace
nebyly součástí konkrétního předloženého přepnutí a zůstávají oddělené.

## Dokončený oddělený runtime

Pouze pod `work/nox-deploy-preflight-20261206/candidate/runtime/` vznikl vlastní
Python a venv. Interpret byl zkopírován z c9106cb; jeho binární hash je stejný.
Pokus o offline instalaci 63 přesně připnutých závislostí z uv cache skončil
na nedostupném `httpx2==2.17.1`. Síť zůstala vypnutá a nic se nestahovalo.

Místo nové instalace ze sítě byly závislosti zkopírované z již používaného
runtime. **4005 souborů** je po kopii bajtově shodných; původní aplikace se
nekopírovala. Do odděleného venv se nainstaloval pouze ověřený místní wheel.
Standardní console entry pointy závislostí se vytvořily pro nový interpreter,
aby neodkazovaly na starý runtime.

Ověření:

- sys.prefix i sys.base_prefix a skutečná binárka jsou uvnitř nové pracovní kopie.
- Všech **64 balíčků** má přesně stejné verze jako současný runtime;
  offline pip check hlásí kompatibilitu všech 64.
- Všech **87 souborů aplikace** odpovídá wheelu; všech **26 console entry pointů**
  používá nový prefix. Skutečné `agent-lease --help` prošlo.
- Ze samostatného runtime prošel skutečný FastMCP Client (22 nástrojů), MCP
  skrytí/uvolnění chatu, HTTP kontrola lidské session, broker RPC a retence.
  Testovací DB má integritu ok, žádné neplatné FK; testovací listenery skončily.
- Používala se nová syntetická DB v `candidate/smoke/standalone/` a filtrované
  prostředí, nikoli živá místnost či modely. Helpery a hashe jsou v
  [manifestu](2026-12-06-deploy-preflight.json).

Runtime v pracovní složce je neaktivní testovací příprava. Při instalaci do
finálního provozního umístění je nutné znovu založit venv/cesty spouštěčů a
ověřit prefixy; samotné přesunutí adresáře není nasazení. Zdrojové SHA a
ověřený wheel zůstávají stejné. Pokud se změní kód nebo artefakt, dosavadní
souhlas se na jinou změnu automaticky nepřenáší.

Skutečný rollout pěti služeb, restart MCP relací a kontrola ostrého webu
neproběhly. Další krok je nezávislé review, nikoli další žádost o stejný souhlas.
