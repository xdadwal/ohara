"""Opt-in GPU render device for Jellyfin hardware transcoding."""

import os
import stat

OVERRIDE = 'compose/overrides/jellyfin-render.yaml'


def group(c):
    """The numeric group that owns the configured render device, or None when unset."""
    device = c.get('JELLYFIN_RENDER_DEVICE')
    if not device:
        return None
    try:
        info = os.lstat(device)
    except OSError:
        raise ValueError('JELLYFIN_RENDER_DEVICE does not exist on this host') from None
    if not stat.S_ISCHR(info.st_mode):
        raise ValueError('JELLYFIN_RENDER_DEVICE is not a character device')
    if not info.st_gid:
        raise ValueError(
            'JELLYFIN_RENDER_DEVICE belongs to the root group; expected a render group'
        )
    return str(info.st_gid)


def override(c, root):
    return ['-f', str(root / OVERRIDE)] if c.get('JELLYFIN_RENDER_DEVICE') else []


def environment(c):
    """What the override interpolates besides the configured device path."""
    gid = group(c)
    return {'JELLYFIN_RENDER_GID': gid} if gid else {}
