"""Pictures of a built site, for whoever must see it before it is sent (docs/adr/0041).

A browser in a container of its own, in the offline zone: no network, no door to any service, no credential, nothing but
the built pages and the public files served beside them, read-only. What it prints is read as if its author were
hostile: only pictures of known names, of the right type and within limits, are kept.
"""
import base64
import json
import os
import re
import shutil

import containers
from base import CONF, ROOT, shown

MAX_PAGES = 5                                    # as many as a preview shows links
MAX_PICTURE, MAX_OUTPUT = 3 << 20, 40 << 20      # bytes: one picture; all that the browser prints
NAME = re.compile(r'[1-5]-(desktop|phone)-[1-4]\.jpg')


def enabled():
    return bool(CONF.get('pictures'))


def errors(conf):
    setting = conf.get('pictures')
    if setting is None or isinstance(setting, dict) and isinstance(setting.get('image'), str) and setting['image']:
        return []
    return ['pictures.image missing']


def confinement():
    """What holds the browser. The probe starts a container with the same (agent/probe.py)."""
    return ['--network', 'none', *containers.zones()['offline'].kernel, *containers.hardened(), '--read-only',
            '--tmpfs', '/tmp', '-e', 'HOME=/tmp', '--shm-size', '512m', *containers.BROWSER]


def take(volume, folder, origin, pages, dest, beside=None):
    """Pictures of these pages of the site built in this folder of a volume of the offline zone, written in dest, which
    is emptied first. beside: {address: folder of the server}, what the web server adds to the pages. Returns
    [(name, page)], and what the browser noticed: {missing, outside, failed}, lists."""
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, mode=0o700)
    beside = beside or {}
    places = {address: f'/beside/{n}' for n, address in enumerate(beside)}
    with containers.scratch() as out:
        r = containers.run_container(
            *confinement(), *containers.part(volume, folder, '/site', 'readonly'),
            *[x for address, where in places.items() for x in ('-v', f'{beside[address]}:{where}:ro')],
            '-v', f'{ROOT}/agent/pictures.js:/pictures.js:ro', CONF['pictures']['image'],
            'sh', '-c', f'node /pictures.js "$1" | head -c {MAX_OUTPUT}', 'sh',
            json.dumps({'origin': origin, 'pages': pages, 'beside': places}),
            command=containers.zones()['offline'].docker, stdout=out, timeout=150)
        out.seek(0)
        text = out.read(MAX_OUTPUT)
    try:
        seen = json.loads(text)
        found = {p['name']: (pages.index(p['page']), base64.b64decode(p['data'], validate=True))
                 for p in seen['pictures'] if NAME.fullmatch(p['name'])}
        notes = {k: [shown(x)[:200] for x in seen[k][:20]] for k in ('missing', 'outside', 'failed')}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise RuntimeError(f'pictures: no usable output ({type(e).__name__}) {(r.stderr or "").strip()[-300:]}') from e
    kept = []
    for name, (page, data) in sorted(found.items()):
        if data.startswith(b'\xff\xd8\xff') and len(data) <= MAX_PICTURE:
            with open(f'{dest}/{name}', 'xb') as f:
                f.write(data)
            kept.append((name, pages[page]))
    return kept, notes
