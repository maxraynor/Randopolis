# Foire aux questions

## Qu’est-ce qu’un randomizer ?

Un randomizer mélange les objets de progression d’un jeu pour renouveler la partie. Randopolis est un fork communautaire
d’[Archipelago](https://archipelago.gg/), qui fournit le générateur et le serveur de multimonde. Chaque génération
crée une nouvelle répartition.

## Qu’est-ce qu’un multimonde ?

Un multimonde relie les parties randomisées de plusieurs joueurs. Chacun a son propre monde et peut trouver un objet
destiné à un autre joueur. Le serveur l’envoie alors dans la partie de son destinataire. Les joueurs s’entraident
pour atteindre leurs objectifs.

## Que signifie « multijeu » ?

Les joueurs peuvent choisir des jeux différents et échanger des objets entre leurs mondes. Consultez le
[catalogue de Randopolis](/games) pour voir les jeux dont les options sont hébergées sur le site.

## Puis-je générer une partie solo ?

Oui. Dans le [catalogue](/games), ouvrez les options du jeu et choisissez **Générer une partie solo**. Vous pouvez
aussi générer une seed sur votre ordinateur avec le générateur Archipelago inclus dans le lanceur Randopolis.
Certains jeux nécessitent leur propre client, émulateur ou serveur. Consultez le [guide du jeu](/tutorial/).

## Comment commencer ?

Le lanceur Randopolis est réservé à Windows. Téléchargez son installateur V1, `Randopolis-Setup-win-x64.exe`, depuis les
[versions publiées de Randopolis](https://github.com/maxraynor/Randopolis/releases),
puis suivez le [guide de démarrage](/tutorial/Archipelago/setup_fr). Sous Linux, utilisez l’AppImage d’Archipelago
disponible dans les [versions d’Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases). Sur macOS,
suivez le [guide macOS](/tutorial/Archipelago/mac_fr). Une salle hébergée sur Randopolis reste sur le site, quel que
soit le client utilisé. Sous Windows,
cliquez sur le nom du joueur pour ouvrir Randopolis avec `randopolis://`. Si le lanceur est déjà ouvert, il réutilise
sa fenêtre. **Jouer avec Archipelago** ouvre `archipelago://` si un gestionnaire est enregistré. Sinon, recopiez
l’adresse de l’hôte, le port et le nom du joueur dans votre client.

Le [Discord de Randopolis](/discord) permet de poser des questions et de trouver d’autres joueurs.

## Quels termes dois-je connaître ?

Le [glossaire](/glossary/fr/) définit le vocabulaire courant des randomizers et du jeu en multimonde.

## Tout le monde doit-il se connecter en même temps ?

Non. Le groupe peut jouer en mode synchrone, tous ensemble, ou en mode asynchrone, chacun à son rythme. La configuration
est la même. Le groupe choisit comment organiser la partie. Si un joueur part plus tôt, `!release` peut envoyer ses
objets restants à leurs destinataires, selon les réglages de la salle. Voir le [guide des commandes du serveur](/tutorial/Archipelago/commands_fr).

## Un objet peut-il se retrouver dans un endroit inaccessible ?

Le générateur tient compte de la logique de chaque jeu et des réglages choisis pour placer les objets nécessaires dans
des emplacements accessibles. Certains jeux permettent d’activer des glitches ou techniques avancées qui ouvrent
d’autres emplacements.

<a id="comment-intégrer-un-nouveau-jeu-à-archipelago"></a>

## Comment ajouter un jeu à Randopolis ?

Commencez par chercher le jeu dans le [catalogue](/games). Si vous disposez d’un fichier `.apworld`
de confiance, ouvrez **Installer des APWorlds** dans le lanceur Windows. Cet ajout reste local.
Le [guide des mondes personnalisés](/tutorial/Archipelago/setup_fr#playing-with-custom-worlds)
explique comment générer la seed et l’héberger.

Pour créer une intégration, consultez le [guide de développement d’Archipelago](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/adding%20games.md).
Vous pouvez poser vos questions sur la compatibilité avec notre lanceur ou notre site sur le
[Discord de Randopolis](/discord).
