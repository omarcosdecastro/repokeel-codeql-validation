"""Exercise released share and preflight commands with disposable synthetic data."""
from hashlib import sha256
from pathlib import Path
import runpy

contract = runpy.run_path(str(Path(__file__).with_name('release_contract.py')))
cli, run, read, require = (contract[key] for key in ('cli', 'run', 'read', 'require'))


def fixture(root):
    def git(*args):
        run(root, 0, 'git', '-c', 'user.name=Fixture', '-c',
            'user.email=fixture@example.invalid', *args)

    git('init', '-q', '-b', 'main')
    (root / 'README.md').write_text('# Demo\n\nDemo turns CSV files into charts for analysts.\n')
    (root / 'LICENSE').write_text('MIT')
    (root / 'AGENTS.md').write_text('# Demo\n\n```bash\nnpm test\n```\n')
    return git


def reports(release, root, hidden, code, *args):
    text = cli(release, root, code, *args)
    machine = cli(release, root, code, *args, '--json')
    require(all(value not in text and value not in machine for value in hidden))
    return text, read(machine)


def lfs(release, root):
    git = fixture(root)
    version = 'version https://git-lfs.github.com/spec/v1'
    hidden = {'8500000', '9' * 32}

    def pointer(payload, size=None):
        digest = sha256(payload).hexdigest()
        hidden.add(digest)
        return f'{version}\noid sha256:{digest}\nsize {len(payload) if size is None else size}\n'

    def check(expected, strict=False, skipped=False):
        args = ('--strict',) if strict else ()
        code = int(strict and bool(expected))
        text, report = reports(release, root, hidden, code, 'share', 'check', *args)
        warnings = [f for f in report['findings'] if f['severity'] != 'info']
        require(len(warnings) == text.count('SHARE_SCAN_INCOMPLETE') == len(expected) + int(skipped))
        actual = []
        for warning in warnings:
            require(warning['id'] == 'SHARE_SCAN_INCOMPLETE' and warning['severity'] == 'warning')
            require(set(warning) == {'evidencePath', 'fixHint', 'id', 'layer', 'message', 'severity', 'title'})
            name, message = warning['evidencePath'], warning['message']
            require(message in text)
            if 'Git LFS' in warning['fixHint']:
                require(name in expected)
                require(message == f'Unverified payloads for 1 pointer version(s). First in {expected[name]} (Git LFS).')
                actual.append(name)
            else:
                require(skipped and name == 'large' and 'oversized' in message)
        require(sorted(actual) == sorted(expected))
        return report['findings']

    payload = 'café'.encode('utf8')
    other = b'cafe!'
    pdf = b'%PDF-1.7\n\x00\xff'
    item = root / 'text'
    item.write_text(pointer(payload).rstrip().replace('\n', '\r\n'))
    (root / 'empty').write_text(pointer(b''))
    (root / 'report.pdf').write_text(pointer(pdf))
    git('add', '.')
    git('commit', '-qm', 'Synthetic pointers')
    pending = dict.fromkeys(['empty', 'report.pdf', 'text'], 'working tree')
    check(pending)
    check(pending, strict=True)

    for name, data in [('text', payload), ('empty', b''), ('report.pdf', pdf)]:
        (root / name).write_bytes(data)
    clean = check({}, strict=True)
    require(any(f['id'] == 'SHARE_BINARY_CONTENT' and f['format'] == 'PDF' for f in clean))

    # Equal byte lengths isolate the digest check. An unrelated path cannot satisfy HEAD.
    item.write_text(pointer(other))
    git('add', 'text')
    item.write_bytes(other)
    (root / 'other').write_bytes(payload)
    check({'text': 'HEAD'}, strict=True)
    item.write_bytes(payload)
    check({'text': 'index'})
    item.write_text(pointer(payload).rstrip().replace('\n', '\r\n'))
    git('add', 'text')
    item.write_bytes(payload)

    large = b'A' * (1024 * 1024 + 1)
    (root / 'large').write_text(pointer(large))
    (root / 'missing').write_text(pointer(payload, 8500000))
    (root / 'size').write_text(pointer(payload, len(payload) + 1))
    (root / 'duplicate').write_text(pointer(payload) + 'size 5\n')
    git('add', 'large', 'missing', 'size', 'duplicate')
    (root / 'large').write_bytes(large)
    (root / 'missing').unlink()
    (root / 'size').write_bytes(payload)
    (root / 'duplicate').write_bytes(payload)
    (root / 'malformed').write_text(version + '\noid\nsize -1')
    (root / 'long').write_text(version + '\noid sha256:' + 'a' * 4096 + '\nsize ' + '9' * 2048)
    (root / 'blank').touch()
    (root / 'prose').write_text('See ' + pointer(payload))
    expected = dict.fromkeys(['large', 'missing', 'size', 'duplicate'], 'index')
    expected.update(malformed='working tree', long='working tree')
    check(expected, skipped=True)


