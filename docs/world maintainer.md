# World Maintainer

A world maintainer looks after a game integration for Archipelago. Randopolis can load an integration bundled
with this repository or one installed separately as an [APWorld](apworld%20specification.md).
The [CODEOWNERS file](CODEOWNERS) records maintainers inherited from the Archipelago project.
An entry there does not imply responsibility for the Randopolis launcher or WebHost.

## Responsibilities

When a game fails in Randopolis, establish which version of the world is running and where it came from.
The installation used to generate a seed, the WebHost and a player’s computer may have different games installed.

- If the launcher cannot list the game, load its options or start the right client, report the problem to
  [Randopolis](https://github.com/maxraynor/Randopolis/issues). Include the component name, version and a redacted log.
- For a problem with the game’s logic, patch or mod, check the game guide and the maintainer’s reporting instructions.
  Mention whether the issue also occurs with the matching Archipelago version if you tested it.
- When reviewing an integration, check its [player options](options%20api.md), [logic tests](tests.md),
  client connection, item delivery and the effect on existing seeds. Document any additional software players need.

## Adding or maintaining a world

Start with [Adding games](adding%20games.md). An author can distribute a separate `.apworld` and provide updates
independently. To try it locally in Randopolis, select **Installer des APWorlds** and check the new entry in
**Bibliothèque** or **Options Creator**. This changes only the local installation.

For work in this fork, follow the [Randopolis contribution guide](contributing.md). Include the original authors,
license and source of any imported changes. When handing over a project, document the versions you tested,
any pending fixes and where users can obtain compatible builds.

## Upstream roles

Joining or leaving the Archipelago maintainer team, its voting rules and the handling of unmaintained worlds
are covered by the [Archipelago world maintainer guide](https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/world%20maintainer.md).
A change to this repository does not appoint or remove a maintainer in the upstream project.
