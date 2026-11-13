# Guide du plando Archipelago

Le plando permet de choisir certains placements au lieu de les tirer au hasard. Il peut servir à placer des objets ou des boss, à modifier du texte ou à imposer des connexions. La prise en charge des boss, du texte et des connexions dépend du jeu.

## Activer les modules de plando

Sur Randopolis, choisissez les modules voulus dans le [formulaire de génération](/generate). En local, ajoutez les modules à `plando_options` dans `host.yaml`, par exemple `plando_options: bosses, items, texts, connections`.

Pour refuser la génération si un module nécessaire est désactivé, indiquez-le dans `requires` à la racine du YAML.

```yaml
requires:
  plando: items, connections
```

Consultez le [guide YAML avancé](/tutorial/Archipelago/advanced_settings_fr) pour la syntaxe et les pondérations.

## Placer des objets

Ajoutez les blocs de placement à `plando_items` dans la section du jeu. Utilisez `item` pour choisir un objet ou `items` pour en placer plusieurs. Utilisez `location` pour choisir un emplacement ou `locations` pour en proposer plusieurs. Sans assez d’objets ou d’emplacements, le placement s’arrête quand l’une des listes est épuisée.

- Sous `item`, les nombres sont des poids et un objet est tiré. Sous `items`, les nombres indiquent des quantités et `true` utilise toutes les copies disponibles dans la réserve.
- `early_locations` désigne les emplacements accessibles avec l’inventaire de départ. `non_early_locations` désigne ceux qui demandent de trouver au moins un objet auparavant.
- `from_pool` vaut `true` par défaut. Le générateur prend un objet existant dans la réserve, ou en crée un s’il n’existe pas. Avec `false`, il crée l’objet directement.
- `world` désigne le monde de destination par numéro, nom ou liste de noms. `true` désigne un autre monde, `false` votre monde et `null` un monde choisi au hasard.
- `force: true` fait échouer la génération si le placement échoue. `false` émet un avertissement et `silent` ignore l’échec.
- `percentage` donne la probabilité d’appliquer le bloc, de 0 à 100. La valeur par défaut est 100.
- `count` définit la quantité à placer. Vous pouvez indiquer un nombre, utiliser `false` pour placer autant d’objets que possible ou définir des bornes `min` et `max`. Par défaut, la quantité est 1 avec `item` ou `location`, et `false` sinon.

Le [paquet de données](/datapackage) donne les noms d’objets et d’emplacements sous `item_name_to_id` et `location_name_to_id`. Respectez la casse. Les groupes d’objets et d’emplacements peuvent aussi être utilisés lorsqu’ils existent.

## Placer des boss

A Link to the Past et Kirby’s Dream Land 3 prennent en charge le plando de boss. Les instructions de `boss_shuffle` sont séparées par le caractère `;`.

- `Eastern Palace-Trinexx` affecte un boss à une arène précise.
- `King Dedede` affecte le boss à autant d’arènes restantes que possible.
- Un mode comme `full` remplit les arènes restantes et s’utilise généralement en dernier.

```yaml
A Link to the Past:
  boss_shuffle: Turtle Rock-Trinexx;basic
Kirby's Dream Land 3:
  boss_shuffle: Iceberg-King Dedede;full
```

## Modifier du texte

Consultez le [guide plando d’A Link to the Past](/tutorial/A%20Link%20to%20the%20Past/plando_en) pour les textes de PNJ et de panneaux.

## Imposer des connexions

Une connexion indique une `entrance`, une `exit`, une `direction` et éventuellement un `percentage`. La direction peut être `both` (par défaut), `entrance` ou `exit`. La probabilité vaut 100 par défaut. Selon le jeu et son mode de mélange des entrées, les deux sens peuvent être dissociés.

```yaml
A Link to the Past:
  plando_connections:
    - entrance: Cave Shop (Lake Hylia)
      exit: Cave 45
      direction: entrance
    - entrance: Cave 45
      exit: Cave Shop (Lake Hylia)
      direction: entrance
```

Cet exemple relie chaque entrée à l’intérieur de l’autre grotte. La sortie du joueur dépend de la connexion de retour définie par le jeu. Le [guide spécifique au jeu](/tutorial/A%20Link%20to%20the%20Past/plando_en#connections) donne d’autres exemples.
