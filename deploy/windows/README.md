# Installateur Windows de Randopolis DEV

L’assistant installe le lanceur, les clients, le générateur et le serveur dans le profil Windows courant. Il utilise un identifiant et un dossier propres à Randopolis DEV. L’installateur Archipelago d’origine reste indépendant.

## Construction

Utiliser Windows x64, PowerShell 7 et [Inno Setup 6.7 ou plus récent](https://jrsoftware.org/inno-setup/downloads). Préparer une archive portable propre de la branche DEV avec les exécutables, les bibliothèques Python et le runtime Visual C++ à la racine. Le répertoire `lib` et les ressources `data` doivent conserver leur arborescence. L’archive doit provenir d’une compilation de confiance.

Depuis la racine du dépôt, exécuter la commande suivante.

```powershell
pwsh -File .\deploy\windows\build-installer.ps1 -Archive .\Randopolis-DEV-win-x64.zip
```

Utiliser `-Compiler` pour indiquer le chemin de `ISCC.exe` si nécessaire et `-OutputDir` pour choisir le dossier de sortie. Par défaut, le script écrit `Randopolis-DEV-Setup-win-x64.exe` et son fichier `.sha256` dans `setups`. La version de l’assistant provient de l’exécutable du lanceur. Cette étape ne signe pas le paquet.

## Liens de partie

- Le raccourci du menu Démarrer ouvre le kiosque. L’activation d’un lien utilise `"ArchipelagoLauncher.exe" --open-uri "%1"` avec le chemin absolu de l’exécutable.
- Le lanceur valide l’unique argument avant le chargement des mondes. Le sélecteur conserve le lien complet pour le client choisi, y compris les clients enregistrés par les APWorlds.
- `protocol.iss` déclare le ProgID `Randopolis.DEV.Archipelago` dans le profil courant. Si la tâche est cochée et la clé utilisateur disponible, il enregistre aussi le gestionnaire direct. Les associations de fichiers et le choix protégé de Windows restent intacts.
- Si une autre application a déjà été choisie, l’assistant propose les [paramètres des applications par défaut](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-apps-settings). La désinstallation retire le gestionnaire direct uniquement si la commande enregistrée correspond encore à cette installation.

## Contrôle avant diffusion

Dans un profil de test, vérifier une installation neuve, la présence préalable d’Archipelago, un choix d’application existant et la désactivation de la tâche. Tester également une mise à jour et une désinstallation avec des fichiers témoins dans `Players`, `output` et `custom_worlds`.

Un lien de test local tel que `archipelago://Alice:None@127.0.0.1:38281?game=Starcraft%202&room=local` doit ouvrir le choix du client. Vérifier aussi un jeu inconnu et un APWorld doté de son propre client. Un serveur est nécessaire uniquement pour aller jusqu’à la connexion.

### Défilement et fenêtres

- Restaurer le lanceur, puis agrandir légèrement la fenêtre. Dans une liste qui dépasse la zone visible, tester la molette dans les deux sens sur la première case, au centre et en bas à droite. Répéter dans la bibliothèque, le choix du jeu, les options et les deux colonnes de YAML.
- Faire une recherche sans résultat, utiliser le bouton proposé pour retrouver la liste et vérifier que les cases sont de nouveau cliquables.
- Dans un client, faire défiler les indices jusqu’au milieu de la liste. Redimensionner la fenêtre et vérifier que la liste ne revient pas en haut.
- Déplacer le lanceur et un client par leur barre de titre. Vérifier ensuite le redimensionnement par les bords, le double-clic pour agrandir et restaurer, puis le passage en plein écran.
