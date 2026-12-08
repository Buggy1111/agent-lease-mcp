# Retence a osiřelé indexy úkolů

6. 12. 2026, Nox. Při read-only kontrole provozní DB `integrity_check=ok`, ale
`foreign_key_check` našel 57 neplatných odkazů: 35 v `task_metadata`, 22 v `task_paths`.

## Příčina a oprava

`Store.prune()` maže staré dokončené zprávy a ručně uklízí doručenky,
potvrzení a screening. SQLite spojení nevynucují foreign_keys; deklarované
ON DELETE CASCADE se tedy neprovedou. Chyběl úklid priorit a cest úkolů.

Retence nyní ve stejné transakci odstraní i indexy právě mazaných úkolů.
Zachová čerstvé a nedokončené úkoly. Navíc ponechá zprávy svázané s opravami
nebo výzkumem, stejně jako již chránila zprávy koordinátoru: jejich smazání by
osiřelo další FK a ztratilo vazby review či historii pokusů potřebnou pro rozpočet.
Archivace dokončených workflow je samostatný budoucí krok; tato oprava je automaticky nemaže.

## Ověření

Cílená sada Store, receipts, coordinator dispatch a nové regresní testy:
**85 PASS, 57,04 s**. Nový test ověřuje smazání indexů, zachování sousedních úkolů,
vyprázdnění reply_to, idempotenci, FK/integritu a zachování fix/research evidence.

Na soukromé kopii skutečné DB (vytvořena přes SQLite backup, oprávnění 0600)
se ověřil i návrh úklidu již vzniklých osiřelých indexů:

| Ukazatel | Před | Po |
|---|---:|---:|
| Zprávy | 2541 | 2541 |
| Doručenky | 770 | 770 |
| Neplatné FK | 57 | 0 |
| Odebrané task_metadata / task_paths | — | 35 / 22 |
| integrity_check | ok | ok |

Soukromá DB po ověření odstraněna; zůstává jen souhrn bez obsahu zpráv
`evidence/retention-repair-copy.json`. Provozní DB nebyla změněna.

## Podklad pro pozdější schválenou údržbu

Až po ověřené záloze a schválení zásahu do provozních dat lze v jedné transakci
odstranit výhradně odkazy, jejichž nadřazená zpráva už neexistuje:

```sql
BEGIN IMMEDIATE;
DELETE FROM task_metadata
WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.id=task_metadata.message_id);
DELETE FROM task_paths
WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.id=task_paths.message_id);
PRAGMA foreign_key_check;
PRAGMA integrity_check;
-- Před COMMIT ověřit počty a očekávaný výsledek; při neshodě ROLLBACK.
```

Tento blok v provozu proveden nebyl. Lokální oprava zabraňuje novým osiřelým
indexům; samotné její nasazení neopravuje již existujících 57 řádků.
