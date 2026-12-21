# Glossaire du multimonde

Vocabulaire courant des randomizers et du jeu en multimonde dans les communautés [Archipelago](https://archipelago.gg/)
et Randopolis.

## Objet (item)
Un objet est placé dans un emplacement et reçu par un joueur, dans son propre monde ou dans un autre. Il peut s’agir
d’un équipement, d’une amélioration, d’un sort ou d’une ressource propre au jeu.

## Emplacement (location)
Un point ou une action du jeu qui peut contenir un objet, comme un coffre, un ennemi vaincu ou un achat en boutique.

## Vérification (check)
Valider un emplacement envoie l’objet qu’il contient. Les joueurs emploient aussi « check » pour désigner l’emplacement
lui-même.

## Emplacement de joueur (slot)
La place numérotée d’un joueur dans un multimonde, identifiée par le nom de son YAML. Chaque nom doit être unique dans
la partie générée. Plusieurs personnes peuvent jouer ensemble sur le même slot.

## Monde (world)
Le jeu d’un joueur dans le multimonde, associé à un slot. Dans le développement d’Archipelago, un monde désigne aussi
l’intégration d’un jeu, comme le paquet `worlds/factorio`.

## Multimonde (multiworld)
Une partie qui relie plusieurs mondes. Les joueurs peuvent jouer à des jeux différents et recevoir des objets les uns
des autres.

## Générateur pseudo-aléatoire (RNG)
« RNG » signifie *Random Number Generator*. C’est le processus qui détermine les résultats aléatoires. La seed et les
réglages permettent de reproduire une génération avec des versions compatibles des jeux.

## Seed
La valeur initiale qui détermine la répartition aléatoire. Le mot désigne aussi le multimonde généré et ses fichiers.
Avec les mêmes réglages et des versions compatibles du générateur et des jeux, la même seed reproduit la même répartition.

## Salle (room)
Une session hébergée créée à partir d’une seed. Sa page donne les informations de connexion et, si disponibles, les
fichiers des joueurs et les suivis de partie. Une seed peut avoir plusieurs salles indépendantes.

## Logique (logic)
Les règles qui déterminent les emplacements accessibles selon les objets et réglages actuels. Un emplacement atteint
en dehors de ces règles est dit « hors logique ».

## Progression
Les objets qui ouvrent l’accès à d’autres emplacements ou permettent d’atteindre l’objectif du jeu.

## Objet de remplissage (filler ou trash)
Un objet non requis pour la progression, mais qui peut tout de même être utile.

## Mode BK (Burger King)
Expression de la communauté pour un joueur qui ne peut plus avancer dans la logique en attendant un objet. En « BK
logique », il peut encore essayer des techniques hors logique. En « BK complet », il ne connaît aucun moyen d’avancer.

## Sphère
Les emplacements accessibles à une étape de la progression. La sphère 0 contient les objets de départ. La sphère 1
regroupe les emplacements accessibles avec ces objets. Les sphères suivantes dépendent des objets reçus aux étapes
précédentes.

## Repérage (scouting)
Le repérage demande au serveur de révéler l’objet placé dans un emplacement. Certains clients peuvent aussi afficher
l’objet quand son emplacement est visible dans le jeu.
