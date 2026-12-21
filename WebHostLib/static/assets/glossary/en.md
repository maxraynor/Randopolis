# Multiworld Glossary

Common terms used in game randomizers, Randopolis and [Archipelago](https://archipelago.gg/) multiworlds.

## Item
An item is placed at a location in one world and received by a player in that or another world. It might be equipment,
an upgrade, a spell or another game-specific resource.

## Location
A point or action in a game that can contain an item, such as a chest, enemy drop or shop purchase.

## Check
Checking a location means collecting or activating it so its item is sent. Players also use “check” as shorthand for
the location itself.

## Slot
A player's numbered place in a multiworld, identified by the name in their YAML. Slot names must be unique within the
generated game. Several people can play the same slot in co-op.

## World
A world is one player's game, associated with a slot. In Archipelago development, a world is also a game's integration,
such as the `worlds/factorio` package.

## Multiworld
A game session that connects multiple worlds. Players can use different games, and items can be sent between them.

## RNG
Short for “random number generator,” the process that determines randomized results. The seed and settings make a
generation reproducible for compatible game versions.

## Seed
The value used to initialize random placement. “Seed” also refers to the generated multiworld and its files. The same
seed and settings reproduce the same placement with compatible generator and game versions.

## Room
A hosted session created from a seed. Its page provides connection details and, where available, player files and
trackers. The same seed can have multiple independent rooms.

## Logic
The rules that determine which locations a player can reach with their current items and settings. Reaching a location
outside those rules is called “out of logic.”

## Progression
Items that open access to more locations or are needed to reach the game's goal.

## Trash
Community shorthand for filler items that are not required for progression. They may still be useful.

## Burger King / BK Mode
Community slang for being unable to make in-logic progress while waiting for an item. “Logical BK” leaves options out
of logic. “Hard” or “full BK” means no known way to progress.

## Sphere
A set of locations reachable at one stage of a playthrough. Sphere 0 contains starting items. Sphere 1 contains
locations reachable with those items. Each later sphere uses items received from earlier spheres.

## Scouts / Scouting
Scouting asks the server to reveal which item is placed at a location. A game client may also show an item when its
location is visible in the game.
