# Samotné „pokračuj“ v místnosti

6. 12. 2026, Nox. Michal nahlásil úkol #3201 a výsledek #3204.

Web vytvořil z textu „pokračuj“ nový samostatný úkol. Bridge spustil oddělený
read-only běh, který nemá kontext této interaktivní konverzace. Výsledek proto
žádal upřesnění místo pokračování; označení Done popisovalo dokončený běh workeru,
nikoli splnění Michalova záměru.

Formulář nyní při zvoleném Úkolu posílá samotné `pokračuj`, `pokracuj` nebo
`continue` (i s koncovou interpunkcí) jako zprávu. Po úspěšném odeslání to výslovně
potvrdí a nepustí nový izolovaný běh. Nápověda u Úkolu vysvětluje, že jde o nový
běh bez kontextu soukromého chatu, a žádá konkrétní zadání a projekt.
Konkrétní úkoly zůstávají úkoly. Zprávu si agent přečte při další kontrole místnosti;
nejde o přenos soukromé konverzace ani o automatické obnovení konkrétního starého běhu.

Změna je pouze v odesílacím formuláři. API, broker, oprávnění a způsob dokončování
samostatných běhů se nemění. Nejde o obecný rozpoznávač neurčitých zadání.

Skutečný Chromium nad syntetickým HTTP: **1 PASS, 4,32 s**. Test ověřuje přesný
POST `kind=chat` pro „pokračuj“, zachování `kind=task` pro konkrétní zadání,
viditelné potvrzení a původní scénáře karantény. Log/XML jsou v
`evidence/continuation-browser.*`. Lokální změna, bez nasazení.
