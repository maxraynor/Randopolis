# Contributing to Randopolis

Use the [Randopolis issue tracker](https://github.com/maxraynor/Randopolis/issues) for the launcher, installer,
WebHost and differences you encounter in this fork. The [Randopolis Discord](https://discord.com/invite/SM95hX9v5z)
is a good place to discuss a feature or ask for help with a game.

## Reproduce the problem

Include the operating system, Randopolis build or commit, the game and APWorld version, the steps you followed
and the result you expected. For a room link, mention the scheme and whether the launcher was already open.
For a generation failure, include the relevant log excerpt and a minimal YAML if you can share one.

Remove passwords, player details, room links, session codes and personal paths before posting. Keep ROMs,
private seeds and saves out of public reports.

## Prepare a change

1. Start from the branch you intend to change. Select `DEV` as the pull request base for work on the development
   launcher and WebHost described here. Check the [source setup](running%20from%20source.md) and [style guide](style.md).
2. Keep changes focused. Retain the Archipelago protocol, file formats, game identifiers and license notices.
   A change to a Randopolis label should leave the component names used by existing APWorlds intact.
3. Add a regression test when fixing a bug. Run the relevant [Randopolis checks](validation-randopolis.md).
   Describe the affected platforms, the automated checks you ran
   and anything that still needs a player or maintainer to verify.

| Area | Where to start | What to check |
| --- | --- | --- |
| Launcher and clients | [Program tests](../test/programs/) | Try a built-in game and a custom APWorld. Verify generation, hosting, reconnecting and receiving a check. |
| Windows installer | [Build and upgrade checks](../deploy/windows/README.md) | Test a clean install and an upgrade with disposable player files. Check both room link handlers. |
| WebHost | [WebHost guide](../WebHostLib/README.md) and [tests](../test/webhost/) | Check desktop and mobile layouts, existing rooms, API responses and trackers. Include screenshots for visual changes. |
| Game integration | [Adding games](adding%20games.md) and [logic tests](tests.md) | State the game, settings and seeds you tested. Include an error case when applicable. |

## Review and attribution

When reviewing a pull request, say whether you read the code, ran tests or played a seed. Mention dependencies
on other changes and which revisions you combined. If a change affects several games, list those you checked.

Randopolis is based on [Archipelago](https://github.com/ArchipelagoMW/Archipelago). A change in one repository
does not automatically reach the other. See [world maintenance](world%20maintainer.md) for the distinction
between a bundled integration and a separately distributed APWorld. Preserve the [original credits](../README.md#history)
and the [license notices](../LICENSE) when adapting existing code, documentation or assets.
