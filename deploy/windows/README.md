# Installateur Windows de Randopolis

L’assistant installe le lanceur, les clients, le générateur et le serveur dans le profil Windows courant. Sur un nouveau poste, il propose `%LOCALAPPDATA%\Programs\Randopolis`. L’installation d’Archipelago d’origine reste indépendante.

## Mise à jour d’une ancienne installation

Fermer le lanceur, ses clients et les éventuels serveurs locaux avant la mise à jour. Exécuter le nouvel installateur sans désinstaller l’ancien. L’assistant réutilise le dossier choisi précédemment, y compris les installations nommées `Randopolis Launcher V1` ou `Randopolis DEV`. Le même identifiant d’installation est conservé. Les fichiers personnels restent à leur emplacement.

Le groupe du menu Démarrer et le raccourci facultatif du Bureau prennent le nom **Randopolis**. Le second raccourci du menu Démarrer ouvre le dossier de l’installation. L’assistant retire les anciens raccourcis de Randopolis Launcher V1 et Randopolis DEV seulement s’ils pointent vers le lanceur de cette installation sans arguments. Il laisse en place les liens personnalisés et les autres raccourcis. Le choix du raccourci facultatif du Bureau est conservé d’une mise à jour à l’autre.

À la fin d’une mise à jour réussie, l’assistant vérifie les anciens exécutables dans le dossier d’installation enregistré. Il retire uniquement les fichiers dont le nom et l’empreinte SHA-256 correspondent à une version de Randopolis déjà distribuée. Il conserve les fichiers modifiés ou inconnus.

### Noms des programmes

Le raccourci **Randopolis** ouvre `Randopolis.exe`. Utilisez `RandopolisLauncherDebug.exe` pour afficher la console de diagnostic.

Les 18 exécutables Windows de Randopolis portent la même icône que le lanceur. Les 16 programmes ci-dessous prennent aussi le préfixe `Randopolis`. Les icônes propres aux jeux et aux outils tiers sont conservées.

| Fonction | Ancien nom | Nouveau nom |
| --- | --- | --- |
| Génération | `ArchipelagoGenerate.exe` | `RandopolisGenerate.exe` |
| Hébergement local | `ArchipelagoServer.exe` | `RandopolisServer.exe` |
| Options Creator | `ArchipelagoOptionsCreator.exe` | `RandopolisOptionsCreator.exe` |
| Client texte | `ArchipelagoTextClient.exe` | `RandopolisTextClient.exe` |
| Autres clients et ajusteurs | `Archipelago…Client.exe` et `Archipelago…Adjuster.exe` | `Randopolis…Client.exe` et `Randopolis…Adjuster.exe` |

Le lanceur continue à reconnaître les anciens noms via `worlds.LauncherComponents.get_exe`. Si un script, un raccourci personnel ou une extension appelle directement un ancien fichier, remplacez sa cible par le nouveau nom dans le même dossier. Les utilitaires SNI, les outils de compression et les programmes fournis par des APWorlds externes conservent leurs noms.

## Construction

Utiliser Windows x64, PowerShell 7 et [Inno Setup 6.7 ou plus récent](https://jrsoftware.org/inno-setup/downloads). Préparer une archive portable propre de Randopolis avec les exécutables, les bibliothèques Python et le runtime Visual C++ à la racine. Le répertoire `lib` et les ressources `data` doivent conserver leur arborescence. L’archive doit provenir d’une compilation de confiance.

Depuis la racine du dépôt, exécuter la commande suivante.

```powershell
pwsh -File .\deploy\windows\build-installer.ps1 -Archive .\Randopolis-win-x64.zip
```

Utiliser `-Compiler` pour indiquer le chemin de `ISCC.exe` si nécessaire et `-OutputDir` pour choisir le dossier de sortie. Par défaut, le script écrit `Randopolis-Setup-win-x64.exe` et son fichier `.sha256` dans `setups`.

Le script vérifie la présence et l’architecture x64 des 18 exécutables Randopolis et de `python3.dll`. Il refuse les fichiers `Archipelago*.exe` dans toute l’archive ainsi que l’ancien lanceur `RandopolisLauncher.exe` à la racine. La version d’Archipelago provient de `Randopolis.exe`. Le script ne signe pas le paquet.

## Liens de partie

Les cases **randopolis://** et **archipelago://** se règlent séparément. On peut ainsi ouvrir les liens Randopolis avec le kiosque et conserver une autre application pour Archipelago. Le site peut continuer à publier des liens `archipelago://`.

- L’assistant déclare les deux protocoles dans les applications par défaut du compte Windows, avec les identifiants `Randopolis.DEV.Randopolis` et `Randopolis.DEV.Archipelago`. Il conserve l’AppId de l’installation existante. Il active les liens cochés lorsque l’association est disponible ou appartient déjà à cette installation.
- Si une autre application a déjà été choisie, l’assistant propose les [paramètres des applications par défaut](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-apps-settings). Il respecte les choix protégés et les associations de fichiers. Décocher une case ou désinstaller retire le gestionnaire direct uniquement si la commande enregistrée correspond encore à cette installation.
- Windows transmet le lien à `"Randopolis.exe" --open-uri "%1"` en utilisant le chemin absolu du lanceur. Le lanceur valide l’unique argument avant de charger les mondes, puis propose les clients compatibles.
- Pour que les clients Archipelago et les APWorlds existants comprennent un lien `randopolis://`, le lanceur leur transmet `archipelago://` suivi du reste de l’adresse à l’identique. Le serveur, le port, le joueur, le jeu et la salle restent inchangés.

## Contrôle avant diffusion

Dans un profil de test, vérifier une installation neuve, la présence préalable d’Archipelago, un choix d’application existant et la désactivation de la tâche. Tester également une mise à jour et une désinstallation avec des fichiers témoins dans `Players`, `output` et `custom_worlds`. Vérifier les cibles des raccourcis du menu Démarrer et du Bureau, avec et sans l’option Bureau. Après une mise à jour, les raccourcis doivent toujours pointer vers le dossier d’origine. Réexécuter l’assistant en décochant le raccourci du Bureau et vérifier que ceux du menu Démarrer restent disponibles.

Vérifier que `randopolis://Alice:None@127.0.0.1:38281?game=Starcraft%202&room=local` et `archipelago://Alice:None@127.0.0.1:38281?game=Starcraft%202&room=local` ouvrent le même sélecteur. Vérifier les deux cases séparément, puis ensemble. Vérifier aussi un jeu inconnu et un APWorld doté de son propre client. Un serveur est nécessaire uniquement pour aller jusqu’à la connexion.

### Défilement et fenêtres

- Restaurer le lanceur, puis agrandir légèrement la fenêtre. Dans une liste qui dépasse la zone visible, tester la molette dans les deux sens sur la première case, au centre et en bas à droite. Répéter dans la bibliothèque, le choix du jeu, les options et les deux colonnes de YAML.
- Faire une recherche sans résultat, utiliser le bouton proposé pour retrouver la liste et vérifier que les cases sont de nouveau cliquables.
- Dans un client, faire défiler les indices jusqu’au milieu de la liste. Redimensionner la fenêtre et vérifier que la liste ne revient pas en haut.
- Déplacer le lanceur et un client par leur barre de titre. Vérifier ensuite le redimensionnement par les bords, le double-clic pour agrandir et restaurer, puis le passage en plein écran.
