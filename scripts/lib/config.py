"""Strict, non-executable configuration shared by Ohara's commands."""

import os
from pathlib import Path
import re

BAMBUDDY_KEYS = {'BAMBUDDY_ROOT', 'BAMBUDDY_MOUNT'}
# Retired Kutt settings: accepted but ignored so existing .env files keep loading.
KUTT_KEYS = {
    'KUTT_HOST',
    'KUTT_ROOT',
    'KUTT_MOUNT',
    'KUTT_LAN_NETWORK',
    'KUTT_TLS_CERT',
    'KUTT_TLS_KEY',
    'KUTT_ALLOW_SHORT_DB_PASSWORD',
}
NTFY_KEYS = {'NTFY_HOST', 'NTFY_ROOT', 'NTFY_MOUNT', 'NTFY_IOS_RELAY', 'NTFY_ALLOW_SHORT_PASSWORD'}
DNS_KEYS = {'ADGUARD_BIND_IP', 'ADGUARD_NETWORK', 'DNS_IP', 'SEERR_LAN_ONLY'}
# Extra hostnames HealthLog's server-wide AI key may call; see docs/healthlog.md.
HEALTHLOG_KEYS = {'HEALTHLOG_AI_HOSTS'}
IMMICH_KEYS = {
    'IMMICH_LIBRARY_ROOT',
    'IMMICH_DATABASE_ROOT',
    'IMMICH_LIBRARY_MOUNT',
    'IMMICH_DATABASE_MOUNT',
}

KEYS = (
    DNS_KEYS
    | IMMICH_KEYS
    | HEALTHLOG_KEYS
    | BAMBUDDY_KEYS
    | NTFY_KEYS
    | KUTT_KEYS
    | {
        'DOMAIN',
        'LAN_IP',
        'TZ',
        'DATA_ROOT',
        'FILES_ROOT',
        'RUN_UID',
        'RUN_GID',
        'ACME_EMAIL',
        'REQUESTS_HOST',
        'FILES_HOST',
        'SPEED_HOST',
        'MEDIA_ROOT',
        'MEDIA_POOL_MOUNT',
        'JELLYFIN_HOST',
        'JELLYFIN_RENDER_DEVICE',
        'JELLYFIN_STILL_WATCHING',
        'HOMEPAGE_HOST',
        'PORTFOLIO_PORT',
        'NAVIDROME_HOST',
    }
)
HOST = re.compile(r'(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z')
PATH = re.compile(r'/[a-zA-Z0-9_./-]+\Z')
# The GPU render node Jellyfin may use for hardware transcoding; see docs/media.md.
RENDER_DEVICE = re.compile(r'/dev/dri/renderD\d{3}\Z')
# Presets of Jellyfin Web's Still Watching Prompt; see docs/jellyfin-theme.md.
STILL_WATCHING = ('short', 'default', 'long', 'veryLong')
IMAGES = {
    'SEERR_IMAGE',
    'SPEED_IMAGE',
    'HOMEPAGE_IMAGE',
    'JELLYFIN_IMAGE',
    'RADARR_IMAGE',
    'SONARR_IMAGE',
    'PROWLARR_IMAGE',
    'QBITTORRENT_IMAGE',
    'LIDARR_IMAGE',
    'BAZARR_IMAGE',
    'NAVIDROME_IMAGE',
    'SEARXNG_IMAGE',
}

# Settings that each name one hostname the main Nginx routes serve.
HOST_KEYS = (
    'DOMAIN',
    'REQUESTS_HOST',
    'SPEED_HOST',
    'JELLYFIN_HOST',
    'HOMEPAGE_HOST',
    'NAVIDROME_HOST',
)


def hostnames(c):
    """The distinct hostnames of the main routes for a loaded configuration."""
    return {c[key] for key in HOST_KEYS}


