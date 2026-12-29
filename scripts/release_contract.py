"""Check released behavior with disposable inputs. Only fixed case labels leave this process."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

MARK = 'PRIVATE_PROBE_MARKER'
GUIDANCE = 'Coverage checks execution evidence only. Review any findings privately. Complete coverage does not approve a release.'
PARTIAL = 'Check each run for successful invocations and a results array. Never assume a clean scan.'


def require(condition):
    if not condition:
        raise ValueError()


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result))
    return result


def read(text):
    return json.loads(text, object_pairs_hook=unique)


def run(root, code, *args, expected_stderr=False, **env):
    # No credentials or runner command channels pass through to the process under test.
    # Some CLI failures exit immediately. A pipe can lose buffered JSON on exit.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = subprocess.run(args, cwd=root, stdout=output, stderr=errors, timeout=30,
                                 env={'PATH': os.environ['PATH'], 'HOME': str(root),
                                      'GIT_CONFIG_NOSYSTEM': '1', **env})
        selected, silent = (errors, output) if expected_stderr else (output, errors)
        require(process.returncode == code and silent.seek(0, os.SEEK_END) == 0)
        limit = 1024 * 1024
        size = selected.seek(0, os.SEEK_END)
        require(size <= limit and (not expected_stderr or size > 0))
        selected.seek(0)
        return selected.read(limit).decode('utf8')


def cli(release, root, code, *args, expected_stderr=False):
    output = run(root, code, 'node', release / 'packages/cli/bin/repokeel.js', *args,
                 expected_stderr=expected_stderr)
    require(str(root) not in output and MARK not in output and str(release) not in output)
    return output


def powershell(release, root):
    run(root, 0, 'git', 'init', '-q')
    (root / 'README.md').write_text('# Demo\n\nDemo turns CSV files into charts for analysts.\n')
    (root / 'LICENSE').write_text('MIT')
    (root / 'AGENTS.md').write_text('# Demo\n\n```bash\nnpm test\n```\n')
    raw = 'https://raw.githubusercontent.com/example/demo/'
    pinned = raw + 'a' * 40 + '/bootstrap'
    pipe, movable = 'SC_PIPE_TO_SHELL', 'SC_REMOTE_REF_MUTABLE'
    for name, line, rules in [
        ('setup.ps1', f'IrM {pinned} -OutFile setup.ps1', []),
        ('setup.ps1', f'IrM {pinned} | iEx', [pipe]),
        ('module.PSM1', f'Invoke-RestMethod {raw}main/bootstrap | Invoke-Expression', [pipe, movable]),
        ('module.PSM1', f'irm {raw}main/bootstrap -OutFile saved.ps1', [movable]),
        ('module.PSM1', '# irm https://example.invalid/setup | iex', []),
    ]:
        file = root / name
        file.write_text('# Synthetic input only\n' + line + '\n')
        result = read(cli(release, root, int(bool(rules)), 'share', 'check', '--strict', '--json'))
        hits = [(f['id'], f['evidencePath'], f['line']) for f in result['findings']
                if f['severity'] in ('error', 'warning')]
        require(sorted(hits) == sorted((rule, name, 2) for rule in rules))
        file.unlink()


def maps(release, root):
    def git(*args):
        return run(root, 0, 'git', '-c', 'user.name=Fixture', '-c',
                   'user.email=fixture@example.invalid', *args).strip()

    git('init', '-q')
    names = ['BUILD.bazel', 'CMakeLists.txt', 'MODULE.bazel']
    nested = [f'lib/p{i}/BUILD.bazel' for i in range(10)]
    for name in names + nested + ['README.md', 'dist/MODULE.bazel', 'secrets/CMakeLists.txt', 'BUILD.bazel.bak']:
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(MARK)
    git('add', '-f', '.')
    git('commit', '-qm', 'Fixture')
    head = git('rev-parse', 'HEAD')
    (root / 'uncommitted').mkdir()
    (root / 'uncommitted/BUILD.bazel').touch()

    def listing(*args):
        result = read(cli(release, root, 0, 'map', '--json', *args))
        require(result['commit'] == head)
        return result

    result = listing()
    require(result['coverage'] == dict(total=17, eligible=15, excluded=2, shown=7, omitted=8))
    expected = [dict(path=name, score=100) for name in names] + [dict(path='README.md', score=90)]
    require(result['files'] == expected + [dict(path=name, score=75) for name in nested[:3]])
    require(listing('--limit', '100')['files'] == expected + [
        dict(path=name, score=75) for name in nested] + [dict(path='BUILD.bazel.bak', score=10)])
    require(listing('--focus', 'lib/p0')['files'] == [dict(path=nested[0], score=75)])
    require(listing('--path', 'lib/p0')['files'] == [dict(path='BUILD.bazel', score=100)])
    start = cli(release, root, 0, 'map').split('## Start Here')[1].split('## Main Flow')[0]
    for name, role in zip(names, ['Bazel package build definition', 'CMake build configuration', 'Bazel module definition']):
        require(f'**`{name}`**: {role}.' in start)


def scanner(release, root):
    # Capture the real Action entry point in private files, never the runner's own summary.
    plan = root / 'plan.json'
    plan.write_text(json.dumps(dict(version=1, scanners=[
        dict(id='demo', driver=MARK, report='input.sarif')])))
    invocation = dict(invocations=[dict(executionSuccessful=True)])
    finding = dict(level='error', message=dict(text=MARK))
    summary, output = root / 'summary', root / 'output'

    def case(results, partial=False):
        data = dict(tool=dict(driver=dict(name=MARK)), results=results)
        if not partial:
            data.update(invocation)
        (root / 'input.sarif').write_text(json.dumps(dict(version='2.1.0', runs=[data])))
        code = int(partial)
        state, reason, status = (('incomplete', 'partial-report', 'incomplete') if partial else
                                 ('ran', 'confirmed-invocations', 'complete'))
        args = ('security', 'coverage', '--file', plan.name)
        human = cli(release, root, code, *args)
        machine = cli(release, root, code, *args, '--json')
        require(read(machine) == dict(status=status, scanners=[dict(id='demo', state=state, reason=reason)]))
        require(f'demo: {state} ({reason})' in human)
        summary.write_text('')
        output.write_text('')
        stdout = run(release, code, 'node', 'action/audit.mjs',
                     GITHUB_WORKSPACE=str(release), INPUT_MODE='enforce', INPUT_PATH='examples/demo-lib',
                     GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(output), RUNNER_TEMP=str(root),
                     **{'INPUT_SCANNER-COVERAGE': plan.name})
        body, values = summary.read_text(), output.read_text()
        require(f'| `demo` | {state} | {reason} |' in body)
        lines = values.splitlines()
        for line in ['errors=0', 'warnings=0', f'scanner-coverage-status={status}']:
            require(lines.count(line) == 1)
        for text in (human, body):
            require(text.count(GUIDANCE) == 1 and text.count(PARTIAL) == code)
        channels = (human, machine, stdout, body, values)
        for field in (MARK, '.sarif', 'executionSuccessful', str(root), str(release)):
            require(all(field not in text for text in channels))
        return channels

    for partial in (False, True):
        require(case([], partial) == case([finding], partial))
    for invalid in ('', '{', ' ' * 65537):
        plan.write_text(invalid)
        error = read(cli(release, root, 2, 'security', 'coverage', '--file', plan.name, '--json'))
        require(error['status'] == 'invalid' and set(error) == {'status', 'error'})


if __name__ == '__main__':
    label = 'version'
    try:
        policy = runpy.run_path(str(Path(__file__).with_name('releases.py')))
        require(len(sys.argv) in (4, 5))
        mode = sys.argv[4] if len(sys.argv) == 5 else 'legacy'
        required, prefix = {
            'legacy': ('requires_v18', ''),
            '--sharing': ('requires_v20', 'sharing-v20:'),
            '--pipeline': ('requires_v21', 'pipeline-v21:'),
            '--map': ('requires_v22', 'map-snapshot-v22:'),
        }[mode]
        tag, sha = sys.argv[2:4]
        if not policy[required](tag):
            sys.exit(0)
        release = Path(sys.argv[1]).resolve(strict=True)
        require(policy['SHA'].fullmatch(sha))
        require(run(release, 0, 'git', 'rev-parse', 'HEAD').strip() == sha)
        require(read((release / 'package.json').read_text())['version'] == tag[1:])
        if mode == '--map':
            checks = runpy.run_path(str(Path(__file__).with_name('map_snapshot.py')))
            probes = [('map snapshots', checks['snapshots'])]
        elif mode != 'legacy':
            checks = runpy.run_path(str(Path(__file__).with_name('sharing.py')))
            if mode == '--pipeline':
                probes = [('pipeline privacy', checks['pipeline'])]
            else:
                probes = [('Git LFS', checks['lfs']), ('telemetry', checks['telemetry'])]
        else:
            probes = [('PowerShell', powershell), ('scanner guidance', scanner), ('native map', maps)]
        for label, probe in probes:
            with tempfile.TemporaryDirectory() as tmp:
                probe(release, Path(tmp).resolve())
            print('PASS ' + label)
        label = 'proof'
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            print('proof=' + prefix + tag + '@' + sha, file=output)
    except Exception:
        sys.exit('FAIL ' + label + ' contract. Inspect privately.')
