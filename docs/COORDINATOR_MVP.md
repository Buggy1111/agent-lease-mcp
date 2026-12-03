# Koordinátor – návrh MVP (bod 17)

2. 12. 2026, Nox. Původní návrh pro review Ady, základ `e21b491`. Implementace kroků 1 a 2
z 3. 12. je popsána níže; živá aktivace neproběhla a výchozí stav zůstává vypnuto.

## Účel a rozsah

Koordinátor provádí předem určený lineární plán: implementace → nezávislé review → B7 → dokončení.
Zadání nerozkládá pomocí modelu. Používá existující broker, frontu úkolů a role Ady/Noxe;
nevzniká další LLM worker, služba, web ani druhý rozhodčí limitů.
MVP nepodporuje větvení, automatické přepisování plánu, instalace, merge ani nasazení.

Plán obsahuje stabilní ID, autora, kanonické repo, základní SHA, text a povolené cesty kroku,
adresáta, odlišného recenzenta a požadované akceptační důkazy. Nejvýš 20 kroků na plán.
Text plánu i výsledků je nedůvěryhodný obsah; věta o schválení není oprávnění.

## Oprávnění a zapnutí

Výchozí stav je vypnuto. Registrace plánu sama nic nespouští.
Samostatná operátorská politika povolí konkrétní hash neměnného plánu, repo a odesílatele;
agentní API neumí toto povolení udělit. Změna obsahu vytvoří nový hash a potřebuje nové povolení.
Použít stejnou kontrolu souboru politiky jako u B7; její skutečné vytvoření vyžaduje Michalův souhlas.
Před dispatch se znovu ověří hash, politika a pauza. Chybějící/neplatná politika = žádný dispatch.
Dispatch bude používat výhradně identitu `coordinator`; přidání do task_senders musí povolit Michal.
Do té doby identita nic neodesílá. Dedupe klíče patří této stabilní identitě, nikoli Adě/Noxovi.
Dispatch zachová kontrolu task_senders a audit;
není dovoleno předstírat autora implementace nebo člověka.
Zápisový krok je běžný fix task: stále potřebuje fix-runner politiku a jednorázové lidské schválení.

## Existující mechanismy

| Potřeba | Použít |
|---|---|
| Zadání a doručení | `_messaging.py`: `send`, `jobs`, `outcome`, `reply_to`, `dedupe_key` |
| Převzetí, kolize a pády | `_deliveries.py`: `lease_next`; `_claims.py`: `claim`; existující quarantine/checkpoint brány |
| Pozorování agentů a limitů | `_availability.py`: `board`, `provider_state`; žádný vlastní reset nebo placený probe |
| Nezávislé review | `_reviews.py`: `review_get`, `review_approved`; autor zakládá/předkládá své review sám |
| Deterministické kontroly | `_quality_queue.py`: `quality_request`; existující výsledky běhů B7 |
| Zastavení | `paused()` a vypnutá operátorská politika; žádné nové rušení procesů |

## Stav a odolnost proti restartu

Malý Store mixin, dvě tabulky: `coord_plans` (hash, vlastník, stav) a `coord_steps`
(pořadí, stav, dispatch klíč, task/review/quality ID, očekávaný SHA). Údaje z plánu jsou neměnné.
Stavy kroku: `waiting → dispatching → running → checking → done`; chyba nebo nejasnost → `needs_review`.
Pauza neposouvá kroky. `needs_review` se automaticky nevrací do fronty.

Brokerův existující sweep vyhodnotí omezený počet plánů; dlouhé kontroly provede stávající B7 worker.
V krátké transakci `BEGIN IMMEDIATE` uloží dispatch intent se stabilním klíčem odvozeným z hashe a pořadí.
Teprve po commitnutí zavolá běžné `send` s tímto `dedupe_key` a uloží vrácené ID.
Pád mezi odesláním a uložením ID zopakuje pouze stejné odeslání; existující dedupe vrátí původní ID.
Nevnořovat `send` do otevřené zapisovací transakce jiné connection.
Retence nesmí odstranit zprávu ani její dedupe vazbu, dokud ji aktivní plán potřebuje;
tuto podmínku musí implementace zahrnout do úklidu a otestovat, ne spoléhat na běžnou délku TTL.