def parse(path, keys, optional=frozenset(), ignored=frozenset()):
    values = {}
    seen = set()
    for number, raw in enumerate(Path(path).read_text().splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith('#'):
            continue
        key, sep, value = raw.partition('=')
        if not sep or key not in keys | ignored or key in seen:
            raise ValueError(f'{Path(path).name}:{number}: unknown, duplicate, or malformed key')
        seen.add(key)
        if key in ignored:
            continue  # Credentials have separate literal-value validation; never return them.
        if not value or any(c.isspace() or ord(c) < 32 for c in value):
            raise ValueError(f'{key}: use a nonempty literal value without whitespace')
        values[key] = value
    if keys - set(values) - optional:
        raise ValueError('Missing keys: ' + ', '.join(sorted(keys - set(values) - optional)))
    return values


def load(path):
    import credentials

    values = parse(
        path,
        KEYS,
        DNS_KEYS
        | IMMICH_KEYS
        | HEALTHLOG_KEYS
        | BAMBUDDY_KEYS
        | NTFY_KEYS
        | KUTT_KEYS
        | {
            'MEDIA_ROOT',
            'MEDIA_POOL_MOUNT',
            'JELLYFIN_HOST',
            'JELLYFIN_RENDER_DEVICE',
            'JELLYFIN_STILL_WATCHING',
            'LAN_IP',
            'FILES_ROOT',
            'FILES_HOST',
            'HOMEPAGE_HOST',
            'PORTFOLIO_PORT',
            'NAVIDROME_HOST',
        },
        credentials.ALL_KEYS,
    )
    if values.get('SEERR_LAN_ONLY', 'true') != 'true':
        raise ValueError('SEERR_LAN_ONLY may only be true; remove the line when Seerr is public')
    if values.get('DNS_IP'):
        import ipaddress

        try:
            external = ipaddress.IPv4Address(values['DNS_IP'])
        except ValueError:
            raise ValueError('DNS_IP must be one literal LAN IPv4 address') from None
        if (
            not external.is_private
            or external.is_loopback
            or values['DNS_IP'] == values.get('ADGUARD_BIND_IP')
        ):
            raise ValueError('DNS_IP must be the private LAN address of another device')
    if 'JELLYFIN_RENDER_DEVICE' in values and not RENDER_DEVICE.fullmatch(
        values['JELLYFIN_RENDER_DEVICE']
    ):
        raise ValueError('JELLYFIN_RENDER_DEVICE must be a render node such as /dev/dri/renderD128')
    if values.get('JELLYFIN_STILL_WATCHING', 'long') not in STILL_WATCHING:
        raise ValueError('JELLYFIN_STILL_WATCHING must be one of: ' + ', '.join(STILL_WATCHING))
    if values.get('NTFY_ALLOW_SHORT_PASSWORD', 'false') not in {'true', 'false'}:
        raise ValueError('NTFY_ALLOW_SHORT_PASSWORD must be true or false')
    ai_hosts = values['HEALTHLOG_AI_HOSTS'].split(',') if 'HEALTHLOG_AI_HOSTS' in values else []
    if len(set(ai_hosts)) != len(ai_hosts) or not all(HOST.fullmatch(name) for name in ai_hosts):
        raise ValueError('HEALTHLOG_AI_HOSTS: list distinct DNS hostnames separated by commas')
    values.pop('FILES_ROOT', None)
    values.pop('FILES_HOST', None)
    values.pop('LAN_IP', None)  # Retired DNS-only input; never used.
    values.setdefault('MEDIA_ROOT', values['DATA_ROOT'] + '/media')
    values.setdefault('JELLYFIN_HOST', 'tv.' + values['DOMAIN'])
    values.setdefault('NAVIDROME_HOST', 'music.' + values['DOMAIN'])
    values.setdefault('HOMEPAGE_HOST', values['DOMAIN'])
    values.setdefault('PORTFOLIO_PORT', '0')
    if not values['PORTFOLIO_PORT'].isdigit() or not 0 <= int(values['PORTFOLIO_PORT']) <= 65535:
        raise ValueError('PORTFOLIO_PORT must be 0 (disabled) or a valid TCP port')
    if int(values['PORTFOLIO_PORT']) and (
        int(values['PORTFOLIO_PORT']) < 1024 or values['HOMEPAGE_HOST'] == values['DOMAIN']
    ):
        raise ValueError('Portfolio requires a nonprivileged port and a separate HOMEPAGE_HOST')
    if int(values['PORTFOLIO_PORT']) in {
        2283,
        2586,
        3010,
        3020,
        8008,
        3000,
        3002,
        3003,
        3923,
        4533,
        5055,
        6246,
        6767,
        7878,
        8081,
        8082,
        8096,
        8686,
        8888,
        8989,
        9696,
    }:
        raise ValueError(
            'PORTFOLIO_PORT must not expose an existing application or private admin port'
        )
    if not HOST.fullmatch(values['HOMEPAGE_HOST']) or (
        values['HOMEPAGE_HOST'] != values['DOMAIN']
        and not values['HOMEPAGE_HOST'].endswith('.' + values['DOMAIN'])
    ):
        raise ValueError('HOMEPAGE_HOST must be DOMAIN or a subdomain')
    if values['HOMEPAGE_HOST'] in [
        values[k] for k in ('REQUESTS_HOST', 'SPEED_HOST', 'JELLYFIN_HOST', 'NAVIDROME_HOST')
    ]:
        raise ValueError('HOMEPAGE_HOST must not overlap another service')
    for key in ['DOMAIN', 'REQUESTS_HOST', 'SPEED_HOST', 'JELLYFIN_HOST', 'NAVIDROME_HOST']:
        if not HOST.fullmatch(values[key]):
            raise ValueError(f'{key}: invalid DNS hostname')
    names = [
        values[k]
        for k in ['DOMAIN', 'REQUESTS_HOST', 'SPEED_HOST', 'JELLYFIN_HOST', 'NAVIDROME_HOST']
    ]
    if len(set(names)) != 5 or any(not n.endswith('.' + values['DOMAIN']) for n in names[1:]):
        raise ValueError('Service hostnames must be distinct subdomains of DOMAIN')
    for key in ['DATA_ROOT', 'MEDIA_ROOT'] + (
        ['MEDIA_POOL_MOUNT'] if 'MEDIA_POOL_MOUNT' in values else []
    ):
        value = values[key]
        if not PATH.fullmatch(value) or value == '/' or '..' in value.split('/') or '//' in value:
            raise ValueError(f'{key}: require a safe absolute path without spaces or traversal')
        if Path(value).is_symlink():
            raise ValueError(f'{key}: symlink roots are not supported')
    if 'MEDIA_POOL_MOUNT' in values and values['MEDIA_POOL_MOUNT'] != values['MEDIA_ROOT']:
        raise ValueError('MEDIA_POOL_MOUNT must equal MEDIA_ROOT')
    for key in ['RUN_UID', 'RUN_GID']:
        if not values[key].isdigit() or not 1 <= int(values[key]) <= 2147483647:
            raise ValueError(f'{key}: require a non-root numeric ID')
    if not re.fullmatch(r'[a-zA-Z0-9_+-]+(?:/[a-zA-Z0-9_+-]+)*', values['TZ']):
        raise ValueError('TZ: invalid timezone')
    if not (Path('/usr/share/zoneinfo') / values['TZ']).is_file():
        raise ValueError('TZ: timezone is unavailable on this host')
    if not re.fullmatch(r'[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}', values['ACME_EMAIL']):
        raise ValueError('ACME_EMAIL: invalid email address')
    return values


def images(path):
    values = parse(path, IMAGES)
    for key, value in values.items():
        if not re.fullmatch(r'[a-z0-9./:_-]+@sha256:[a-f0-9]{64}', value):
            raise ValueError(f'{key}: require an immutable image digest')
    return values


def pinned_images(path, keys, reference, message):
    """Parse one project's pin manifest; every value must be REFERENCE@sha256:<digest>.

    REFERENCE is a regular expression for the repository and tag the project
    accepts. A mismatch raises ValueError(message).
    """
    values = parse(path, keys)
    if any(not re.fullmatch(reference + '@sha256:[a-f0-9]{64}', v) for v in values.values()):
        raise ValueError(message)
    return values


def create_file(path, content, mode=0o600):
    """Never overwrite operator edits or follow an existing symlink."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    except FileExistsError:
        return False
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(content)
    return True


def directory_writable(path, uid, gid):
    """Check mode permissions for the container's single UID/GID, not host root."""
    state = Path(path).stat()
    shift = 6 if state.st_uid == uid else 3 if state.st_gid == gid else 0
    return ((state.st_mode >> shift) & 7) == 7
