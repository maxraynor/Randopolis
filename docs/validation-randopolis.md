# Tester Randopolis

Pour savoir ce qu’un commit a validé, ouvrez [les exécutions Randopolis](https://github.com/maxraynor/Randopolis/actions/workflows/build.yml),
sélectionnez le commit puis consultez **Sélectionner les contrôles** et **Validation Randopolis**.
Sur `DEV`, la liste dépend des fichiers modifiés. Pour préparer une version, vérifiez que le profil `full` a réussi sur le bon commit.

## Quand les tests s’exécutent

| Événement | Sélection |
| --- | --- |
| Push ou pull request vers `DEV` | Les contrôles des composants touchés. Une modification de la bibliothèque lance les tests Windows. Un changement de modèle HTML lance les tests WebHost et Chromium. |
| Modification de l’orchestration centrale, du moteur de sélection ou des dépendances communes | Suite complète. Un historique insuffisant déclenche aussi cette suite. |
| Pull request vers `main` ou push sur `main` | Suite complète, y compris les quatre environnements de compatibilité et les paquets. |
| Lancement manuel | `full` par défaut. Les profils `desktop`, `web`, `native` et `distribution` permettent de cibler une vérification. |
| Nouveau tag de version, par exemple `V1.2.3` | Suite complète, relecture des paquets, attestation puis préparation d’un brouillon de release. |

Le [sélecteur](../test/ci/plan.py) combine les domaines de tous les fichiers modifiés. Il tient compte des suppressions
et des deux chemins d’un déplacement. Sur `DEV`, un nouveau push remplace l’exécution automatique précédente encore en cours.
Les demandes de fusion vers `main` testent le résultat de la fusion proposé par GitHub.

**Validation Randopolis** échoue si un groupe attendu échoue, est annulé ou manque. Pour bloquer une fusion à partir de
ce résultat, le dépôt doit aussi exiger ce contrôle dans ses règles de branche. Un résultat vert sur un push ciblé couvre
seulement les groupes sélectionnés. Les vérifications CodeQL et l’étiquetage des pull requests suivent leurs propres règles.

## Couverture

| Domaine | Scénarios exercés |
| --- | --- |
| Lanceur et clients | Fenêtres Kivy sous Windows, favoris, double-clic, défilement après agrandissement, Options Creator, boîtes de dialogue, activation et choix du client. L’absence d’un des sept modules graphiques ou un test graphique ignoré fait échouer le contrôle. |
| APWorlds | Archives temporaires, installation par lot, dépendances, versions, archive invalide et client ajouté à chaud. Le client de test doit apparaître dans les favoris et le sélecteur de salle. |
| Génération | YAML imbriqués, commentaires, sélection et progression. Un APWorld temporaire exige deux clés mais en fournit une seule. Le générateur doit refuser la seed sans créer d’archive, puis produire une seed APQuest valide. Les distributions génèrent aussi une seed VVVVVV. |
| WebHost | Salles, statistiques, API, référencement, format de suivi lu par CheeseTracker, affichage français et suivi de progression. Chromium parcourt les pages à 375 et 1 280 pixels avec deux joueurs et 620 checks. Le Sphere Tracker est testé avec 50, 100, 200 et 500 lignes. |
| Multijoueur | Génération sur le WebHost local, lecture des deux liens réels, connexion par le client réseau commun, check, arrêt puis reprise par un second client. Les tests comparent les identifiants des checks conservés par MultiServer et le WebHost. Le WebHost doit aussi préserver la sauvegarde après une panne simulée. |
| Distribution | Installation Windows propre et mise à niveau depuis V1.0.0, raccourcis, associations `randopolis://` et `archipelago://`, préservation des fichiers et désinstallation. Un APWorld temporaire vérifie que les deux liens rejoignent le même kiosque installé. Docker teste l’installation vierge, la migration depuis V1.0.0 et les redémarrages de deux volumes jetables. |
| Compatibilité | Tests Archipelago du moteur, des mondes et du protocole sous Linux avec Python 3.12 et 3.13, Windows et macOS avec Python 3.13. CTest tourne sous Windows et Linux. Clang analyse les extensions natives sous Ubuntu. La compilation Linux conserve l’AppImage de compatibilité. |

Les rapports pytest distinguent les réussites, échecs et tests ignorés par domaine. Le contrôle échoue si un
[module essentiel](../test/ci/run.py) ne contient plus aucun test réussi, même si les autres tests passent.
Le contrôle des liens entre processus Windows est obligatoire sur Windows. Plusieurs plateformes exécutent
les mêmes scénarios. Les dépréciations répétées sont regroupées par ligne de code et par test. Évitez d’additionner les totaux pour compter les tests distincts.

Pyright contrôle les modules configurés. Les erreurs critiques Flake8 et le typage strict des scripts centraux de CI
sont bloquants. Les autres diagnostics de style et de typage des fichiers Python modifiés et de leurs dépendances sont consultables dans
`analyse-python` lorsqu’un diff est disponible.

## Reproduire un résultat

Utilisez une copie de travail jetable et un environnement virtuel dédié. Suivez le [guide des sources](running%20from%20source.md)
pour les prérequis. À la racine du dépôt, ces commandes préparent l’environnement et créent la configuration de test.

```sh
python -m pip install -r ci-requirements.txt
python ModuleUpdate.py --yes --force --append WebHostLib/requirements.txt
python Launcher.py --update_settings
```

| Besoin | Commande |
| --- | --- |
| Tester le sélecteur, les rapports, la synchronisation du volume et le format des paquets | `python -m unittest discover -s test/ci -t test -b` |
| Prévoir les contrôles d’un diff entre deux commits locaux | `python test/ci/plan.py --base <SHA-complet-du-commit-de-départ>` |
| Tester le lanceur, les clients, les APWorlds et les YAML | `python test/ci/run.py desktop` |
| Tester les fenêtres sur un bureau Windows | `python test/ci/run.py gui` |
| Tester les routes et les données du WebHost | `python test/ci/run.py web` |
| Lancer la suite pytest complète hors fenêtres graphiques | `python test/ci/run.py compatibility` |

### Rejouer un placement impossible

Quand un test de placement standard échoue avec une seed, cherchez **Rejouer le placement** dans le journal
ou le résumé GitHub. La commande cible un seul test. Par exemple, ce tirage a échoué avec les faiblesses strictes
de Mega Man 3 sur la V1.0.0 et sur `DEV` lors de la mise en place de la CI.

```sh
python -m pytest --ap-fill-seed 52687568643224511196 worlds/mm3/test/test_weakness.py::StrictWeaknessTests::test_fill
```

Cette option s’applique au test standard `WorldTestBase.test_fill`. Elle ne change ni les options du jeu ni
la seed utilisée par le lanceur. La CI garde les tirages aléatoires et signale les échecs. Un nouveau tirage réussi
ne prouve pas que le placement d’origine fonctionne.

### Navigateur et multijoueur

Pour le navigateur, installez Chromium et les dépendances de test. Sous Linux, ajoutez `--with-deps` à la commande
Playwright si les bibliothèques système manquent. Le test vérifie les empreintes des fichiers DataTables téléchargés
puis les sert localement au navigateur. Il utilise sa propre session et une base SQLite temporaire.

```sh
python -m pip install -r test/browser/requirements.txt
python -m playwright install chromium
python -m test.browser
```

Sous Linux, dans une copie jetable avec les ports de test libres, lancez le test multijoueur avec
`PYTHONPATH="$PWD" timeout 660 python test/hosting/__main__.py`. Il crée temporairement un monde de test dans les
sources. Pour le serveur conteneurisé, suivez le [guide de vérification Docker](../test/distribution/pterodactyl/README.md).
Les essais de l’installateur et la migration automatique de référence sont réservés aux machines jetables de GitHub.

## Paquets et limites

Les exécutions de distribution conservent les artefacts pendant sept jours. `Randopolis-Windows` et
`Randopolis-Pterodactyl` contiennent chacun un fichier et son empreinte SHA-256. La CI les télécharge à nouveau et
vérifie leurs noms et leur contenu. Le résumé **Paquets vérifiés après téléchargement** indique les deux empreintes
à comparer après extraction des artefacts. `Randopolis-Portable` et `Compatibilite-Linux` restent des artefacts de test.

Un push sur `DEV` ne publie aucune release ni image sur GHCR. Un lancement manuel qui valide les deux paquets
peut produire une attestation. Seul un nouveau tag de version peut préparer un brouillon, sans remplacer une release
existante. Le registre multiarchitecture reçoit les images du WebHost générique sur `main` pour les changements
concernés, et sur les tags de version validés. Aucun de ces workflows ne bascule un serveur Pterodactyl en production.

Le contrôle Docker utilise un lanceur d’egg de test et des données synthétiques. Il vérifie aussi le refus de
remplacer un serveur dont la version est inconnue ou absente. Le contrôle CheeseTracker vérifie
le format HTML attendu. Pour une livraison, vérifiez aussi le rendu sur un vrai téléphone, le comportement des
clients tiers avec leurs jeux et l’egg réellement déployé sur une copie de sauvegarde.
