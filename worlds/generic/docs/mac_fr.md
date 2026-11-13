# Installer Archipelago depuis les sources sur macOS

Ce guide explique comment créer et lancer l’application Archipelago depuis le code source sous macOS.

## Prérequis

Installez [Python pour macOS](https://www.python.org/downloads/macos/) en version 3.12.10 à 3.13 et [Xcode](https://apps.apple.com/us/app/xcode/id497799835). Téléchargez les [sources d’Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases). Pour les jeux SNES qui en ont besoin, téléchargez aussi [SNI pour Darwin](https://github.com/alttpo/sni/releases) et un émulateur compatible, par exemple [RetroArch](https://www.retroarch.com/?page=platforms). Pour générer certaines seeds d’A Link to the Past en local, vous pouvez avoir besoin d’[EnemizerCLI](https://github.com/Ijwu/Enemizer/releases).

## Construire l’application

1. Décompressez l’archive des sources et déplacez le dossier Archipelago hors de Téléchargements.
2. Ouvrez le Terminal dans ce dossier. Créez un environnement virtuel avec `python3 -m venv venv`, puis activez-le avec `source venv/bin/activate`. Pour le quitter plus tard, utilisez `deactivate`.
3. Exécutez `python3 setup.py bdist_mac`. Une fois la compilation terminée, ouvrez le dossier `build` dans le Finder et copiez l’application Archipelago dans Applications.

## Lancer un client

Ouvrez le lanceur Archipelago. Si votre jeu n’a pas besoin de patch, sélectionnez son client dans la colonne de droite. Sinon, cliquez sur `Open Patch` et ouvrez le fichier reçu, par exemple un fichier `.apsm`, `.aplttp` ou `.apsmz3`. Si le client vous demande une ROM, indiquez celle que vous possédez.

## Jeux SNES

Pour RetroArch, suivez le [guide A Link to the Past](/tutorial/A%20Link%20to%20the%20Past/multiworld_fr). Décompressez SNI, renommez son dossier `SNI` et placez-le dans le dossier Archipelago. Il devrait démarrer avec le client SNI. Si nécessaire, lancez son exécutable manuellement. Si vous utilisez EnemizerCLI, décompressez-le dans un dossier `EnemizerCLI` placé dans le dossier Archipelago pour que `Generate.py` le trouve.
