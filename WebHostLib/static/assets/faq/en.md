# Frequently Asked Questions

## What is a randomizer?

A game randomizer shuffles progression items to change how you progress through a game. Randopolis is a community fork of
[Archipelago](https://archipelago.gg/), which provides the multiworld generator and server. Each generation creates a
new arrangement of items.

## What is a multiworld?

A multiworld connects the randomized games of several players. Each player has a world, and may find an item meant
for someone else. The server sends it to that player's game, so players work together to reach their goals.

## What does multi-game mean?

A multi-game multiworld lets players choose different games and exchange items between them. See the Randopolis
[game catalogue](/games) for games with hosted options.

## Can I generate a single-player game with Archipelago?

Yes. On Randopolis, open a game's options in the [catalogue](/games) and select **Générer une partie solo**.
You can also generate locally with the Archipelago generator included in the Randopolis launcher. Some games need
their own client, emulator or server. Check the [game guide](/tutorial/).

## How do I get started?

The Randopolis launcher is for Windows. Download its V1 installer, `Randopolis-Setup-win-x64.exe`, from the
[Randopolis releases](https://github.com/maxraynor/Randopolis/releases),
then follow the [Getting started guide](/tutorial/Archipelago/setup_en). On Linux, use the Archipelago AppImage from
[Archipelago releases](https://github.com/ArchipelagoMW/Archipelago/releases). On macOS, follow the
[macOS guide](/tutorial/Archipelago/mac_en). A room hosted on Randopolis stays there regardless of the client you use.
On Windows, use the player-name
link to open Randopolis with `randopolis://`. The launcher reuses its single window if already open. **Jouer avec
Archipelago** opens `archipelago://` when a handler is registered. Otherwise, copy the room's host, port and player
name into your client.

Join the [Randopolis Discord](/discord) to ask questions or find other players.

## What are some common terms I should know?

The [glossary](/glossary/en/) defines common terms used in randomizers and Archipelago multiworlds.

## Does everyone need to be connected at the same time?

No. A group can play synchronously, at the same time, or asynchronously, at each player's pace. The setup is the same.
Players decide how to organize the session. If a player leaves early, `!release` can send their remaining items to
their recipients, depending on the room settings. See the [server commands guide](/tutorial/Archipelago/commands_en).

## What happens if an item is placed somewhere it is impossible to get?

The generator uses each game's logic and the chosen settings to place required items where they can be reached.
Some games let players enable glitches or advanced techniques that open additional locations.

<a id="i-want-to-develop-a-game-implementation-for-archipelago-how-do-i-do-that"></a>

## How do I add a game to Randopolis?

Start with the [game catalogue](/games). If you have a trusted `.apworld` file, select
**Installer des APWorlds** in the Windows launcher. This installs the game locally.
See [Playing with custom worlds](/tutorial/Archipelago/setup_en#playing-with-custom-worlds)
for generation and hosting.

To develop a game integration, see [Archipelago’s development guide](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/adding%20games.md).
Ask about compatibility with our launcher or website on the [Randopolis Discord](/discord).
