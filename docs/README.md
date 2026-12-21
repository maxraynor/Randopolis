# Randopolis documentation

Randopolis builds on the [Archipelago project](https://archipelago.gg/). The launcher, WebHost and community
support described here belong to Randopolis. The protocol, package format and Python APIs keep their Archipelago
names so existing clients, tools and APWorlds can use them.

## Play

- [Start here in English](https://randopolis.fr/tutorial/Archipelago/setup_en) or [en français](https://randopolis.fr/tutorial/Archipelago/setup_fr).
- Browse the [game guides](https://randopolis.fr/tutorial/), [FAQ](https://randopolis.fr/faq/en/) and [glossary](https://randopolis.fr/glossary/en/).
- On Windows, download `Randopolis-Setup-win-x64.exe` from [Randopolis V1](https://github.com/maxraynor/Randopolis/releases).
- On Linux, use the [Archipelago AppImage](https://github.com/ArchipelagoMW/Archipelago/releases). On macOS, follow the [Archipelago setup guide](https://archipelago.gg/tutorial/Archipelago/mac_en). In the same Randopolis room, use **Jouer avec Archipelago** if a client handles `archipelago://`, or enter the server address, port and slot name manually.
- [Install or update Randopolis on Windows](../deploy/windows/README.md). This guide also covers the two room link handlers and the names of the executables.

## Run and host

- [Tester Randopolis et lire les résultats de la CI](validation-randopolis.md).
- [Run Randopolis from source](running%20from%20source.md) and [test the C++ extensions](../test/cpp/README.md).
- [Work on the WebHost](../WebHostLib/README.md), [deploy with containers](deploy%20using%20containers.md) and review the [sample WebHost configuration](webhost%20configuration%20sample.yaml).
- [Use the WebHost HTTP API](webhost%20api.md) for generation, rooms and tracking.
- [Follow a client connection](network%20diagram/network%20diagram.md) and [look up WebSocket packets](network%20protocol.md). The room links `randopolis://` and `archipelago://` open an application. The client then connects using the Archipelago protocol.

## Integrate a game

| Task | Reference |
| --- | --- |
| Plan a game integration | [Adding games](adding%20games.md) · [APWorld developer FAQ](apworld_dev_faq.md) |
| Write a world | [World API](world%20api.md) · [Rule builder](rule%20builder.md) · [Entrance randomization](entrance%20randomization.md) |
| Configure the game | [Player options](options%20api.md) · [Local settings](settings%20api.md) · [Shared cache](shared_cache.md) |
| Test and distribute | [Logic tests](tests.md) · [APWorld package specification](apworld%20specification.md) |

## Contribute

Start with the [contribution guide](contributing.md), [style guide](style.md) and [code of conduct](code_of_conduct.md).
For reports and reviews, see [triage](triage%20role%20expectations.md) and [world maintenance](world%20maintainer.md).
The [project README](../README.md) lists the credits, history and applicable license notices.
