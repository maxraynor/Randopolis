<a id="premiers-pas-avec-archipelago"></a>

# Premiers pas avec Randopolis

**Vous avez déjà un lien de salle ?** Passez directement à la [connexion](#se-connecter-à-la-partie).
Si vous organisez la partie, rassemblez les réglages des joueurs, générez une seed et créez une salle.

<a id="installer-archipelago"></a>

## Installer Randopolis sous Windows

1. Ouvrez la **V1** dans les [Releases de Randopolis](https://github.com/maxraynor/Randopolis/releases).
   Sous **Assets**, téléchargez et exécutez `Randopolis-Setup-win-x64.exe`.
   Pour une mise à jour, fermez d’abord le lanceur, les clients et les serveurs locaux. Gardez le même dossier.
2. Les liens `randopolis://` sont enregistrés automatiquement. Laissez **Ouvrir les liens archipelago:// avec Randopolis**
   coché pour confier aussi les anciens liens à Randopolis. Décochez cette case si vous utilisez un autre lanceur pour ces liens.
3. Ouvrez **Randopolis** depuis le menu Démarrer. Le bouton **Mes fichiers** donne accès aux YAML,
   aux seeds générées, aux mondes personnalisés et au dossier d’installation.

Le lanceur inclut le générateur et le serveur d’Archipelago. Consultez le [guide du jeu](/tutorial/)
pour les mods, émulateurs et autres prérequis.

## Jouer sous Linux ou macOS

Le lanceur Randopolis V1 est réservé à Windows. Vous pouvez jouer dans la **même salle Randopolis**
avec le client Archipelago adapté à votre jeu.

- **Linux** — Téléchargez l’[AppImage d’Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases) et autorisez son exécution.
- **macOS** — Suivez le [guide d’installation d’Archipelago sur Mac](/tutorial/Archipelago/mac_fr).

Si votre système reconnaît les liens `archipelago://`, cliquez sur **Jouer avec Archipelago** à côté
de votre nom. Sinon, lancez le client du jeu et saisissez l’adresse, le port et le nom de joueur de la salle.
Les étapes ci-dessous qui mentionnent le lanceur Randopolis concernent Windows. Les fonctions du site restent disponibles sur les trois systèmes.

## Préparer les fichiers YAML

Un YAML contient le jeu, le nom du joueur et ses options. Prévoyez **un YAML par monde** et un nom distinct par slot.
Deux personnes qui partagent le même slot en coopération utilisent le même YAML.

- **Dans le lanceur**, ouvrez **Options Creator**, recherchez votre jeu, indiquez votre nom et réglez les options.
  Cliquez sur **Exporter le YAML**, puis **Enregistrer dans le dossier joueurs**. Le fichier apparaîtra dans **Générer**.
- **Sur le site**, ouvrez les options du jeu dans le [catalogue](/games) et cliquez sur **Exporter les options**.
  Vous pouvez ensuite [vérifier les YAML](/check) des jeux disponibles sur le site.

## Générer une partie

### Sur Randopolis

Pour jouer seul, cliquez sur **Générer une partie solo** dans les options du jeu.
Pour jouer à plusieurs, ouvrez [Générer une partie](/generate). Choisissez les réglages du serveur et les modules
de [plando](/tutorial/Archipelago/plando_fr) voulus, puis importez les YAML ensemble ou dans un ZIP.
En mode course, le fichier spoiler est désactivé. À la fin de la génération, vous arrivez sur la page de la seed.

### Sur votre ordinateur

1. Dans **Générer**, ouvrez les sous-dossiers ou recherchez un joueur. Ajoutez les fichiers voulus à **Sélection**.
   Un commentaire sur un fichier reste sur votre ordinateur, en dehors du YAML.
2. Vérifiez la sélection et cliquez sur **Générer la seed**. Le lanceur affiche l’étape en cours.
   Si le générateur indique que la seed est impossible à terminer, consultez le détail, vérifiez les options ou le plando puis relancez.
3. Retrouvez l’archive `AP_….zip` dans **Mes fichiers → Seeds générées**. Conservez-la pour l’hébergement.

**Paramètres** ouvre `host.yaml`. Modifiez les réglages de génération avant de lancer la seed.
La génération classique utilise les fichiers à la racine du dossier des joueurs et ignore la sélection affichée.

<a id="playing-with-custom-worlds"></a>

### Jouer avec des mondes personnalisés

Cliquez sur **Installer des APWorlds** pour sélectionner plusieurs fichiers `.apworld` ou déposez-les dans le lanceur.
Utilisez uniquement des sources de confiance. Ces extensions peuvent exécuter du code sur votre ordinateur.
Après le chargement, recherchez le jeu dans **Options Creator** et son éventuel client dans **Bibliothèque**.

L’ajout est local. Si le jeu est absent du [catalogue du site](/games), générez la seed dans le lanceur et
[importez l’archive obtenue](/uploads). Vérifiez avec le groupe la version du monde à utiliser.
Le site attend une seed compatible pour l’hébergement. Il ne reçoit aucun APWorld par ce formulaire.

## Héberger une partie

### Sur Randopolis

Pour une seed générée en local, choisissez **Héberger → Sur Randopolis** et
[importez l’archive ZIP ou le fichier .archipelago](/uploads). Le ZIP permet aussi de distribuer les patchs qu’il contient.
Si vous avez généré la seed sur le site, ouvrez directement sa page.

Cliquez sur **Créer une nouvelle salle** et partagez le lien de la salle. Vous y trouverez l’adresse, le port,
les fichiers des joueurs et les liens de suivi disponibles.

Pour reprendre, rouvrez **la même salle** dans [Mon contenu](/user-content). Actualisez la page si le serveur est en pause.
Créer une autre salle à partir de la seed démarre une partie indépendante. Gardez votre [code de session](/session) secret.
Il permet de retrouver votre contenu après une perte de cookies.

### Sur votre ordinateur

Choisissez **Héberger → En local** et ouvrez l’archive de la seed ou son fichier `.archipelago`.
Donnez aux joueurs une adresse et un port qu’ils peuvent joindre. Sur le même ordinateur, utilisez `localhost`
et le port indiqué par le serveur, par défaut `38281`.

## Se connecter à la partie

1. Suivez le [guide du jeu](/tutorial/). Pour un patch compatible, téléchargez le fichier de votre ligne
   et utilisez **Ouvrir un patch**. Si une ROM est requise, indiquez votre propre fichier.
2. Sous Windows, quand la salle affiche son port, cliquez sur **votre nom**. Autorisez le navigateur à ouvrir Randopolis.
   Le lanceur réutilise la fenêtre existante et affiche **Rejoindre une partie**. Choisissez le client de votre jeu.
   **Client texte** sert à discuter et à envoyer des commandes.
3. **Jouer avec Archipelago** ouvre le lien `archipelago://` avec l’application associée sur votre système.
   Sous Windows, vous pouvez vérifier cette association dans **Applications par défaut**.

Pour une connexion manuelle, ouvrez le client du jeu. Dans Randopolis, double-cliquez sur sa tuile dans **Bibliothèque**. Recopiez l’adresse et le port
de la salle, puis le nom exact du slot défini dans le YAML. Laissez le mot de passe vide si l’hôte n’en a pas défini.
Les clients qui le permettent acceptent aussi `/connect adresse:port`. Voir le [guide des commandes](/tutorial/Archipelago/commands_fr).

*Guide adapté pour Randopolis d’après le guide de démarrage d’[Archipelago](https://archipelago.gg/) par alwaysintreble.*
