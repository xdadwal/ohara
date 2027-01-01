# Ohara

Deployment definitions live in [`compose/`](compose/), with matching public pins
in [`versions/`](versions/). See [layout and migration](docs/deployment-layout.md).

A small, agent-friendly homeserver setup for **xdadwal.in**. Docker Compose runs
applications; Nginx and Certbot on the Linux host provide public HTTPS.

On the current host, the separate portfolio checkout at `/home/akshay/xdadwal.in`
runs as `portfolio.service` on loopback port 8010 and serves the apex. The password
protected dashboard is at **ohara.xdadwal.in** (`HOMEPAGE_HOST` in `.env`). Other
service hostnames are unchanged.
See [replication](docs/replication.md) to reproduce both routes and the selected
media settings on another machine, or to migrate private state safely.

| Service | Purpose | Access |
|---|---|---|
| Homepage | Password-protected service dashboard | `HOMEPAGE_HOST` (`ohara.xdadwal.in` on this host) |
| Jellyfin | Movie and series playback | `tv.xdadwal.in` after activation |
| Radarr + Sonarr | Movie and series acquisition | Private administration |
| Lidarr | Music acquisition | Private administration (8686) |
| Navidrome | Music playback | `NAVIDROME_HOST` (default `music.xdadwal.in`); loopback 4533 |
| Bazarr | Movie and series subtitles | Private administration (6767) |
| Prowlarr | Indexer management and sync | Private administration |
| qBittorrent | Downloads | Private administration |
| Seerr | Media discovery and requests; successor to Jellyseerr | `seerr.xdadwal.in` after activation; LAN-only on this host |
| SearXNG | Web search for other services and LAN browsers; no login | LAN-only searxng.xdadwal.in; loopback 8082 |
| OpenSpeedTest | Browser-based speed test to this server | `speed.xdadwal.in` after activation |
| Nginx + Certbot | Reverse proxy, certificates, and renewal | Public TCP 80/443 |
| Immich (optional separate project) | Personal photos/videos; machine learning disabled | immich.xdadwal.in; owner setup complete |
| Bambuddy (optional separate project) | Bambu Lab A1 mini management | Public HTTPS bambuddy.xdadwal.in; native login; loopback 8008 |
| Chesskit (optional separate project) | Chess game review and play against Stockfish, in the browser; static, no accounts | Public HTTPS chess.xdadwal.in; loopback 8090 |
| Maintainerr (optional separate project) | Media maintenance; LAN-only administration | maintainerr.xdadwal.in; loopback 6246 |
| HealthLog (optional separate project) | Family health record; LAN-only | health.xdadwal.in; loopback 3020 |
| Vegapunk (optional, installed from its own repository) | Host and container web interface with an agent; LAN-only | vegapunk.xdadwal.in; loopback 8000 |
| ntfy (optional separate project) | Authenticated phone notifications and host alerts | ntfy.xdadwal.in; loopback 2586 |
| AdGuard Home (optional separate project) | LAN DNS, filtering and local domain rewrites | LAN TCP/UDP 53; private dashboard 3003 (retired on the xdadwal.in host, which uses a separate device) |

