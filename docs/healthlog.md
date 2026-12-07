# HealthLog

## Overview

[HealthLog](https://github.com/MBombeck/HealthLog) 1.49.1 is an optional
self-hosted family health record: vitals, diaries, labs, medications, device
sync, a doctor-report PDF and household profiles. It runs as the independent
`ohara-healthlog` Compose project with two containers, the application and
PostgreSQL 18, on its own Docker network. It shares nothing with the main stack,
Immich or the media pool. Both images are pinned by registry index digest in
`versions/healthlog.env`.

`scripts/healthlog` operates it. The command never creates an account, generates
a key, changes Nginx or publishes the service. HealthLog is licensed under
PolyForm Noncommercial 1.0.0: private family use is covered, commercial use is not.

It holds health data, so on this deployment it is **LAN-only**: the backend binds
`127.0.0.1:3020` and the only route is the LAN-restricted HTTPS host
`health.DOMAIN`. The first account registered becomes the administrator, which
is the other reason it must not be reachable from the Internet before the owner
has signed up.

`compose/healthlog.yaml` is adapted from the official v1.49.1 release
`docker-compose.yml`. The deliberate differences:

- loopback port 3020 instead of `3000` on every interface;
- bind-mounted storage under `DATA_ROOT/healthlog` instead of Docker volumes;
- digest-pinned images instead of `:latest` with `pull_policy: always`;
- only the settings Ohara uses. Upstream forwards about 130 optional variables
  (device OAuth clients, SMTP, push, AI providers, single sign-on, off-host
  backups). None is set, so those features stay off until one is added to the
  Compose file and to `healthlog.ENVIRONMENT` deliberately;
- the three requests the server makes on its own are switched off by owner
  decision: the update check, the breached-password check and the sign-in
  location lookup;
- one private notification target is allowed: `https://ntfy.DOMAIN`, this
  server's own ntfy. From the container that name resolves to the host's LAN
  address, which HealthLog refuses ("Private network target") unless the exact
  origin is listed in `NOTIFICATION_PRIVATE_ORIGINS`. Nothing else private is
  listed;
- the server-wide AI key accepts only the application's built-in provider hosts
  unless the owner lists more in `HEALTHLOG_AI_HOSTS`; see
  "Server-wide AI key" below;
- no `db-upgrade` service. It only moves a PostgreSQL 16 database written by
  HealthLog 1.45 or earlier, and this project starts on PostgreSQL 18.

## Inputs

Three private values in the root `.env`, mode 0600. The owner supplies them; an
agent never generates, prints or asks for them in chat.

| Key | Required form | Used for |
|---|---|---|
| `HEALTHLOG_DB_PASSWORD` | 16 to 128 ASCII letters and digits | PostgreSQL login. It is embedded in the database URL, so no other characters |
| `HEALTHLOG_ENCRYPTION_KEY` | 64 hexadecimal characters (32 random bytes) | AES-256-GCM encryption of notes, documents, questionnaire answers and stored credentials |
| `HEALTHLOG_API_TOKEN_HMAC_KEY` | 64 hexadecimal characters (32 random bytes) | Hashing API tokens, including the ones the phone app uses |

The three must differ. Upstream's own instruction for producing each is
`openssl rand -hex 32`, run by the owner in a private terminal and written
straight into `.env`.

**Keep a copy of `HEALTHLOG_ENCRYPTION_KEY` somewhere other than this host.**
Without it the encrypted data cannot be read, and a database dump does not
contain it. Changing any of the three after first start is a separate procedure;
see upstream's key-rotation guide before touching them.

Add the keys only after this change is on the host: `.env` parsing is strict, so
an older checkout rejects the unknown names and every Ohara command stops.
The three names may be present with empty values while the owner fills them in:
every other command keeps working, and `scripts/healthlog check` names the first
one still missing.

There is no hostname or storage setting. The hostname is `health.DOMAIN`, the
storage is `DATA_ROOT/healthlog` and the port is 3020.

One optional setting, `HEALTHLOG_AI_HOSTS`, is not a secret; see the next section.

## Server-wide AI key

HealthLog has two places for an AI provider. Each account can save its own under
Settings, AI; that needs nothing from Ohara. The administrator can also save one
server-wide key under Admin, AI settings, which the provider chain lists as
`admin-openai`.

The server-wide base URL must be `https://` and its hostname must be on a list
built into the application: `api.openai.com`, `api.anthropic.com`,
`generativelanguage.googleapis.com`, `api.mistral.ai`, `api.groq.com` and
`openrouter.ai` in 1.49.1. Any other host is refused. The page then shows only
"Some of the entries were not accepted, so nothing was changed"; the reason is in
the container log:

```sh
docker logs --since 1h ohara-healthlog-app-1 2>&1 | grep -F 'not in allowlist'
```

To allow another provider, the owner adds its exact hostname to the private
`.env` and recreates the application container:

```sh
# .env, one line, hostnames only, separated by commas
HEALTHLOG_AI_HOSTS=api.example.com
```

```sh
scripts/healthlog check
scripts/healthlog up
docker exec ohara-healthlog-app-1 printenv ADMIN_AI_BASE_URL_ALLOWLIST
```

`scripts/healthlog` passes the value to the container as
`ADMIN_AI_BASE_URL_ALLOWLIST`. It adds to the built-in list and does not replace
it. The setting takes lowercase DNS hostnames only: no scheme, port, path, IP
address or wildcard. Leave it out and the variable is empty, which is the same as
not setting it. `up` restarts only the application; sign-ins survive, and the page
is unavailable for about a minute.

Then the owner saves the key, model and base URL under Admin, AI settings. The
key is stored encrypted in the database and never belongs in `.env`.

Listing a host is an owner decision, not a default: AI features send health data
from every account that uses the server-wide key to that provider. To withdraw
it, clear the key in Admin, AI settings, remove the line from `.env` and run
`scripts/healthlog up`. A base URL already saved for a host that is no longer
listed stays stored until it is changed in the application.

## Setup

Prerequisites: the main host setup, Docker, host Nginx with the certificate that
covers `health.DOMAIN`, and the LAN route baseline in
[lan-services](lan-services.md). On this host the wildcard certificate and the
wildcard public DNS record already cover the name.

```sh
scripts/healthlog check --static
sudo scripts/healthlog prepare
scripts/healthlog check
scripts/healthlog up
scripts/healthlog status
sudo scripts/lan-proxy --apply
scripts/healthlog dns
scripts/healthlog homepage
```

- `prepare` needs root once, to give the two new directories to the users the
  images run as: `backups` to 1001:1001 (the application) and `postgres` to 70:70
  (PostgreSQL on Alpine). It refuses symlinks, refuses storage inside the media
  pool, requires a local filesystem (ext4, xfs, btrfs or zfs) with at least 5 GiB
  free, and never changes the owner of a directory that already exists.
- `check` validates the three private values and the resolved Compose model
  without printing either: the loopback port, no database port, the exact mounts
  and environment, pinned images and dropped capabilities.
- `up` starts both containers and waits for them to be healthy. The first start
  runs every database migration and can take several minutes.
- `lan-proxy --apply` installs the reviewed **xdadwal.in** LAN baseline, which
  includes the `health.xdadwal.in` route. It is not a generic installer; adapt
  and verify the route for another domain, certificate or subnet first.
- `dns` adds one exact rewrite for `health.DOMAIN` to the LAN resolver in use and
  preserves every other record.
- `homepage` adds a plain link card named HealthLog to the **Personal** group
  (created if missing) of the live Homepage `services.yaml`, after saving the previous file under
  `local/healthlog-backups/`. The card has no widget and needs no key. Restart
  only Homepage through the normal main-stack lifecycle if it does not appear.

Reminders through this server's ntfy are set up by the owner in HealthLog's
notification settings: server `https://ntfy.DOMAIN`, a topic the ntfy login may
publish to, and that login or an access token created in ntfy. The values stay
in the application, encrypted; none belongs in `.env`. See [ntfy](ntfy.md) for
the account and its role.

Then the owner registers the first account at `https://health.DOMAIN` from a
device on the LAN. That account is the administrator; onboarding continues in the
application. Family members get invites or managed profiles from there. Do not
create an account, a test user or an API token on the owner's behalf.

The route allows uploads up to 1600 MB because an Apple Health `export.zip` can be
1.5 GB, keeps a 300-second read timeout and disables response buffering for the
streamed insight texts. Its access and error logs are off: calendar feeds, share
links and the emergency card carry their credential in the URL path.

## Existing installations

Rerunning any command is safe. `prepare` and `homepage` leave existing
directories and an existing card alone; `dns` leaves a matching record alone and
refuses a conflicting one.

To upgrade, read the upstream release notes for every version in between, update
both pins in `versions/healthlog.env` from that release's own Compose file, check
that the image users are still 1001 and 70 (`healthlog.APP_OWNER`,
`healthlog.DATABASE_OWNER`), run the checks in "Verification", then
`scripts/healthlog up`. Migrations run on start and only go forward; the
application writes a database dump into `backups` before migrating. A PostgreSQL
major-version change is not a pin bump: follow upstream's major-upgrade guide.

`scripts/healthlog stop` stops both containers and keeps all state.

## Verification

```sh
tests/verify.sh
scripts/healthlog check --static
python3 tests/smoke_healthlog.py
python3 tests/smoke_lan_proxy.py
```

`tests/smoke_healthlog.py` starts the pinned images in a disposable project with
throwaway keys and project volumes, waits for health, checks the reported
version against the pin, that migrations created the schema, the two image
users, the three disabled outbound flags, and that state survives recreating the
containers. It then deletes everything it created. It does not test the
production bind mounts, a real account, an upload, a device sync or a restore.

On the real host, check separately and report each:

- `scripts/healthlog status`: both containers healthy and the local API answers.
- `curl -s http://127.0.0.1:3020/api/version` shows the pinned version.
- From a LAN device: the name resolves to the server's LAN address over UDP and
  TCP, HTTPS has a trusted certificate, and the sign-in page loads.
- From outside the allowed network: HTTP and HTTPS return 403, including with
  forged `X-Forwarded-For` and `X-Real-IP` headers.
- The owner's registration, sign-in, a first entry and a backup, in the
  application.

A healthy container is not a completed account, and a database dump on the same
disk is neither an independent backup nor a proven restore.

## Persistence and backup

| Path | Contents | Owner |
|---|---|---|
| `DATA_ROOT/healthlog/postgres` | PostgreSQL 18 data, in `18/docker` | 70:70, mode 0700 |
| `DATA_ROOT/healthlog/backups` | The application's database dumps | 1001:1001, mode 0700 |

The application container is otherwise stateless. With upstream defaults it
writes a dump nightly at 01:30 Europe/Berlin time, keeps seven, and writes one
before each migration. Those dumps sit on the same disk as the database. An
independent off-host backup and a restore test are **not** set up; upstream
supports an encrypted S3-compatible target, which would need new private inputs
and an owner decision.

The encryption key is not in any dump. Back up `.env` privately as well.

## Rollback

To take the service offline and keep its data: `scripts/healthlog stop`.

To remove its integration, in this order: delete the HealthLog card from the live
Homepage `services.yaml` (the pre-change copy is under `local/healthlog-backups/`),
remove the `health.DOMAIN` rewrite in the LAN resolver's dashboard, and restore
the previous LAN route file from `/var/backups/ohara/` followed by
`sudo nginx -t && sudo systemctl reload nginx`.

To go back one application version, restore the dump taken before the migration
with upstream's restore procedure and return both pins to the earlier release.
An older application cannot be assumed to read a migrated database. Never delete
`DATA_ROOT/healthlog` or rotate the three keys as a recovery step.

## This host

Decisions by the owner of xdadwal.in on 2026-12-01:

- HealthLog is LAN-only at `https://health.xdadwal.in`, restricted to
  192.168.1.0/24 and loopback like the administration hosts. Tailscale and IPv6
  LAN clients are not allowed. It is not to be opened publicly without a new
  owner decision. Consequences the owner accepted: the web and phone apps work at
  home only, and device syncs that need a public callback do not work.
- All three automatic outbound requests are off. Known-breached passwords are
  therefore not refused; choose strong ones.
- Storage is `/ohara/healthlog` on the internal disk, not the USB media pool.

AI is off on this host by owner decision (2026-12-02). The owner tried Z.ai as
the provider for the server-wide key that day, then cleared the key and switched
the assistant off in Admin, AI settings. `HEALTHLOG_AI_HOSTS` is not set, so no
extra host is allowed. The reasons are in [verification](verification.md).

Deployed on 2026-12-01: both containers run, the LAN route, the DNS name and
the Homepage link are in place. The three private values were produced by the
owner with `openssl rand -hex 32` on the host. The owner's first account,
sign-in and off-host copy of the encryption key are recorded, with dates, in
[verification](verification.md).

The host has 7.6 GiB of memory shared with every other service; upstream asks for
3 GiB for HealthLog alone and caps the application at 1536 MiB.

## References

- Release and Compose source: <https://github.com/MBombeck/HealthLog/releases/tag/v1.49.1>
- Reverse proxy, proxy trust and credentials in URLs: `docs/self-hosting/reverse-proxy.md` in that release
- Settings: `.env.production.example` in that release
- Backups, restore and key rotation: <https://docs.healthlog.dev/guides/backups/>
- License: <https://polyformproject.org/licenses/noncommercial/1.0.0>
