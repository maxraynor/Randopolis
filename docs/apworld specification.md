# APWorld Specification

Archipelago depends on worlds to provide game-specific details like items, locations and output generation.
These are called "APWorlds".
Bundled worlds are in the `worlds/` folder in source or `<install dir>/lib/worlds/` in an installed build. The loader
also scans a user-writable folder for extra world folders and `.apworld` files. Its current path is available as
`worlds.user_folder`; in a writable source checkout, this is `<repository root>/custom_worlds/`.
See [world api.md](world%20api.md) for details.
APWorlds can either be a folder, or they can be packaged as an .apworld file.

## .apworld File Format

The `.apworld` file format provides a way to package and ship an APWorld that is not part of the main distribution
by placing a `*.apworld` file into the worlds folder.

`.apworld` files are zip archives, all lower case, with the file ending `.apworld`.
The zip has to contain a folder with the same name as the zip, case-sensitive, that contains what would normally be in
the world's folder in `worlds/`. I.e. `worlds/ror2.apworld` containing `ror2/__init__.py`.

**Warning:** `.apworld` files have to be all lower case,
otherwise they raise a bogus Exception when trying to import in frozen python 3.10+!

## Metadata

Metadata about the APWorld is defined in an `archipelago.json` file.

If the APWorld is a folder, the only required field is "game":
```json
{
  "game": "Game Name"
}
```

There are also the following optional fields:
* `minimum_ap_version` and `maximum_ap_version` - if present, each is compared against the version of the
  Archipelago-derived core that loads the world. For Randopolis, use the version reported by this fork; when targeting
  upstream Archipelago, check compatibility against that installation separately.
* `world_version` - an arbitrary version for that world in order to only load the newest valid world.
  An APWorld without a world_version is always treated as older than one with a version
  (**Must** use exactly the format `"major.minor.build"`, e.g. `1.0.0`)
* `authors` - a list of authors of the world. Displayed in user-facing places like the Supported Games page on the
  [Randopolis WebHost](https://randopolis.fr/). Should always be a list of strings.

If the APWorld is packaged as an `.apworld` zip file, it also needs to have `version` and `compatible_version`,
which refer to the version of the APContainer packaging scheme defined in [Files.py](../worlds/Files.py).  
These get automatically added to the `archipelago.json` of an .apworld if it is packaged using the 
["Build APWorlds" launcher component](#build-apworlds-launcher-component),
which is the correct way to package your `.apworld` as a world developer. Do not write these fields yourself.

### Choosing `minimum_ap_version` and `maximum_ap_version`

Both fields are optional, and most worlds only ever need `minimum_ap_version`.

* **`minimum_ap_version`** - set it to the latest stable version of the core distribution you target (Randopolis or
  upstream Archipelago) when you first create your world. Raise it when you deliberately use a core feature that needs
  a newer version. When you want such a feature you can choose to either bump
  `minimum_ap_version`, write code that supports both the old and new core conditionally (for example a
  `try`/`except` around a moved import), or decide the feature is not worth it and leave it alone. There is
  usually no need to determine your world's "true" minimum version, since most players run the latest release
  or close to it.
* **`maximum_ap_version`** - rarely needed. Only set it when you already know a particular version of the targeted
  core distribution breaks your world and you cannot quickly fix the issue or handle it conditionally. Most
  incompatibilities are better resolved by updating the world instead. The main legitimate use case is a world or tool
  tightly coupled to core's generation behavior, where supporting both sides of a breaking change in a single
  release is not feasible.

When present, both fields use the same `"major.minor.build"` string format as the Archipelago version itself,
for example `"0.6.4"`.

### "Build APWorlds" Launcher Component

In a [source checkout](running%20from%20source.md), choose **Créer des APWorlds** to package the
world folders. The component writes the archives to `build/apworlds` and fills in `version` and
`compatible_version` in each `archipelago.json` manifest. The Randopolis release name **V1** is
separate from both these fields and the core version used by `minimum_ap_version`.

The command line keeps the name `Build APWorlds`. To package just one game without opening the
output directory, run the following command from the repository root.

```sh
python Launcher.py "Build APWorlds" -- "Game Name" --skip_open_folder
```

If a world folder has an `archipelago.json` in its root, any fields it contains will be carried over.  
So, a world folder with an `archipelago.json` that looks like this:

```json
{
    "game": "Game Name",
    "minimum_ap_version": "0.6.4",
    "world_version": "2.1.4",
    "authors": ["NewSoupVi"]
}
```

will be packaged into an `.apworld` with a manifest file inside of it that looks like this:

```json
{
    "minimum_ap_version": "0.6.4", 
    "world_version": "2.1.4",
    "authors": ["NewSoupVi"],
    "version": 7,
    "compatible_version": 7,
    "game": "Game Name"
}
```

This is the recommended workflow for packaging your world to an `.apworld`.

### .apignore Exclusions

By default, any additional files inside of the world folder will be packaged into the resulting `.apworld` archive and
can then be read by the world. However, if there are any other files that aren't needed in the resulting `.apworld`, you
can automatically prevent the build component from including them by specifying them in a file called `.apignore` inside
the root of the world folder.

The `.apignore` file selects files in the same way as the `.gitignore` format with patterns separated by line describing
which files to ignore. For example, an `.apignore` like this:

```gitignore
*.iso
scripts/
!scripts/needed.py
```

would ignore any `.iso` files and anything in the scripts folder except for `scripts/needed.py`.

Some exclusions are made by default for all worlds such as `__pycache__` folders. These are listed in the
`GLOBAL.apignore` file inside of the `data` directory.

## Caveats

Imports from other files inside the APWorld have to use relative imports. e.g. `from .options import MyGameOptions`

Imports from AP base have to use absolute imports, e.g. `from Options import Toggle` or
`from worlds.AutoWorld import World`

Any imported subfolders inside the APWorld must contain an `__init__.py`. This file can be empty.
