# Vegapunk

## Overview

[Vegapunk](https://github.com/xdadwal/vegapunk) (0.7.0 on this host) is an optional web
interface for the host and its Docker containers, with an agent that reports
what is going wrong and can carry out a fix the administrator approves.

It is **not an Ohara Compose project**. Vegapunk is run from its own checkout by
its own `scripts/setup.sh`, which since 0.3.0 pulls the release's published image
(`ghcr.io/xdadwal/vegapunk:X.Y.Z`, amd64) and builds from the checkout only when
the checkout differs from a release or the pull fails. It is installed, upgraded
and stopped there. Ohara adds only what makes it reachable:

- the LAN-only HTTPS route `vegapunk.DOMAIN` to its loopback port 8000;
- one exact LAN DNS rewrite for that name;
- a plain Homepage link card;
- `scripts/vegapunk status`, which checks that the installation is the one this
  guide describes.

`scripts/vegapunk` never builds, starts, stops or configures Vegapunk, and never
touches its account, setup token or AI provider key.

Vegapunk mounts the Docker socket, which is full control of Docker, and the
host's `/proc`, `/sys` and `/` read-only. It runs as the user who installed it,
so everything that user can read is within the container's reach, including
this repository's private `.env`. A host fix the administrator approves runs
shell commands on the host as that user. For that reason it is **LAN-only** on
an Ohara host: the backend binds `127.0.0.1:8000` and the only route is the
LAN-restricted `vegapunk.DOMAIN`. Never publish it. Upstream says the same in
its [SECURITY.md](https://github.com/xdadwal/vegapunk/blob/main/SECURITY.md)
("Do not expose Vegapunk to the internet").

Three settings differ from upstream's defaults. They live in git-ignored files in
Vegapunk's checkout; its `compose.yaml` is not edited.

| File in Vegapunk's checkout | Content | Why |
|---|---|---|
| `.env` | `VEGAPUNK_PORT=127.0.0.1:8000` | Upstream publishes port 8000 on every interface. This host has no firewall and every backend stays on loopback |
| `compose.override.yaml` | `VEGAPUNK_SECURE_COOKIES: "1"` | Upstream's setting for an HTTPS reverse proxy: the sign-in cookie is only sent over HTTPS |
| `compose.override.yaml` | the external network `ohara_default` beside its own | Optional, for [web search](#web-search): Vegapunk reaches SearXNG at `http://searxng:8080` |

`VEGAPUNK_PORT` is documented upstream as a port number. Compose places it
before `:8000` in the port mapping, so an address and port work too. Upstream's
`setup.sh` does not expect that form: its "port already in use" check is skipped
and it prints the address as `http://localhost:127.0.0.1:8000`. The real address
is `http://localhost:8000` on the host.

## Inputs

Nothing goes in Ohara's `.env`.

The owner supplies two things, both typed in the browser and nowhere else:

- the administrator password (at least 10 characters);
- optionally an AI provider (base URL, model and API key). Vegapunk stores the
  key encrypted in its data volume. Monitoring works without a provider.

An agent never asks for the password or the key, and never puts either in a
file, a command or an environment variable.

`setup.sh` prints a **setup token** while no administrator account exists. It is
needed once, to create the account, and it changes every time Vegapunk restarts
before then. Relay it to the owner exactly as printed; do not store it.

Adding an AI provider is the owner's decision: the agent reads container logs
live and sends what it reads to that provider.

Since 0.2.0 Vegapunk also answers coding agents at `/mcp`, read-only, with an
**access token** the administrator makes under Settings > Access (shown once, at
most ten, revocable there). A token reads findings, agent runs, fixes, chats,
the host and containers, settings and prompts; it changes nothing. Making one is
the owner's decision, in the browser. An agent never creates, asks for or stores
an access token; the owner places it in the client that will use it.

## Setup

Prerequisites: Docker with the Compose plugin, host Nginx with a certificate that
covers `vegapunk.DOMAIN`, the LAN route baseline in
[lan-services](lan-services.md), and nothing listening on port 8000
(`ss -ltn | grep ':8000 '` prints nothing). On this host the wildcard certificate
covers the name.

Install Vegapunk as the owner's own user, not as root and not with `sudo`:
`setup.sh` records the user it runs as, and host fixes later run as that user.
Stop and ask if a container named `vegapunk` already exists from another folder.

```sh
git clone https://github.com/xdadwal/vegapunk.git ~/vegapunk
cd ~/vegapunk
printf 'VEGAPUNK_PORT=127.0.0.1:8000\n' > .env
cat > compose.override.yaml <<'EOF'
services:
  vegapunk:
    environment:
      VEGAPUNK_SECURE_COOKIES: "1"
EOF
sh scripts/setup.sh
```

Write the two files only when they do not exist yet; on an existing checkout
edit them instead of replacing them. `setup.sh` builds the image (a few minutes
the first time), appends `DOCKER_GID`, `VEGAPUNK_UID` and `VEGAPUNK_GID` to that
`.env`, creates the data volume, starts the container and prints the setup
token. Do not edit those three values or Vegapunk's `compose.yaml` for the owner.

Then, from the Ohara checkout:

```sh
scripts/vegapunk status
sudo scripts/lan-proxy --apply
scripts/vegapunk dns
scripts/vegapunk homepage
```

- `status` requires the container to be healthy, published on `127.0.0.1:8000`
  and nowhere else, started with `VEGAPUNK_SECURE_COOKIES=1`, and answering its
  local health request. It reports whether the administrator account exists. It
  does not print the setup token.
- `lan-proxy --apply` installs the reviewed **xdadwal.in** LAN baseline, which
  includes the `vegapunk.xdadwal.in` route. It is not a generic installer; adapt
  and verify the route for another domain, certificate or subnet first.
- `dns` adds one exact rewrite for `vegapunk.DOMAIN` to the LAN resolver in use
  and preserves every other record.
- `homepage` adds a plain link card named Vegapunk to the **Utility** group of
  the live Homepage `services.yaml`, after saving the previous file under
  `local/vegapunk-backups/`. The card has no widget and needs no key. Restart
  only Homepage through the normal main-stack lifecycle if it does not appear.

Then the owner opens `https://vegapunk.DOMAIN` from a device on the LAN, creates
the administrator account with the setup token, and adds an AI provider or skips
it. Do not create the account, a provider entry or a fix on the owner's behalf.

The route keeps a 300-second read timeout and disables response buffering,
because the agent's answers stream as they are written. Its access and error
logs are off, like the other LAN administration routes.

## Web search

Optional, from Vegapunk 0.4.0: its agent can search the web through Ohara's
[SearXNG](searxng.md). Two steps, the second the owner's.

1. Put Vegapunk on the main stack's network. In its `compose.override.yaml`, next
   to the cookie setting:

   ```yaml
   services:
     vegapunk:
       environment:
         VEGAPUNK_SECURE_COOKIES: "1"
       networks: [default, ohara]
   networks:
     ohara:
       external: true
       name: ohara_default
   ```

   The main stack must be running first, because the network is external. Then
   `sh scripts/setup.sh` in Vegapunk's checkout recreates the container. This is
   an owner decision: on that network Vegapunk can also call the other
   main-stack services by name, behind their own logins. Check it from inside
   the container:

   ```sh
   docker exec vegapunk python -c "import urllib.request as u; print(u.urlopen('http://searxng:8080/search?q=test&format=json', timeout=25).status)"
   ```

2. The owner opens Settings > Web search, switches it on, enters
   `http://searxng:8080`, presses Test and saves. The setting is stored in
   Vegapunk's database and has no environment variable or command; an agent does
   not write it there. With it on, the agent's queries leave the network through
   SearXNG and what it reads goes to the AI provider; upstream's
   [web search guide](https://github.com/xdadwal/vegapunk/blob/main/docs/web-search.md)
   lists the checks and limits.

`scripts/vegapunk status` does not look at networks, so it passes with or without
the extra one.

## Trace export

From 0.7.0, Settings > Tracing can send each agent run to Langfuse or another
OTLP address. It is off by default and the owner's to switch on: with **Include
prompts and answers** on, traces carry what the agent read, container log lines
included, to that service. Upstream's
[trace export guide](https://github.com/xdadwal/vegapunk/blob/main/docs/tracing.md)
has the details.

## Existing installations

Rerunning `scripts/vegapunk` is safe: `homepage` leaves an existing card alone,
and `dns` leaves a matching record alone and refuses a conflicting one.
Rerunning Vegapunk's `sh scripts/setup.sh` pulls or builds the checkout's version
again and keeps the data volume; before the administrator account exists it also
issues a new setup token.

To upgrade, follow upstream's
[install guide](https://github.com/xdadwal/vegapunk/blob/main/docs/install.md)
("Back up" and "Upgrading"). First read the
[changelog](https://github.com/xdadwal/vegapunk/blob/main/CHANGELOG.md) and
compare `compose.yaml` and `scripts/setup.sh` with the running tag
(`git fetch --tags`, then `git diff OLD_TAG NEW_TAG -- compose.yaml
scripts/setup.sh`): a change to upstream's port mapping, mounts or reverse-proxy
requirements needs this guide and the route reviewed before the upgrade.

Then, in Vegapunk's checkout, as the user who installed it. Monitoring pauses
for about a minute. `OLD_VERSION` is what `docker exec vegapunk python -m
vegapunk version` prints before the upgrade:

```sh
VOLUME=$(docker inspect vegapunk --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}')
docker compose stop
(umask 077; docker run --rm -v "$VOLUME":/data:ro python:3.12-slim tar -C /data -cpf - . > ~/vegapunk-backup-OLD_VERSION-DATE.tar)
docker compose start
tar -tvf ~/vegapunk-backup-OLD_VERSION-DATE.tar
git pull --ff-only
sh scripts/setup.sh
docker exec vegapunk python -m vegapunk version
```

The archive must list `vegapunk.db` and `secret.key`. It holds the key that
decrypts the saved AI provider key, GitHub token and trace export secrets: keep
it outside both checkouts, readable only by the owner (the `umask` does that), and never print or copy its
contents. Do not overwrite an earlier archive; removing old ones is the owner's
choice. `setup.sh` pulls the new version's image (or builds it, as above),
recreates the container, waits until it is healthy and, with an account present,
prints no token. Check what runs with `docker inspect vegapunk --format
'{{.Config.Image}}'`; the image's `org.opencontainers.image.revision` label is
the tagged commit. The database is migrated at
start, and an older Vegapunk refuses a newer database: going back means
checking out the old tag and restoring that archive with upstream's "Restore"
steps, which delete the current volume and so need the owner's decision.

The two git-ignored files survive the pull. Run `scripts/vegapunk status`
afterwards: it fails if an upgrade or a hand-run Compose command has published
the port beyond loopback or dropped the cookie setting. Then repeat the route
checks under [Verification](#verification), and record the new version under
[This host](#this-host).

To stop it and keep everything, run `docker compose stop` in Vegapunk's
checkout. Never run `docker compose down -v` or remove the `vegapunk-data`
volume unless the owner asks for exactly that: it holds the account, settings,
history and the key that decrypts the saved API key.

## Verification

```sh
tests/verify.sh
python3 tests/smoke_lan_proxy.py
```

`tests/test_vegapunk.py` covers the status rules, the card and the route's
source guard. `tests/smoke_lan_proxy.py` runs the actual LAN baseline against a
fixture backend and checks the Vegapunk hostname with the others: allowed and
refused sources, the HTTP redirect and forged forwarding headers. Neither starts
Vegapunk or proves anything about a real installation.

On the real host, check separately and report each:

- `scripts/vegapunk status` passes.
- `ss -ltn | grep ':8000 '` shows only `127.0.0.1:8000`.
- `dig +short vegapunk.DOMAIN @RESOLVER` returns the server's LAN address over
  UDP and with `+tcp`.
- From a LAN device: HTTPS has a trusted certificate and the sign-in or setup
  page loads.
- From outside the allowed network: HTTP and HTTPS return 403, including with
  forged `X-Forwarded-For` and `X-Real-IP` headers.
- `/mcp` through the route: a POST without a token returns 401 from the LAN and
  403 from outside it. The route passes the path and its `Authorization` header
  unchanged. Every LAN client reaches Vegapunk from Nginx's address, so five
  wrong tokens from one client pause wrong tokens from all for 15 minutes; a
  working token is never refused.
- The owner's account creation and sign-in, in the browser.

A healthy container is not a completed account.

## Persistence and backup

| Where | Contents |
|---|---|
| Docker volume `vegapunk_vegapunk-data` | Administrator account, settings, captured history, findings, chats, access token hashes, the encrypted AI provider key and `secret.key`, which decrypts it |
| `~/vegapunk-backup-VERSION-DATE.tar`, mode 0600 | The whole volume as it was before an upgrade, `secret.key` included |
| Vegapunk's checkout: `.env`, `compose.override.yaml` | The loopback port, the cookie setting, the extra network, and the user and Docker group `setup.sh` recorded. No secrets |
| `local/vegapunk-backups/` in the Ohara checkout | The Homepage `services.yaml` as it was before the card was added |

The volume is outside `DATA_ROOT` and the media pool. Ohara does not back it up;
upstream's install guide has the back up and restore commands. A backup holds
`secret.key` beside the encrypted key, so store it like a password. The
pre-upgrade archive is on the same disk as the volume: it allows going back to
the earlier version, and is not an independent backup.

## Rollback

To take Vegapunk off Ohara and leave it installed:

1. Remove the Vegapunk card from `DATA_ROOT/homepage/services.yaml`, or copy back
   the file saved under `local/vegapunk-backups/` if nothing else changed since.
2. Delete the `vegapunk.DOMAIN` rewrite in the LAN resolver's dashboard.
3. Restore the previous LAN route file from `/var/backups/ohara/` (or revert the
   route in `configs/nginx/deployed/ohara-lan.conf` and apply it), then
   `sudo nginx -t` and reload Nginx.

Vegapunk stays reachable at `http://localhost:8000` on the host and through an
SSH tunnel (`ssh -L 8000:127.0.0.1:8000 USER@HOST`).

To remove Vegapunk itself, run `docker compose down` in its checkout. That keeps
the data volume; deleting the volume is a separate owner decision.

## This host

- 2026-12-09: the owner asked for Vegapunk on xdadwal.in, chose the loopback
  port over upstream's every-interface default, and asked for it to be exposed
  as an Ohara service. It follows the standing approval for LAN-only
  administration subdomains; public access was not requested.
- Checkout: `~/vegapunk` of the owner's user, tag `v0.7.0` (commit `18a59f8`), Compose
  project `vegapunk`, container `vegapunk`, running the published image
  `ghcr.io/xdadwal/vegapunk:0.7.0` as uid 1000 with the Docker group 115.
  Installed as `v0.1.0` (commit `645d2ef`).
- 2026-12-10: upgraded from 0.1.0 to 0.2.0 at the owner's request, after the
  owner had created the administrator account. The volume as it was under 0.1.0
  is in `~/vegapunk-backup-0.1.0-20261210.tar`. No access token was made by an
  agent.
- 2026-12-13: upgraded from 0.2.0 to 0.4.0 at the owner's request, and joined to
  `ohara_default` for web search. The volume as it was under 0.2.0 is in
  `~/vegapunk-backup-0.2.0-20261213.tar`. Web search itself was left for the
  owner to switch on in Settings.
- 2026-12-14: upgraded from 0.4.0 to 0.5.0 at the owner's request. The volume as
  it was under 0.4.0 is in `~/vegapunk-backup-0.4.0-20261214.tar`. Its two
  git-ignored files were not changed.
- 2026-12-16: upgraded from 0.5.0 to 0.6.0 at the owner's request. The volume as
  it was under 0.5.0 is in `~/vegapunk-backup-0.5.0-20261216.tar`. Its two
  git-ignored files were not changed.
- 2026-12-16: upgraded from 0.6.0 to 0.7.0 at the owner's request. The volume as
  it was under 0.6.0 is in `~/vegapunk-backup-0.6.0-20261216.tar`. Its two
  git-ignored files were not changed, and trace export was left off.
- No AI provider key or password was handled during setup. See
  [verification](verification.md) for what was checked on that date and what was
  still pending.

## References

- [Vegapunk repository](https://github.com/xdadwal/vegapunk)
- [Agent setup](https://github.com/xdadwal/vegapunk/blob/main/docs/agent-setup.md),
  [install guide](https://github.com/xdadwal/vegapunk/blob/main/docs/install.md),
  [host fixes](https://github.com/xdadwal/vegapunk/blob/main/docs/host-fixes.md),
  [socket proxy](https://github.com/xdadwal/vegapunk/blob/main/docs/socket-proxy.md)
  and [SECURITY.md](https://github.com/xdadwal/vegapunk/blob/main/SECURITY.md)
