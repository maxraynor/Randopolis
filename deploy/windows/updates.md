# Publier une mise à jour Windows

Cette procédure s’adresse à la personne qui prépare les versions de Randopolis. GitHub héberge les fichiers et annonce le numéro de version. Le lanceur utilise une clé publique intégrée à sa compilation pour vérifier chaque proposition. La clé privée reste chez l’éditeur.

## Choisir un canal

| Canal de publication | Exemple de tag | Réglages de la release GitHub |
| --- | --- | --- |
| Stable | `V1.1.0` | Décocher **Pre-release** et choisir **Latest** |
| Bêta | `V1.1.0-beta.2` | Cocher **Pre-release** et conserver la version finale comme **Latest** |

Respectez la majuscule de `V` et utilisez un numéro de bêta positif. Le lanceur compare les nombres séparément. `V1.1.0-beta.10` suit `V1.1.0-beta.2`, puis `V1.1.0` termine cette série. Une correction après la version finale peut commencer à `V1.1.1-beta.1`. Une version publiée est définitive pour les postes déjà à ce numéro. Utilisez un nouveau numéro pour toute correction.

Stable interroge la [dernière release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release). Bêta parcourt les releases publiques et retient la version compatible la plus élevée, finale ou bêta. Une publication incomplète ou incohérente bloque la proposition. Publiez depuis un brouillon contenant déjà les deux fichiers.

## Préparer la clé une seule fois

Utilisez un dossier hors du dépôt, hors du dossier d’installation et hors de l’archive portable. Exécutez les commandes depuis la racine du dépôt, avec PowerShell 7 et l’environnement Python Windows du projet. Les opérations de signature demandent les paquets `cryptography` et `pywin32`.

```powershell
$keys = Join-Path $env:LOCALAPPDATA 'Randopolis\SigningKeys'
$key = Join-Path $keys 'publication.rpkey'
python -m deploy.windows.sign_release init --key $key
```

Choisissez une longue phrase secrète unique. Conservez une sauvegarde chiffrée hors ligne de `publication.rpkey` et une copie de `publication.pub`. Le secret et la phrase restent hors des releases, du dépôt et de l’ordinateur des joueurs. Une machine de compilation peut utiliser uniquement le fichier public. La signature peut ensuite se faire sur un autre poste de confiance.

Pour les essais privés, utilisez **une autre paire**. Le paramètre `--local-test` protège cette clé d’essai avec [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) sous le compte Windows courant.

```powershell
$key = Join-Path $keys 'essai.rpkey'
python -m deploy.windows.sign_release init --key $key --local-test
```

Les étapes suivantes utilisent la paire choisie dans `$key`. Un lanceur de test ne reconnaît que sa clé d’essai. Installez manuellement une première version officielle avec la clé de publication avant de distribuer les mises à jour publiques. En cas de perte ou de compromission de cette clé, interrompez les publications et distribuez un nouvel installeur de confiance par un moyen vérifié indépendamment.

## Compiler et tester

Partez d’une copie propre du code à distribuer sans données de joueur, avec [l’environnement Windows de développement](../../docs/running%20from%20source.md) et Inno Setup 6.7 ou plus récent. La commande suivante suppose Python 3.13 x64. Utilisez une sortie neuve à chaque compilation. Conservez le même fichier public pour toutes les versions destinées à une installation donnée.

Préparez aussi le [ZIP Windows standard du patcher Wind Waker 2.6.0](README.md#construction). Une compilation avec clé publique exige cette archive lors de la création de l’installeur. Adaptez son chemin si nécessaire.

```powershell
$ErrorActionPreference = 'Stop'
$windWaker = (Resolve-Path -LiteralPath "$env:USERPROFILE\Downloads\wwrando_ap-2.6.0-windows.zip").Path
$tag = 'V1.1.0-beta.2'
$public = [IO.Path]::ChangeExtension($key, '.pub')
$env:RANDOPOLIS_TAG = $tag
$env:RANDOPOLIS_PUBLIC_KEY_FILE = (Resolve-Path -LiteralPath $public).Path
$dist = Join-Path $PWD "setups\$tag"
$archive = Join-Path $dist 'Randopolis-win-x64.zip'
$exe = Join-Path $dist 'Randopolis-Setup-win-x64.exe'
New-Item -ItemType Directory -Path $dist | Out-Null
python setup.py build_exe --yes
if ($LASTEXITCODE) { throw 'Échec de la compilation' }
$payload = (Resolve-Path 'build\exe.win-amd64-3.13').Path
[IO.Compression.ZipFile]::CreateFromDirectory($payload, $archive)
& .\deploy\windows\build-installer.ps1 -Archive $archive -WindWakerArchive $windWaker -OutputDir $dist
```

Le tag et la clé publique sont figés dans le programme. Modifier une variable d’environnement sur le poste du joueur ne change aucun des deux. Le moteur Archipelago conserve sa propre version. Une compilation sans clé intégrée refuse toute mise à jour automatique.

Testez l’installeur sur un profil dédié. Hors ligne, vérifiez l’ouverture du patcher Wind Waker par la tuile, le dépôt d’un fichier `.aptww` et **Ouvrir un patch**. Vérifiez aussi le lancement, une génération, un client connecté, la fermeture du kiosque, les fichiers de joueur et les deux protocoles. Pour les contrôles de distribution, consultez la [liste de vérification Windows](README.md#contrôle-avant-diffusion).

## Signer le fichier testé

La commande de signature lit la version de l’installeur sans l’exécuter. Utilisez la clé privée correspondant à la clé publique de la version déjà installée. Gardez les fichiers `.pub` et `.rpkey` côte à côte sur la machine de signature.

```powershell
python -m deploy.windows.sign_release sign $exe --tag $tag --key $key
if ($LASTEXITCODE) { throw 'Échec de la signature' }
python -m deploy.windows.sign_release verify $exe --tag $tag --public $public
if ($LASTEXITCODE) { throw 'Échec de la vérification' }
```

La [signature Ed25519](https://cryptography.io/en/stable/hazmat/primitives/asymmetric/ed25519/) couvre le tag, le canal, la cible Windows x64, le nom du fichier, sa taille et son empreinte SHA-256. Le fichier `.sig` contient une ligne JSON suivie de la signature en base64. Les fins de ligne font partie du format. Transférez le fichier tel quel.

## Mettre en ligne

1. Préparez manuellement un brouillon dans les [Releases Randopolis](https://github.com/maxraynor/Randopolis/releases). Vérifiez le tag, sa cible et le réglage du canal.
2. Joignez `Randopolis-Setup-win-x64.exe` et `Randopolis-Setup-win-x64.exe.sig`. Le fichier `.sha256` est facultatif pour les vérifications manuelles. Aucun fichier de clé n’est à joindre.
3. Publiez et contrôlez depuis la version précédente. Vérifiez que le changement de canal persiste, que l’annulation préserve la version installée et qu’un second démarrage ne repropose pas la mise à jour.

L’installeur est vérifié de nouveau sous verrou Windows avant son ouverture. La signature du fichier `.sig` protège les mises à jour au sein de Randopolis. Elle est distincte d’Authenticode et ne garantit aucune décision de SmartScreen. La première installation, l’intégrité du poste qui signe et la disponibilité de GitHub restent des points de confiance.
