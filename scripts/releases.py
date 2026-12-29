"""Discover published RepoKeel builds and record successful external probes."""
# Author: Marcos de Castro
# X/Twitter: @oMarcosdeCastro
import json
import os
import re
import subprocess
import sys

UPSTREAM = 'omarcosdecastro/repokeel'
LAB = 'omarcosdecastro/repokeel-codeql-validation'
# Stable status namespace independent of changes to the test workflow.
ANCHOR = 'f61998280ac5f838dad0f4597c2b42035c6c4884'
START = '2026-12-22T17:38:27Z'
PREFIX = 'repokeel/coverage/'
COMBINED = 'repokeel/coverage-codemap/'
CONTRACT = 'repokeel/release-contract-v18/'
SHARING = 'repokeel/sharing-v20/'
PIPELINE = 'repokeel/pipeline-v21/'
MAP = 'repokeel/map-snapshot-v22/'
PREFIXES = (PREFIX, COMBINED, CONTRACT, SHARING, PIPELINE, MAP)
RUNS = f'https://github.com/{LAB}/actions/runs/'
RUN_URL = re.compile(re.escape(RUNS) + r'[1-9][0-9]{0,19}')
TAG = re.compile(r'v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)')
SHA = re.compile('[a-f0-9]{40}')


def require(ok):
    if not ok:
        raise SystemExit('Release identity or receipt check failed.')


def api(path, *args):
    process = subprocess.run(['gh', 'api', 'repos/' + path, *args],
                             capture_output=True, timeout=45)
    require(process.returncode == 0)
    return json.loads(process.stdout)


def pages(path):
    for page in range(1, 101):
        rows = api(f'{path}?per_page=100&page={page}')
        require(isinstance(rows, list))
        yield from rows
        if len(rows) < 100:
            return
    raise SystemExit('Pagination limit reached.')


def candidate(row):
    tag = row['tag_name']
    if row['draft'] or row['prerelease'] or not TAG.fullmatch(tag):
        return None
    if row['published_at'] < START:
        return None
    sha = row['target_commitish']
    require(len(tag) <= 65 and SHA.fullmatch(sha) and type(row['id']) is int and row['id'] > 0)
    return dict(tag=tag, sha=sha, release=row['id'])


def version(tag):
    require(isinstance(tag, str) and len(tag) <= 65 and TAG.fullmatch(tag))
    return tuple(map(int, tag[1:].split('.')))


def requires_v18(tag):
    return version(tag) >= (0, 18, 0)


def requires_v20(tag):
    return version(tag) >= (0, 20, 0)


def requires_v21(tag):
    return version(tag) >= (0, 21, 0)


def requires_v22(tag):
    return version(tag) >= (0, 22, 0)


def context(tag):
    return (COMBINED if version(tag) >= (0, 16, 0) else PREFIX) + tag


def contexts(tag):
    # Write the newest contract first and the compatibility status last.
    extensions = ((MAP, requires_v22), (PIPELINE, requires_v21),
                  (SHARING, requires_v20), (CONTRACT, requires_v18))
    return tuple(prefix + tag for prefix, required in extensions if required(tag)) + (context(tag),)


def distinct_ids(statuses):
    ids = [s.get('id') for s in statuses]
    return all(type(i) is int and i > 0 for i in ids) and len(set(ids)) == len(ids)


def trusted(status):
    creator = status.get('creator')
    return (isinstance(creator, dict) and creator.get('login') == 'github-actions[bot]'
            and creator.get('type') == 'Bot'
            and type(creator.get('id')) is int and creator['id'] == 41898282)


def identity(item):
    return f"{item['release']}@{item['sha']}"


def pending(releases, receipts):
    latest, identities = {}, {}
    for status in receipts:
        key = status['context']
        if not key.startswith(PREFIXES):
            continue
        # The statuses endpoint returns newest first. Never fall back to an older pass.
        latest.setdefault(key, status)
        if status['state'] == 'success' and trusted(status):
            require(identities.setdefault(key, status['description']) == status['description'])
    queue = {}
    for row in releases:
        item = candidate(row)
        if item is None:
            continue
        tag = item['tag']
        # Keep historical identity checks even across contract upgrades.
        for prefix in PREFIXES:
            if prefix + tag in identities:
                require(identities[prefix + tag] == identity(item))
        statuses = [latest.get(key, {}) for key in contexts(tag)]
        done = all(trusted(s) and s['state'] == 'success' for s in statuses)
        if done and requires_v18(tag):
            url = statuses[0].get('target_url')
            done = (isinstance(url, str) and RUN_URL.fullmatch(url)
                    and all(s.get('target_url') == url for s in statuses[1:]))
        if done and requires_v22(tag):
            done = distinct_ids(statuses)
        if not done:
            require(queue.setdefault(tag, item) == item)
    return list(queue.values())[:16]


def verify(item):
    tag, sha = item['tag'], item['sha']
    require(type(item['release']) is int and item['release'] > 0
            and len(tag) <= 65 and TAG.fullmatch(tag) and SHA.fullmatch(sha))
    require(candidate(api(f'{UPSTREAM}/releases/tags/{tag}')) == item)
    obj = api(f'{UPSTREAM}/git/ref/tags/{tag}')['object']
    require(obj['type'] == 'commit' and obj['sha'] == sha)
    comparison = api(f'{UPSTREAM}/compare/{sha}...main')
    require(comparison['merge_base_commit']['sha'] == sha)


def main(mode):
    require(os.environ['GITHUB_REPOSITORY'] == LAB and os.environ['GITHUB_REF'] == 'refs/heads/main')
    if mode == 'discover':
        jobs = pending(pages(UPSTREAM + '/releases'), pages(f'{LAB}/commits/{ANCHOR}/statuses'))
        for job in jobs:
            verify(job)
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print('jobs=' + json.dumps(jobs, separators=(',', ':')), file=out)
        print(f'Pending releases: {len(jobs)}')
    elif mode == 'record':
        item = json.loads(os.environ['BUILD'])
        if requires_v18(item['tag']):
            proof = item['tag'] + '@' + item['sha']
            require(os.environ.get('PROBE_PROOF') == proof)
            if requires_v20(item['tag']):
                require(os.environ.get('SHARING_PROOF') == 'sharing-v20:' + proof)
            if requires_v21(item['tag']):
                require(os.environ.get('PIPELINE_PROOF') == 'pipeline-v21:' + proof)
            if requires_v22(item['tag']):
                require(os.environ.get('MAP_PROOF') == 'map-snapshot-v22:' + proof)
        verify(item)
        url = RUNS + os.environ['GITHUB_RUN_ID']
        require(RUN_URL.fullmatch(url))
        written = []
        for key in contexts(item['tag']):
            result = api(f'{LAB}/statuses/{ANCHOR}', '-f', 'state=success',
                         '-f', 'context=' + key, '-f', 'description=' + identity(item),
                         '-f', 'target_url=' + url)
            require(trusted(result) and result['state'] == 'success'
                    and result['description'] == identity(item)
                    and result['context'] == key and result.get('target_url') == url)
            written.append(result)
            if requires_v22(item['tag']):
                require(distinct_ids(written))
        print('Validated ' + item['tag'])
    else:
        raise SystemExit('Unknown operation.')


if __name__ == '__main__':
    main(sys.argv[1])
