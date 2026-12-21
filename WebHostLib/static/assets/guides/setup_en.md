<a id="archipelago-setup-guide"></a>

# Getting started with Randopolis

**Already have a room link?** Skip to [joining a room](#joining-a-room).
If you are organising the game, gather a YAML for each world, generate a seed and host it in a room.
This guide uses the French button labels you will see in Randopolis.

<a id="installing-the-archipelago-software"></a>

## Installing Randopolis on Windows

1. Open **V1** in [Randopolis Releases](https://github.com/maxraynor/Randopolis/releases).
   Under **Assets**, download and run `Randopolis-Setup-win-x64.exe`. When updating, close the launcher,
   clients and local servers first and keep the existing installation folder.
2. Setup registers `randopolis://` automatically. Keep **Ouvrir les liens archipelago:// avec Randopolis**
   checked to open older room links as well. Clear it to leave those links to another launcher.
3. Open **Randopolis** from the Start menu. **Mes fichiers** takes you to the player files,
   generated seeds, custom worlds and installation folder.

The Windows package includes the Archipelago generator and server. Check your [game guide](/tutorial/)
for extra mods, emulators or other software.

## Playing on Linux or macOS

The Randopolis V1 launcher is for Windows only. You can play in **the same Randopolis room**
with the Archipelago client for your game.

- **Linux** — Download the [Archipelago AppImage](https://github.com/ArchipelagoMW/Archipelago/releases) and allow it to run as an executable.
- **macOS** — Follow the [Archipelago setup guide for Mac](/tutorial/Archipelago/mac_en).

If your system handles `archipelago://` links, select **Jouer avec Archipelago** next to your name.
Otherwise open your game client and enter the room’s host, port and player name manually.
The launcher instructions below are for Windows. You can use the website on all three platforms.

## Generating a game

### What is a YAML?

A YAML file specifies a game, a player name and the settings for one world. Use a distinct name for each slot.
Players sharing the same slot in co-op use a single YAML.

### Creating a YAML

- **In the launcher**, open **Options Creator**, search for your game, enter your name and choose the settings.
  Select **Exporter le YAML → Enregistrer dans le dossier joueurs** to make it available in **Générer**.
- **On the website**, open the game’s options in the [catalogue](/games) and select **Exporter les options**.
  You can [validate YAMLs](/check) for games installed on this WebHost.

### Generating a single player game

Choose **Générer une partie solo** on the game’s options page or select one YAML in the launcher.
A single-player game may still need a server or a client. Check the game’s own guide.

### Generating a multiplayer game

**On the website**, open [Générer une partie](/generate). Choose server settings and the
[plando modules](/tutorial/Archipelago/plando_en) you need, then upload everyone’s YAMLs together or in a ZIP.
Race mode disables the spoiler log. You will land on the seed page when generation finishes.

**In the launcher**, open **Générer**. Browse the subfolders or search for a player. Add each file you want
to **Sélection**. File comments stay on this computer and leave the YAML unchanged. Select **Générer la seed**
and follow the steps on screen. If the seed is unbeatable, read the error details, check the options and plando
and try again. Find the resulting `AP_….zip` under **Mes fichiers → Seeds générées**.

Use **Paramètres** to edit `host.yaml` before generating. Classic generation takes the files at the root of
the player folder and ignores the on-screen selection.

### Playing with custom worlds

Select **Installer des APWorlds** to add one or more `.apworld` files, or drop them into Randopolis.
Only install worlds you trust as they can run code on your computer. Once loaded, look for the game in
**Options Creator** and any client it adds in **Bibliothèque**.

Installing a world locally leaves the [hosted catalogue](/games) unchanged. If the game is missing there,
generate locally and [upload the resulting seed](/uploads). Check which version of the world your group uses.
The hosting form takes a compatible seed archive or multidata file, never the APWorld itself.

<a id="hosting-an-archipelago-server"></a>

## Hosting a game

### Hosting on the website

For a locally generated seed, choose **Héberger → Sur Randopolis** and [upload the ZIP or .archipelago file](/uploads).
Uploading the ZIP lets players download any patches it contains. For a seed generated on the website, go straight
to its seed page.

Select **Créer une nouvelle salle** and share the room URL. The room lists the address, port, player files
and available trackers.

Resume by reopening **the same room** under [Mon contenu](/user-content). Refresh the room page if the server is paused.
Creating another room starts an independent game. Keep your [session code](/session) private.
It lets you restore access if you lose the browser cookies.

### Hosting on a local machine

Select **Héberger → En local** and open the seed ZIP or its `.archipelago` file.
Give other players a reachable address and port. On the host computer, use `localhost` and the port shown
by the server, which defaults to `38281`.

<a id="connecting-to-an-archipelago-server"></a>

## Joining a room

1. Follow your [game guide](/tutorial/). For a supported patch, download the file in your row and open it with
   **Ouvrir un patch**. Supply your own ROM if prompted.
2. On Windows, once the room shows a port, click **your player name** and allow the browser to open Randopolis.
   The launcher reuses its existing window. In **Rejoindre une partie**, select the game client.
   **Client texte** is for chat and commands.
3. **Jouer avec Archipelago** opens an `archipelago://` link using the application registered on your system.
   On Windows, you can check the protocol in Default apps.

### Connection Info

To connect manually, open the game client. In Randopolis, double-click its tile in **Bibliothèque**. Copy the host and port shown in the room
and use the exact slot name from your YAML. Leave the password blank unless the host set one.
Clients with command support can also use `/connect host:port`. See the [command guide](/tutorial/Archipelago/commands_en).

*Adapted for Randopolis from the [Archipelago](https://archipelago.gg/) setup guide by alwaysintreble.*
