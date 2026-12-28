# Media requests, downloads, and playback

For the approved Abyss web theme, persistent Spotlight overlay and rollback,
see [Jellyfin theme operations](jellyfin-theme.md).
For the installed Enhanced plugin's QoL profile and Seerr/Arr integration, see
[Enhanced setup](jellyfin-enhanced.md).

Ohara includes the complete local stack:

| Application | Internal connection | Private host port | Role |
|---|---|---|---|
| Jellyfin | `http://jellyfin:8096` | 8096 | Movie/series playback, media login |
| Navidrome | `http://navidrome:4533` | 4533 | Music playback and library |
| Seerr | `http://seerr:5055` | 5055 | Discover and request movies/shows |
| Radarr | `http://radarr:7878` | 7878 | Movie acquisition and import |
| Sonarr | `http://sonarr:8989` | 8989 | Series acquisition and import |
| Lidarr | `http://lidarr:8686` | 8686 | Music acquisition and import |
| Bazarr | `http://bazarr:6767` | 6767 | Movie/series subtitles |
| Prowlarr | `http://prowlarr:9696` | 9696 | Indexer management and sync |
| qBittorrent | `http://qbittorrent:8081` | 8081 | Downloads |

Jellyfin (`tv.xdadwal.in`), Seerr (`seerr.xdadwal.in`) and Navidrome
(`NAVIDROME_HOST`) have public Nginx routes after explicit activation. On this host
the owner restricted the Seerr site to the LAN ([LAN services](lan-services.md#seerr-lan-only-since-2026-11-18)).
`music.xdadwal.in` is the default Navidrome hostname; change NAVIDROME_HOST if needed. Every backend host port binds to loopback. No peer, discovery, UPnP,
or DLNA ports are published. Normal outbound torrent connections work; inbound
peer connectivity is not configured. No VPN service or routing policy is assumed.

## Initial setup

Confirm actual media disk capacity, mount, backup destination, and owner email.
The optional `.env` keys `MEDIA_ROOT` and `JELLYFIN_HOST` default to
`DATA_ROOT/media` and `tv.DOMAIN` for older configurations.
`JELLYFIN_RENDER_DEVICE` is optional too: see
[Hardware transcoding](#hardware-transcoding). So is `JELLYFIN_STILL_WATCHING`:
see [Still Watching Prompt default](jellyfin-theme.md#still-watching-prompt-default). Use a separate
media mount by setting MEDIA_ROOT explicitly. Its parent must already exist;
setup does not mount disks or recursively change existing ownership.

Create and fill the private root `.env` described in [credentials.md](credentials.md),
then run host setup and `scripts/up`. Your supplied media passwords and API keys
are read from `.env` (0600). The initial username is `admin`.
Jellyfin's password is also used for its Seerr media-server login, as required by
that integration; each other service has its own password entry
([credentials](credentials.md) records this host's shared-password decision). Neither passwords nor
API keys are printed. Keep this recovery file in encrypted backups.

After all local services are ready, run as the checkout owner:

```sh
scripts/media-setup --owner-email your-real-email@example.com
```

The command uses local HTTP APIs to set the Radarr/Sonarr/Lidarr/Prowlarr admin accounts,
create qBittorrent movie/TV/music categories, configure download clients, root folders,
and Prowlarr application sync. It initializes Jellyfin with remote access enabled
and automatic port mapping disabled, adds Movies and TV Shows libraries, then
creates the Seerr owner using Jellyfin login and connects the default Radarr/Sonarr
servers. The initial request profile is **HD-1080p**, minimum movie availability
**released**, automatic searching enabled, and one copy of each title. Change
profiles deliberately in Seerr after setup. Seerr supports movie/series requests
only; add music directly in Lidarr. Its initial music root uses the first existing
quality and metadata profiles; review those profiles before adding artists.
No source/indexer is chosen for you.

It initializes Navidrome's `admin` account through the supported application API
using supplied `NAVIDROME_PASSWORD` (at least 16 characters when setup creates the
account); no additional API key
is needed. Existing accounts must pass login verification; setup does not reset
them. An authentication mismatch stops setup for manual review. Music flows from
Lidarr → `/data/library/music` → Navidrome scan/playback.

Existing Jellyfin Music libraries are preserved. If the earlier setup already
created one, manually hide it or remove only its library definition in Jellyfin
if desired. Never select deletion of the underlying music files.

Setup seeds Bazarr with its supplied API key/password and Radarr/Sonarr connections
using their internal URLs and API keys. Existing Bazarr configuration is preserved;
manually verify those connections after an upgrade. Select subtitle languages and
providers yourself and supply any required provider credentials privately in Bazarr.
No subtitle language, provider or provider account is assumed.

A private journal (`local/media-state.json`) records completed account setup.
Reruns preserve configured accounts, existing connections and library choices;
missing named connections are added. Do not remove the journal to rotate passwords.
If existing credentials differ or a default profile is unavailable, the command
stops for manual review. It is for first-run setup, not importing an old stack.
Back up and migrate existing databases deliberately before running it. An API
failure can leave earlier steps complete; fix the failing service and rerun.

Use SSH forwarding for private administration:

```sh
ssh -L 7878:127.0.0.1:7878 -L 8989:127.0.0.1:8989 \
    -L 8686:127.0.0.1:8686 -L 6767:127.0.0.1:6767 \
    -L 9696:127.0.0.1:9696 -L 8081:127.0.0.1:8081 \
    -L 4533:127.0.0.1:4533 -L 8096:127.0.0.1:8096 \
    -L 5055:127.0.0.1:5055 user@server
```

Add your chosen indexers and any required account/API credentials in Prowlarr.
To reproduce this server's explicitly selected public indexers and enabled
renaming, run `scripts/media-setup --profile ohara --profile-only` after account
setup. This preserves existing accounts and naming formats; it does not invoke
the first-run Jellyfin/Seerr login flow. See [replication.md](replication.md) for
the selected indexers, category limitations and migration procedure.
Test each indexer and trigger application sync. Prowlarr sends compatible indexers to
Radarr, Sonarr and Lidarr; it is not a search provider itself. Do not treat healthy
containers or successful API connections as proof of working acquisition.
Only fetch content you have permission to access.

### LimeTorrents in Radarr

Radarr tests an indexer with a search that has no keywords. LimeTorrents labels
those results Other (8000) or TV, never Movies, so the test fails and Prowlarr
cannot add it, although searches by title do return movies. Prowlarr's own
LimeTorrents definition says to include 8000. In Prowlarr, open Settings > Apps >
the Radarr application, add 8000 (Other) to Sync Categories, save, and run Sync
App Indexers. LimeTorrents must then appear in Radarr with categories 2000 and
8000. Applied on this host on December 29, 2026 at the owner's request. Radarr
also sees some non-movie releases as a result. To roll back, remove 8000 and
delete LimeTorrents in Radarr; the application's Add and Remove Only sync level
does not update an indexer that already exists.

### Anime requests

In Seerr, open Settings > Services > the Sonarr server and set Anime Series Type
to Anime. Sonarr then searches new anime by absolute episode number too, as many
Nyaa.si releases are named. Set on this host on December 29, 2026; series added
earlier keep their type, which is changed per series in Sonarr. To roll back, set
it to Standard.

## Indexer failures and recovery

### October 27, 2026 incident

Radarr reported The Pirate Bay unavailable for more than six hours; Sonarr
reported all search/RSS indexers unavailable. Containers and HTTP health checks
were passing. Prowlarr logs contained intermittent DNS lookup failures
(`SocketException` / `Resource temporarily unavailable`) and subsequent responses
saying an indexer was temporarily disabled due to recent failures. These backoff
responses used HTTP 429; they did not by themselves prove upstream rate limiting.
The underlying cause of the intermittent DNS failures remains unresolved.

During investigation, every configured indexer passed its built-in test in
Prowlarr and the connected Radarr/Sonarr instances. Successful tests cleared their
recorded failure state. A read-only Radarr release search returned 87 results,
and Seerr's Radarr/Sonarr connection tests passed. No configuration change,
container restart, new indexer, or download was required. This established
recovery at that time, not a permanent DNS fix or end-to-end fulfillment.

### December 2026: Nyaa.si blocked by name

From December 4, TLS connections to `nyaa.si` were reset from both the host and
the Prowlarr container, although DNS resolved. The same address completed TLS
under another server name, which points to blocking by hostname on the network
path (probably the ISP; not confirmed). Prowlarr also no longer had Nyaa.si
synced to Sonarr after a tag change on December 18.

On December 29 the owner asked for a fix, and the live Prowlarr indexer's Base
URL was changed from `https://nyaa.si/` to `https://nyaa.wiki/`, one of the
addresses in Prowlarr's own definition. It is a third-party mirror, so its
operator is trusted for search results and links. To reproduce it on a network
with the same block:

1. Confirm the block: `curl -sS -o /dev/null https://nyaa.si/` reports a
   connection reset while other HTTPS sites work.
2. Check a mirror before using it: its `/view/ID` page for a release already
   known from the real site must show the same info hash.
3. In Prowlarr, open Indexers > Nyaa.si, set Base URL to the mirror, then Test
   and Save. Run Sync App Indexers.
4. Test Nyaa.si in Sonarr and Radarr, and run an interactive search without
   grabbing a release.

Verified on December 29: the Prowlarr, Sonarr and Radarr tests passed, and a
Sonarr interactive search returned Nyaa.si results. No download was tested. To
roll back, set Base URL to `https://nyaa.si/` again; saving needs the block to
be gone.

### When it happens again

1. Run `scripts/status`, then inspect System → Status and recent warning/error
   logs in Prowlarr and the affected Arr app through private administration.
   Record timestamps and affected indexers before testing. Healthy containers
   establish neither indexer availability nor request fulfillment. Keep raw
   logs private: URLs and responses can contain credentials.
2. Identify the failing layer: Seerr → Radarr/Sonarr, Arr → Prowlarr, or
   Prowlarr → upstream indexer. Read the response body as well as the HTTP status.
   A Prowlarr 429 saying an indexer is disabled until a time indicates backoff;
   inspect the preceding error to find what triggered it.
3. If logs show DNS errors, check resolution on the host and inside the running
   Prowlarr container, plus its actual resolver configuration. A successful
   lookup now does not explain earlier failures. If errors recur, capture
   timestamped resolver failures and compare host/container behavior before
   proposing a networking change. Do not change host/router/client DNS, disable
   IPv6, add a VPN/proxy, or restart the stack based only on generic error advice.
4. Once connectivity is working, run each existing indexer's built-in Test in
   Prowlarr, then Test in Radarr/Sonarr. Successful tests can clear failure state;
   verify System → Status afterward. If tests still fail, address the specific
   DNS, authentication, upstream, category, or rate-limit error. Respect backoff
   rather than repeatedly hammering Test or Search.
5. For missing synced indexers, inspect Prowlarr's application connection test,
   sync level, tags, supported categories, and sync errors before syncing.
   LimeTorrents fails Radarr's test with movie categories only; see
   [LimeTorrents in Radarr](#limetorrents-in-radarr). Do not force TV categories
   into Radarr or replace selected indexers merely to make a test green. Preserve intentional per-app settings
   rather than switching to Full Sync without reviewing its effects.
6. Verify Seerr's existing Radarr/Sonarr connection tests and perform an
   interactive release search for an existing title without grabbing a release.
   Inspect pending requests and download queues before retrying anything; avoid
   duplicate requests or downloads. A successful search proves search recovery,
   not download, import, Jellyfin availability, or playback. Verify those stages
   separately for an owner-approved title when fulfillment needs acceptance.

Do not clear databases, reset accounts, rotate credentials, delete torrents/media,
or rerun first-run media setup to clear an indexer warning. A cached warning about the former qBittorrent automatic-removal policy is
separate from indexer failure; the current policy stops torrents and retains files.

See [Prowlarr application sync and category behavior](https://wiki.servarr.com/en/prowlarr/quick-start-guide#apps).

## Storage and connections

Radarr, Sonarr, Lidarr and qBittorrent share **one `/data` bind mount**, preserving
consistent paths and allowing hardlinks/atomic moves when the filesystem supports
them. Do not create separate library/download bind mounts inside these containers.

```text
MEDIA_ROOT/
  downloads/incomplete/
  downloads/complete/movies/
  downloads/complete/tv/
  downloads/complete/music/
  library/movies/
  library/tv/
  library/music/
  recycle-bin/movies/
  recycle-bin/tv/
```

Radarr root: `/data/library/movies`; Sonarr root: `/data/library/tv`;
Lidarr root: `/data/library/music`.
All three use qBittorrent hostname `qbittorrent`, port **8081**, user-supplied password,
and category `movies`, `tv` or `music` respectively. The listening and published Web UI ports both use 8081 for qBittorrent Host validation. Prowlarr
uses `http://radarr:7878`, `http://sonarr:8989` and `http://lidarr:8686`
with their user-supplied API keys.
Seerr uses container names and ports from the table, with both defaults enabled.
If updating an existing Homepage deployment, remove any retired Copyparty link
and add the Jellyfin entry from
`configs/homepage/services.yaml` to your existing `${DATA_ROOT}/homepage/services.yaml`;
setup preserves that file and your customizations.

Jellyfin mounts the library **read-write** at `/media/movies` and `/media/tv`,
allowing deletion by users with Jellyfin's content-deletion permission. Keep that
permission limited to trusted accounts. Deleting library files in Jellyfin bypasses
the Arr recycle bins; a monitored missing item can be acquired again by Radarr/Sonarr.
Source torrent hardlinks remain separate directory entries and are preserved.
Jellyfin does not mount the downloads directory.
Its cache/transcodes use DATA_ROOT/jellyfin-cache, so reserve enough disk space
for transcoding. Navidrome uses the official `deluan/navidrome` image with
writable application state at `DATA_ROOT/navidrome` mounted as `/data`, and
`MEDIA_ROOT/library/music` mounted read-only as `/music`. Its host port 4533
binds only to loopback.
Bazarr mounts only `/data/library` read-write, so its Radarr/Sonarr media paths
match without remote path mappings. Verify it can write subtitle files beside
movies and episodes. Lidarr and Bazarr have no public admin subdomains.

Software transcoding is the default. [Hardware transcoding](#hardware-transcoding)
is opt-in.

### Hardware transcoding

Optional. Without it Jellyfin converts video on the CPU (`libx264`), which can
saturate a small host for the length of a stream. Setting
`JELLYFIN_RENDER_DEVICE` in `.env` adds `compose/overrides/jellyfin-render.yaml`
to every main-stack command: it maps that one GPU render node into Jellyfin and
adds the node's numeric group as a supplementary group. The group is read from
the device node each time, so it is not configured. Jellyfin stays unprivileged,
with all capabilities dropped and its usual user. `scripts/check` refuses a
device on any other service, or any other device on Jellyfin.

Discover the node on the target; do not copy this host's values:

```sh
ls -l /dev/dri            # the renderD* node and its group
lscpu | grep 'Model name' # decides which codecs the GPU can decode and encode
```

The node must be a character device owned by a non-root group (usually
`render`); the commands stop with a message otherwise.

Apply, with nothing playing (Jellyfin is recreated, which ends its streams):

```sh
printf 'JELLYFIN_RENDER_DEVICE=/dev/dri/renderD128\n' >> .env  # the node found above
scripts/check
scripts/up
```

`scripts/up` recreates only a service whose definition changed, here Jellyfin.
Then the owner selects the method in Jellyfin: Dashboard > Playback >
Transcoding > **Hardware acceleration** (Intel QuickSync for an Intel GPU), with
hardware decoding ticked only for codecs that GPU supports and hardware encoding
on. Jellyfin keeps this in `DATA_ROOT/jellyfin/config/encoding.xml`, which
survives recreation. The device alone changes nothing until that setting is made.

Verify, and report each separately:

```sh
docker exec ohara-jellyfin-1 ls -l /dev/dri
docker inspect ohara-jellyfin-1 --format '{{.HostConfig.Devices}} {{.HostConfig.GroupAdd}} {{.HostConfig.Privileged}}'
```

Then play a title that needs conversion and read the newest
`DATA_ROOT/jellyfin/log/FFmpeg.Transcode-*.log`: its command line names a
hardware encoder (`-codec:v:0 h264_qsv` or `hevc_qsv` for QuickSync) instead of
`libx264`, and it holds no error. A healthy container with the device present is
not evidence that a stream uses it.

Rollback: set Hardware acceleration to None in the dashboard first (with it
still selected and no device, conversions fail), remove the
`JELLYFIN_RENDER_DEVICE` line from `.env`, then `scripts/check` and `scripts/up`.

On this host the owner approved it on 2026-12-15 after software conversion of
1080p streams held all four cores near 96% and 88 °C. The GPU is the Intel HD
Graphics 620 of an i5-7300U, at `/dev/dri/renderD128` with group `render` (992),
and the owner selected Intel QuickSync. See
[verification](verification.md#jellyfin-hardware-transcoding-2026-12-15).

#### Transcoding settings on this host

At the owner's request (2026-12-15) the settings under Dashboard > Playback >
Transcoding were set for this GPU, a 7th-generation Intel (Kaby Lake). They are
host-specific: another GPU decodes and encodes a different set of codecs, and a
codec ticked without hardware support makes such a file fail to convert.

| Setting | Value | Why |
|---|---|---|
| Hardware acceleration | Intel QuickSync (QSV) | The owner's selection |
| Hardware decoding | H264, HEVC, MPEG2, VC1, VP8, VP9, HEVC 10bit, VP9 10bit | What this GPU decodes |
| Hardware decoding: AV1, HEVC RExt 8/10bit, HEVC RExt 12bit | off | Not supported by this GPU |
| Hardware encoding | on | H.264 through the GPU |
| Low-power H.264 and HEVC encoders | off | Jellyfin's default; they need the GPU's HuC firmware loaded, which was not checked here |
| Allow encoding in HEVC | off | H.264 plays on every client; turn on for better quality at a low bitrate if all clients handle HEVC |
| Allow encoding in AV1 | off | Not supported by this GPU |
| Tone mapping | on | HDR video is converted to SDR colours instead of looking washed out; uses OpenCL on the GPU |
| VPP tone mapping | off | Not relied on for this GPU generation |
| Throttle transcodes | on | Conversion pauses once it is 180 seconds ahead of playback instead of running the whole file at full speed |
| Delete segments | off | Default; seeking back needs no new conversion |

Everything else on that page is Jellyfin's default. Trickplay images are not
generated for any library, so its hardware options are untouched.

The values were written through Jellyfin's API (`GET` and `POST
/System/Configuration/encoding` with the administrator API key from `.env`),
which is what the dashboard page does; never edit `encoding.xml` under a running
server. The settings as they were before are in
`local/jellyfin-encoding-backups/TIMESTAMP/encoding.json` (private, no secrets);
posting that file to the same address restores them. A running conversion keeps
the settings it started with.

#### A browser freezes a few seconds into an HEVC title

Seen on this host on 2026-12-15 in Firefox: playback stopped at the end of the
first segment (about 10 seconds in) on two HEVC titles, while a native app
played the same file. Jellyfin was sending the HEVC video unconverted, which the
web client asks for when its **Prefer fMP4-HLS Media Container** setting is on
(the default in Firefox, Chrome, Edge and Safari). The server was delivering
every segment at once, so no server setting was changed.

Fix, in the affected browser: user menu > Settings > Playback, untick **Prefer
fMP4-HLS Media Container**, save and reload. Jellyfin then converts HEVC to
H.264 for that browser, on the GPU where hardware transcoding is set up. The
setting is stored in that browser only. The owner confirmed that Firefox plays
normally after it.

To tell this from a server fault, read the newest
`DATA_ROOT/jellyfin/log/FFmpeg.DirectStream-*.log`: `-codec:v:0 copy` with a
steadily advancing `time=` means the server did its part.

### Storage policy and existing installations

Initial media setup enables automatic torrent management for **new** torrents,
creates movie/TV categories with their matching completed-download paths, enables
Radarr/Sonarr hardlinks, and configures a seven-day recycle bin when none exists.
Custom recycle paths/retention are preserved. Recycle bins are outside Jellyfin's
library and are a recovery window, not a backup; explicit permanent deletion and
files removed outside Radarr/Sonarr can bypass them.

The selected qBittorrent policy seeds completed downloads for **4 cumulative
hours (240 minutes)**, then **stops the torrent and preserves its downloaded
files**. Ratio and inactive-seeding limits are disabled. Queued/stopped time and
machine downtime do not count toward seeding time. The policy is global,
including music and uncategorized torrents. Existing per-torrent share-limit
overrides require separate review; none were present at the policy change.

Hardlinked download/library files already share physical storage. Stopping seeding
does not reclaim space; source links remain until separately removed. No automatic
file deletion or periodic cleanup job is configured. Verify library imports and
hardlinks before any future source cleanup. Managed Arr completed-download removal
stays disabled so it cannot delete downloads when the new stop limit is reached.

This replaces the previous 72-hour automatic torrent/file removal policy. During
migration, the helper switches the action to Stop before shortening the limit,
avoiding immediate deletion under the previous action. Torrent-list cleanup is a
separate operator action: confirmed missing-file entries may be removed with
`deleteFiles=false` after privately preserving their metadata. Do not treat queued,
stalled, stopped or slow torrents as broken without checking their content.

After updating an existing installation, run host setup to prepare the new
directories, then `scripts/media-setup --storage-only`. This skips owner/account
initialization and preserves credentials, torrents, naming formats and other
preferences. The command does not resume stopped torrents: after reviewing their
files/imports and share-limit overrides, select the completed torrents to resume
in qBittorrent. Leave missing-files torrents for separate recovery. Torrents already
above the four-hour limit may stop as soon as qBittorrent evaluates their limits;
files are preserved.
Existing category paths that differ from the expected paths require
manual review because changing them could relocate active torrents. Existing
manually managed torrents are not moved by this command. To migrate one, verify
its category and source first, then enable automatic management for that specific
torrent in qBittorrent and verify its new path, completion and library hardlink.

### Missing movie recovery and acceptance

The October 2026 Oppenheimer incident imported successfully, then Radarr logged
deletion of the movie and its library directory. qBittorrent retained the source;
Jellyfin and Seerr still advertised cached availability. The download's generic
completed path was a separate automatic-management setting issue, not the cause
of deletion. Logs established deletion but did not establish who initiated it.

Before repair, back up application settings and use supported application backups.
Check the actual file on the host and its mapped container path, download status,
movie record and import/deletion history. Re-add a missing movie using the same
TMDB identity/root/profile with automatic searching disabled. Use Radarr manual
import from the existing source with **Copy** and hardlinks enabled; preserve the
torrent and avoid another download. A DownloadedMoviesScan can complete without
importing: inspect the resulting movie file and manual-import decisions. For the
manual-import API, movieId without downloadId examines the library directory;
provide the correct downloadId when inspecting a download instead.

Verify both files exist, have the same device/inode and link count at least two;
confirm Radarr hasFile and its movie-file record. Refresh Jellyfin, wait for its
library scan, then run Seerr's Radarr and full Jellyfin scans. Confirm TMDB identity,
mapped path, availability and actual authenticated media reads. Browser playback
is a separate acceptance step; metadata counts alone do not establish playback.

Jellyfin has its own login. Create ordinary non-admin viewing accounts after setup;
use them for routine playback and requests. Seerr authenticates Jellyfin users,
so a separate shared login service is not needed. Review Seerr user permissions
and approval requirements before inviting anyone. Movie/show metadata needs
working internet access to upstream metadata services.

## Bounded 1080p downloads

Initial setup configures the HD-1080p profile used by Seerr in Radarr and Sonarr.
Existing installations can apply it with `scripts/media-setup --quality-only`.
It allows HDTV-1080p, WEB-DL, WEBRip and encoded Blu-ray 1080p, preserving the
existing source ordering and custom-format scores. Remux, raw/disc, 4K, 720p and
lower resolutions are disabled in this profile. Automatic upgrades are disabled
to avoid repeated downloads. No search, title reassignment, or file replacement
is triggered; existing large files are retained.

| Service | Minimum | Preferred | Maximum | Example maximum |
|---|---:|---:|---:|---|
| Radarr movies | 8 MiB/min | 30 MiB/min | 79.47 MiB/min | ~10 GB (9.31 GiB) for 120 minutes |
| Sonarr episodes | 5 MiB/min | 20 MiB/min | 52.98 MiB/min | ~2.5 GB (2.33 GiB) for 45 minutes |

GB examples use decimal units; Arr size definitions use binary MiB per minute.
These are Ohara's storage-conscious defaults, not a guarantee of visual quality.
Size definitions apply globally to these four qualities, including titles using
other profiles. Quality exclusions apply only to HD-1080p. Seerr's configured
default must continue selecting that profile; users choosing another profile can
change the exclusions. Limits scale with runtime; season packs and runtime
estimation can affect episode size calculations. Preferred size is a selection
hint, not a fixed download size or a guarantee of the smallest release.

### Movies under another profile

A Seerr administrator can pick another Radarr profile in a request's advanced
options, and a movie added in Radarr itself can use any profile. Radarr ships
remux, 4K and disc-image qualities with no maximum size, so such a request could
fetch a 40 GB disc image that Jellyfin may not even play. The same command
therefore gives every other Radarr quality the movie maximum of 79.47 MiB/min:
no movie download can exceed about 10 GB for 120 minutes, whatever its profile.
A quality's minimum is kept. Its preferred size is lowered only when it was
unset or above the maximum, which keeps "prefer the largest release" within the
limit. A quality already inside the limit is not rewritten.

In practice this stops remux, 4K and disc-image downloads, because almost none
are that small. Sonarr is not changed: its remux and 4K qualities keep their
shipped sizes and stay excluded only from HD-1080p.

To check, read Settings → Quality in Radarr: no row has an unlimited maximum.
For one title, Radarr's interactive search lists what would be refused and why
("larger than maximum allowed"); it downloads nothing until a release is picked.

To undo it, set the rows back in Settings → Quality. Radarr ships the qualities
below 1080p as 0 / 95 / 100 MiB/min and Remux-1080p, every 2160p quality,
BR-DISK and Raw-HD as 0 with no preferred or maximum size. Running the command
again reapplies the limit.

### Requesting a title again after deleting it

Deleting a movie in Jellyfin removes its library folder. Radarr then marks the
file missing and stops monitoring the movie, and it keeps the profile the title
was first requested with. Seerr goes on showing the title as available, with a
link to a Jellyfin page that no longer exists, until its Media Availability Sync
job runs. Until then the title cannot be requested again. Jellyfin notifies
neither service; each one finds the missing file on its own schedule.

Seerr ships that job as daily at 05:00. On xdadwal.in the owner asked for it
every hour (2026-12-03): in Seerr, open Settings → Jobs & Cache, edit Media
Availability Sync and choose every 1 hour. Seerr stores the choice as
`0 0 */1 * * *` under `jobs.availability-sync.schedule` in its `settings.json`
and applies it without a restart; the job list shows the next run on the hour.
Setup does not change this schedule, so repeat the step on a rebuilt Seerr. The
dialog offers intervals in hours only: choosing every 24 hours runs the job once
a day at midnight, which is the nearest it gets to the shipped 05:00 value.

1. Wait for the next run, or in Settings → Jobs & Cache run Media Availability
   Sync now. The title then shows as deleted.
2. Request it again in Seerr without changing the advanced options. Seerr sets
   the existing Radarr movie to the default HD-1080p profile, monitors it and
   starts a search.

The first download stays in `downloads/complete` under the storage policy. Once
its library copy is deleted it is no longer a hardlink and occupies its full
size; remove that torrent with its files in qBittorrent to reclaim the space.

Filtering happens in Radarr/Sonarr after indexer results arrive, so Prowlarr sync
cannot overwrite it. Both H.264 and HEVC remain eligible to preserve availability;
this policy does not guarantee direct play on every Jellyfin client. See the
[Radarr quality documentation](https://wiki.servarr.com/radarr/settings#quality)
and [Sonarr quality documentation](https://wiki.servarr.com/sonarr/settings#quality).

### Seeder preference

Radarr and Sonarr already rank torrent seeds/peers after quality, custom-format
score and indexer priority (Sonarr also considers episode coverage). Keep the
selected indexers at equal priority 25 so an indexer preference does not override
seed-count ranking. The Prowlarr Standard sync profile retains a one-seeder minimum
to preserve availability for older titles; this is a rejection threshold, not a
preference score. Indexer-reported seed counts may be stale and do not guarantee
speed or completion. RSS only compares the releases it sees, not every existing
release on the indexer.

Blu-ray remains above WEB, with HDTV as fallback. More seeds do not override that
quality ordering. Grouping qualities would make them equal for ranking and should
be an explicit owner decision. No custom seeder-ranking script or periodic broad
search is needed. See the [Radarr ranking FAQ](https://wiki.servarr.com/radarr/faq#how-are-possible-downloads-compared)
and [Sonarr ranking FAQ](https://wiki.servarr.com/sonarr/faq#how-are-possible-downloads-compared).

## Public activation and acceptance

Add a DNS A record for `tv.xdadwal.in`, then rerun explicit TLS activation
so its certificate includes the new name. Only forward TCP 80/443. Before enabling
public routes, verify Jellyfin owner login, Navidrome login and Seerr setup through
the tunnel. Confirm NAVIDROME_HOST before adding its DNS record and activating TLS.
In Jellyfin Dashboard → Networking, set Known Proxies to the actual Docker bridge
gateway used by host Nginx (inspect the Ohara network locally). Trust that single
proxy address, not arbitrary networks, so forwarded client IPs work correctly.
Confirm external server URL in Seerr is `https://tv.xdadwal.in`.

Verify a permitted test request travels Seerr → Radarr/Sonarr → qBittorrent,
completes, imports to the matching library, appears after a Jellyfin scan, and plays
through HTTPS. Check both a movie and a series episode. Check library availability
sync in Seerr. Indexer credentials and real download/playback acceptance remain
operator steps; no automatic external download is performed by repository tests.
Also verify a permitted music import through Lidarr → qBittorrent →
`/data/library/music` → Navidrome scan/playback, including HTTPS access at the
confirmed NAVIDROME_HOST. After the operator configures
subtitle languages/providers, verify Bazarr connections and a permitted subtitle
write beside movie/episode media. Healthy containers do not establish these outcomes.

Back up all application config directories, `.env`,
`local/media-state.json`, and media you cannot replace. Stop database writers or
use supported exports for consistent backups. Media images run directly as RUN_UID/RUN_GID using supported non-root operation,
so their initialization does not recursively change existing ownership. Ohara's
host setup also preserves existing directories. Review write access before startup.

All services currently run in the same Compose stack. The discussed final
NAS/multiple-node topology is not implemented; Lidarr and Bazarr are intended for
a future acquisition node. Storage/node migration needs separate implementation.

References: [Seerr services](https://docs.seerr.dev/using-seerr/settings/services/),
[Jellyfin containers](https://jellyfin.org/docs/general/installation/container/),
[Navidrome containers](https://www.navidrome.org/docs/installation/docker/),
[Radarr](https://docs.linuxserver.io/images/docker-radarr/),
[Sonarr](https://docs.linuxserver.io/images/docker-sonarr/),
[Lidarr](https://docs.linuxserver.io/images/docker-lidarr/),
[Bazarr](https://docs.linuxserver.io/images/docker-bazarr/),
[Prowlarr](https://docs.linuxserver.io/images/docker-prowlarr/),
[qBittorrent](https://docs.linuxserver.io/images/docker-qbittorrent/).

Storage API references: [qBittorrent Web API](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29),
[Radarr manual import controller](https://github.com/Radarr/Radarr/blob/develop/src/Radarr.Api.V3/ManualImport/ManualImportController.cs),
[Seerr settings and scan jobs](https://github.com/seerr-team/seerr/blob/develop/server/routes/settings/index.ts).

For the optional LetterboxdSync plugin (outgoing Letterboxd diary sync, which its
guide keeps disabled for now), use
[scripts/jellyfin-letterboxd and its guide](jellyfin-letterboxd.md). Account linking
is private in the plugin UI; installation does not enable backfills or Seerr
automation. Restart only when playback permits.
