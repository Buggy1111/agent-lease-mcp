# Quality Gate: automatický bezpečnostní sken (Bandit)

Michal 8. 12. 2026 schválil, aby Agent Lease sám hlídal bezpečnost kódu podobně jako
Claude Security: každý běh B7 zkontroluje celý kód a nový nález nad přijatým dluhem
nepustí commit bez posouzení.

## Jak to funguje

- Ve stejném kroku jako pokrytí a CRAP spustí sběrač v sandboxu připnutý Bandit
  (`quality-tools-20261208/site`, Bandit 1.9.4, stevedore 5.10.0) nad **všemi** Python soubory (`*.py`, `*.pyw`)
  neměnného snapshotu včetně testů, aby se rizikový kód nedal schovat do `test_*.py`.
  Bez sítě, bez modelu, zdarma.
- Ven jdou jen počty: kolik souborů se prohlédlo, kolik se nedalo zpracovat a kolik nálezů
  má závažnost i jistotu aspoň MEDIUM. Žádné cesty, názvy ani text kódu.
- `# nosec` se ignoruje, projekt si vlastní nálezy umlčet nemůže.
- Soubor větší než 1 MiB, symlink, soubor, který Bandit nezpracuje, nebo pravidlo, které při
  skenu spadne, se počítá jako neznámé. Neúplný sken = REVIEW („Bandit scan incomplete“), nikdy čistý výsledek.
- Kontrola **Security** zůstává PASS jen tehdy, když je nezávislé B6 review schválené
  **a** počet nálezů nepřekročí `sast_accepted_review` z operátorské politiky
  `~/.agent-lease/quality-runner.toml`. Jinak REVIEW. Zamítnuté review zůstává FAIL.
- Hodnota u kontroly ukazuje např. `Bandit 56 findings, 56 accepted`.
- Bandit nesmí věřit cache entry pointů ve sdíleném HOME (projekt ji může zapsat): sběrač
  použije čerstvou soukromou cache a sadu pravidel porovná s `entry_points.txt` připnuté
  distribuce. Porovnávají se deklarace i skutečně načtená pravidla a blacklisty; jiná sada = neúplný sken.
- Python se skenuje i v projektu nastaveném na JavaScript (smíšené repo); rozhoduje
  operátorská politika, ne jazyk z projektové konfigurace.
- Když operátor sken zapnul (`sast_accepted_review` v politice, i explicitní 0) a výsledek chybí, Bandit selže
  nebo něco nezpracoval, Security je REVIEW (fail-closed). Bez klíče v politice (nezapisuje se
  ani do evidence běhu) a u starších běhů rozhoduje jen B6.

## Mez (shortcut)

Přijatý dluh je **počet**, stejně jako u CRAP: oprava jednoho nálezu a současný nový nález
počet nezmění. Přísnější varianta = porovnání otisků nálezů proti běhu `policy_base`.

## Aktivace (operátor)

1. Nasadit kód s touto kontrolou (stará verze neznámý klíč politiky odmítne).
2. V politice přepnout `mounts.site` na `quality-tools-20261208/site` s novým `tree_sha256`
   a nastavit `sast_accepted_review` na naměřený výchozí stav (8. 12.: 68 na celém repozitáři včetně testů, 164 souborů).
3. Ostrý `agent-lease quality check` na main: hodnota Security musí ukázat počet Bandit nálezů.
