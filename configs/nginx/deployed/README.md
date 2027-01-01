# Stable xdadwal.in Nginx baseline

These non-secret files track `/etc/nginx/conf.d/` on the xdadwal.in server after
the authorized music/subtitles deployment on 2026-10-17. The Jellyfin hostname
cutover to `tv.xdadwal.in` and Navidrome activation have been applied. They contain
public routes and certificate paths, never private keys or application credentials.
Bambuddy was promoted from LAN-only to public native-auth HTTPS on 2026-10-30;
other LAN routes retain their existing restrictions.

- `ohara.conf`: wildcard HTTPS, portfolio apex, Homepage at ohara.xdadwal.in,
  Seerr/Jellyfin/OpenSpeedTest/Navidrome, IPv4/IPv6, localhost redirects and local TLS.
  Jellyfin is at tv.xdadwal.in; Navidrome is at music.xdadwal.in. The dedicated
  music HTTP redirect and HTTPS route suppress URL-bearing access/error logs. The
  Seerr HTTPS route denies normalized `/imageproxy` path-equivalence variants
  while Seerr remains on the owner-selected vulnerable image. Since 2026-11-18
  the owner also restricts the whole Seerr host, HTTP and HTTPS, to the LAN
  sources allowed by `$ohara_lan_allowed`. That variable is defined in
  `ohara-lan.conf`, so `ohara.conf` no longer validates without it: install
  `ohara-lan.conf` first on a rebuild. The reusable `../https.template` keeps a
  public Seerr route for other hosts. Since 2026-11-26 `www.xdadwal.in`
  redirects with 301 straight to `https://xdadwal.in` on HTTP and HTTPS, using
  the existing wildcard certificate (`*.xdadwal.in` covers it; nothing was
  issued). The reusable templates have no `www` redirect: their HTTP-mode
  certificate lists only the configured hostnames. Since 2026-11-26 the
  portfolio block also sets browser caching for static files:
  - `/static/css/` and `/static/fonts/`: one year, `immutable`, because the
    portfolio links those files with a content version (`?v=<content hash>`).
    This rule depends on the app always linking them that way; a file linked
    without a version would stay stale in browsers for up to a year.
  - `/static/img/` and `/favicon.ico`: one week (not versioned).
  - Everything else under `/static/`: one hour.
  - HTML pages, `/api/`, `robots.txt`, `sitemap.xml` and `llms.txt`: no
    `Cache-Control` from Nginx. Each visit must fetch a fresh page, because the
    page is what points browsers at the current CSS version. Errors are not
    cached either.

  The same block compresses CSS, JavaScript, JSON, XML, plain text and SVG
  (`gzip_types` plus `gzip_vary on`); fonts and images are already compressed
  and are left alone. The global `nginx.conf` only compresses HTML and is
  unchanged, so no other site is affected. `../portfolio.template` carries the
  same settings.
- `ohara-immich.conf`: separate public photo HTTPS route, promoted from LAN-only
  onboarding on 2026-10-22 after the operator confirmed owner setup and the API
  reported initialized/onboarded. Uses the existing wildcard certificate and
  loopback 2283, with large uploads, WebSockets and mobile discovery routing.
  The previous LAN-only route is backed up privately under /var/backups/ohara.
- `ohara-bambuddy.conf`: public Bambuddy HTTPS and HTTP redirect, with native
  owner authentication. Use `scripts/bambuddy-proxy --apply --onboarding-only`
  for fresh LAN-only signup, then `--accounts-ready` after owner login. The helper
  migrates the legacy Bambuddy LAN block and validates/reloads both files with
  rollback. Other LAN hosts retain their source guards.
- `ohara-lan.conf`: separately approved on 2026-10-22; since 2026-12-01 it also carries
  the LAN-only `health.xdadwal.in` route for [HealthLog](../../../docs/healthlog.md),
  since 2026-12-09 the LAN-only `vegapunk.xdadwal.in` route for
  [Vegapunk](../../../docs/vegapunk.md), and since 2026-12-13
  `searxng.xdadwal.in` for [SearXNG](../../../docs/searxng.md).
  Eight LAN-only administration
  HTTPS routes with source-address restrictions and loopback backends. Apply with
  `sudo scripts/lan-proxy --apply` after review; see [LAN services](../../../docs/lan-services.md).

The generic `../http.template`, `../https.template`, `../portfolio.template` and
`../proxy-headers.conf` remain the fresh-host rendering sources. Their shared
IPv6 listeners and Jellyfin policy match this deployment. This baseline also
captures host-specific additions; generic setup does not install these files
automatically or assume another host owns this IP/domain or has local CA keys.

Compare against the running host without changing anything:

```sh
cmp configs/nginx/deployed/ohara.conf /etc/nginx/conf.d/ohara.conf
```

To apply this reference configuration, restore/issue the wildcard certificate at
`/etc/letsencrypt/live/ohara-wildcard/{fullchain,privkey}.pem` and restore the local
certificate/key at `/etc/ohara/tls/server.{crt,key}` privately first. Also prepare
the documented loopback services and `/var/lib/ohara/acme`. Review these public
names for the target machine before installing the file.
Back up existing Nginx configuration, test the candidate with `nginx -t`, and
reload only after validation. Do not overwrite unrelated sites or replace a
working certificate. DNS renewal remains a separate operation.

This stable baseline intentionally keeps Jellyfin's currently deployed defaults:
300-second proxy read timeout, default response buffering/body-size limit and
inherited access logging. Disabling token-bearing URL logs or changing streaming
timeouts should be a separate deliberate change to both the live configuration
and the repository, followed by playback verification.

`files.xdadwal.in` appears only in the old HTTP ACME/redirect host list; there is
no HTTPS file service. Localhost redirects to the apex portfolio. Keep these
details when comparing/restoring this baseline, rather than inferring new routes.

The temporary public-IP probe (`ohara-public-ip-test.conf`, a fixed message on
HTTP for 45.120.160.21) was removed on 2026-11-26 after the router's port-80
forward was confirmed. Requests to the bare IP now reach the default servers,
which close the connection. The removed file is backed up privately under
/var/backups/ohara.

## Chesskit route

`ohara-chesskit.conf` is the public static chess site, installed by
`sudo scripts/chesskit proxy` from `../chesskit.template` (approved by the owner
on 2027-01-01). It uses the existing wildcard certificate, redirects HTTP to
HTTPS, allows only GET/HEAD, and proxies to loopback 8090. See
[Chesskit](../../../docs/chesskit.md).

## ntfy route

`ohara-ntfy.conf` records the authenticated notification route activated on
2026-10-31 through scripts/ntfy-proxy. It preserves streaming/WebSockets,
redirects HTTP with 308 and suppresses token-bearing request-URL logs. Backend
2586 remains loopback-only. See docs/ntfy.md for host-specific prerequisites,
credential handling, installation and verification scope.