The dashboard runs [Homepage](https://github.com/gethomepage/homepage), with links to
Jellyfin, Navidrome, Seerr, and OpenSpeedTest, plus native media, resource, clock and weather
widgets ([configuration](docs/homepage-widgets.md)). Immich is available as a separate optional project for personal photos/videos,
with machine learning disabled. See [Immich operations](docs/immich.md); Immich is running with public HTTPS and owner setup complete on this host;
independent backups/restore testing are explicitly deferred by the owner.
Seerr connects to the included media stack. Follow [media setup](docs/media.md) to
initialize accounts/connections and add your chosen indexers. Music flows from Lidarr into the shared music library and Navidrome. Select subtitle languages
and providers explicitly in Bazarr; Seerr requests remain movies and series only.

See [the current stack overview](docs/stack.md) for access, storage and pending work.
The optional [Abyss Jellyfin theme](docs/jellyfin-theme.md) includes persistent
CSS and Spotlight without changing the official image or media storage.
Optional [Maintainerr](docs/maintainerr.md) connects the existing media services
for owner-selected maintenance rules; initial integration creates no cleanup rules.
Optional [Chesskit](docs/chesskit.md) serves a public chess-analysis site built from
a pinned upstream commit; the engine runs in each visitor's browser.

## Network of the xdadwal.in host

Current state (2026-11-24). Host-specific; details, commands and open items are in
[network architecture](docs/network.md).

```mermaid
flowchart TB
    internet(("Internet"))

    subgraph isp["ISP router · 192.168.1.1"]
        direction TB
        isp_role["Gateway and NAT<br/>DHCP server for the whole LAN<br/>Forwards TCP 80/443 to the server<br/>Forwards DNS to 192.168.1.105<br/>Wi-Fi: ohara"]
    end

    subgraph owrt["OpenWrt device · 192.168.1.105 (static)"]
        direction TB
        bridge["Switch and Wi-Fi access point<br/>lan1-lan4 and Wi-Fi ohara bridged<br/>No DHCP, no routing, no NAT"]
        adguard["AdGuard Home :53<br/>filtering and local rewrites<br/>dashboard :3000"]
        unbound["Unbound :5335<br/>recursive, DNSSEC"]
        adguard --> unbound
    end

    subgraph server["Ohara server · 192.168.1.101 (DHCP reservation)"]
        direction TB
        nginx["Host Nginx :80/:443<br/>public sites and LAN-only routes"]
        apps["Docker applications<br/>all backends on loopback"]
        pool[("Media pool /ohara/mnt<br/>internal disk + 2 USB drives")]
        nginx --> apps --> pool
    end

    wifi["Wi-Fi and wired devices<br/>192.168.1.0/24"]
    auth(("Root, TLD and<br/>authoritative DNS"))
    fallback(("Fallback resolver<br/>only if Unbound fails"))

    internet <--> isp
    isp <-->|"cable to lan1"| owrt
    owrt <-->|"cable from lan2"| server
    wifi <-.-> isp
    wifi <-.-> owrt

    isp -->|"DNS lookups"| adguard
    unbound -->|"plain DNS"| auth
    adguard -.->|"fallback"| fallback
    isp -->|"HTTPS port forward"| nginx
    nginx -->|"adguard.xdadwal.in"| adguard
```

- **Addresses:** the ISP router is the only DHCP server. The OpenWrt device's
  address is set on the device itself.
- **Web traffic:** Internet to ISP router to the server's Nginx, passing through
  the OpenWrt device as a plain switch.
- **DNS:** every device asks the ISP router, which forwards to AdGuard; Unbound
  resolves directly, with no third-party resolver in the normal path.
- **Single point of failure:** the OpenWrt device carries LAN DNS, its own Wi-Fi
  and the server's uplink.

## Fresh-host quick start

Bootstrap target: **Ubuntu 24.04 LTS or Debian 13**, systemd, amd64/arm64. Reserve
a stable LAN IP and prepare your storage mounts first. Ansible is not required.
Setup also installs [bpytop](https://github.com/aristocratos/bpytop) from the
distribution packages for terminal monitoring. Run `bpytop` locally or over SSH
to view CPU, memory, disk, network and process usage; press `q` to quit.

```sh
git clone https://github.com/xdadwal/ohara.git
cd ohara
sudo ./scripts/setup
# First run creates .env and stops. Edit paths, IDs, domain/email.
# Use an editor; .env is literal KEY=value, not a shell script.
# Create/fill the private .env file described in docs/credentials.md first.
sudo ./scripts/setup --dry-run
sudo ./scripts/setup --non-interactive
./scripts/check
./scripts/up
./scripts/status
```

If Docker requires elevated access, the commands try `sudo -n docker`; refresh
sudo authentication with `sudo -v` first. Users are not added to the Docker group.
Credentials must be supplied in user-created `.env`. Setup never generates or
replaces these values. Follow [credential setup](docs/credentials.md) to copy
the empty example into `.env`, fill it privately, and set permissions before rerunning setup.
For an existing deployment using split credential files, run
`scripts/migrate-credentials` before check/up. It preserves values and archives the
old files privately; see [migration instructions](docs/credentials.md#migrate-the-old-files).

Run `scripts/media-setup --owner-email YOUR_REAL_EMAIL` to initialize media accounts
and connections, then add indexers through private administration ([instructions](docs/media.md)).
Complete service accounts using SSH forwarding before exposing applications:

```sh
ssh -L 5055:127.0.0.1:5055 \
    -L 3000:127.0.0.1:3000 -L 3002:127.0.0.1:3002 user@server
```

Homepage uses its own password login at HOMEPAGE_HOST. Native Jellyfin and Seerr
widgets use supplied application API keys over the Docker network; no Docker socket
is exposed. The Navidrome Now Playing widget uses a token derived locally from
its existing password; see [widget setup](docs/homepage-widgets.md).
See [the Immich follow-up](docs/immich-next.md).

Then follow [public activation and operations](docs/operations.md). Only forward
router TCP ports **80 and 443**. Never forward DNS or backend/admin ports.
GoDaddy DNS-01 wildcard certificates and automated renewal are also supported by
`scripts/tls --dns-provider godaddy`; see the private-token setup and existing
certificate migration in [operations](docs/operations.md#godaddy-dns-validation-and-wildcard-renewal).

## Optional LAN DNS

For LAN DNS and filtering, see [AdGuard Home setup](docs/adguard.md).
This host's network, DNS path and OpenWrt device are described in
[network architecture](docs/network.md).
On another target it starts independently with `scripts/adguard up`; router/client DNS cutover is
a separate verified step. Existing applications and public DNS are preserved.
For AdGuard and media administration in a browser without SSH tunnels, see
[LAN-only HTTPS service routes](docs/lan-services.md).

## Optional remote SSH

Use the host Tailscale client for private SSH access while public HTTPS and LAN
traffic keep their existing routes. Run `scripts/tailscale --dry-run`, then
`sudo scripts/tailscale --install`; enrollment is a separate browser login.
Follow [Tailscale setup](docs/tailscale.md) for routing flags, SSH access policy
and verification. No additional .env credentials or Compose service are needed.

## Optional notifications

Use [ntfy setup](docs/ntfy.md) for the independent server, authenticated phone
subscription and systemd alerts for service outages, disk disconnects and recovery.

Optional owner-approved headless OrcaSlicer backend: see [setup and recovery](docs/orcaslicer.md).

## For agents and contributors

Start with [AGENTS.md](AGENTS.md) for the rules and the [guide index](docs/README.md)
for everything else. Commands are listed in [scripts/README.md](scripts/README.md),
config files in [configs/README.md](configs/README.md) and tests in
[tests/README.md](tests/README.md). Background: [decisions](docs/decisions.md) and
[the approved implementation plan](docs/superpowers/plans/2026-10-15-ohara-setup.md).
The current approved one-by-one security maintenance checklist is
[security update remediation](docs/superpowers/plans/2026-11-17-security-update-remediation.md).

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # once
./tests/verify.sh       # lint, unit tests, CLI and static checks; requires ShellCheck
./tests/lint.sh --fix   # apply the formatter and safe lint fixes (ruff.toml)
./tests/smoke.sh        # Docker; isolated disposable project and dummy data
```

`tests/verify.sh` runs `tests/lint.sh`, `python3 -m unittest discover -s tests`,
`tests/test_setup.sh`, `tests/test_cli.sh` and `tests/static.sh`; each also runs alone.

`./scripts/check --static` checks configuration/Compose without requiring local
storage or private files. It requires Docker CLI/Compose but no running daemon.
Host provisioning, real DNS/port forwarding, and public HTTPS need their own
verification; local tests cannot establish those outcomes.

MIT licensed. Individual services retain their own licenses.
