# Quality Gate: automatický bezpečnostní sken (Bandit)

Michal 8. 12. 2026 schválil, aby Agent Lease sám hlídal bezpečnost kódu podobně jako
Claude Security: každý běh B7 zkontroluje celý kód a nový nález nad přijatým dluhem
nepustí commit bez posouzení.

## Jak to funguje

- Ve stejném kroku jako pokrytí a CRAP spustí sběrač v sandboxu připnutý Bandit
  (`quality-tools-20261208/site`, Bandit 1.9.4, stevedore 5.10.0) nad Python soubory
  neměnného snapshotu, bez testů (stejný rozsah jako CRAP). Bez sítě, bez modelu, zdarma.
- Ven jdou jen počty: kolik souborů se prohlédlo, kolik se nedalo zpracovat a kolik nálezů
  má závažnost i jistotu aspoň MEDIUM. Žádné cesty, názvy ani text kódu.
- `# nosec` se ignoruje, projekt si vlastní nálezy umlčet nemůže.
- Kontrola **Security** zůstává PASS jen tehdy, když je nezávislé B6 review schválené
  **a** počet nálezů nepřekročí `sast_accepted_review` z operátorské politiky
  `~/.agent-lease/quality-runner.toml`. Jinak REVIEW. Zamítnuté review zůstává FAIL.
- Hodnota u kontroly ukazuje např. `Bandit 56 findings, 56 accepted`.
- Když Bandit chybí nebo selže, metrika se neuloží a bezpečnost řídí jen B6 (nikdy falešné PASS).

## Mez (shortcut)

Přijatý dluh je **počet**, stejně jako u CRAP: oprava jednoho nálezu a současný nový nález
počet nezmění. Přísnější varianta = porovnání otisků nálezů proti běhu `policy_base`.

## Aktivace (operátor)

1. Nasadit kód s touto kontrolou (stará verze neznámý klíč politiky odmítne).
2. V politice přepnout `mounts.site` na `quality-tools-20261208/site` s novým `tree_sha256`
   a nastavit `sast_accepted_review` na naměřený výchozí stav (8. 12.: 56 na celém repozitáři).
3. Ostrý `agent-lease quality check` na main: hodnota Security musí ukázat počet Bandit nálezů.
