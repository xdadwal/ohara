"""Optional LAN-only HealthLog lifecycle; never creates accounts or generates keys."""

import datetime
import json
import os
from pathlib import Path
import re
import shutil
import urllib.request

import adguard
import config
import credentials
import homepage_services
import host
import runtime

IMAGE_KEYS = {'HEALTHLOG_IMAGE', 'HEALTHLOG_POSTGRES_IMAGE'}
PORT = 3020
# Fixed by the pinned images: the app runs as nextjs (1001:1001) and the Alpine
# PostgreSQL entrypoint drops to postgres (70:70). Recheck both when a pin changes.
APP_OWNER = (1001, 1001)
DATABASE_OWNER = (70, 70)
MINIMUM_FREE_GIB = 5
ENVIRONMENT = {
    'NODE_ENV': 'production',
    'TRUST_PROXY_HOPS': '1',
    # Owner decision: the server makes no request of its own.
    'UPDATE_CHECK_DISABLED': '1',
    'PASSWORD_BREACH_CHECK_DISABLED': '1',
    'IP_GEO_LOOKUP_DISABLED': '1',
}
DATABASE_COMMAND = [
    'postgres',
    '-c',
    'shared_preload_libraries=pg_stat_statements',
    '-c',
    'pg_stat_statements.track=top',
]


def hostname(c):
    return 'health.' + c['DOMAIN']


def ntfy_hostname(c):
    """The server's own ntfy, the one private notification target HealthLog may reach."""
    return c.get('NTFY_HOST', 'ntfy.' + c['DOMAIN'])


def ai_hosts(c):
    """Hostnames the server-wide AI key may call besides the application's built-in
    list. Empty unless the owner sets HEALTHLOG_AI_HOSTS."""
    return c.get('HEALTHLOG_AI_HOSTS', '')


def storage(c):
    """DATA_ROOT/healthlog, which must be a real path outside the media pool."""
    path = Path(c['DATA_ROOT']) / 'healthlog'
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('HealthLog storage must not use symlinks')
    media = Path(c['MEDIA_ROOT'])
    if path == media or media in path.parents:
        raise ValueError('HealthLog storage must stay outside the media pool')
    return path


def images(root):
    return config.pinned_images(
        root / 'versions/healthlog.env',
        IMAGE_KEYS,
        r'(?:ghcr\.io/mbombeck/healthlog:v[0-9.]+|postgres:[0-9.]+-alpine)',
        'HealthLog requires its official release image and the matching PostgreSQL image',
    )


def secrets(root):
    """The three owner-supplied values, read from the private .env and validated."""
    values = credentials.read_env(root, credentials.HEALTHLOG_KEYS)
    if not re.fullmatch(r'[A-Za-z0-9]{16,128}', values['HEALTHLOG_DB_PASSWORD']):
        # It is embedded in the database URL, so it must need no escaping.
        raise ValueError(
            'HEALTHLOG_DB_PASSWORD: supply 16 to 128 ASCII letters/digits privately in .env'
        )
    for key in ('HEALTHLOG_ENCRYPTION_KEY', 'HEALTHLOG_API_TOKEN_HMAC_KEY'):
        if not re.fullmatch(r'[0-9a-fA-F]{64}', values[key]):
            raise ValueError(f'{key}: supply 32 random bytes as 64 hexadecimal characters')
    if len(set(values.values())) != len(values):
        raise ValueError('HealthLog needs three different values; do not reuse one')
    return values


def compose(c, root, args, *, static=False, capture=False, timeout=60):
    """Run Compose for the project. STATIC leaves the secrets empty: use it for
    commands that only inspect or stop containers."""
    values = {
        'DATA_ROOT': c['DATA_ROOT'],
        'HEALTHLOG_HOST': hostname(c),
        'HEALTHLOG_NTFY_HOST': ntfy_hostname(c),
        'HEALTHLOG_AI_HOSTS': ai_hosts(c),
    }
    values.update(images(root))
    values.update(dict.fromkeys(credentials.HEALTHLOG_KEYS, '') if static else secrets(root))
    return runtime.project_compose(
        root, 'compose/healthlog.yaml', values, args, capture=capture, timeout=timeout
    )


