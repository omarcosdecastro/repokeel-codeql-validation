"""Probe committed maps and workflow roles using only disposable local Git data."""
import json
import os
from pathlib import Path
import runpy

contract = runpy.run_path(str(Path(__file__).with_name('release_contract.py')))
cli, run, read, require, MARK = (contract[key] for key in ('cli', 'run', 'read', 'require', 'MARK'))


def _fixture(root, algorithm):
    root.mkdir()

    def git(*args):
        return run(root, 0, 'git', '-c', 'core.hooksPath=' + os.devnull, '-c', 'user.name=Fixture',
                   '-c', 'user.email=fixture@example.invalid', *args, GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1', GIT_AUTHOR_DATE='2001-01-01T00:00:00Z',
                   GIT_COMMITTER_DATE='2001-01-01T00:00:00Z').strip()

    git('init', '-q', '-b', 'main', '--template=', '--object-format=' + algorithm)
    return git


def _commit(root, git, names):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        # Importing any JavaScript config must fail, even if its exception would be caught.
        path.write_text(f'process.exit(79) // {MARK}\n')
    git('add', '-f', '.')
    git('commit', '-qm', 'Synthetic map input')
    return git('rev-parse', 'HEAD')


def _state(root):
    # Include HEAD, refs, index and untracked output. Reading files may change only atime.
    state = {}
    for path in root.rglob('*'):
        info = path.lstat()
        state[path] = (info.st_mode, info.st_ino, info.st_size, info.st_mtime_ns)
    return state


def _report(release, root, expected, *args):
    raw = cli(release, root, 0, 'map', '--json', *args)
    # Python considers True == 1 and 0.0 == 0. Compare typed JSON after duplicate-key checks.
    require(json.dumps(read(raw), sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True))
    return raw


def _reject(release, root, git, first):
    def reject(code, *args):
        raw = cli(release, root, code, 'map', *args, expected_stderr=True)
        error = read(raw)
        require(set(error) == {'error'} and isinstance(error['error'], str))
        message = error['error']
        require(0 < len(message) < 200 and message.isprintable())
        require(all(value not in message for value in (str(root), str(release), MARK, first)))
        if code == 2:
            require('--commit' in message and '40' in message and '64' in message)
        return message

    # Git can peel the annotated tag, and can expand a 40-digit SHA-256 prefix.
    other_width = first[:40] if len(first) == 64 else first + '0' * 24
    missing = 'f' * len(first)
    generic = reject(1, '--json', '--commit', missing)
    require(missing not in generic)
    require(reject(1, '--json', '--commit', other_width) == generic)
    if len(first) == 64:
        return
    for ref in ('HEAD^{tree}', 'HEAD:new-only/main.go', 'refs/tags/example'):
        require(reject(1, '--json', '--commit', git('rev-parse', ref)) == generic)
    require(reject(1, '--json', '--commit', first, '--focus', 'new-only') == generic)

    usage = reject(2, '--json', '--commit')
    for value in ('', 'HEAD', 'example', MARK, first[:12], 'g' * 40, 'a' * 4097):
        require(reject(2, '--json', '--commit=' + value) == usage)
    for flags in [('--json', '--commit=' + first), ('--json', '--write'),
                  ('--json', '--out', 'result.md'), ('--write',), ('--out', 'result.md'), ()]:
        require(reject(2, *flags, '--commit', first) == usage)


def _replay(release, root, algorithm, width):
    git = _fixture(root, algorithm)
    target, focus = 'site[1]', 'src/jobs[1]'
    folder = f'{target}/{focus}'
    args = ('--path', target, '--focus=' + focus, '--match', 'JoB[1]', '--limit=1')
    first = _commit(root, git, [
        f'{folder}/a/job[1].js', f'{folder}/b/job[1].ts', f'{folder}/job1.ts',
        f'{folder}/dist/job[1].js', f'{folder}/secrets/job[1].ts',
        f'{target}/src/jobs1/job[1]', f'site1/{focus}/job[1]',
    ])
    require(len(first) == width)
    expected = dict(commit=first, focus=focus,
                    coverage=dict(total=5, excluded=2, eligible=3, shown=1, omitted=1, unmatched=1),
                    files=[dict(path=f'{focus}/a/job[1].js', score=60)],
                    directories=[dict(path=f'{focus}/a', count=1)], omittedDirectories=1)
    before = _state(root)
    original = _report(release, root, expected, *args)
    require(_state(root) == before)

    second = _commit(root, git, [f'{folder}/job[1]', 'new-only/main.go'])
    git('tag', '-a', 'example', '-m', 'Synthetic tag')
    git('replace', first, second)
    require(git('rev-parse', first + '^{tree}') == git('rev-parse', 'HEAD^{tree}'))
    git('--literal-pathspecs', 'rm', '-q', '--', f'{folder}/job[1]')
    (root / folder / 'job[1].untracked').write_text(MARK)
    before = _state(root)
    current = dict(expected, commit=second, files=[dict(path=f'{focus}/job[1]', score=60)],
                   coverage=dict(total=6, excluded=2, eligible=4, shown=1, omitted=2, unmatched=1))
    _report(release, root, current, *args)
    require(_report(release, root, expected, *args, '--commit', first.upper()) == original)
    require(_report(release, root, expected, *args, '--commit=' + first) == original)
    empty = dict(commit=first, focus='.', files=[], directories=[], omittedDirectories=0,
                 coverage=dict(total=1, excluded=1, eligible=0, shown=0, omitted=0))
    for excluded in ('dist', 'secrets'):
        _report(release, root, empty, '--commit', first, '--path', f'{folder}/{excluded}')
    _reject(release, root, git, first)
    require(git('rev-parse', 'HEAD') == second and _state(root) == before)


def _workflows(release, root):
    git = _fixture(root, 'sha1')
    github = '.github/workflows/wmill.yaml'
    trigger = ['trigger.config.js', 'trigger.config.mjs', 'trigger.config.ts']
    configs = trigger + ['wmill.yaml']
    # A separate folder keeps case-only variants distinct on case-insensitive filesystems.
    similar = ['Trigger.config.ts', 'WMILL.yaml', 'trigger.config.cjs', 'wmill.yml']
    nested = ['examples/' + name for name in similar]
    head = _commit(root, git, configs + nested + [github, 'dist/wmill.yaml', 'secrets/trigger.config.ts'])
    before = _state(root)
    files = [dict(path=github, score=75)] + [dict(path=name, score=70) for name in configs]
    files += [dict(path=name, score=10) for name in nested]
    expected = dict(commit=head, focus='.', files=files, omittedDirectories=0,
                    directories=[dict(path='examples', count=4), dict(path='.github', count=1)],
                    coverage=dict(total=11, excluded=2, eligible=9, shown=9, omitted=0))
    _report(release, root, expected, '--limit', '100')

    def roles(names, *args):
        report = cli(release, root, 0, 'map', *args)
        start = report.split('## Start Here')[1].split('## Main Flow')[0]
        lines = [line for line in start.splitlines() if line]
        require(sorted(lines) == sorted(f'- **`{name}`**: {role}.' for name, role in names.items()))

    labels = {name: 'Trigger.dev project configuration' for name in trigger}
    labels['wmill.yaml'] = 'Windmill workspace configuration'
    labels[github] = 'GitHub Actions workflow definition'
    roles(labels)
    roles(dict.fromkeys(similar, 'Repository file'), '--path', 'examples')
    require(_state(root) == before)


def snapshots(release, root):
    for algorithm, width in [('sha1', 40), ('sha256', 64)]:
        _replay(release, root / algorithm, algorithm, width)
    _workflows(release, root / 'workflows')
