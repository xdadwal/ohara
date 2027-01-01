# Adding a service to Ohara

Use this workflow for future service additions. It records lessons from Immich's
implementation and deployment on 2026-10-22. The operator expects an authorized
service setup to include the server, hostname, Homepage card and local DNS, with
user-account creation handled at the appropriate onboarding stage. A code-only
request still does not authorize live deployment.

## Inspect and reuse settled choices

Read AGENTS.md, stack/operations documentation and the service's current upstream
installation, proxy and backup instructions. Inspect existing containers, ports,
mounted storage, hardware capacity, private-input validity, live Homepage,
Nginx routes/certificates and AdGuard rewrites. Keep secrets out of output.

Reuse verified facts and prior decisions. Detect paths, IDs, LAN address, DNS and
certificate coverage rather than asking the operator to supply them again.
Ask early only for genuinely missing inputs; continue independent preparation
while waiting. Do not keep repeating a request already answered or authorized.

## Deliver all integration points

For an authorized live addition, track these together:

- An independently operable service lifecycle, using a separate Compose project
  where its database, storage or upgrade lifecycle warrants it. Pin official
  release-matched images and retain required dependencies.
- Dedicated persistent storage with validation of the actual mounted filesystem,
  space and ownership. Keep database/originals separate from unrelated services;
  never recursively change existing ownership or remove data.
- Host Nginx HTTPS using a verified existing certificate when it covers the new
  hostname. Keep backend ports on loopback; preserve other routes and ACLs.
  Check upload limits, streaming timeouts, WebSockets, discovery endpoints and
  trusted forwarding headers against upstream requirements.
- A selective merge of the Homepage card into the live services.yaml, with a
  private backup and existing widgets/customizations preserved. Update the seed
  as well. A plain card needs no API key or shared Docker network. Verify the
  card through the authenticated Homepage response after reload/restart.
- An exact AdGuard rewrite to the verified LAN address when local access is
  requested or part of the service integration. Use its authenticated API,
  preserve existing rewrites, update initial seeds if appropriate, and test UDP
  and TCP DNS. Public DNS and AdGuard local DNS are separate responsibilities.
  Use `adguard.api_base(c)` for the API address, never a literal: on the
  xdadwal.in host it is the owner's external AdGuard ([network.md](network.md)).
- Updated deployment baselines, operations/replication notes and an accurate
  account of what is live versus pending. Commit/push the feature work and
  update the existing PR for continuing work on that feature.

Do not stop after creating Compose files when startup and integration were
requested. Conversely, a healthy test instance is not the production instance.

## Step-by-step checklist

The files and commands one service needs, in order. Chesskit
([chesskit.md](chesskit.md)) is a small complete example with no state or
login, and Maintainerr ([maintainerr.md](maintainerr.md)) is one with storage
and API connections. Replace `NAME` with the service's name.

**Before writing code**

1. Get the owner's decisions: public or LAN-only, the hostname, and approval
   for the functional change. Record each decision with its date.
2. Read upstream's install, proxy and backup instructions, and its image or
   release tags. Note every outbound call (telemetry, analytics, APIs) and
   every setting that switches one on.
3. Pick a free loopback port: check `ss -ltn` on the host and
   `grep -rn 127.0.0.1: compose/`.

**Repository**

4. Pins go in `versions/NAME.env`: an official image tag pinned by digest
   (`tag@sha256:…`). If upstream publishes no image, pin a full commit SHA and
   digest-pinned base images, and build locally (see Chesskit).
5. The project goes in `compose/NAME.yaml`, named `ohara-NAME`:
   - the port is `127.0.0.1:PORT`;
   - it has `cap_drop: [ALL]`, `no-new-privileges`, log rotation and a
     healthcheck;
   - it is read-only where the application allows it;
   - it never gets the whole `.env`, and values come only through
     `runtime.project_compose`.
6. Put the logic in `scripts/lib/NAME.py`:
   - `images`/`pins` validates the pin file;
   - `compose` calls `runtime.project_compose`;
   - `check` loads the resolved model and refuses extra ports, mounts,
     privileges or networks;
   - add `status`, `homepage` (through `homepage_services`, with a backup in
     `local/NAME-backups/`) and `dns` (`adguard.ensure_rewrite`).
7. Write `scripts/NAME`: a thin argparse entry point ending in `cli.run`.
   Make it executable.
8. Set up the route:
   - for a public site, render `configs/nginx/NAME.template` and install it
     with `nginx_site.install` (root only, refuses a duplicate `server_name`,
     rolls back on failure);
   - for a LAN-only site, add a server block to
     `configs/nginx/deployed/ohara-lan.conf`, which
     `sudo scripts/lan-proxy --apply` installs as a whole;
   - either way, track the installed file under `configs/nginx/deployed/`.
9. Add the card to the Homepage seed, `configs/homepage/services.yaml`, in the
   group the owner chose.
10. Optional: add a health check to `scripts/lib/alerts.py` (the running
    optional services and the container projects), and a row to
    [alerts](alerts.md).
11. Write `tests/test_NAME.py`. Cover the pins rejecting moving references,
    Compose seeing no private keys, `check` passing, the route rendering, the
    deployed copy matching the rendered route, and the Homepage merge being
    idempotent.