def _ports(service):
    return {
        (p.get('host_ip'), int(p['published']), int(p['target'])) for p in service.get('ports', [])
    }


def _mounts(service):
    return {
        (v.get('type'), v.get('source'), v.get('target'), v.get('read_only', False))
        for v in service.get('volumes', [])
    }


def validate_model(model, c, root, values):
    """Refuse a resolved project that differs from the reviewed private shape."""
    base, pins, origin = storage(c), images(root), 'https://' + hostname(c)
    if model.get('name') != 'ohara-healthlog' or set(model['services']) != {'app', 'db'}:
        raise ValueError('Unexpected HealthLog project inventory')
    app, db = model['services']['app'], model['services']['db']
    password = values['HEALTHLOG_DB_PASSWORD']
    expected = ENVIRONMENT | {
        'DATABASE_URL': 'postgresql://healthlog:'
        + password
        + '@db:5432/healthlog?schema=public&connection_limit=20&pool_timeout=20',
        'ENCRYPTION_KEY': values['HEALTHLOG_ENCRYPTION_KEY'],
        'API_TOKEN_HMAC_KEY': values['HEALTHLOG_API_TOKEN_HMAC_KEY'],
        'NEXT_PUBLIC_APP_URL': origin,
        'APP_URL': origin,
        'NOTIFICATION_PRIVATE_ORIGINS': 'https://' + ntfy_hostname(c),
        'ADMIN_AI_BASE_URL_ALLOWLIST': ai_hosts(c),
    }
    networks = model.get('networks', {})
    if (
        _ports(app) != {('127.0.0.1', PORT, 3000)}
        or _ports(db)
        or _mounts(app) != {('bind', str(base / 'backups'), '/var/lib/healthlog/backups', False)}
        or _mounts(db) != {('bind', str(base / 'postgres'), '/var/lib/postgresql', False)}
        or app['image'] != pins['HEALTHLOG_IMAGE']
        or db['image'] != pins['HEALTHLOG_POSTGRES_IMAGE']
        or app.get('environment') != expected
        or db.get('environment')
        != {'POSTGRES_USER': 'healthlog', 'POSTGRES_PASSWORD': password, 'POSTGRES_DB': 'healthlog'}
        or db.get('command') != DATABASE_COMMAND
        or app.get('cap_drop') != ['ALL']
        or any(
            s.get('security_opt') != ['no-new-privileges:true']
            or s.get('privileged')
            or s.get('network_mode')
            or s.get('user')
            or s.get('devices')
            or s.get('restart') != 'unless-stopped'
            for s in (app, db)
        )
        or int(app.get('mem_limit', 0)) != 1536 * 1024 * 1024
        or set(networks) != {'default'}
        or networks['default'].get('external')
    ):
        raise ValueError(
            'HealthLog must keep its loopback port, private database, dedicated storage, '
            'pinned images, disabled outbound requests and listed AI hosts'
        )


def _owner(path):
    state = path.stat()
    return state.st_uid, state.st_gid


def require_storage(c):
    """The prepared directories exist on local storage with the owners the images need."""
    base = storage(c)
    for path, owner, label in (
        (base / 'backups', APP_OWNER, 'backup'),
        (base / 'postgres', DATABASE_OWNER, 'database'),
    ):
        if path.is_symlink() or not path.is_dir():
            raise ValueError('Run sudo scripts/healthlog prepare; HealthLog storage is missing')
        if _owner(path) != owner or path.stat().st_mode & 0o700 != 0o700:
            raise ValueError(
                f'HealthLog {label} directory must be owned by {owner[0]}:{owner[1]} and writable '
                'by that user; review existing storage manually'
            )
    info = json.loads(
        runtime.run(
            ['findmnt', '--json', '--target', str(base), '--output', 'TARGET,FSTYPE'], capture=True
        )
    )['filesystems'][0]
    if info['fstype'] not in runtime.LOCAL_FILESYSTEMS:
        raise ValueError('HealthLog PostgreSQL requires local Linux storage, never a pool or share')
    free = shutil.disk_usage(base).free // 2**30
    if free < MINIMUM_FREE_GIB:
        raise ValueError(
            f'HealthLog storage has {free} GiB free; at least {MINIMUM_FREE_GIB} needed'
        )
    return free


