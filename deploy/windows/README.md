# Installateur Windows de Randopolis

L’assistant installe le lanceur, les clients, le générateur et le serveur dans le profil Windows courant. Sur un nouveau poste, il propose `%LOCALAPPDATA%\Programs\Randopolis`. L’installation d’Archipelago d’origine reste indépendante.

## Mise à jour d’une ancienne installation

Fermer le lanceur, ses clients et les éventuels serveurs locaux avant la mise à jour. Exécuter le nouvel installateur sans désinstaller l’ancien. L’assistant réutilise le dossier choisi précédemment, y compris les installations nommées `Randopolis Launcher V1` ou `Randopolis DEV`. Le même identifiant d’installation est conservé. Les fichiers personnels restent à leur emplacement.

Le groupe du menu Démarrer et le raccourci facultatif du Bureau prennent le nom **Randopolis**. Le second raccourci du menu Démarrer ouvre le dossier de l’installation. L’assistant retire les anciens raccourcis de Randopolis Launcher V1 et Randopolis DEV seulement s’ils pointent vers le lanceur de cette installation sans arguments. Il laisse en place les liens personnalisés et les autres raccourcis. Le choix du raccourci facultatif du Bureau est conservé d’une mise à jour à l’autre. Windows peut conserver l’ancien nom sur une épingle créée manuellement.

## Construction

Utiliser Windows x64, PowerShell 7 et [Inno Setup 6.7 ou plus récent](https://jrsoftware.org/inno-setup/downloads). Préparer une archive portable propre de Randopolis avec les exécutables, les bibliothèques Python et le runtime Visual C++ à la racine. Le répertoire `lib` et les ressources `data` doivent conserver leur arborescence. L’archive doit provenir d’une compilation de confiance.

Depuis la racine du dépôt, exécuter la commande suivante.

```powershell
pwsh -File .\deploy\windows\build-installer.ps1 -Archive .\Randopolis-win-x64.zip
```

Utiliser `-Compiler` pour indiquer le chemin de `ISCC.exe` si nécessaire et `-OutputDir` pour choisir le dossier de sortie. Par défaut, le script écrit `Randopolis-Setup-win-x64.exe` et son fichier `.sha256` dans `setups`.

Le paquet doit contenir `Randopolis.exe`, l’exécutable principal, et les deux exécutables de compatibilité `RandopolisLauncher.exe` et `ArchipelagoLauncher.exe`, recompilés depuis le code courant. Le processus Windows, le produit, les métadonnées de l’installateur et les raccourcis affichent **Randopolis**. Le dossier d’installation par défaut reste `Randopolis`. Le script vérifie que les trois exécutables et `python3.dll` sont des binaires x64. La version d’Archipelago provient de `Randopolis.exe`. Cette étape ne signe pas le paquet.

## Liens de partie

- Le raccourci du menu Démarrer ouvre le kiosque. L’activation d’un lien utilise `"Randopolis.exe" --open-uri "%1"` avec le chemin absolu de l’exécutable.
- Le lanceur valide l’unique argument avant le chargement des mondes. Le sélecteur conserve le lien complet pour le client choisi, y compris les clients enregistrés par les APWorlds.
- Windows affiche **Randopolis** dans ses applications par défaut. L’identifiant interne `Randopolis.DEV.Archipelago` et l’AppId Inno Setup restent stables pour conserver les choix et le dossier d’installation existants. À la mise à jour, l’assistant reconnaît les commandes directes de l’ancien lanceur (`Randopolis.exe`, `RandopolisLauncher.exe` ou `ArchipelagoLauncher.exe`) dans le dossier d’installation précédent et les bascule vers `Randopolis.exe`. Il nettoie les anciennes inscriptions Randopolis Launcher V1 et Randopolis DEV uniquement si elles pointent vers les clés appartenant à cette installation. Si l’option est cochée et la clé du profil disponible, l’assistant enregistre aussi le gestionnaire direct. Les associations de fichiers et le choix protégé de Windows restent intacts.
- Si une autre application a déjà été choisie, l’assistant propose les [paramètres des applications par défaut](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-apps-settings). La désinstallation retire le gestionnaire direct uniquement si la commande enregistrée correspond encore à cette installation.

## Contrôle avant diffusion

Dans un profil de test, vérifier une installation neuve, la présence préalable d’Archipelago, un choix d’application existant et la désactivation de la tâche. Tester également une mise à jour et une désinstallation avec des fichiers témoins dans `Players`, `output` et `custom_worlds`. Vérifier les cibles des raccourcis du menu Démarrer et du Bureau, avec et sans l’option Bureau. Après une mise à jour, les raccourcis doivent toujours pointer vers le dossier d’origine. Réexécuter l’assistant en décochant le raccourci du Bureau et vérifier que ceux du menu Démarrer restent disponibles.

Un lien de test local tel que `archipelago://Alice:None@127.0.0.1:38281?game=Starcraft%202&room=local` doit ouvrir le choix du client. Vérifier aussi un jeu inconnu et un APWorld doté de son propre client. Un serveur est nécessaire uniquement pour aller jusqu’à la connexion.

### Défilement et fenêtres

- Restaurer le lanceur, puis agrandir légèrement la fenêtre. Dans une liste qui dépasse la zone visible, tester la molette dans les deux sens sur la première case, au centre et en bas à droite. Répéter dans la bibliothèque, le choix du jeu, les options et les deux colonnes de YAML.
- Faire une recherche sans résultat, utiliser le bouton proposé pour retrouver la liste et vérifier que les cases sont de nouveau cliquables.
- Dans un client, faire défiler les indices jusqu’au milieu de la liste. Redimensionner la fenêtre et vérifier que la liste ne revient pas en haut.
- Déplacer le lanceur et un client par leur barre de titre. Vérifier ensuite le redimensionnement par les bords, le double-clic pour agrandir et restaurer, puis le passage en plein écran.
