# Installateur Windows de Randopolis

Dans les [Releases de Randopolis](https://github.com/maxraynor/Randopolis/releases), ouvrez la dernière version stable et téléchargez `Randopolis-Setup-win-x64.exe` sous **Assets**. Les archives de code source servent au développement.

L’assistant installe le lanceur, les clients, le générateur et le serveur dans le profil Windows courant. Sur un nouveau poste, il propose `%LOCALAPPDATA%\Programs\Randopolis`. L’installation d’Archipelago d’origine reste indépendante.

## Mises à jour depuis le lanceur

Cliquez sur le numéro de version en bas du kiosque, à côté du bouton des fichiers. Quand une nouvelle version vérifiée est disponible, le bouton affiche **Mise à jour**. La fenêtre indique séparément la version de Randopolis et celle du moteur Archipelago.

- **Stable** est le canal par défaut. Il suit la dernière version finale publiée.
- **Bêta** inclut les versions de test et les versions finales plus récentes. Vous pouvez revenir à Stable à tout moment. La version installée sera conservée jusqu’à la prochaine version finale plus récente.

Le lanceur installé vérifie les versions en arrière-plan après avoir chargé les mondes. Les versions portables proposent une vérification manuelle.

Le bouton **Vérifier** indique le temps restant avant une nouvelle recherche. Le lanceur garde les résultats de chaque canal pendant trois minutes. Si vous changez plusieurs fois de canal pendant la recherche, il termine la vérification en cours puis affiche le résultat du dernier canal sélectionné.

En cas de panne réseau, vous pouvez réessayer après 15 secondes. Si [GitHub limite les requêtes](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api), le délai s’applique aux deux canaux et reste valable après un redémarrage du lanceur. Vous pouvez fermer cette fenêtre et continuer à jouer. Une fois le délai écoulé, cliquez sur **Vérifier**.

Terminez la génération en cours et fermez les clients et les serveurs locaux. **Installer et redémarrer** télécharge le paquet complet du lanceur et des outils fournis. Le téléchargement est annulable. Une fois le fichier contrôlé, l’assistant réutilise le dossier de l’installation Windows, affiche sa progression et rouvre le kiosque. Les APWorlds personnels restent sous votre contrôle.

## Première mise à jour depuis la V1.0.0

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

## The Wind Waker sous Windows

L’installeur Windows de Randopolis inclut le patcher 2.6.0. Vous pouvez l’utiliser hors ligne dès la première ouverture. Préparez votre propre ISO GameCube nord-américaine et le fichier `.aptww` de votre joueur.

1. Déposez le fichier `.aptww` sur le lanceur ou sélectionnez-le avec **Ouvrir un patch**. Pour choisir le fichier plus tard, double-cliquez sur **The Wind Waker · Patcher 2.6.0** dans **Bibliothèque > Outils**.
2. Dans la fenêtre du randomizer, sélectionnez votre ISO, le dossier de sortie et, si nécessaire, le fichier du joueur. Cliquez sur **Randomize**.
3. Lancez l’ISO générée dans Dolphin, puis ouvrez **The Wind Waker** dans **Bibliothèque > Clients** pour rejoindre la salle.

Randopolis contrôle l’empreinte SHA-256 du programme dans `tools/WindWaker` à chaque ouverture. Les réglages et les modèles personnalisés restent dans `WindWaker/settings.txt` et `WindWaker/models` du dossier utilisateur Randopolis.

Si le programme manque ou si le contrôle échoue, réexécutez l’installeur hors ligne. Pour une réparation manuelle ou une utilisation depuis les sources, vous pouvez aussi importer le ZIP Windows d’origine ou demander son téléchargement tant que l’archive est disponible.

## Construction

Utiliser Windows x64, PowerShell 7 et [Inno Setup 6.7 ou plus récent](https://jrsoftware.org/inno-setup/downloads). Préparer une archive portable propre de Randopolis avec les exécutables, les bibliothèques Python et le runtime Visual C++ à la racine. Le répertoire `lib` et les ressources `data` doivent conserver leur arborescence. L’archive doit provenir d’une compilation de confiance.

Conservez l’archive Windows standard `wwrando_ap-2.6.0-windows.zip` de la [compilation de tanjo3](https://github.com/tanjo3/wwrando/actions/runs/51728635413) hors du dépôt. Le script vérifie les empreintes du ZIP et de l’exécutable. La variante Qt 5 est incompatible avec ce paquet. Indiquez le chemin du ZIP avec `-WindWakerArchive` ou placez-le à côté de l’archive portable sous son nom d’origine.

```powershell
pwsh -File .\deploy\windows\build-installer.ps1 -Archive .\Randopolis-win-x64.zip `
    -WindWakerArchive "$env:USERPROFILE\Downloads\wwrando_ap-2.6.0-windows.zip"
```

Utiliser `-Compiler` pour indiquer le chemin de `ISCC.exe` si nécessaire et `-OutputDir` pour choisir le dossier de sortie. Par défaut, le script écrit `Randopolis-Setup-win-x64.exe` et son fichier `.sha256` dans `setups`.

Le script vérifie la présence et l’architecture x64 des 18 exécutables Randopolis et de `python3.dll`. Il refuse les fichiers `Archipelago*.exe` dans toute l’archive ainsi que l’ancien lanceur `RandopolisLauncher.exe` à la racine. La version d’Archipelago provient de `Randopolis.exe` et le tag Randopolis du manifeste. La signature intervient après les essais du paquet.

Voir le [guide de compilation locale et de signature des versions](updates.md) pour préparer les deux canaux GitHub sans GitHub Actions.

## Liens de partie

L’assistant enregistre automatiquement **randopolis://**, y compris lors d’une mise à jour si l’ancienne case était décochée. La case **Ouvrir les liens archipelago:// avec Randopolis** reste facultative. Décochez-la pour continuer à utiliser une autre application pour ces liens.

- L’assistant déclare les deux protocoles dans les applications par défaut du compte Windows, avec les identifiants `Randopolis.DEV.Randopolis` et `Randopolis.DEV.Archipelago`. Il conserve l’AppId de l’installation existante et associe directement les protocoles demandés lorsque l’association est disponible ou appartient déjà à cette installation.
- Si une autre application a déjà été choisie, l’assistant propose les [paramètres des applications par défaut](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-apps-settings). Il respecte les choix protégés et les associations de fichiers. Décocher la case Archipelago ou désinstaller Randopolis retire le gestionnaire direct concerné uniquement si la commande enregistrée correspond encore à cette installation.
- Windows transmet le lien à `"Randopolis.exe" --open-uri "%1"` en utilisant le chemin absolu du lanceur. Si le kiosque de cette installation est ouvert dans la même session, le processus appelé lui transmet le lien validé puis se termine sans recharger les mondes. Sinon le lanceur démarre normalement. Le choix du client s’affiche dans le kiosque dès que les APWorlds sont prêts et que la boîte de dialogue en cours est fermée.
- Pour que les clients Archipelago et les APWorlds existants comprennent un lien `randopolis://`, le lanceur leur transmet `archipelago://` suivi du reste de l’adresse à l’identique. Le serveur, le port, le joueur, le jeu et la salle restent inchangés.

## Contrôle avant diffusion

Dans un profil de test, vérifier une installation neuve, la présence préalable d’Archipelago, un choix d’application existant et la désactivation de la case Archipelago. Tester la mise à jour depuis une version où les deux protocoles étaient décochés. Seul `randopolis://` doit être activé automatiquement dans ce cas. Vérifier la préservation des fichiers témoins dans `Players`, `output` et `custom_worlds` après mise à jour et désinstallation. Vérifier les cibles des raccourcis du menu Démarrer et du Bureau, avec et sans l’option Bureau. Après une mise à jour, les raccourcis doivent toujours pointer vers le dossier d’origine. Réexécuter l’assistant en décochant le raccourci du Bureau et vérifier que ceux du menu Démarrer restent disponibles.

Une fois les deux protocoles associés, vérifier que `randopolis://Alice:None@127.0.0.1:38281?game=Starcraft%202&room=local` et `archipelago://Alice:None@127.0.0.1:38281?game=Starcraft%202&room=local` ouvrent le même sélecteur. Répéter avec le lanceur fermé, ouvert, réduit et en cours de chargement. Vérifier que la fenêtre existante revient au premier plan et qu’une saisie en cours reste intacte. Tester aussi un jeu inconnu et un APWorld doté de son propre client. Un serveur est nécessaire uniquement pour aller jusqu’à la connexion.

### Défilement et fenêtres

- Restaurer le lanceur, puis agrandir légèrement la fenêtre. Dans une liste qui dépasse la zone visible, tester la molette dans les deux sens sur la première case, au centre et en bas à droite. Répéter dans la bibliothèque, le choix du jeu, les options et les deux colonnes de YAML.
- Faire une recherche sans résultat, utiliser le bouton proposé pour retrouver la liste et vérifier que les cases sont de nouveau cliquables.
- Dans un client, faire défiler les indices jusqu’au milieu de la liste. Redimensionner la fenêtre et vérifier que la liste ne revient pas en haut.
- Déplacer le lanceur et un client par leur barre de titre. Vérifier ensuite le redimensionnement par les bords, le double-clic pour agrandir et restaurer, puis le passage en plein écran.
