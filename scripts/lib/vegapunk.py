"""Ohara's side of an optional Vegapunk: local checks, Homepage card and LAN DNS name.

Vegapunk is built and run from its own checkout by its own `scripts/setup.sh`.
Nothing here builds, starts, stops or configures it, or touches its account.
"""

import datetime
import json
import urllib.request

import adguard
import homepage_services
import runtime

CONTAINER = 'vegapunk'
# The loopback port the LAN route in configs/nginx/deployed/ohara-lan.conf proxies to.
PORT = 8000
SECURE_COOKIES = 'VEGAPUNK_SECURE_COOKIES=1'


def hostname(c):
    return 'vegapunk.' + c['DOMAIN']


def _inspect():
    """Docker's record of the container, or a plain message when there is none."""
    docker = runtime.docker_prefix()
    try:
        rows = json.loads(
            runtime.run(docker + ['inspect', '--type', 'container', CONTAINER], capture=True)
        )
    except RuntimeError:
        raise RuntimeError(
            'No container named vegapunk; install it from its own checkout (docs/vegapunk.md)'
        ) from None
    return rows[0]


def _get(path):
    """One local request to the app, never through a proxy."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f'http://127.0.0.1:{PORT}{path}', timeout=15) as response:
        return json.loads(response.read())


def published(row):
    """Every host address the container publishes, as (address, host port, container port)."""
    bindings = row['HostConfig'].get('PortBindings') or {}
    return {
        (binding.get('HostIp', ''), binding.get('HostPort', ''), port)
        for port, rows in bindings.items()
        for binding in rows or []
    }


def status(c, root):
    row = _inspect()
    state = row['State']
    if state.get('Status') != 'running' or (state.get('Health') or {}).get('Status') != 'healthy':
        raise RuntimeError(
            'Vegapunk is not running healthy; run sh scripts/setup.sh in its checkout'
        )
    # Upstream publishes on every interface by default. It holds the Docker socket,
    # so on an Ohara host it must only be reachable through the LAN-restricted route.
    if row['HostConfig'].get('NetworkMode') == 'host' or published(row) != {
        ('127.0.0.1', str(PORT), '8000/tcp')
    }:
        raise RuntimeError(
            f'Vegapunk must publish only 127.0.0.1:{PORT}; set VEGAPUNK_PORT=127.0.0.1:{PORT} '
            'in its .env and run its setup again (docs/vegapunk.md)'
        )
    if SECURE_COOKIES not in (row['Config'].get('Env') or []):
        raise RuntimeError(
            'Vegapunk is behind HTTPS here and needs VEGAPUNK_SECURE_COOKIES=1 in its '
            'compose.override.yaml (docs/vegapunk.md)'
        )
    try:
        healthy = _get('/api/health').get('status') == 'ok'
        account = _get('/api/setup/status').get('admin_created') is True
    except (OSError, ValueError, AttributeError):
        healthy = False
    if not healthy:
        raise RuntimeError('Vegapunk container is healthy but the local API is unreachable')
    print(
        f'Vegapunk: container healthy, published on loopback {PORT} only, secure cookies on, '
        'local API reachable. Access through Ohara remains LAN-only.'
    )
    print(
        'Administrator account exists; sign-in needs verification in the browser.'
        if account
        else 'No administrator account yet: the owner creates it in the browser with the setup token.'
    )


def homepage(c, root):
    """Add a plain link card; it needs no key and shares no network with the app."""
    path, before, data = homepage_services.read(c)
    if homepage_services.cards(data, 'Vegapunk'):
        print('Existing Vegapunk Homepage card preserved.')
        return
    homepage_services.group(data, 'Utility').append(
        {
            'Vegapunk': {
                'icon': 'mdi-server',
                'href': 'https://' + hostname(c),
                'description': 'Server and containers (local network)',
            }
        }
    )
    homepage_services.backup(
        root
        / 'local/vegapunk-backups'
        / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-homepage'),
        before,
    )
    # Replace file contents without changing existing ownership/mode.
    path.write_text(homepage_services.dump(data))
    print('Homepage Vegapunk card merged; existing cards/widgets preserved.')


def dns(c, root):
    adguard.ensure_rewrite(
        c,
        root,
        hostname(c),
        'Conflicting or disabled Vegapunk DNS rewrite; preserve and review',
    )
    print('Exact Vegapunk LAN DNS rewrite present; other records preserved.')
