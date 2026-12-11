"""Compare upstream tests/ directories with the myapp fork.

Usage examples:
  python myapp/tools/audit_fork.py
  python myapp/tools/audit_fork.py --base upstream/8078 --json report.json

The script is read-only. Include paths are normalized (myapp/ -> tests/)
before content comparison, so pure path rewrites are not reported as
customizations. With --base, the absorption rate of upstream changes
relative to that older branch is reported for each differing file.
"""

import argparse
import difflib
import json
import os
import subprocess
from pathlib import Path

PAIRS = [('tests/cefclient', 'myapp/cefclient'),
         ('tests/cefsimple', 'myapp/cefsimple'),
         ('tests/shared', 'myapp/shared')]
MARKERS = ['webagent', 'WEBAGENT', 'HostCLR', 'hostclr',
           'TabbedRootWindow', 'projectidentity', 'cef_query', 'custom_scheme']


def collect(root):
    out = {}
    for base, dirs, files in os.walk(root):
        for f in files:
            p = os.path.join(base, f)
            out[os.path.relpath(p, root).replace('\\', '/')] = Path(p).read_bytes()
    return out


def normalize(data):
    return (data.replace(b'\r\n', b'\n')
                .replace(b'"myapp/cefclient/', b'"tests/cefclient/')
                .replace(b'"myapp/cefsimple/', b'"tests/cefsimple/')
                .replace(b'"myapp/shared/', b'"tests/shared/'))


def text(data):
    return normalize(data).decode('utf-8', 'replace').splitlines()


def diff_lines(a, b):
    d = difflib.unified_diff(a, b, lineterm='')
    return sum(1 for x in d if (x.startswith('+') or x.startswith('-'))
               and not x.startswith(('+++', '---')))


def show_base(repo, ref, path):
    r = subprocess.run(['git', '-C', str(repo), 'show', ref + ':' + path],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return text(r.stdout) if r.returncode == 0 else None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path,
                    default=Path(__file__).resolve().parents[2],
                    help='CEF repository root (default: two levels up from this script)')
    ap.add_argument('--base', default=None,
                    help='older upstream ref used to classify differences (e.g. upstream/8078)')
    ap.add_argument('--json', dest='json_out', type=Path, default=None,
                    help='write the structured result to a JSON file')
    args = ap.parse_args()
    repo = args.repo.resolve()
    result = {}
    for up_rel, my_rel in PAIRS:
        up = collect(repo / up_rel)
        my = collect(repo / my_rel)
        only_up = sorted(set(up) - set(my))
        only_my = sorted(set(my) - set(up))
        common = sorted(set(up) & set(my))
        same = [r for r in common if normalize(my[r]) == normalize(up[r])]
        diff = sorted(set(common) - set(same))
        print('### %s <-> %s' % (up_rel, my_rel))
        print('  upstream %d  myapp %d  only_up %d  only_my %d  common %d  identical %d  diff %d'
              % (len(up), len(my), len(only_up), len(only_my),
                 len(common), len(same), len(diff)))
        for r in only_up:
            print('   U', r)
        for r in only_my:
            print('   M', r)
        for r in diff:
            print('   D', r)
        entries = []
        for r in diff:
            item = {'file': r}
            markers = [m for m in MARKERS if m in my[r].decode('utf-8', 'replace')]
            item['markers'] = markers
            if args.base:
                base = show_base(repo, args.base, up_rel + '/' + r)
                if base is not None:
                    u, m = text(up[r]), text(my[r])
                    added = [x[1:] for x in difflib.unified_diff(base, u, lineterm='')
                             if x.startswith('+') and not x.startswith('+++')]
                    item['upstream_added'] = len(added)
                    item['absorbed_pct'] = (100.0 * sum(1 for x in added if x in m)
                                            / len(added)) if added else 100.0
                    item['myapp_diff_lines'] = diff_lines(base, m)
            entries.append(item)
        result[my_rel] = {'upstream': len(up), 'myapp': len(my),
                          'only_upstream': only_up, 'only_myapp': only_my,
                          'common': len(common), 'identical': len(same),
                          'different': entries}
    if args.base:
        print('### classification (base %s)' % args.base)
        for my_rel, data in result.items():
            for it in data['different']:
                print('  %-28s %-52s up_added=%4s absorbed=%6s%% my_diff=%4s %s'
                      % (my_rel, it['file'], it.get('upstream_added', '-'),
                         ('%.1f' % it['absorbed_pct']) if 'absorbed_pct' in it else '-',
                         it.get('myapp_diff_lines', '-'), ','.join(it['markers'])))
    if args.json_out:
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                 encoding='utf-8')
        print('JSON written to', args.json_out)


if __name__ == '__main__':
    main()