def telemetry(release, root):
    git = fixture(root)
    (root / '.gitignore').write_text('node_modules/\n')
    # Synthetic literals are assembled here so no credential is needed or saved in source.
    grafana = '_'.join(['glsa', 'Ab1c' * 8, '1aBc' * 2])
    signoz = '-'.join(['fe1a', '38b9', '02cc', '1234', 'd1b3'])
    basic, bearer = 'QVh1' * 5 + 'YQ==', 'Bb9_' * 6
    encoded = 'eC%2b%2F' * 5 + 'YQ%3D%3d'
    hidden = [grafana, signoz, bearer, basic, encoded]
    headers = 'OTEL_EXPORTER_OTLP_HEADERS'
    config = root / 'collector.yaml'

    def share(count=0, source='working tree', link=False, redacted=False):
        args = () if link else ('--strict',)
        text, report = reports(release, root, hidden, int(bool(count)), 'share', 'check', *args)
        errors = [f for f in report['findings'] if f['severity'] == 'error']
        require(len(errors) == text.count('SHARE_SECRET') == int(bool(count)))
        if count:
            finding, = errors
            require(finding['id'] == 'SHARE_SECRET')
            if redacted:
                require(finding['evidencePath'] == '[redacted]' and '[redacted]' in text)
            else:
                require(finding['line'] == 2 and finding['evidencePath'] == config.name)
            require(finding['message'] == f'{count} match(es). First in {source}.' and finding['message'] in text)
        if link:
            warning, = [f for f in report['findings'] if f['id'] == 'LLMS_LINK_MISSING']
            require(warning['message'] == '[redacted]' and 'LLMS_LINK_MISSING' in text and '[redacted]' in text)

    def preflight(violations):
        code = int(bool(violations))
        text, report = reports(release, root, hidden, code, 'preflight', '--stage', 'seed')
        gate, = [g for g in report['hardGates'] if g['id'] == 'HG_SECRETS']
        require(gate['passed'] is (not violations) and gate['violations'] == violations)
        require(report['verdict'] == ('BLOCKED' if violations else 'APPROVED_FOR_PUBLISH'))
        require(gate['name'] in text and gate['details'] in text)
        require(all(entry in text for entry in violations[:3]))

    config.write_text('\n'.join([
        '', headers + '=service.name=collector,region=us-east-1',
        'signoz-ingestion-key: "${env:TOKEN}"', headers + '=Authorization=Bearer%20$TOKEN',
        headers + '=Authorization=Basic%2' + basic, 'Authorization=Bearer ' + bearer,
        headers + '=Authorization=Basic ' + 'X' * 4097 + '$ref',
        'token: ' + grafana + '0', 'signoz-ingestion-key: YOUR_INGESTION_KEY',
    ]))
    share()
    preflight([])

    config.write_text('\n'.join([
        '# Synthetic configuration', 'token: ' + grafana, '"SigNoZ-Ingestion-Key": "' + signoz + '"',
        headers + ': "region=eu,Authorization=Basic%20' + basic + '"',
        'OTEL_EXPORTER_OTLP_TRACES_HEADERS: Authorization=Bearer ' + bearer,
        headers + '=Authorization=Basic%20' + encoded,
        headers + '=Authorization=Bearer%20' + bearer + ',Authorization=Basic ' + basic,
    ]))
    share(6)
    types = ['Grafana Service Account Token', 'SigNoz Ingestion Key'] + ['OTLP Authorization Header'] * 4
    preflight([f'{config.name}:{line} ({kind})' for line, kind in enumerate(types, 2)])

    config.write_text('')
    named = root / (grafana + '.txt')
    named.write_text('signoz-ingestion-key: ' + signoz)
    share(2, redacted=True)
    preflight(['[redacted]:1 (SigNoz Ingestion Key)'])
    named.unlink()

    # The only secret is staged. A second validator echoes the earlier header out of context.
    config.write_text('# Synthetic configuration\n' + headers + '=Authorization=Bearer%20' +
                      bearer + ',Authorization=Basic%20' + encoded)
    git('add', config.name)
    config.write_text('')
    (root / 'llms.txt').write_text('# Demo\n\n> A sample project.\n\n## Docs\n\n- [Guide](' + bearer + '.md)\n')
    share(1, 'index', link=True)
    preflight([])