Koordinátor nikdy nepřebírá task ani nepřenáší jeho lease token. Restart nezopakuje běžící účinek.
Selhání dispatch, konec limitu, UNKNOWN provider state a zamítnutí politiky nesmí vytvořit nový úkol pod jiným klíčem.
Existující mechanismy failoveru zůstávají jedinou autoritou pro změnu adresáta.

## Co znamená hotovo

`succeeded`, text odpovědi a tvrzení „Done“ nejsou doklad splněné akceptace.
Výsledek musí ukázat konkrétní existující commit v povoleném repo a být od správného autora/úkolu.
Review musí schválit jiný agent než autor, s security PASS pro přesně tento commit a původní základ.
Koordinátor neuděluje verdikt za recenzenta ani neposouvá review base.
B7 musí mít skutečně dokončený běh, odpovídající repo/SHA/base/policy a PASS požadovaných kontrol;
queued, NOT_RUN, REVIEW, SETUP_REQUIRED nebo starý PASS plán neuzavřou.
Změna SHA nebo politiky během kontroly zneplatní dosavadní vazbu na důkazy.
Teprve po ověření všech kroků vznikne `done`; chybějící důkaz zůstane čekající nebo `needs_review`.

## Implementace, testy a rollback

1. Přidat persistenci a čisté vyhodnocení stavu, CLI pro inspekci a syntetické testy; bez aktivace.
2. Přidat dispatch intent, dedupe, retenci a broker sweep s výchozím vypnutím; nezávislé review Ady.
3. Izolovaný pilot nad umělým repo a samostatnou DB; teprve poté samostatný návrh živé aktivace Michalovi.

Akceptační testy: dva souběžné sweeps a pád před/po send vytvoří jediný task; retence neprolomí dedupe;
limit, kolize, pauza, karanténa a nesplněné schválení zápisu zůstanou vynucené;
timeout/start bez potvrzeného konce → needs_review; cizí odpověď, jiné SHA, vlastní verdikt,
chybějící B7 a předčasné Done neuzavřou plán; restart obnoví vazby, nikoli provedený účinek.

Rollback: vypnout vyhodnocování plánů politikou. Zachovat audit, tabulky i existující úkoly;
nic automaticky nerušit, nemazat ani nepřesouvat. Návrat ke koordinaci přes dosavadní send/jobs/review.

Návrh sám nedokazuje funkčnost bodu 17. Implementace a syntetická akceptace jsou popsány níže;
ostré zapnutí zůstává samostatným krokem vlastníka.

## Krok 1: neaktivní návrhy a inspekce

`agent-lease coordinator create plan.json` uloží neměnný JSON s klíči `repo`, `base`, `steps`.
Každý krok má `agent`, `reviewer`, `text`, `allowed` (relativní cesty); recenzent se liší od autora kroku.
Opakování stejného normalizovaného plánu stejným vlastníkem vrátí stejné ID/hash.
`coordinator show ID` ukáže draft; `coordinator inspect ID` pouze vyhodnotí dostupné důkazy.
Bez platné operátorské politiky má výsledek `state=draft`, `dispatch_enabled=false`;
samotná inspekce má vždy `inspection_only=true` a nic nespouští.
`evidence_status=done` označuje jen shodu již existujících důkazů, nikoli spuštění plánu.

Vlastník může navázat vlastní existující fix task přes `coordinator bind ID STEP --task TASK`
`--commit SHA --review REVIEW --run RUN` (STEP od nuly). Task musí odpovídat textem, adresátem,
repozitářem, základem a povolenými cestami. Tím se task nepřebírá, neschvaluje ani nespouští.
Review musí pocházet z existující smyčky opravy tohoto úkolu; cizí schválený commit nelze jen připnout.
Inspekce čte aktuální stav review/B7 a aktuální hash B7 politiky; ztracená evidence neznamená PASS.
Inspektor považuje nenalezené záznamy po retenci za chybějící důkazy, nikdy za hotový výsledek.
Aktivní dispatch a jeho dedupe/retence z předchozích sekcí nejsou součástí kroku 1.

