# Randopolis

[Télécharger la V1 pour Windows](https://github.com/maxraynor/Randopolis/releases) · [Site](https://randopolis.fr/) · [Guides par jeu](https://randopolis.fr/tutorial/) · [Discord](https://discord.com/invite/SM95hX9v5z) · [Signaler un bug](https://github.com/maxraynor/Randopolis/issues) · [English](#playing-with-randopolis)

Randopolis réunit un **lanceur Windows** et un **site pour créer, héberger et suivre des parties multimonde**.
Chaque joueur peut choisir un jeu différent. Un coffre ouvert dans A Link to the Past peut ainsi contenir
un objet qui fera progresser un ami dans un autre jeu.

Pour jouer sous Windows x64, ouvrez les [Releases de Randopolis](https://github.com/maxraynor/Randopolis/releases)
et téléchargez **`Randopolis-Setup-win-x64.exe`** dans les fichiers de la **V1**.
La branche [`DEV`](https://github.com/maxraynor/Randopolis/tree/DEV) contient les changements en développement
du lanceur et du WebHost.

Randopolis est un projet communautaire indépendant basé sur [Archipelago](https://archipelago.gg/).
Il reprend son générateur, son serveur, son protocole et les intégrations de jeux appelées APWorlds.

**Linux et macOS** — Le lanceur Randopolis V1 est réservé à Windows. Sous Linux, utilisez
[l’AppImage d’Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases). Sur Mac, suivez le
[guide d’installation d’Archipelago](https://randopolis.fr/tutorial/Archipelago/mac_fr).
Vous pouvez rejoindre la même salle Randopolis avec votre client.

## Rejoindre une partie

1. Ouvrez la salle partagée par l’hôte. Consultez le [guide du jeu](https://randopolis.fr/tutorial/)
   pour préparer le client, le patch ou le mod dont vous avez besoin.
2. Sous Windows, cliquez sur **votre nom** pour ouvrir Randopolis, puis choisissez le client du jeu.
   Si le lanceur est déjà ouvert, la même fenêtre affiche le choix du client.
3. Sous Linux et macOS, choisissez **Jouer avec Archipelago** si `archipelago://` est associé à votre client.
   Pour une connexion manuelle, recopiez l’adresse et le port affichés dans la salle
   et utilisez le nom de joueur choisi dans le YAML.

L’[installateur Windows](deploy/windows/README.md) enregistre automatiquement `randopolis://`.
Vous pouvez lui confier aussi les liens `archipelago://` ou garder votre application habituelle.
En cas de doute, vérifiez l’association choisie dans les applications par défaut de Windows.

## Organiser une partie

| Étape | Sur [randopolis.fr](https://randopolis.fr/) | Dans le lanceur |
| --- | --- | --- |
| Préparer un YAML par monde | Choisissez un jeu dans le [catalogue](https://randopolis.fr/games) et ouvrez ses options. | Dans **Options Creator**, choisissez le jeu et exportez votre YAML dans le dossier des joueurs. |
| Générer la seed | [Vérifiez les YAML](https://randopolis.fr/check), puis [envoyez-les ensemble](https://randopolis.fr/generate). | Dans **Générer**, ouvrez les sous-dossiers utiles et vérifiez la colonne **Sélection** avant de lancer la génération. |
| Héberger | Sur la page de la seed, cliquez sur **Créer une nouvelle salle** et partagez son adresse. | Dans **Héberger**, choisissez **En local** ou **Sur Randopolis** pour [importer la seed](https://randopolis.fr/uploads). |

Pour ajouter des jeux absents du catalogue, utilisez **Installer des APWorlds** et choisissez un ou plusieurs
fichiers `.apworld` de confiance. Ces extensions peuvent exécuter du code sur votre ordinateur.
Le site et le lanceur ont chacun leur liste de jeux. Si un jeu manque sur le site, générez la seed en local.

Pour reprendre une partie, retrouvez la salle dans [Mon contenu](https://randopolis.fr/user-content).
Ouvrez la salle existante pour conserver la progression. Gardez votre [code de session](https://randopolis.fr/session) privé.

[Guide de démarrage](https://randopolis.fr/tutorial/Archipelago/setup_fr) · [FAQ](https://randopolis.fr/faq/fr/) · [Glossaire](https://randopolis.fr/glossary/fr/)

## Playing with Randopolis

Randopolis is a community fork of Archipelago. Download `Randopolis-Setup-win-x64.exe` from
[Randopolis V1 on GitHub Releases](https://github.com/maxraynor/Randopolis/releases).
The Windows launcher and the WebHost share the same multiworld
protocol. See the [English setup guide](https://randopolis.fr/tutorial/Archipelago/setup_en),
[game guides](https://randopolis.fr/tutorial/) and [FAQ](https://randopolis.fr/faq/en/).

- **Linux and macOS** — The Randopolis V1 launcher is for Windows only. Use the [Archipelago AppImage](https://github.com/ArchipelagoMW/Archipelago/releases)
  on Linux or the [Archipelago macOS guide](https://randopolis.fr/tutorial/Archipelago/mac_en). Keep the same Randopolis room.
- **Joining a room** — On Windows, click your player name to choose a client in Randopolis. **Jouer avec Archipelago**
  uses the application registered for `archipelago://`. You can also copy the room address and port into your game client.
- **Hosting** — Create one YAML per world in **Options Creator**. Use **Générer** to select your files, then
  **Héberger** to host locally or upload your seed. Reopen the same room to resume play.
- **Custom games** — Install trusted `.apworld` files through **Installer des APWorlds**. If the game is missing
  from the hosted catalogue, generate locally and upload the resulting archive.

<details>
<summary>Games included in this source tree</summary>

* The Legend of Zelda: A Link to the Past
* Factorio
* Subnautica
* Risk of Rain 2
* The Legend of Zelda: Ocarina of Time
* Timespinner
* Super Metroid
* Secret of Evermore
* Final Fantasy
* VVVVVV
* Raft
* Super Mario 64
* Meritous
* Super Metroid/Link to the Past combo randomizer (SMZ3)
* ChecksFinder
* Hollow Knight
* The Witness
* Sonic Adventure 2: Battle
* Starcraft 2
* Dark Souls 3
* Super Mario World
* Pokémon Red and Blue
* Hylics 2
* Overcooked! 2
* Zillion
* Lufia II Ancient Cave
* Blasphemous
* Wargroove
* Stardew Valley
* The Legend of Zelda
* The Messenger
* Kingdom Hearts 2
* The Legend of Zelda: Link's Awakening DX
* Adventure
* DLC Quest
* Noita
* Undertale
* Bumper Stickers
* Mega Man Battle Network 3: Blue Version
* Muse Dash
* DOOM 1993
* Terraria
* Lingo
* Pokémon Emerald
* DOOM II
* Shivers
* Heretic
* Landstalker: The Treasures of King Nole
* Final Fantasy Mystic Quest
* TUNIC
* Kirby's Dream Land 3
* Celeste 64
* Castlevania 64
* A Short Hike
* Yoshi's Island
* Mario & Luigi: Superstar Saga
* Bomb Rush Cyberfunk
* Aquaria
* Yu-Gi-Oh! Ultimate Masters: World Championship Tournament 2006
* A Hat in Time
* Old School Runescape
* Kingdom Hearts 1
* Mega Man 2
* Yacht Dice
* Faxanadu
* Saving Princess
* Castlevania: Circle of the Moon
* Inscryption
* Civilization VI
* The Legend of Zelda: The Wind Waker
* Jak and Daxter: The Precursor Legacy
* Super Mario Land 2: 6 Golden Coins
* shapez
* Paint
* Celeste (Open World)
* Choo-Choo Charles
* APQuest
* Satisfactory
* EarthBound
* Mega Man 3
* Gauntlet Legends

</details>

## Development

- [Tests et validation de Randopolis](docs/validation-randopolis.md) · [GitHub Actions](https://github.com/maxraynor/Randopolis/actions/workflows/build.yml)
- [Documentation index](docs/README.md) · [Running from source](docs/running%20from%20source.md) · [Windows installer](deploy/windows/README.md)
- [WebHost](WebHostLib/README.md) · [Container deployment](docs/deploy%20using%20containers.md) · [WebHost API](docs/webhost%20api.md)
- [Schéma réseau en français](docs/network%20diagram/network%20diagram.fr.md) · [Network diagram in English](docs/network%20diagram/network%20diagram.md)
- [Contributing](docs/contributing.md) · [Code of conduct](docs/code_of_conduct.md)

## Crédits et licences

**© 2026 Randopolis - Powered by Archipelago**

Merci à la [communauté Archipelago](https://archipelago.gg/), aux
[contributeurs du projet d’origine](https://github.com/ArchipelagoMW/Archipelago/graphs/contributors),
aux auteurs des APWorlds et des guides, ainsi qu’à [Sphere Tracker](https://spheretracker.de/) pour son outil de suivi.

La [licence MIT du dépôt](LICENSE) conserve les mentions de LLCoolDave, Berserker66, CaitSith2 et LegendaryLinux.
Certains sous-dossiers ont leur propre licence. Les mentions de chaque module et des ressources tierces restent applicables.
Voir aussi les [polices du lanceur](data/randopolis/OFL.txt) et les [ressources du WebHost](WebHostLib/README.md).

## History

The following account comes from [Archipelago’s original README](https://github.com/ArchipelagoMW/Archipelago#history).

Archipelago is built upon a strong legacy of brilliant hobbyists. We want to honor that legacy by showing it here.
The repositories which Archipelago is built upon, inspired by, or otherwise owes its gratitude to are:

* [bonta0's MultiWorld](https://github.com/Bonta0/ALttPEntranceRandomizer/tree/multiworld_31)
* [AmazingAmpharos' Entrance Randomizer](https://github.com/AmazingAmpharos/ALttPEntranceRandomizer)
* [VT Web Randomizer](https://github.com/sporchia/alttp_vt_randomizer)
* [Dessyreqt's alttprandomizer](https://github.com/Dessyreqt/alttprandomizer)
* [Zarby89's](https://github.com/Ijwu/Enemizer/commits?author=Zarby89)
  and [sosuke3's](https://github.com/Ijwu/Enemizer/commits?author=sosuke3) contributions to Enemizer, which make up the
  vast majority of Enemizer contributions.

We recognize that there is a strong community of incredibly smart people that have come before us and helped pave the
path. Just because one person's name may be in a repository title does not mean that only one person made that project
happen. We can't hope to perfectly cover every single contribution that lead up to Archipelago, but we hope to honor
them fairly.

### Path to the Archipelago

Archipelago was directly forked from bonta0's `multiworld_31` branch of ALttPEntranceRandomizer (this project has a
long legacy of its own, please check it out linked above) on January 12, 2020. The repository was then named to
_MultiWorld-Utilities_ to better encompass its intended function. As Archipelago matured, then known as
"Berserker's MultiWorld" by some, we found it necessary to transform our repository into a root level repository
(as opposed to a 'forked repo') and change the name (which came later) to better reflect our project.

## Related Repositories

Archipelago also draws on the work of the maintainers and contributors of these projects.

* [z3randomizer](https://github.com/ArchipelagoMW/z3randomizer)
* [Enemizer](https://github.com/Ijwu/Enemizer)
* [Ocarina of Time Randomizer](https://github.com/TestRunnerSRL/OoT-Randomizer)