def pipeline(release, root):
    git = fixture(root)
    marker = 'synthetic-pipeline-value'
    names = ['.dlt/secrets.toml', '.streamlit/secrets.toml']
    names.extend('.meltano/meltano.db' + suffix for suffix in ('', '-journal', '-wal', '-shm'))

    def put(name, data):
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def check(expected=(), source='working tree'):
        args = () if expected else ('--strict',)
        text, report = reports(release, root, [marker], int(bool(expected)), 'share', 'check', *args)
        rule = 'SHARE_PRIVATE_FILE'
        hits = [f for f in report['findings'] if f['id'] == rule or f['severity'] == 'error']
        require(len(expected) == text.count(rule) == text.count('ERROR') == len(hits))
        require(sorted(f['evidencePath'] for f in hits) == sorted(expected))
        for finding in hits:
            require(finding['id'] == rule and finding['severity'] == 'error')
            require(finding['message'] == f'First in {source}.')
            require(finding['message'] in text and finding['evidencePath'] in text)

    for name in [
        '.dlt/config.toml', '.streamlit/config.toml', 'secrets.toml', 'docs/secrets.toml',
        '.dlt/secrets.toml.example', '.streamlit/secrets.toml.template', 'other.dlt/secrets.toml',
        '.streamlit/examples/secrets.toml', 'other.meltano/meltano.db', '.meltano/meltano.db-wal.bak',
        '.meltano/meltano.db-old', '.meltano/other.db', 'meltano.db',
    ]:
        put(name, marker.encode())
    check()

    # The CLI groups private paths by rule and reports only the first path.
    upper = 'portable/.DLT/SECRETS.TOML'
    put(upper, marker.encode())
    check([upper])
    (root / upper).unlink()
    ignore = root / '.gitignore'
    for name in names:
        nested = 'apps/demo/' + name
        for path, data in [(name, b''), (nested, b'[broken\n' + marker.encode()),
                           (nested, marker.encode() * 50000)]:
            put(path, data)
            check([path])
            (root / path).unlink()

        ignore.write_text('.dlt/\n.streamlit/\n.meltano/\n')
        header = 'SQLite format 3\0' if '.meltano/' in name else '[demo]\nvalue = '
        put(nested, (header + '"' + marker + '"').encode())
        check()
        git('add', '-f', '--', nested)
        (root / nested).unlink()
        check([nested], 'index')
        git('commit', '-qm', 'Synthetic pipeline snapshot')
        git('rm', '--cached', '--', nested)
        check([nested], 'HEAD')
        git('commit', '-qm', 'Clear synthetic snapshot')
        ignore.unlink()
