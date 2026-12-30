# Headless OrcaSlicer for Bambuddy

Optional `ohara-orcaslicer` project, using the upstream sidecar matched to
Bambuddy 1.3.2 (OrcaSlicer 2.5.0), pinned in `versions/orcaslicer.env`.
Native Linux x86-64 only. It has no desktop/web UI or account login. Bambuddy's
existing authenticated UI supplies the slicing controls. No new hostname,
Homepage card, AdGuard rewrite, proxy or public port is needed.

## Fresh setup and existing installations

First provision and onboard Bambuddy using [bambuddy.md](bambuddy.md). Discover
its real BAMBUDDY_ROOT, BAMBUDDY_MOUNT, RUN_UID and RUN_GID through the validated
private root .env; do not source it. Verify local storage and available RAM/disk.
This sidecar uses BAMBUDDY_ROOT/orcaslicer on the same verified local filesystem,
separate from SQLite and archives. Existing files and ownership are preserved.
No additional credentials are required. On this host the root is
/ohara/bambuddy/orcaslicer; never copy this identity blindly to a new host.

```sh
scripts/orcaslicer check --static
sudo scripts/orcaslicer prepare
sudo scripts/orcaslicer up
scripts/orcaslicer status
```

Bambuddy must already have created its owned `ohara-bambuddy_default` bridge.
The helper validates that bridge rather than creating a new one. The sidecar
joins it with the DNS name `orcaslicer`; no host ports are published. It runs
with the configured unprivileged UID/GID, all capabilities dropped, no-new-privileges,
a 2 GiB memory limit, two CPUs and a 256-process limit. Its working directory is
`/tmp`, with a private `/run/user/UID` tmpfs directory. This
is required by the upstream OrcaSlicer CLI: without a writable CWD it tries to
create its default `00000.log` at `/` and aborts. Do not remove these settings.
The Node entrypoint is set to an absolute path because the image's normal
relative command assumes `/app`.
Uploads are bounded to 128 MB; temporary files have a 512 MiB tmpfs. Complex
models can exceed these limits; review capacity before deliberately raising
them. State persists in the separate directory; the container root filesystem
is writable for upstream compatibility. No Docker socket, printer devices or
other host state is mounted.

In the existing owner session at https://bambuddy.DOMAIN, open Settings → Slicer:

- Preferred Slicer: OrcaSlicer.
- Use Slicer API: enabled.
- OrcaSlicer sidecar URL: `http://orcaslicer:3000`.

Alternatively, an agent can apply exactly these three fields through native owner
login. Fill the optional BAMBUDDY_USERNAME and BAMBUDDY_PASSWORD entries in the
private root .env with the existing owner login (never in chat), then run:

```sh
scripts/orcaslicer configure
```

