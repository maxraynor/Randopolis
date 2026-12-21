# Deploy Using Containers

The [Dockerfile](../Dockerfile) builds the Randopolis WebHost from the local checkout.
It uses Archipelago's server and generation components. For the separate panel deployment, see
[Pterodactyl](#pterodactyl).

## Building the Container Image

What you'll need:

 * A Docker or Podman container engine
 * The repository source checked out locally

From the repository root, build the image:

```sh
docker build -t randopolis-webhost:dev .
```

Or with Podman:

```sh
podman build -t randopolis-webhost:dev .
```

The Dockerfile installs the WebHost requirements, runs `ModuleUpdate.py` during the image build, and starts `python WebHost.py` when the container launches.

## Running the Container

This example uses one container, a configuration file outside the image and a named volume for the
SQLite database and uploads. The host publishes the website on port 8080 and game rooms on TCP ports
4097 through 4196. Change the range to match the ports allocated on your host.

Create `config.yaml` in the repository root. Replace the example hostname and secret with your own
values before starting the server. Keep the same private secret and volume when updating an existing host.

```yaml
HOST_ADDRESS: "games.example.org"
PORT: 8080
GAME_PORTS: ["4097-4196"]
SECRET_KEY: "replace-with-a-private-random-secret"
UPLOAD_FOLDER: /data/uploads
PONY:
  provider: sqlite
  filename: /data/ap.db3
  create_db: true
```

If the site has a different hostname, set `PUBLIC_WEB_URL` to its origin, such as
`https://play.example.org`, for canonical URLs and the sitemap. See the
[configuration reference](webhost%20configuration%20sample.yaml) for additional options.

From a shell in the repository root, start the container.

```sh
docker run -d --name randopolis-webhost --restart unless-stopped \
  -e PORT=8080 -p 8080:8080 -p 4097-4196:4097-4196/tcp \
  --mount type=bind,src="$(pwd)/config.yaml",dst=/app/config.yaml,readonly \
  --mount type=volume,source=randopolis-data,target=/data \
  randopolis-webhost:dev
```

Use the equivalent `podman run` command with Podman. The health check reads the `PORT` environment
variable and the website reads `PORT` from YAML. Keep the internal port the same in both places.
Check [the local site](http://127.0.0.1:8080/), then verify that another computer can connect to a
room using its advertised address and port. Forward the configured game ports through any firewall or
NAT between clients and the server. Omitting `0` from `GAME_PORTS` keeps room ports within the published range.

### Updating an existing installation

Schedule a maintenance window, stop the server cleanly, and back up the database, uploads, configuration,
custom worlds and any other persistent files. Verify a restore on a separate copy before replacing the
container. Check the original database path first. Starting with an empty volume and `create_db: true`
creates a new database, which makes the old rooms appear to be missing. Retain the previous image and
backup together to roll back. After the update, check an existing room and its tracker.

## Using Docker Compose

The example [Compose file](../deploy/docker-compose.yml) and its service configuration files are in [`deploy/`](../deploy/). From that directory, build and start the example stack with:

```sh
docker compose up -d --build
```

### Services

 * `multiworld` runs `WebHost.py` with the self-launch configuration. It uses host networking so hosted room ports are reachable on the host network.
 * `web` runs Gunicorn against `WebHost:get_app()` and serves the website inside the Compose network on port 8000.
 * `nginx` proxies HTTP requests to `web` and publishes port 8080 on the host.

### Configuration

Before starting, set a private `SECRET_KEY` and a reachable `HOST_ADDRESS` in
[example_config.yaml](../deploy/example_config.yaml). Also choose a `GAME_PORTS` range that the host
can accept. For a public installation, configure an external TLS reverse proxy for the website as needed.
Restart the affected services after changing a mounted config file.

The Compose example shares `app_volume` across services at `/app`. That volume contains application
files as well as state. An existing volume can hide code from a rebuilt image. Back it up before an
upgrade, and verify that the services use the intended version. Never discard an existing volume to
refresh code without first recovering and testing the data it contains.

## Pterodactyl

Use the matching Randopolis wrapper image and egg for Pterodactyl. They are distributed separately.
The wrapper copies the application from `/app` on first start and normally launches
`python3 ptero_launcher.py` from the persistent server directory `/home/container`.

Check the allocations for the WebHost and every room port. Set `HOST_ADDRESS` to the hostname players
can reach. For an update, back up the full persistent directory first, including `config.yaml` and the
database at the path configured in `PONY.filename`. Keep the old image tag available and verify a
room from before the update. The standalone image built above has a different entrypoint and storage layout.

## Windows

The checked-in Compose example uses host networking for the `multiworld` service. Run it on a Linux host or a WSL environment whose container engine supports host networking. On a different Windows container setup, configure and publish the WebHost port and game port range explicitly.

## Optional: Git

Building an image requires a local source checkout. Clone the [Randopolis repository](https://github.com/maxraynor/Randopolis) and use the `DEV` branch for the development version described here. See [Running From Source](running%20from%20source.md#optional-git) for the clone command.
