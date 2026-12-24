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
    require(len(tag) <= 65 and SHA.fullmatch(sha) and type(row['id']) is int)
    return dict(tag=tag, sha=sha, release=row['id'])


def context(tag):
    require(TAG.fullmatch(tag) and len(tag) <= 65)
    version = tuple(map(int, tag[1:].split('.')))
    return (COMBINED if version >= (0, 16, 0) else PREFIX) + tag


def identity(item):
    return f"{item['release']}@{item['sha']}"


def pending(releases, receipts):
    done = {}
    for status in receipts:
        key = status['context']
        if key.startswith((PREFIX, COMBINED)) and status['state'] == 'success':
            require(done.setdefault(key, status['description']) == status['description'])
    queue = {}
    for row in releases:
        item = candidate(row)
        if item is None:
            continue
        tag = item['tag']
        # Preserve the original identity check even during a contract upgrade.
        if PREFIX + tag in done:
            require(done[PREFIX + tag] == identity(item))
        key = context(tag)
        if key in done:
            require(done[key] == identity(item))
        else:
            require(queue.setdefault(tag, item) == item)
    return list(queue.values())[:16]


def verify(item):
    tag, sha = item['tag'], item['sha']
    require(TAG.fullmatch(tag) and SHA.fullmatch(sha))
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
        verify(item)
        run = os.environ['GITHUB_RUN_ID']
        require(run.isdecimal())
        result = api(f'{LAB}/statuses/{ANCHOR}', '-f', 'state=success',
                     '-f', 'context=' + context(item['tag']), '-f', 'description=' + identity(item),
                     '-f', f'target_url=https://github.com/{LAB}/actions/runs/{run}')
        require(result['state'] == 'success' and result['description'] == identity(item)
                and result['context'] == context(item['tag']))
        print('Validated ' + item['tag'])
    else:
        raise SystemExit('Unknown operation.')


if __name__ == '__main__':
    main(sys.argv[1])
