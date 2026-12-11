"""Static consistency checks for the myapp fork and the CEF patch config.

Read-only. Usage:
  python myapp/tools/check_sync.py
  python myapp/tools/check_sync.py --repo /path/to/cef
"""

import argparse
import os
import re
import subprocess
from pathlib import Path

INC_RE = re.compile(r'^#include "([^"]+)"', re.M)
GROUP_RE = re.compile(r"^\s*'([^']+)'\s*:\s*\[")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2])
    args = ap.parse_args()
    repo = args.repo.resolve()
    markers, tests_inc, missing_inc = [], [], []
    scanned = 0
    for base, dirs, files in os.walk(repo / 'myapp'):
        for f in files:
            if not f.endswith(('.cc', '.h', '.mm', '.cpp', '.gypi')):
                continue
            p = Path(base) / f
            scanned += 1
            t = p.read_text(encoding='utf-8', errors='replace')
            rel = p.relative_to(repo).as_posix()
            if '<<<<<<<' in t or '>>>>>>>' in t:
                markers.append(rel)
            for inc in INC_RE.findall(t):
                if inc.startswith('tests/'):
                    tests_inc.append((rel, inc))
                if inc.startswith('myapp/') and not (repo / inc).is_file():
                    missing_inc.append((rel, inc))
    print('myapp files scanned:', scanned)
    print('conflict markers:', markers)
    print('tests/ includes:', len(tests_inc), tests_inc[:5])
    print('missing myapp includes:', len(missing_inc), missing_inc[:5])

    gypi = (repo / 'myapp/myapp_sources.gypi').read_text(encoding='utf-8')
    gn = (repo / 'BUILD.gn').read_text(encoding='utf-8')
    entries = re.findall(r"'([^']+\.(?:cc|h|mm|cpp|png|html|pdf|rc|manifest|ico|plist\.in))'", gypi)
    missing_entries = [e for e in entries if not (repo / e).is_file()]
    print('gypi entries:', len(entries), 'missing files:', missing_entries)
    groups = GROUP_RE.findall(gypi)
    unused = [g for g in groups if g.startswith('myapp_') and ('myapp_paths.' + g) not in gn]
    print('gypi groups unused in BUILD.gn:', unused)

    status = subprocess.check_output(['git', '-C', str(repo), 'status', '--short',
                                     '--untracked-files=all']).decode('utf-8', 'replace')
    new_src = [l[3:] for l in status.splitlines()
               if l.startswith('?? ') and l[3:].endswith(('.cc', '.h', '.mm', '.cpp'))]
    not_in_gypi = [f for f in new_src if ("'" + f + "',") not in gypi]
    print('new source files:', len(new_src), 'missing from gypi:', not_in_gypi)

    cfg = (repo / 'patch/patch.cfg').read_text(encoding='utf-8')
    names = re.findall(r"'name'\s*:\s*'([^']+)'", cfg)
    no_file = [n for n in names if not (repo / 'patch/patches' / (n + '.patch')).is_file()]
    print('patch.cfg entries:', len(names), 'missing patch files:', no_file)
    failed = bool(markers or tests_inc or missing_inc or missing_entries
                  or no_file or not_in_gypi or unused)
    print('RESULT:', 'FAIL' if failed else 'PASS')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
