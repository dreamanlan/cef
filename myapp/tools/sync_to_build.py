"""Sync the customized CEF files from this repository to a build tree.

The file list is derived from `git diff --name-only <upstream> HEAD` plus
untracked files in the working tree, so nothing in the build tree is deleted.
By default this is a dry run; use --apply to copy.

Usage:
  python myapp/tools/sync_to_build.py --upstream upstream/8127 \
      --build-cef E:/.../chromium/src/cef
  python myapp/tools/sync_to_build.py --upstream upstream/8127 \
      --build-cef E:/.../chromium/src/cef --apply
"""

import argparse
import hashlib
import shutil
import subprocess
from pathlib import Path


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


# Repository maintenance files are not CEF sources and must not enter the
# Chromium build tree.
EXCLUDE_PREFIXES = ('myapp/tools/',)
EXCLUDE_FILES = ('MYAPP_CUSTOMIZATIONS.txt',)


def file_list(repo, upstream):
    out = subprocess.check_output(['git', '-C', str(repo), '-c', 'core.quotepath=false',
                                   'diff', '--name-only', upstream, 'HEAD'])
    files = [f for f in out.decode('utf-8').splitlines() if f]
    status = subprocess.check_output(['git', '-C', str(repo), 'status', '--short',
                                     '--untracked-files=all']).decode('utf-8', 'replace')
    files += [l[3:] for l in status.splitlines() if l.startswith('?? ')]
    return sorted(f for f in set(files)
                  if not f.startswith(EXCLUDE_PREFIXES) and f not in EXCLUDE_FILES)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument('--upstream', required=True,
                    help='upstream ref that the myapp branch is based on (e.g. upstream/8127)')
    ap.add_argument('--build-cef', type=Path, required=True,
                    help='CEF root inside the Chromium build tree')
    ap.add_argument('--apply', action='store_true', help='actually copy the files')
    args = ap.parse_args()
    repo = args.repo.resolve()
    build = args.build_cef.resolve()
    files = file_list(repo, args.upstream)
    print('sync list:', len(files))
    bad = []
    for rel in files:
        a = repo / rel
        b = build / rel
        if not a.is_file():
            continue
        if args.apply:
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(a, b)
        if b.is_file() and digest(a) != digest(b):
            bad.append(rel)
    print('mode:', 'APPLY' if args.apply else 'DRY RUN')
    print('hash mismatch after sync:', len(bad))
    for r in bad[:20]:
        print('  ', r)
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
