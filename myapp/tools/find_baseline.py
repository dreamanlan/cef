"""Find the closest upstream branch for myapp files.

Useful when deciding whether a differing file is one of our customizations
or just an old upstream copy that can be replaced with the new branch version.

Usage examples:
  python myapp/tools/find_baseline.py --file myapp/cefclient/browser/views_window.cc
  python myapp/tools/find_baseline.py --auto --branches 'upstream/7*,upstream/8*'
"""

import argparse
import difflib
import fnmatch
import os
import subprocess
from pathlib import Path

PAIRS = [('tests/cefclient', 'myapp/cefclient'),
         ('tests/cefsimple', 'myapp/cefsimple'),
         ('tests/shared', 'myapp/shared')]
MARKERS = ['webagent', 'WEBAGENT', 'HostCLR', 'hostclr',
           'TabbedRootWindow', 'projectidentity', 'cef_query', 'custom_scheme']


def normalize(data):
    return (data.replace(b'\r\n', b'\n')
                .replace(b'"myapp/cefclient/', b'"tests/cefclient/')
                .replace(b'"myapp/cefsimple/', b'"tests/cefsimple/')
                .replace(b'"myapp/shared/', b'"tests/shared/'))


def lines(data):
    return normalize(data).decode('utf-8', 'replace').splitlines()


def diff_count(a, b):
    d = difflib.unified_diff(a, b, lineterm='')
    return sum(1 for x in d if (x.startswith('+') or x.startswith('-'))
               and not x.startswith(('+++', '---')))


def upstream_branches(repo, patterns):
    out = subprocess.check_output(['git', '-C', str(repo), 'branch', '-r', '--format=%(refname:short)'])
    names = [x.strip() for x in out.decode('utf-8', 'replace').splitlines() if x.strip()]
    return [n for n in names if any(fnmatch.fnmatch(n, p) for p in patterns)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument('--file', action='append', default=[],
                    help='myapp file path relative to the repo (repeatable)')
    ap.add_argument('--auto', action='store_true',
                    help='check all differing common files from the three directory pairs')
    ap.add_argument('--branches', default='upstream/*',
                    help='comma separated glob patterns for upstream branches')
    args = ap.parse_args()
    repo = args.repo.resolve()
    patterns = args.branches.split(',')
    branches = upstream_branches(repo, patterns)
    print('branches:', ' '.join(branches))

    targets = list(args.file)
    if args.auto:
        # collect differing common files by walking both trees
        for up_rel, my_rel in PAIRS:
            up_files, my_files = {}, {}
            for root, dest in ((repo / up_rel, up_files), (repo / my_rel, my_files)):
                for base, dirs, files in os.walk(root):
                    for f in files:
                        p = Path(base) / f
                        dest[p.relative_to(root).as_posix()] = p
            for rel in sorted(set(up_files) & set(my_files)):
                if normalize(up_files[rel].read_bytes()) != normalize(my_files[rel].read_bytes()):
                    targets.append((my_rel + '/' + rel))
    for rel in targets:
        p = repo / rel
        if not p.is_file():
            print('MISSING', rel)
            continue
        my = lines(p.read_bytes())
        up_rel = None
        for u, m in PAIRS:
            if rel.startswith(m + '/'):
                up_rel = u + '/' + rel[len(m) + 1:]
                break
        if up_rel is None:
            print('NOT IN MYAPP DIRS', rel)
            continue
        scores = []
        for br in branches:
            r = subprocess.run(['git', '-C', str(repo), 'show', br + ':' + up_rel],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if r.returncode == 0:
                scores.append((diff_count(lines(r.stdout), my), br))
        scores.sort()
        best = ('%s (diff %d)' % (scores[0][1], scores[0][0])) if scores else 'no upstream version'
        markers = [m for m in MARKERS if m in p.read_text(encoding='utf-8', errors='replace')]
        print('%-60s best=%-32s markers=%s' % (rel, best, ','.join(markers)))


if __name__ == '__main__':
    main()