def check(c, root, *, static=False):
    values = dict.fromkeys(credentials.HEALTHLOG_KEYS, '') if static else secrets(root)
    model = json.loads(
        compose(c, root, ['config', '--format', 'json'], static=static, capture=True)
    )
    validate_model(model, c, root, values)
    if static:
        print('HealthLog configuration valid (static only; storage and secrets not checked)')
        return
    free = require_storage(c)
    print(f'HealthLog configuration valid; loopback port {PORT}; {free} GiB free.')


def prepare(c, root):
    """Create the storage directories. Existing directories are never re-owned."""
    check(c, root, static=True)
    base = storage(c)
    wanted = ((base / 'backups', APP_OWNER), (base / 'postgres', DATABASE_OWNER))
    if any(not path.exists() for path, _ in wanted) and os.geteuid() != 0:
        raise RuntimeError(
            'Administrator access is required to give the new directories to the container '
            'users: sudo scripts/healthlog prepare'
        )
    host.ensure_directory(base, int(c['RUN_UID']), int(c['RUN_GID']), 0o700)
    for path, owner in wanted:
        host.ensure_directory(path, *owner, 0o700)
    free = require_storage(c)
    print(f'HealthLog storage prepared at {base}; existing content preserved; {free} GiB free.')


def _get(path):
    """One local request to the app, never through a proxy."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f'http://127.0.0.1:{PORT}{path}', timeout=15) as response:
        return json.loads(response.read())


def up(c, root):
    check(c, root)
    # The first start runs every migration; later starts dump the database first.
    compose(c, root, ['up', '-d', '--wait', '--wait-timeout', '900'], timeout=1200)
    print(f'HealthLog started on loopback port {PORT}; no account was created.')
    print(
        'Next: sudo scripts/lan-proxy --apply, scripts/healthlog dns, scripts/healthlog homepage,'
    )
    print(f'then register the first account (the admin) at https://{hostname(c)} from the LAN.')


def stop(c, root):
    compose(c, root, ['stop'], static=True, timeout=120)
    print('HealthLog stopped; database, backups and settings preserved.')


def status(c, root):
    rows = compose(c, root, ['ps', '--all', '--format', 'json'], static=True, capture=True).strip()
    containers = (
        json.loads(rows)
        if rows.startswith('[')
        else [json.loads(line) for line in rows.splitlines()]
    )
    states = {row.get('Service'): (row.get('State'), row.get('Health')) for row in containers}
    if states != {'app': ('running', 'healthy'), 'db': ('running', 'healthy')}:
        raise RuntimeError('HealthLog is not running healthy; run scripts/healthlog up')
    try:
        version = _get('/api/version')['data']['version']
    except (OSError, ValueError, KeyError, TypeError):
        raise RuntimeError(
            'HealthLog containers are healthy but the local API is unreachable'
        ) from None
    print(
        f'HealthLog {version}: containers healthy and local API reachable. Access remains LAN-only.'
    )
    print('Owner registration, sign-in and backups need verification in the application.')


def homepage(c, root):
    """Add a plain link card; it needs no key and shares no network with the app."""
    path, before, data = homepage_services.read(c)
    if homepage_services.cards(data, 'HealthLog'):
        print('Existing HealthLog Homepage card preserved.')
        return
    homepage_services.group(data, 'Personal').append(
        {
            'HealthLog': {
                'icon': 'mdi-heart-pulse',
                'href': 'https://' + hostname(c),
                'description': 'Family health record (local network)',
            }
        }
    )
    homepage_services.backup(
        root
        / 'local/healthlog-backups'
        / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-homepage'),
        before,
    )
    # Replace file contents without changing existing ownership/mode.
    path.write_text(homepage_services.dump(data))
    print('Homepage HealthLog card merged; existing cards/widgets preserved.')


def dns(c, root):
    adguard.ensure_rewrite(
        c,
        root,
        hostname(c),
        'Conflicting or disabled HealthLog DNS rewrite; preserve and review',
    )
    print('Exact HealthLog LAN DNS rewrite present; other records preserved.')
