"""Check every patch/patch.cfg entry against a Chromium source tree.

Mirrors the logic of CEF's tools/patcher.py (git apply -p0 --ignore-whitespace,
reverse-check first, then normal check) without modifying any file.

Usage:
  python myapp/tools/check_patches.py --cef E:/.../chromium/src/cef
  python myapp/tools/check_patches.py --cef ... --chromium-src ...
"""

import argparse
import os
import subprocess
from pathlib import Path

COMMON = ['git', 'apply', '-p0', '--ignore-whitespace']


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cef', type=Path, required=True,
                    help='CEF root inside the Chromium checkout (chromium/src/cef)')
    ap.add_argument('--chromium-src', type=Path, default=None,
                    help='Chromium src root (default: parent of --cef)')
    args = ap.parse_args()
    cef = args.cef.resolve()
    src = (args.chromium_src or cef.parent).resolve()
    cfg = cef / 'patch/patch.cfg'
    scope = {}
    exec(compile(cfg.read_bytes(), str(cfg), 'exec'), scope)
    patches = scope['patches']
    print('patch entries:', len(patches))
    res = {'applied': [], 'ok': [], 'fail': [], 'skip': [], 'missing': []}
    for p in patches:
        name = p['name']
        if 'condition' in p and p['condition'] not in os.environ:
            res['skip'].append(name)
            continue
        pf = cef / 'patch/patches' / (name + '.patch')
        if not pf.is_file():
            res['missing'].append(name)
            continue
        target = src
        if 'path' in p:
            pd = Path(p['path'])
            target = pd if pd.is_absolute() else src / pd
            target = target.resolve()
            if not target.is_dir():
                res['skip'].append(name)
                continue
        data = pf.read_bytes().replace(b'\r\n', b'\n')
        rev = subprocess.run(COMMON + ['--reverse', '--check'], input=data, cwd=target,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if b'error:' not in rev.stderr:
            res['applied'].append(name)
            continue
        chk = subprocess.run(COMMON + ['--check'], input=data, cwd=target,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if b'error:' in chk.stderr:
            res['fail'].append((name, chk.stderr.decode('utf-8', 'replace').strip()))
        else:
            res['ok'].append(name)
    for k in ('applied', 'ok', 'skip', 'missing', 'fail'):
        print(k + ':', len(res[k]))
    for name, err in res['fail']:
        print('### ' + name)
        print('\n'.join(err.splitlines()[:8]))
    print('RESULT:', 'FAIL' if (res['fail'] or res['missing']) else 'PASS')
    return 1 if (res['fail'] or res['missing']) else 0


if __name__ == '__main__':
    raise SystemExit(main())
