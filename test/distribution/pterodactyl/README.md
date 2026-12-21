# Pterodactyl image verification

Run from the repository root on a Linux host with Docker, `curl`, `sha256sum`, and Python 3:

```sh
bash test/distribution/pterodactyl/verify.sh randopolis-ci:local
```

The script builds the repository Dockerfile as the application base, then builds the Pterodactyl
wrapper for `linux/amd64`. It refuses to replace an output tag that already exists. On success it
leaves the verified image under the requested tag and removes only its own containers, named volume,
and temporary build tags.

Set `PTERODACTYL_UPGRADE_FROM_V1=1` only in a GitHub-hosted Linux x64 workflow to add the upgrade
case. The script downloads the official V1.0.0 Pterodactyl image archive from GitHub Releases,
checks SHA-256 `46b2966ee4cb5e3a2dfa66da8e1c961dfa13aeb0a8de8323501a8e441472ef3c`, refuses to load
any tag already present in the daemon, and checks the loaded image is Randopolis Pterodactyl on
`linux/amd64`. It starts the V1 image and current image against the same disposable named volume.
It checks the stopped V1 SQLite room/seed/save before starting the current image, then also tests
the current image on a separate fresh volume.

The smoke uses a generated test-only Pterodactyl launcher and SQLite configuration. It checks
non-root startup, HTTP health, generation, room hosting, an APQuest location check, and that
the seed, room save, session, configuration, uploads, and custom data survive an image upgrade and
container restart. The wrapper only upgrades a volume whose revision matches the build-time
`MIGRATION_BASE_REVISION`. It refuses to upgrade unknown or unmarked existing installations.
It never removes old or user files. The check needs no ROM, production data or private egg.
It does not publish an image.
