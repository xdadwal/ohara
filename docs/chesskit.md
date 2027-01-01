# Chesskit

## Overview

[Chesskit](https://github.com/GuillaumeSD/Chesskit) is a chess website: it
imports games from lichess.org and chess.com, reviews them with Stockfish,
classifies moves and lets you play the engine. It is an optional separate Compose
project, `ohara-chesskit`, served publicly at `https://chess.DOMAIN`
(`chess.xdadwal.in` on this host, approved by the owner on 2027-01-01).

It is a static site. Stockfish runs in each visitor's browser, not on the
server. It has no accounts, no database and no server-side state; saved games
stay in the visitor's own browser storage. Nothing is backed up because nothing
is stored.

Upstream publishes no image and no release tags, so `scripts/chesskit build`
builds it locally from one reviewed commit. The image is about 470 MB, most of it
Stockfish engine files.

It never:

- reads the private `.env`, mounts a volume or joins another project's network;
- publishes a port beyond `127.0.0.1:8090`;
- reports to Firebase Analytics or Sentry (see [Privacy](#privacy)).

Command: `scripts/chesskit --help`.

## Inputs

None are private. `versions/chesskit.env` holds three pins, each checked before
any Docker command runs:

| Key | Value |
|---|---|
| `CHESSKIT_COMMIT` | Full 40-character upstream commit SHA |
| `CHESSKIT_NODE_IMAGE` | `node:22.x-slim@sha256:…`, the build stage (upstream requires Node.js 22.11 or newer) |
| `CHESSKIT_NGINX_IMAGE` | `nginxinc/nginx-unprivileged:x.y.z-alpine@sha256:…`, the runtime (non-root, port 8080) |

The hostname is `chess.` followed by `DOMAIN` from `.env`. The HTTPS route needs
an existing wildcard certificate at
`/etc/letsencrypt/live/ohara-wildcard/` that covers it, and public DNS for that
name (on this host the GoDaddy wildcard record already covers it).

## How it is built

`configs/chesskit/Dockerfile`:

1. BuildKit checks out exactly `CHESSKIT_COMMIT` from GitHub.
2. `npm ci` installs the lockfile's exact dependencies (network needed).
3. `npm run build` runs with `--network=none`, producing the static `out/` tree.
4. The runtime stage copies `out/` into the unprivileged Nginx image with
   `configs/chesskit/nginx.conf`.

`configs/chesskit/nginx.conf` replaces upstream's `docker/nginx.default.conf`,
which terminates TLS itself and redirects to `chesskit.org`. Ours speaks plain
HTTP on container port 8080 and keeps upstream's cross-origin isolation headers
(`Cross-Origin-Embedder-Policy: require-corp`,
`Cross-Origin-Opener-Policy: same-origin`) on every response. It adds long-lived
caching for `/engines/` and `/_next/static/`, plus gzip for JavaScript and
WebAssembly. Host Nginx terminates HTTPS and proxies to loopback 8090.

The container is read-only with a small `/tmp` tmpfs, drops every capability,
sets `no-new-privileges`, and is limited to 1 CPU, 256 MB and 64 processes.

## Setup

On the server, from the repository:

```sh
scripts/chesskit build          # several minutes; needs GitHub and npm access
scripts/chesskit up             # starts on 127.0.0.1:8090 and runs the status check
scripts/chesskit render         # review the Nginx site before installing it
sudo scripts/chesskit proxy     # install /etc/nginx/conf.d/ohara-chesskit.conf
scripts/chesskit homepage       # add the card to the live Homepage (Personal group)
scripts/chesskit dns            # exact LAN DNS rewrite chess.DOMAIN -> server LAN IP
```

- `proxy` verifies that the wildcard certificate covers the hostname and is
  valid for at least a day, runs the status check, and refuses if any other site
  already names the host. It then tests Nginx, installs the file, tests again and
  reloads. If any step fails, it restores the previous file or removes the new
  one. A previous managed file is backed up under `/var/backups/ohara/`. The
  route redirects HTTP to HTTPS, serves ACME challenges, refuses request bodies
  and allows only `GET` and `HEAD`.
- `homepage` keeps an existing Chesskit card and saves the previous
  `services.yaml` under `local/chesskit-backups/`. Homepage reloads the file on
  its own.
- `dns` uses the resolver in use: the owner's OpenWrt AdGuard when `DNS_IP` is
  set ([network](network.md)), otherwise the bundled one. It preserves other
  rewrites and refuses a conflicting one. Public DNS is separate.

If the host alert timer is installed ([alerts](alerts.md)), rerun
`sudo scripts/ntfy install-alerts` with Chesskit running so its loopback site is
included in the checks.

## Existing installations

Upgrade by reviewing a newer upstream commit and changing `CHESSKIT_COMMIT` (and
the base images when needed) in `versions/chesskit.env`. Then run:

```sh
scripts/chesskit build && scripts/chesskit up
```

The route, card and DNS name stay as they are. Roll back by restoring the
previous pin and repeating the same two commands; the old image is reused if it
is still present. `scripts/chesskit stop` stops the site. To retire it, stop it,
remove `/etc/nginx/conf.d/ohara-chesskit.conf` (then `nginx -t` and reload), the
Homepage card and the DNS rewrite. No data is lost, because none is kept.

## Privacy

- Firebase Analytics and Sentry switch on only when their `NEXT_PUBLIC_*`
  settings are set at build time. None are set, so their SDK code is bundled
  but never initialised. The offline build step also keeps the Sentry build
  plugin from sending its own usage telemetry.
- Visitors' browsers talk to third parties directly, not through the server:
  lichess.org and api.chess.com to import games, lichess.org's cloud evaluation
  for positions it already knows, and the Iconify icon API (api.iconify.design)
  for some icons.

## Verification

`scripts/chesskit status` requires the single container to be running and
healthy. It also requires `/`, `/play`, `/database` and an engine file to answer
200 over loopback with both isolation headers. After the route is installed:

```sh
curl -sI https://chess.DOMAIN/ | grep -i cross-origin
curl -sI http://chess.DOMAIN/ | head -1            # 301 to HTTPS
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://chess.DOMAIN/   # 405
```

Then, in a browser: analyse a game, check that the engine evaluation moves,
import a game from Lichess or Chess.com, and check the Homepage card.

A passing status check proves that the files and headers are served. It does
not prove that the engine runs in a browser, and LAN HTTPS does not prove
Internet reachability.