**Documentation** (part of the change)

12. Write `docs/NAME.md` in the section order in [the guide index](README.md).
13. Link it from:
    - `docs/README.md`
    - `README.md` (service table)
    - `docs/stack.md`
    - `docs/operations.md`
    - `docs/replication.md`
    - `docs/deployment-layout.md`
    - `compose/README.md`
    - `scripts/README.md` (command and module tables)
    - `configs/README.md`
    - `configs/nginx/deployed/README.md`
    - `docs/homepage-widgets.md` (groups)
14. Add a service block to `AGENTS.md` with the owner's decisions and the
    rules that protect them.

**Check, then deploy (only when the owner authorized it)**

15. Run `tests/verify.sh`. Unit-test errors about host state under
    `DATA_ROOT` (the example file points at this host's real `/ohara`) also
    occur on master, so compare against it before calling a failure new.
16. Commit on a feature branch, push, and open a PR.
17. Start the service: `scripts/NAME up` (or build, then up), then
    `scripts/NAME status`.
18. Add the card and the DNS rewrite: `scripts/NAME homepage`, then
    `scripts/NAME dns`. Check the name over UDP and TCP against the resolver.
19. Install the route with `sudo scripts/NAME proxy`. The owner runs this in a
    real terminal when `sudo -n true` fails; the Claude prompt's `!` has no
    terminal for the password. Never take or pipe a sudo password.
20. Verify the route:
    - `cmp` the installed file with its `deployed/` copy;
    - HTTPS answers, and HTTP redirects to it;
    - LAN-only routes refuse other sources;
    - the other sites still answer.

    Public DNS is separate: on this host the GoDaddy wildcard already covers
    new names.
21. Append a dated entry to [verification](verification.md): what was checked,
    what was not, and the rollback. Push it to the PR.
22. The owner checks the service in a browser from outside the LAN. The owner
    decides on the merge.

## Credentials and administrator access

Use the single private `.env` and supported application APIs. Never generate,
invent or reuse service passwords by inference, source dotenv contents, pass the
whole file to containers, or reveal values in diagnostics. Validate only the
inputs needed by the target service; optional service credentials should not
block unrelated lifecycle commands.

When the operator explicitly accepts a value outside a repository preference,
check the actual application's constraints. Support a narrowly scoped, explicit
exception where technically valid; retain the normal default and reject empty
or unsupported values. Preserve the supplied value and existing account state.
Do not ask for approval again for the exception already authorized.

Before implementation, check which setup actions the service allows through API
keys versus an authenticated owner session. Tell the owner early about any manual
UI step or existing-login requirement, with exact settings and values. Prefer a
small documented owner UI step over collecting another account password when it
completes setup. Never broaden an existing read-only integration key by inference;
some APIs reject keys for administrative settings regardless of scope. For example,
Bambuddy's general settings require owner-session authentication: its Homepage
Read Status key cannot enable a slicer sidecar. Offer native owner login through
private inputs only when the owner wants the agent to apply those settings.

Test `sudo -n` before assuming privileged access. `sudo -v` in the operator's
terminal may not authenticate the agent's separate terminal/session; do not send
someone through repeated refreshes that cannot work. Prepare and test the exact
privileged command, then let the operator run it in their authenticated terminal
if needed. Use the environment's secure interactive authentication where
available. Never request a sudo password in chat or persist one in repository
files, memory notes, scripts, command history or logs. Do not bypass sudo through
Docker or change sudoers to avoid authentication.

## Complete setup before owner signup where possible

Do not block independent host, storage, proxy, Homepage and DNS work merely
because a first owner has not been created. If public onboarding would expose an
unclaimed administrator account, prepare a temporary LAN-only HTTPS mode using
the verified LAN and loopback source addresses. Enforce restrictions on HTTP and
HTTPS before redirects, and reject forged forwarding headers. Keep other sources
denied while the operator creates the owner through the intended hostname.

For Immich this is `scripts/immich-proxy --apply --onboarding-only`. Once owner
login is verified, `--apply --accounts-ready` enables public access. Never attest
to account readiness solely because containers are healthy or the initialized
flag is true. Do not invent owner details or create a test account in production.

## Verify and report each layer

Run the required repository checks and focused disposable runtime checks for the
changed behavior. Verify the real containers/API separately, then trusted HTTPS,
HTTP redirects, source restrictions, authenticated Homepage card and UDP/TCP DNS.
Verify existing routes still work. Track deliberate live Nginx changes exactly
under configs/nginx/deployed/.

Report local readiness, LAN access, public access, owner login, actual
upload/playback, backups and restore testing separately. LAN HTTPS is not proof
of Internet reachability. A ready onboarding page is not a completed account;
a successful database dump is not an independent backup or a proven restore.
Keep archive-readiness claims pending real backup/restore evidence.

End with what works, its URL, and only the specific remaining action. Avoid
calling the whole task complete while requested integration is still pending.

For the approved Bambuddy service, its optional read-only printer widget is
configured with `scripts/bambuddy widget` after owner key provisioning; follow
[the scoped-key instructions](bambuddy.md#bambuddy-printer-status). Normal
Bambuddy startup and its Homepage link do not require this optional key.
