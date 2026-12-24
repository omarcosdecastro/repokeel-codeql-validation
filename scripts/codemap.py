"""Exercise the released CLI on disposable inputs. Never echo child output."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

MARKER = 'PRIVATE_CODEMAP_CANARY'


def check(condition):
    if not condition:
        raise ValueError()


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def validate(process, expected, fields):
    check(process.returncode == expected and not process.stderr)
    report = json.loads(process.stdout.decode('utf8'), object_pairs_hook=unique)
    check(isinstance(report, dict) and MARKER not in json.dumps(report))
    check(set(report) == set(fields))
    for key, value in fields.items():
        check(type(report[key]) is type(value) and report[key] == value)


def probe(release, root):
    cli = release / 'packages/cli/bin/repokeel.js'
    # Link only this checkout's workspaces. No downloads or package scripts.
    scope = release / 'node_modules/@repokeel'
    scope.mkdir(parents=True, exist_ok=True)
    for name in ('core', 'content', 'governance', 'identity', 'lifecycle', 'presets'):
        link = scope / name
        source = release / 'packages' / name
        if not link.exists():
            link.symlink_to(source, target_is_directory=True)
        check(link.resolve() == source and source.is_dir())

    def run(*args):
        return subprocess.run(['node', str(cli), 'codemap', *args], cwd=root,
                              env={'PATH': os.environ['PATH'], 'HOME': str(root)},
                              capture_output=True, timeout=25)

    def status(case, code, exists=True, valid=False, stale=True, **details):
        fields = dict(repo='.', exists=exists, valid=valid, stale=stale, **details)
        try:
            validate(run('status', '--json'), code, fields)
        except Exception:
            sys.exit('FAIL ' + case)
        print('PASS ' + case)

    status('absent', 0, exists=False)
    folder = root / 'docs/codemap'
    folder.mkdir(parents=True)
    file = folder / 'codemap.json'
    for case, raw in [('empty', ''), ('malformed', MARKER + '{'),
                      ('oversized', '{}' + ' ' * (33 * 1024 * 1024))]:
        file.write_text(raw)
        status(case, 1)
    file.unlink()
    file.symlink_to(MARKER)
    status('symlink', 1)
    file.unlink()
    folder.rmdir()
    folder.symlink_to(root, target_is_directory=True)
    status('linked directory', 1, exists=False)
    folder.unlink()
    (root / 'package.json').write_text('{"name":"demo","version":"1.0.0"}')
    (root / 'index.js').write_text('export function run() {}')
    check(run('infer', '--write').returncode == 0)
    check(run('build').returncode == 0)
    lock = folder / 'codemap.lock'
    data = json.loads(lock.read_text())
    details = dict(nodesCount=1, edgesCount=0, flowsCount=0, redWordsCount=0,
                   mismatchesCount=0, changedNodes=[], lockCommit='none',
                   lockDirty=None, lockGeneratedAt=data['generated_at'])
    status('fresh', 0, valid=True, stale=False, **details)
    data['codemap']['node_fingerprints']['/' + MARKER] = MARKER
    data.update(commit=MARKER, dirty={}, generated_at=MARKER)
    lock.write_text(json.dumps(data))
    details.update(lockCommit=None, lockGeneratedAt=None, reason='nodes changed')
    status('filtered metadata', 0, valid=True, **details)
    lock.write_text(MARKER)
    details.update(reason='codemap artifacts out of date')
    status('corrupt lock', 0, valid=True, **details)
    file.write_text(json.dumps(dict(nodes=dict(length=MARKER), edges=MARKER, flows=None)))
    details.update(reason='invalid codemap', nodesCount=0)
    status('wrong schema', 0, **details)


if __name__ == '__main__':
    try:
        policy = runpy.run_path(str(Path(__file__).with_name('releases.py')))
        if policy['context'](sys.argv[2]).startswith(policy['PREFIX']):
            print('Legacy release: scanner coverage only.')
            sys.exit(0)
        with tempfile.TemporaryDirectory() as tmp:
            probe(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
    except Exception:
        sys.exit('Codemap contract failed. Reproduce privately with the same release.')
