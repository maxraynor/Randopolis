# Commandes Archipelago

Les commandes commençant par `!` sont envoyées au serveur dans le chat. Si votre client n’a pas de chat, vous pouvez utiliser le client texte d’Archipelago. Les commandes commençant par `/` dépendent de l’endroit où vous les saisissez, dans votre client ou dans la console de l’hôte.

## Commandes du serveur depuis le chat

### Informations générales

- `!help` affiche les commandes disponibles.
- `!license` affiche les informations de licence.
- `!options` affiche les réglages du serveur, y compris le mot de passe en clair.
- `!players` indique quels joueurs sont connectés.
- `!status` affiche l’état de connexion et la progression des joueurs. Vous pouvez filtrer par étiquette, par exemple `!status DeathLink`.

### Outils

- `!countdown 10` lance un compte à rebours de dix secondes. Dix secondes est aussi la durée par défaut.
- `!alias nom` vous donne un alias. Utilisez `!alias` sans argument pour reprendre votre nom d’origine.
- `!admin commande` exécute une commande comme dans la console du serveur si l’administration à distance est activée.

### Progression et indices

- `!remaining` liste les objets encore présents dans votre monde.
- `!missing` et `!checked` listent respectivement les emplacements non validés et validés selon le serveur.
- `!hint` affiche vos indices, vos points et le coût d’un indice.
- `!hint nom_de_l_objet` indique le monde et l’emplacement de l’objet demandé.
- `!hint_location nom_de_l_emplacement` indique l’objet qui se trouve à cet emplacement.

### Objets restants et triche

- `!collect` récupère les objets qui vous sont destinés et qui restent dans les autres mondes. Cette commande est généralement utilisée après avoir atteint l’objectif.
- `!release` envoie les objets restants dans votre monde à leurs destinataires. Selon la configuration, cet envoi peut aussi être automatique.
- `!getitem nom_de_l_objet` donne un objet au joueur connecté si la triche est activée.

## Commandes de la console de l’hôte

- `/help`, `/license`, `/options` et `/players` affichent les commandes, la licence, les réglages et les joueurs connectés.
- `/save` enregistre la progression. Le serveur la sauvegarde aussi automatiquement.
- `/exit` arrête le serveur.
- `/countdown 10` lance un compte à rebours visible par tous.
- `/option nom valeur` modifie un réglage. Consultez `/options` pour connaître les noms des réglages.
- `/alias joueur alias` attribue un alias à un joueur.
- `/collect joueur` envoie au joueur les objets qui lui sont destinés dans les autres mondes.
- `/release joueur` distribue les objets restants dans le monde du joueur, quel que soit son état de progression.
- `/allow_release joueur` et `/forbid_release joueur` autorisent ou interdisent `!release` au joueur.
- `/send joueur objet` donne un objet et `/send_multiple quantité joueur objet` en donne plusieurs.
- `/send_location joueur emplacement` valide l’emplacement comme si le joueur l’avait visité.
- `/hint joueur objet_ou_emplacement` envoie un indice au joueur.

## Commandes locales du client

Ces commandes s’appliquent aux clients basés sur CommonClient, dont TextClient et SNIClient.

- `/connect adresse:port` ouvre une connexion au serveur et `/disconnect` met fin à la connexion.
- `/help` et `/license` affichent les commandes et la licence.
- `/received` affiche les objets reçus.
- `/missing` affiche les emplacements et leur état.
- `/items` et `/item_groups` listent les objets et les groupes d’objets du jeu.
- `/locations` et `/location_groups` listent les emplacements et leurs groupes.
- `/ready` signale au serveur que vous êtes prêt.
- Un message qui ne commence pas par `/` est envoyé dans le chat.

### SNIClient

- `/snes` tente de se connecter à l’appareil SNES via SNI.
- `/snes_close` ferme la connexion SNES.
- `/slow_mode` active ou désactive le mode lent, qui limite la vitesse de réception des objets.