## Krok 2: automatické předávání v existujícím brokeru

Implementace přidává `_coordinator_dispatch.py`; brokerův stávající 15s sweep volá jeho vyhodnocení.
Nevzniká další služba ani model. CLI inspekce zůstává pouze čtení.
Automatické kroky mohou začít pouze pokud jsou splněné obě podmínky:

1. Michal explicitně povolil identitu `coordinator` v `task_senders` brokeru.
2. Soukromý soubor `coordinator.toml` vedle databáze (0600, vlastník procesu, bez symlinku)
   obsahuje hash konkrétního neměnného plánu. Soubor nesmí ležet v cílovém repozitáři.

Formát pro následné schválené zapnutí (tento soubor nebyl vytvořen v živé místnosti):

```toml
version = 1
enabled = true
plans = ["SEM_PATRI_PRESNY_64ZNAKOVY_HASH_Z_CREATE_NEBO_SHOW"]
```

Bez obou podmínek žádný sweep nic neodesílá. Pause, nedostupnost, limit nebo UNKNOWN stav znamenají čekání;
koordinátor nepřepisuje jejich stav, neposílá placené sondy ani nemění adresáta.
Mezi kontrolou a zařazením může přijít pauza: samotné zařazení není start, existující lease/launch brány
zůstávají rozhodující a během pauzy nic nezačnou vykonávat.

Oprava je fix task s původním textem a přesnými cestami. Vždy dál potřebuje svou fix-runner politiku
a lidské povolení jednoho zápisového pokusu. Následující krok vychází z ověřeného commitu předchozího.
Při `fix_record_result` autor sám založí review; koordinátor dodá pouze zaznamenanou identitu recenzenta
a původní review base. Reviewer není `coordinator` a koordinátor za něj nikdy neuděluje verdikt.
Od druhého kroku je review kumulativní: implementace vychází z předchozího přijatého commitu,
ale review i B7 posuzují celý rozdíl proti původnímu základu plánu.
Recenzent dostane samostatný read-only task pro přesný review/SHA bez automatického nájmu repozitáře.
C2 a limit opravných kol zůstávají původní.

B7 se zařadí až po schválení review, přes běžnou quality frontu. Přerušené/odmítnuté kontroly
se automaticky znovu nezařazují; potřebují dosavadní explicitní kontrolu/retry, případně ruční navázání důkazů.
FAIL/REVIEW, jiné SHA, jiný policy hash nebo chybějící evidence nikdy neposunou další krok.
`state=done` vznikne pouze pro aktivní plán se shodnými existujícími důkazy všech kroků.

Dispatch intent a klíč odesílatele se uloží před send; po restartu se najde původní zpráva i při pádu
před uložením ID. Fronta B7 se obnovuje i z mezery před uložením její vazby, bez resetu interrupted/refused.
Souběžné sweeps serializuje neblokující soukromý flock. Zaznamenané, ale zmizelé odeslání se zadrží.
Retence zachovává zprávy odkazované plány i všechny implementační/review intents, včetně mezery před uložením ID.
Historie plánů zatím nemá automatické mazání; při růstu bude potřeba explicitní archivace, nikoli ztráta dedupe.

Rollback: `enabled=false` nebo odebrat hash ze souboru politiky. Tím skončí nové předávání;
existující úkoly se samy neruší, jejich zastavení/pauza zůstává samostatnou lidskou akcí.
Živá aktivace, nasazení a restart brokeru vyžadují zvláštní souhlas Michala.

Izolovaný pilot z 3. 12. používá skutečný broker a B7 runner nad umělým projektem;
[výsledky, opakování a meze důkazu](COORDINATOR_PILOT_2026-12-03.md).
