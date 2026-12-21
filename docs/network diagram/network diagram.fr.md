# Schéma réseau de Randopolis

[Voir le schéma vectoriel](network%20diagram.fr.svg) · [Ouvrir le JPG](network%20diagram.fr.jpg) · [Source Mermaid](#source-du-schéma) · [English](network%20diagram.md)

## Comment lire le schéma

Suivez les flèches depuis la page de salle à gauche. Sous Windows, un clic sur votre nom
utilise **randopolis://**. Le lanceur Randopolis s’ouvre ou réutilise sa fenêtre existante.
Choisissez alors le client du jeu.

Le bouton **Jouer avec Archipelago** utilise **archipelago://**. L’application ouverte dépend
de votre système. Sous Linux ou macOS, utilisez un client Archipelago compatible. Si le lien ne
s’ouvre pas, saisissez l’adresse, le port et votre nom de joueur dans le client.

Dans les deux cas, le client échange directement avec le serveur de la même salle Randopolis.
Une fois le client ouvert, vous pouvez fermer le lanceur. Gardez le client et le serveur actifs.
Les jeux illustrés à droite donnent des exemples de passerelles, d’émulateurs et de mods.

Adaptation française pour [Randopolis](https://randopolis.fr/) du
[schéma d’Archipelago](https://github.com/ArchipelagoMW/Archipelago/tree/main/docs/network%20diagram).
Merci aux contributeurs d’Archipelago et aux équipes des jeux. [Licence MIT et mentions](../../LICENSE).

## Source du schéma

```mermaid
flowchart LR
    %% Les liens ouvrent le programme local. Les clients se connectent au serveur de salle.
    AS["Serveur de salle Randopolis<br/>Protocole Archipelago"]
    subgraph Launch["Rejoindre une salle"]
        ROOM["Page de salle Randopolis"]
        KIOSK["Randopolis V1 · Windows"]
        AP["Application associée à archipelago://"]
        ROOM -->|randopolis://| KIOSK
        ROOM -->|archipelago://| AP
        KIOSK -.-> PICK["Client du jeu choisi"]
        AP -.-> PICK
    end
    PICK <-- WebSockets --> AS

    %% CommonClient.py
    CC[CommonClient.py]
    AS <-- WebSockets --> CC

    subgraph "StarCraft II"
        SC2[Client de StarCraft II]
        SC2C[worlds/sc2/client.py]
        SC2AI[worlds/_sc2common/bot]

        SC2C <--> SC2AI <-- WebSockets --> SC2
    end
    CC <-- Intégration --> SC2C

    %% ChecksFinder
    subgraph ChecksFinder
        CFC[ChecksFinderClient]
        CF[ChecksFinder]
        CFC <--> CF
    end
    CC <-- Intégration --> CFC

    %% A Link to the Past
    subgraph A Link to the Past
        LTTP[SNES]
    end
    SNI <-- Selon le matériel SNES --> LTTP

    %% Final Fantasy
    subgraph Final Fantasy 1
        FF1[FF1Client]
        FFLUA[Connecteur Lua]
        BZFF[Final Fantasy dans EmuHawk]
        FF1 <-- LuaSockets --> FFLUA
        FFLUA <--> BZFF
    end
    CC <-- Client BizHawk --> FF1

    %% Ocarina of Time
    subgraph Ocarina of Time
        OC[OoTClient]
        LC[Connecteur Lua]
        OCB[Ocarina of Time dans EmuHawk]
        OC <-- LuaSockets --> LC
        LC <--> OCB
    end
    CC <-- Intégration --> OC

    %% Connecteurs SNI
    SC[SNIClient]
    SNI["Super Nintendo Interface (SNI)"]
    CC <-- Intégration --> SC
    SC <-- WebSockets --> SNI

    %% Super Metroid
    subgraph Super Metroid
        SM[SNES]
    end
    SNI <-- Selon le matériel SNES --> SM

    %% Super Metroid/A Link to the Past Combo Randomizer
    subgraph "SMZ3"
        SMZ[SNES]
    end
    SNI <-- Selon le matériel SNES --> SMZ

    %% Super Mario World
    subgraph Super Mario World
        SMW[SNES]
    end
    SNI <-- Selon le matériel SNES --> SMW

    %% Lufia II Ancient Cave
    subgraph Lufia II Ancient Cave
        L2AC[SNES]
    end
    SNI <-- Selon le matériel SNES --> L2AC

    %% Jeux et clients natifs
    %% Le client peut être intégré au jeu.
    subgraph "Clients natifs"
        APCLIENTPP[Jeu utilisant la bibliothèque apclientpp]
        APCPP[Jeu utilisant la bibliothèque Apcpp]
        subgraph Secret of Evermore
            SOE[ap-soeclient]
        end
        SM64[Super Mario 64 Ex]
        V6[VVVVVV]
        MT[Meritous]
        TW[The Witness]
        SA2B[Sonic Adventure 2: Battle]
        DS3[Dark Souls 3]

        APCLIENTPP <--> SOE
        APCLIENTPP <--> MT
        APCLIENTPP <-- The Witness Randomizer --> TW
        APCLIENTPP <--> DS3
        APCPP <--> SM64
        APCPP <--> V6
        APCPP <--> SA2B
    end
    SOE <--> SNI <-- Selon le matériel SNES --> SOESNES
    AS <-- WebSockets --> APCLIENTPP
    AS <-- WebSockets --> APCPP

    %% Jeux Java
    subgraph Java
        JM[Mod utilisant Archipelago.MultiClient.Java]
    end
    AS <-- WebSockets --> JM

    %% Jeux .NET
    subgraph .NET
        NM[Mod utilisant Archipelago.MultiClient.Net]
        subgraph FNA/XNA
            TS[Timespinner]
        end
        NM <-- TsRandomizer --> TS
        subgraph Unity
            ROR[Risk of Rain 2]
            SN[Subnautica]
            HK[Hollow Knight]
            R[Raft]
        end
        NM <-- BepInEx --> ROR
        NM <-- "QModLoader (BepInEx)" --> SN
        NM <-- HK Modding API --> HK
        NM <--> R
    end
    AS <-- WebSockets --> NM

    %% Randopolis WebHost
    subgraph "WebHost Randopolis (randopolis.fr)"
        WHNOTE(["Serveur web au choix (Waitress, Gunicorn, Flask)"])
        AH[AutoHoster]
        PDB[(Base de données via Pony ORM)]
        WH[WebHost]
        FWC[Pages web avec Flask]
        AG[AutoGenerator]

        AH <-- SQL --> PDB
        WH -- Sous-processus --> AH
        FWC <-- SQL --> PDB
        WH --> FWC
        AG -- Enregistrement des seeds --> PDB
        PDB -- Options de génération --> AG
        WH -- Sous-processus --> AG
    end
    AH -- Sous-processus --> AS

    %% Connexion SNES de Secret of Evermore
    subgraph Secret of Evermore
        SOESNES[SNES]
    end

    %% Factorio
    subgraph Factorio
        FC[worlds/factorio/Client.py] <-- RCON --> FS[Serveur Factorio]
        FS <-- UDP --> FG[Clients Factorio]
        FMOD[Mod Factorio généré par Archipelago]
        FMAPI[API des mods Factorio]
        FMAPI <--> FS
        FMAPI <--> FG
        FMOD <--> FMAPI
    end
    CC <-- Intégration --> FC
```