The helper validates private-file permissions, uses the local authenticated API,
backs up only the previous three fields in local/bambuddy-backups/*-slicer/slicer.json,
and verifies persisted values. It never creates/resets accounts or forwards
owner credentials to containers/Homepage. Missing login or MFA requirements stop
configuration; complete MFA in the UI instead. Remove these optional entries
when no longer needed. Other lifecycle commands do not require them. For rollback,
use the owner UI to restore the three values from that private backup; preserve
all other settings and accounts.

These settings persist in Bambuddy's existing database. Do not use localhost:
it refers to the Bambuddy container. The existing Homepage Read Status key cannot
change settings; never broaden it or edit the live SQLite database to bypass login.
Review printer/nozzle/filament/process profiles for the actual printer before
slicing. Advanced painting/model editing still needs desktop OrcaSlicer.
Bambu-authored/MakerWorld 3MFs may hit documented Orca CLI compatibility problems.
No Bambu cloud login or Bambu Studio sidecar is enabled.

## Upload, slice, then print

The Print upload action expects an already sliced file; enabling a sidecar does
not make it automatically slice project .3mf uploads. For an unsliced model:

1. Upload the .3mf through Bambuddy File Manager (not the Print upload action).
2. Use the file's Slice action, available in its action/menu controls.
3. Select the actual A1 mini printer, nozzle, filament and process profiles.
4. Run Slice and review the resulting .gcode.3mf and its preview/settings.
5. Use Print on that generated file only when the owner is ready to print.

If Slice opens desktop OrcaSlicer, recheck Use Slicer API. If it reports an error,
record the exact slicing message separately from Print upload rejection; Bambu-
authored projects may encounter Orca CLI compatibility issues. A healthy sidecar
alone does not prove that a particular project can be sliced. Never rename an
unsliced .3mf to .gcode.3mf as a workaround.

### Imported filament profile crashes the slicer

Symptom: every slice that uses a filament profile imported from Bambu Studio
fails, whatever the model, with `Slicer process failed (signal SIGABRT)` and
`ConfigOptionVector::set_at(): Assigning from an empty vector` in the Bambuddy and
`orcaslicer` container logs. Slices without picked profiles still work.

Cause: Bambu Studio exports an empty Notes field as `"filament_notes": ""`, a
plain string. OrcaSlicer (2.4.2 in the 1.3.2 sidecar) holds that option as a list
and aborts when it loads an empty one. Found and fixed on this host on
2026-12-07 for the two imported Numakers profiles; not reported upstream yet.

Fix, owner-approved data change: back up Bambuddy's database, then store the
value as a one-element list (what OrcaSlicer itself exports). Bambuddy's UI cannot
edit this field. Run from the host:

```sh
docker exec -i CONTAINER_ID python3 -I - <<'PY'
import sqlite3, json
db = sqlite3.connect('/app/data/bambuddy.db')
backup = sqlite3.connect('/app/data/bambuddy.db.YYYYMMDD-pre-filament-notes')
db.backup(backup); backup.close()
with db:
    for pid, setting in db.execute('select id, setting from local_presets').fetchall():
        d = json.loads(setting)
        if d.get('filament_notes') == '':
            d['filament_notes'] = ['']
            db.execute('update local_presets set setting=? where id=?', (json.dumps(d), pid))
            print('fixed preset', pid)
PY
```

Bambuddy reads presets from the database for each slice, so no restart is
needed. Owner alternative without a database change: type any text in the
filament's Notes in Bambu Studio, export again, delete and re-import the profile
in Bambuddy, then reselect it in saved slicer pipelines and the printer's
filament slot (a re-import gets a new ID). Rollback: stop Bambuddy, copy the
backup file over `bambuddy.db` (removing its `-wal`/`-shm` files), start it.

### Slicer scratch space full of crash dumps

Symptom: every slice fails, whatever the model or profile, with `Failed exporting
3mf files` (exit code 243, `run found error, return -13`) or `GCode processor post
process export failed. Is the disk full?` (exit code 156). Many `Not precalculated
Placeable areas requested` lines may come before it; they are noise, not the cause.

Cause: each slicer crash leaves a core file (60–110 MB) in the container's
512 MB `/tmp` tmpfs, and they stay until the container restarts. On this host the
crashes from the filament-profile bug above (2026-11-30 to 2026-12-07) left six,
filling `/tmp` to 98%. Slices kept working until 2026-12-30, when a larger model
no longer had room for its output.

Check and fix from the host (substitute the discovered container ID):

```sh
docker ps --filter label=com.docker.compose.project=ohara-orcaslicer \
  --filter label=com.docker.compose.service=orcaslicer --format '{{.ID}}'
docker exec CONTAINER_ID sh -c 'df -h /tmp; ls -la /tmp'
docker exec CONTAINER_ID sh -c 'rm -f /tmp/core.[0-9]*; df -h /tmp'
```

Remove only `core.NUMBER` files: the rest of `/tmp` is the slicer's working space.
Restarting the container also empties `/tmp`. No rollback is needed, because a
core file is only crash debugging output. Applied on 2026-12-30: `/tmp` went from
502 MB to 13 MB used, and the model that had failed sliced in 8 seconds through
the sidecar API. A core-size limit in `compose/orcaslicer.yaml` would stop
this recurring; it is not applied, because it is a behaviour change that needs an
owner decision.

## Verification, upgrades and recovery

```sh
scripts/orcaslicer check
scripts/orcaslicer status
tests/verify.sh
tests/smoke.sh
```

Verify health from inside the actual Bambuddy container (discover its ID):

```sh
docker ps --filter label=com.docker.compose.project=ohara-bambuddy \
  --filter label=com.docker.compose.service=bambuddy --format '{{.ID}}'
# Substitute the discovered ID, not a sample container name.
docker exec CONTAINER_ID python -c 'import urllib.request; print(urllib.request.urlopen("http://orcaslicer:3000/health", timeout=10).read().decode())'
```

In the UI, slice a small owner-selected model for the actual A1 mini profile,
review the result/preview and settings. Actual slicing and printer dispatch are
separate checks: deployment must not start or queue a print. Health alone does
not prove model compatibility or successful slicing. The owner confirmed UI activation on 2026-11-03 and a successful UI slice with
the A1 mini profiles on 2026-12-07.

Before upgrades, review both Bambuddy and sidecar releases, architecture and CLI
compatibility; update the matching digest in a PR, take Bambuddy's supported
backup, and stop the sidecar before copying its state to a private backup.
A same-host copy is not independent backup/restore evidence. Apply with
`sudo scripts/orcaslicer up`; no image build is required. Keep the previous pin
and stopped-state copy for rollback. Stop only this backend with
`sudo scripts/orcaslicer stop`, disable Use Slicer API in the owner UI, and retain
all data. Revert the pin and restart only the backend for an image rollback;
restore state only under explicit recovery scope. Do not stop or recreate
Bambuddy to install/remove this backend.

Sources: [upstream sidecar](https://github.com/maziggy/bambuddy/tree/v.1.3.2/slicer-api),
[slicing guide](https://wiki.bambuddy.cool/features/slicer-api/).

## Verified on the current host

On 2026-11-01 the release-matched image was pulled and the production backend
started independently, with UID/GID 1000:1000, a 2 GiB memory limit and no host
port bindings. Health from the existing Bambuddy container reported OrcaSlicer
2.4.2 and accessible data storage. Existing Bambuddy was not recreated. The owner
confirmed UI activation on 2026-11-03; the owner confirmed an actual model slice from the Bambuddy UI on 2026-12-07, after the [filament profile fix](#imported-filament-profile-crashes-the-slicer). No printer operation was
performed. All 255 repository unit tests, setup/CLI/static checks and the full main-stack
disposable smoke suite passed; these do not establish
fresh Linux provisioning or public reachability of a new endpoint.
