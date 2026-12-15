# Abyss for Jellyfin

The operator selected [Abyss](https://github.com/AumGupta/abyss-jellyfin) for the
official Jellyfin container. Ohara vendors upstream commit
`2f809171ed7f3a34b5e78297608b5f2b63dd3f0f` (the `main` branch on 2026-12-02, 20
commits after release v1.2.3, with Jellyfin 12 layout fixes and a Spotlight
backdrop; upstream has no newer release) under `configs/jellyfin/abyss/` with
its MIT license and SHA-256 asset manifest.

To update: download `abyss.css`, `LICENSE`, `styles/abyss-je.css` and
`scripts/spotlight/spotlight.{html,css}` and `spotlight-loader.js` at the chosen
commit into `configs/jellyfin/abyss/`, review the diff (especially new script
and any new network origins), record the commit and new hashes in
`upstream.json`, then run `scripts/jellyfin-theme install` on the host. Install
recreates the Jellyfin container, so check first that nothing is playing.

The implementation follows upstream's manual CSS, Dark-theme and Spotlight
instructions, adapted to persistent Compose mounts. It does not run the upstream
interactive/root installer or modify the image.

## Install

Keep a valid Jellyfin administrator API key in the private `.env` as
`HOMEPAGE_VAR_JELLYFIN_API_KEY` (the existing Homepage widget key). The key is read
only by the local API client and is never placed in theme assets or Docker command
arguments. Setup does not reset passwords or create accounts/API keys.

```sh
scripts/jellyfin-theme prepare  # optional: files only, no branding change
scripts/jellyfin-theme install
scripts/jellyfin-theme check
```

Install validates API access, generates the overlay from the exact digest-pinned
image in versions/stack.env, recreates only Jellyfin, and applies branding/preferences
through supported APIs. It briefly interrupts Jellyfin playback during recreation.
Open https://tv.xdadwal.in and hard-refresh the browser after installation.

The full integration includes:

- Abyss CSS served from the existing Jellyfin origin at `/web/ui/abyss.css`.
- The pinned Enhanced compatibility stylesheet follows the core import; see
  [Enhanced QoL setup](jellyfin-enhanced.md) for the installed plugin integration.
- Spotlight files served from `/web/ui/`, loaded through exactly one marked
  script in the web entry page. A second marked script is added only when
  [`JELLYFIN_STILL_WATCHING`](#still-watching-prompt-default) is set.
- Dark client/dashboard base themes for existing users, preserving every other
  preference, including the home-section order and playback settings.
- Existing Custom CSS, logo styling, login disclaimer and splash setting kept.
  A marked CSS import is prepended so existing overrides still apply.
- The Jellyfin 12 login header logo is centered independently of its flex spacers
  and icon margin. This managed CSS adjustment is scoped to the login page.
  The host's legacy multiline Google Fonts import was also repaired in Branding
  so subsequent CSS rules can be parsed.
- Private pre-change branding and display-preference snapshots under
  `local/jellyfin-theme-backups/`. Libraries/accounts/media files are preserved.

The upstream font declarations use Google Fonts and a versioned jsDelivr icon
font. Spotlight also checks GitHub for release notices. Core theme CSS/JS/HTML
are served locally from the reviewed vendored files, with no runtime download
of a mutable `main` script. Authentication tokens are not embedded in assets.

## Still Watching Prompt default

Jellyfin Web can ask "Are you still watching?" after a number of episodes
played back to back without anyone touching the player. Each person chooses the
preset under user menu > Settings > Playback > **Still Watching Prompt**. The
web client keeps that choice in the browser only (local storage key
`USERID-stillWatchingPrompt`), per signed-in user, and treats a missing choice
as Disabled. Jellyfin has no server setting for the default, so the overlay
supplies one.

| `JELLYFIN_STILL_WATCHING` | Asks after |
|---|---|
| `short` | 2 episodes or 60 minutes |
| `default` | 3 episodes or 90 minutes |
| `long` | 5 episodes or 150 minutes |
| `veryLong` | 8 episodes or 240 minutes |

The values are the web client's own presets in Jellyfin 12.4; check them again
after a Jellyfin upgrade (the `stillWatching` constants in its web bundle).

With the key set in `.env`, the overlay also serves
`configs/jellyfin/web-defaults.js` as `/web/ui/ohara-defaults.js` and loads it
from the entry page with the preset on its script tag. The script writes the
preset for a signed-in user who has no saved choice in that browser. It never
replaces a saved choice, including Disabled, so anyone can still change or turn
off the prompt in their own settings. It reads no token and calls no server.

Apply or change it (the overlay must already be installed):

```sh
# Check that nothing is playing: recreating Jellyfin ends every stream.
printf 'JELLYFIN_STILL_WATCHING=long\n' >> .env   # or edit the existing line
scripts/jellyfin-theme refresh
scripts/jellyfin-theme check
scripts/status
```

`refresh` rebuilds the overlay files from the pinned image and recreates only
Jellyfin. Unlike `install` it needs no API key and touches no branding or user
preference. Until it has run, `scripts/check`, `up` and `status` stop with
"JELLYFIN_STILL_WATCHING changed: run scripts/jellyfin-theme refresh", so a
restart cannot serve a page that disagrees with `.env`.

Verify:

```sh
curl -fsS http://127.0.0.1:8096/web/index.html | grep -o '<script[^>]*data-ohara-still-watching[^>]*>'
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8096/web/ui/ohara-defaults.js
```

Then in a browser: reload Jellyfin, open Settings > Playback and read the Still
Watching Prompt value. Someone who had already saved a choice keeps it.

Roll back: remove the line from `.env` and run `scripts/jellyfin-theme refresh`.
Choices already written in browsers stay until each person changes them.

Limits: it reaches only clients that load the server's web interface (browsers
and the apps that wrap it). Native apps such as Findroid have their own
settings. A browser that has cached the entry page picks it up on its next
reload.

## Persistence and upgrades

Generated files live under `DATA_ROOT/jellyfin-theme/`: the patched `index.html`,
reviewed `ui/` assets and `manifest.json` (enabled state, base-image pin, the
Still Watching preset when set, and hashes).
Normal check/up/status commands retain `compose/overrides/jellyfin-theme.yaml` when enabled.
The two web mounts are read-only; image, user, port bindings and existing config,
cache and media mounts retain their configuration. Preparing files alone does not
enable the overlay on a fresh host.

An image change causes lifecycle commands to fail clearly instead of serving an
old entry page over a new web bundle. Run `scripts/jellyfin-theme install` to
rebuild against the new pin. Reinstallation updates only files matching recorded
managed hashes; manual edits are rejected for review. Put custom styling in the
Custom CSS field rather than changing vendor files. Back up generated theme state
and private snapshots with application state.

## Remove / recover

```sh
scripts/jellyfin-theme remove
```

This removes only the marked CSS block, disables the overlay and recreates only
Jellyfin. It retains theme files/backups and users' Dark preferences. Users may
select a different base theme after removal; original preference JSON is in the
private backups if needed. No libraries or media are removed.

Branding/display update failures attempt to restore changes already applied.
A failed first activation disables the overlay and recreates the prior service
configuration. Inspect private backups for a failed API rollback; do not reset
accounts or delete persistent Jellyfin state to recover styling.

## Verification scope

Unit checks cover CSS preservation/idempotence, single script injection, private
backups, unrelated preference preservation and rejection of stale/tampered
overlays, plus the optional Still Watching script tag, its setting's validation
and the refresh command. The script itself has no automated test in this
repository; it was run once against a simulated browser store (see
`docs/verification.md`). The disposable Docker smoke test applies the theme with fixture
accounts, checks served assets and retained libraries, and recreates Jellyfin
again to verify persistence. Neither this nor HTTP checks establish visual
appearance or playback on every native/mobile/TV client; upstream primarily
targets the web client. The separate Jellyfin 12 admin app may not load custom CSS.
