# SearXNG

## Overview

SearXNG is a metasearch engine: it sends a query to public search engines and
returns the combined results. Ohara runs it so that other services, first of all
Vegapunk's agent, can search the web through a JSON API. It is part of the main
stack (`compose/stack/searxng.yaml`) and is operated with `scripts/check`,
`scripts/up` and `scripts/status`.

It has no login and its rate limiter is off, so it must never be public. It is
reached the way Radarr or Sonarr are (owner decision, 2026-12-13, replacing a
network of its own):

- containers on the main stack's network, `ohara_default`, call it by name;
- browsers and other machines on the LAN use the LAN-only Nginx route, which
  proxies to its loopback port. Anyone on the LAN can search.

`scripts/check` enforces the loopback port. It does not restrict which services
share the network.

| | |
|---|---|
| Docker network | `ohara_default`, the main stack's |
| Address on that network | `http://searxng:8080` |
| JSON search | `http://searxng:8080/search?q=QUERY&format=json` |
| Browser or LAN machine | `https://searxng.DOMAIN` (loopback 8082); JSON at `/search?q=QUERY&format=json` |
| On the server itself | `http://127.0.0.1:8082` |
| Settings | `configs/searxng/settings.yml`, mounted read-only |

A container that is not on `ohara_default` cannot use the LAN hostname instead: its
request reaches Nginx from a Docker bridge address, outside the LAN allowlist, and
gets 403, as on every LAN-only route.

The settings change three things from the image's defaults: JSON output is allowed
next to HTML, safe search is 1 (moderate), and the limiter is explicitly off
because it would block API requests. The engines are the defaults.

`general.contact_url` is `https://DOMAIN`, set in the Compose file through
`SEARXNG_CONTACT_URL`. Wikipedia, Wikidata and OpenStreetMap ask automated clients
to name their operator, and SearXNG does not load those engines without it. The
address is sent to those sites with each request. The owner approved this for
xdadwal.in on 2026-12-13; on another host, confirm it with that host's owner.

## Inputs

`SEARXNG_SECRET` in the private `.env`: at least 32 characters, supplied by the
owner, used for nothing else. SearXNG reads it as `server.secret_key` and signs
its own URLs with it. Nobody logs in with it, and replacing it loses nothing. The
owner can append one without displaying it:

```sh
printf 'SEARXNG_SECRET=%s\n' "$(openssl rand -hex 32)" >> .env
```

`scripts/up` and `scripts/check` stop when it is missing. The boot-time media unit
does not need it, so a missing secret never keeps media from starting.

## Setup

```sh
scripts/check
scripts/up
scripts/status
```

`scripts/up` starts the container with the rest of the main stack, on its network.
`scripts/setup` has nothing to prepare for it.

### LAN browser access

On the xdadwal.in host, after the container is healthy:

```sh
sudo scripts/lan-proxy --apply   # installs the reviewed LAN-only routes, with backup
scripts/searxng dns              # searxng.DOMAIN -> the server, in the LAN resolver
```

`dns` adds one exact rewrite to the resolver in use (the device at `DNS_IP` when
set) with `ADGUARD_PASSWORD`, and refuses to change a conflicting record. No public
DNS record is needed. The Nginx baseline is specific to this host; see
[LAN services](lan-services.md) before adapting it.

## Connecting another Compose project

Main-stack services need nothing: they are on the network already. A service of
another project on this host joins the main network, as Maintainerr does
(`compose/maintainerr.yaml`). The network must exist first, so start Ohara's main
stack before the other project. In that project:

```yaml
services:
  app:
    networks: [default, ohara]
networks:
  ohara:
    external: true
    name: ohara_default
```

Listing `default` keeps the service on its own project's network. The service then
uses `http://searxng:8080`. Joining that network also lets it call the other
main-stack services by name (`http://radarr:7878` and so on); their own logins and
API keys still apply, SearXNG has none.

A machine elsewhere on the LAN, such as a later cluster node, uses
`https://searxng.DOMAIN`. A Docker network does not reach another machine.

## Existing installations

After changing `configs/searxng/settings.yml`, restart the container: Compose does
not see a change inside a mounted file.

```sh
docker restart ohara-searxng-1
```

SearXNG publishes rolling images tagged `DATE-COMMIT`. To upgrade, change the tag
and digest together in `versions/stack.env`, as described there, and run
`scripts/up`. Search engines change often, so an old image gradually returns fewer
results.

## Verification

```sh
docker run --rm --network ohara_default curlimages/curl -s \
  "http://searxng:8080/search?q=jellyfin&format=json" | head -c 300
docker port ohara-searxng-1     # 8080/tcp -> 127.0.0.1:8082 only
dig +short searxng.xdadwal.in   # from a LAN device: 192.168.1.101
```

Open `https://searxng.xdadwal.in` on a LAN device and search. Then request the
server's public address with that name from mobile data, which must return 403:
`curl -k --resolve searxng.xdadwal.in:443:PUBLIC_IP https://searxng.xdadwal.in/`.

The first command prints JSON with a `results` list. Wikipedia and Wikidata answers
appear under `infoboxes` instead, so a client should read both. A `results` list that is empty or short
is not a fault of the container: public engines rate-limit or block addresses, and
the response names them under `unresponsive_engines`.

The image logs an error at startup for each default engine it cannot load. Ahmia
and Torch need Tor, so their errors are expected.

## Persistence and backup

None. The cache is in memory and the settings are in Git.

## Rollback

Remove the `searxng.DOMAIN` rewrite in the LAN resolver's dashboard and restore
the previous LAN Nginx file ([LAN services](lan-services.md)). Then remove the
container and revert the change:

```sh
docker rm -f ohara-searxng-1
```

A host that ran the first version also has an unused Docker network named
`searxng`. `scripts/up` moves the container off it but does not delete it; once
`docker network inspect searxng` lists no container, `docker network rm searxng`
removes it.

`SEARXNG_SECRET` must also leave `.env`, because an older checkout rejects unknown
keys.

## This host

Deployed on 2026-12-13 at the owner's request: `SEARXNG_SECRET` was appended to
the private `.env` with the command under [Inputs](#inputs), then `scripts/up`,
`sudo scripts/lan-proxy --apply` and `scripts/searxng dns`. The same day the owner
moved it from a network of its own to the main stack's network, so services reach
it as they reach Radarr; `scripts/up` recreated the container there and the unused
`searxng` network was removed. Vegapunk joined the main network the same day and
reaches `http://searxng:8080`; switching its web search on is the owner's step
([Vegapunk](vegapunk.md#web-search)). See [verification](verification.md) for what
was checked and what is pending.

## References

- [SearXNG settings](https://docs.searxng.org/admin/settings/index.html)
- [Search API](https://docs.searxng.org/dev/search_api.html)
