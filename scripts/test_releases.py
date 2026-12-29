# Author: Marcos de Castro
# X/Twitter: @oMarcosdeCastro
import os
import runpy
import json
from subprocess import CompletedProcess
import unittest
from pathlib import Path
from unittest.mock import patch

module = runpy.run_path(str(Path(__file__).with_name('releases.py')))
pending, verify = module['pending'], module['verify']
row = dict(tag_name='v0.14.0', draft=False, prerelease=False, published_at=module['START'],
           id=1, target_commitish='a' * 40)
item = module['candidate'](row)
bot = dict(login='github-actions[bot]', type='Bot', id=41898282)
url = 'https://github.com/omarcosdecastro/repokeel-codeql-validation/actions/runs/42'
receipt = dict(context=module['PREFIX'] + item['tag'], state='success',
               description=module['identity'](item), creator=bot, target_url=url)
release18 = dict(row, tag_name='v0.18.0')
combined = dict(receipt, context='repokeel/coverage-codemap/v0.18.0')
contract = dict(receipt, context='repokeel/release-contract-v18/v0.18.0')
release20 = dict(row, tag_name='v0.20.0')
sharing20 = dict(receipt, context='repokeel/sharing-v20/v0.20.0')
contract20 = dict(receipt, context='repokeel/release-contract-v18/v0.20.0')
combined20 = dict(receipt, context='repokeel/coverage-codemap/v0.20.0')
triple = [sharing20, contract20, combined20]


release21 = dict(row, tag_name='v0.21.0')
pipeline = dict(receipt, context='repokeel/pipeline-v21/v0.21.0')
four = [pipeline] + [dict(r, context=r['context'].replace('v0.20.0', 'v0.21.0')) for r in triple]
release22 = dict(row, tag_name='v0.22.0')
snapshot = dict(receipt, context='repokeel/map-snapshot-v22/v0.22.0')
five = [snapshot] + [dict(r, context=r['context'].replace('v0.21.0', 'v0.22.0')) for r in four]


class Releases(unittest.TestCase):
    def test_pipeline_and_map_backfill(self):
        for tag in ('v0.21.0', 'v0.21.99', 'v0.22.0', 'v0.100.0', 'v1.0.0'):
            release = dict(row, tag_name=tag)
            required = four if tag.startswith('v0.21.') else five
            statuses = [dict(r, id=i, context=r['context'].rsplit('/', 1)[0] + '/' + tag)
                        for i, r in enumerate(required, 1)]
            self.assertEqual(pending([release], statuses), [])
            for i, status in enumerate(statuses):
                rest = statuses[:i] + statuses[i+1:]
                self.assertEqual(pending([release], rest), [module['candidate'](release)])
                for change in (dict(target_url=url+'1'), dict(creator=None), dict(state='failure')):
                    self.assertTrue(pending([release], [dict(status, **change)] + statuses))
                with self.assertRaises(SystemExit):
                    pending([release], statuses + [dict(status, description='drift')])

    def test_snapshot_receipts_have_distinct_ids_and_one_run(self):
        records = [dict(s, id=i) for i, s in enumerate(five, 1)]
        for change in (dict(id=2), dict(id=None), dict(id=True), dict(id=0),
                       dict(target_url=url+'1'), dict(state='pending'), dict(creator=None)):
            self.assertTrue(pending([release22], [dict(records[0], **change)] + records))
        self.assertEqual(pending([release22], records + [dict(records[0], state='failure')]), [])

    def test_snapshot_proof_required_before_writes(self):
        main = module['main']
        proof = 'v0.22.0@' + 'a'*40
        env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'], GITHUB_REF='refs/heads/main',
                   BUILD=json.dumps(module['candidate'](release22)), PROBE_PROOF=proof,
                   SHARING_PROOF='sharing-v20:' + proof, PIPELINE_PROOF='pipeline-v21:' + proof,
                   MAP_PROOF='map-snapshot-v22:' + proof)
        for key in ('PROBE_PROOF', 'SHARING_PROOF', 'PIPELINE_PROOF', 'MAP_PROOF'):
            for bad in (None, '', 'other:' + proof, env[key] + 'x', env[key].replace('0.22.', '0.21.'), env[key][:-1] + 'b'):
                invalid = env.copy()
                if bad is None:
                    del invalid[key]
                else:
                    invalid[key] = bad
                with patch.dict(os.environ, invalid, clear=True), patch.dict(
                        main.__globals__, api=lambda *_: self.fail('Unexpected API call')):
                    with self.assertRaises(SystemExit):
                        main('record')

        # Stop at the second response if GitHub repeats the first status ID.
        answers = iter(dict(s, id=1) for s in five[:2])
        with patch.dict(os.environ, env, clear=True), patch.dict(
                main.__globals__, api=lambda *_: next(answers), verify=lambda _: None):
            with self.assertRaises(SystemExit):
                main('record')
            self.assertIsNone(next(answers, None))

    def test_pipeline_proof_required_before_writes(self):
        main = module['main']
        proof = 'v0.21.0@' + 'a'*40
        env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'], GITHUB_REF='refs/heads/main',
                   BUILD=json.dumps(module['candidate'](release21)), PROBE_PROOF=proof,
                   SHARING_PROOF='sharing-v20:' + proof, PIPELINE_PROOF='pipeline-v21:' + proof)
        for key in ('PROBE_PROOF', 'SHARING_PROOF', 'PIPELINE_PROOF'):
            for bad in ('', env[key] + 'x', env[key].replace('0.21.', '0.20.'), env[key][:-1] + 'b'):
                with patch.dict(os.environ, dict(env, **{key: bad}), clear=True), patch.dict(
                        main.__globals__, api=lambda *_: self.fail('Unexpected API call')):
                    with self.assertRaises(SystemExit):
                        main('record')

    def test_sharing_upgrade_and_backfill(self):
        for tag in ('v0.19.99', 'v0.20.0', 'v0.20.999'):
            release = dict(row, tag_name=tag)
            statuses = [dict(r, context=r['context'].replace('v0.20.0', tag)) for r in triple]
            expected = [] if tag == 'v0.19.99' else [module['candidate'](release)]
            self.assertEqual(pending([release], statuses[1:]), expected)
            self.assertEqual(pending([release], statuses), [])
        for i in range(3):
            rest = triple[:i] + triple[i+1:]
            self.assertEqual(pending([release20], rest), [module['candidate'](release20)])
            for change in (dict(target_url=url+'1'), dict(creator=None), dict(state='failure')):
                self.assertTrue(pending([release20], [dict(triple[i], **change)] + triple))
            with self.assertRaises(SystemExit):
                pending([release20], triple + [dict(triple[i], description='drift')])

    def test_sharing_proof_is_distinct_and_bound_to_build(self):
        main = module['main']
        env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'],
                   GITHUB_REF='refs/heads/main', BUILD=json.dumps(module['candidate'](release20)))
        proof = 'v0.20.0@' + 'a'*40
        for legacy, sharing in [('', 'sharing-v20:' + proof), (proof, ''), (proof, proof),
                                (proof, 'sharing-v20:v0.20.1@' + 'a'*40),
                                (proof, 'sharing-v20:v0.20.0@' + 'b'*40)]:
            with patch.dict(os.environ, dict(env, PROBE_PROOF=legacy, SHARING_PROOF=sharing), clear=True), \
                    patch.dict(main.__globals__, api=lambda *_: self.fail('Unexpected API call')):
                with self.assertRaises(SystemExit):
                    main('record')

    def test_sharing_rejects_false_pass_and_disclosure(self):
        probe = runpy.run_path(str(Path(__file__).with_name('sharing.py')))
        def simulate(pair):
            responses = iter(pair)

            def command(args, *, stdout, stderr, **kwargs):
                code, data, error = next(responses)
                stdout.write(data)
                stderr.write(error)
                return CompletedProcess(args, code)
            return command

        text, valid = (1, b'blocked', b''), (1, b'{}', b'')
        bad_channels = [(0, b'{}', b''), (1, b'{}', b'unexpected'),
                        (1, b'{"leak":"synthetic-value"}', b'')]
        invalid_json = [(1, data, b'') for data in (b'', b'{', b'{"id":1,"id":2}')]
        pairs = [(bad, valid) for bad in bad_channels] + [(text, bad) for bad in bad_channels + invalid_json]
        for pair in pairs:
            with patch('subprocess.run', side_effect=simulate(pair)), self.assertRaises(ValueError):
                probe['reports'](Path('release'), Path('fixture'), ['synthetic-value'], 1, 'preflight')

    def test_private_error_channel(self):
        probe = runpy.run_path(str(Path(__file__).with_name('release_contract.py')))

        def check(code=2, out=b'', err=b'{"error":"invalid"}'):
            def command(args, *, stdout, stderr, env, **kwargs):
                self.assertNotIn('GITHUB_OUTPUT', env)
                self.assertNotIn('GH_TOKEN', env)
                stdout.write(out)
                stderr.write(err)
                return CompletedProcess(args, code)

            with patch('subprocess.run', side_effect=command):
                return probe['cli'](Path('release'), Path('fixture'), 2, 'map', expected_stderr=True)

        self.assertEqual(check(), '{"error":"invalid"}')
        for change in (dict(code=0), dict(out=b'unexpected'), dict(err=b''),
                       dict(err=b'fixture'), dict(err=b'release'), dict(err=b'\xff'),
                       dict(err=probe['MARK'].encode()), dict(err=b'x' * (2 ** 20 + 1))):
            with self.assertRaises(ValueError):
                check(**change)

    def test_contract_upgrade(self):
        for tag in ['v0.16.0', 'v0.16.1', 'v0.17.9']:
            release = dict(row, tag_name=tag)
            old = dict(receipt, context=module['PREFIX'] + tag)
            new = dict(receipt, context=module['COMBINED'] + tag)
            self.assertEqual(pending([release], [old]), [module['candidate'](release)])
            self.assertEqual(pending([release], [old, new]), [])
            self.assertTrue(pending([release], [old, dict(new, state='failure')]))
            for record in (old, new):
                with self.assertRaises(SystemExit):
                    pending([release], [dict(record, description='drift')])

    def test_contract_version(self):
        for tag in ('v0.0.0', 'v0.17.999'):
            self.assertIs(module['requires_v18'](tag), False)
        for tag in ('v0.18.0', 'v0.19.99', 'v0.100.0', 'v1.0.0'):
            self.assertIs(module['requires_v18'](tag), True)
            self.assertEqual(module['context'](tag), 'repokeel/coverage-codemap/' + tag)
            pair = [dict(r, context=r['context'].replace('v0.18.0', tag)) for r in (combined, contract)]
            release = dict(row, tag_name=tag)
            self.assertTrue(pending([release], pair[:1]))
            if tag in ('v0.100.0', 'v1.0.0'):
                self.assertTrue(pending([release], pair))
                pair.append(dict(receipt, context='repokeel/sharing-v20/' + tag))
                self.assertTrue(pending([release], pair))
                pair.append(dict(receipt, context='repokeel/pipeline-v21/' + tag))
                self.assertTrue(pending([release], pair))
                pair.append(dict(receipt, context='repokeel/map-snapshot-v22/' + tag))
                pair = [dict(r, id=i) for i, r in enumerate(pair, 1)]
            self.assertEqual(pending([release], pair), [])
        for tag in ('', None, 'v0.018.0', 'v0.18.0-beta', 'v0.18.' + '9' * 80):
            with self.assertRaises(SystemExit):
                module['requires_v18'](tag)

    def test_current_matching_pair(self):
        for first, second in ((contract, combined), (combined, contract)):
            self.assertTrue(pending([release18], [first]))
            self.assertTrue(pending([release18], [first, dict(second, target_url=url+'1')]))
            for state in ('failure', 'error', 'pending'):
                stale = dict(first, state=state)
                self.assertTrue(pending([release18], [stale, first, second]))
                self.assertEqual(pending([release18], [first, second, stale]), [])
            for description in ('2@' + 'a'*40, '1@' + 'b'*40):
                with self.assertRaises(SystemExit):
                    pending([release18], [first, second, dict(first, description=description)])
        for bad in (None, '', url.replace('github.com', 'example.org'), url.replace('42', '0'),
                    url.replace('validation', 'other'), url+'?x', url+'0'*100):
            self.assertTrue(pending([release18], [dict(r, target_url=bad) for r in (contract, combined)]))

    def test_only_actions_receipts(self):
        for creator in (None, {}, dict(bot, id=7), dict(bot, id=41898282.0),
                        dict(bot, type='User'), dict(bot, login='other')):
            self.assertTrue(pending([row], [dict(receipt, creator=creator)]))
            for first, second in ((contract, combined), (combined, contract)):
                self.assertTrue(pending([release18], [dict(first, creator=creator), second]))

    def test_record_roundtrip(self):
        main = module['main']
        for release, expected in ((row, [receipt]), (release18, [contract, combined]), (release20, triple),
                                  (release21, four), (release22, five)):
            build = module['candidate'](release)
            env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'],
                       GITHUB_REF='refs/heads/main', BUILD=json.dumps(build))
            if release in (release18, release20, release21, release22):
                env['PROBE_PROOF'] = build['tag'] + '@' + build['sha']
            if release in (release20, release21, release22):
                env['SHARING_PROOF'] = 'sharing-v20:' + env['PROBE_PROOF']
            if release in (release21, release22):
                env['PIPELINE_PROOF'] = 'pipeline-v21:' + env['PROBE_PROOF']
            if release == release22:
                env['MAP_PROOF'] = 'map-snapshot-v22:' + env['PROBE_PROOF']
            written = []

            def post(path, *args):
                self.assertEqual(path, module['LAB'] + '/statuses/' + module['ANCHOR'])
                result = dict(field.split('=', 1) for field in args[1::2])
                written.append(dict(result, creator=bot, id=len(written)+1))
                return written[-1]

            with patch.dict(os.environ, env), patch('builtins.print'), \
                    patch.dict(main.__globals__, api=post, verify=lambda _: None):
                main('record')
                expected = [dict(r, id=i) for i, r in enumerate(expected, 1)]
                self.assertEqual(written, expected)
                self.assertEqual(pending([release], written), [])
                self.assertTrue(pending([release], written[:-1]))
                for bad in ('', '0', '42/1', '1'*100):
                    os.environ['GITHUB_RUN_ID'] = bad
                    with self.assertRaises(SystemExit):
                        main('record')
                self.assertEqual(written, expected)

    def test_missing_or_mismatched_probe_never_writes(self):
        main = module['main']
        env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'],
                   GITHUB_REF='refs/heads/main', BUILD=json.dumps(module['candidate'](release18)))
        for proof in (None, '', 'v0.17.0@' + 'a'*40, 'v0.18.0@' + 'b'*40):
            with patch.dict(os.environ, env, clear=True), patch.dict(
                    main.__globals__, api=lambda *_: self.fail('Unexpected API call')):
                if proof is not None:
                    os.environ['PROBE_PROOF'] = proof
                with self.assertRaises(SystemExit):
                    main('record')

    def test_record_checks_response(self):
        main = module['main']
        env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'],
                   GITHUB_REF='refs/heads/main', BUILD=json.dumps(module['candidate'](release18)))
        env['PROBE_PROOF'] = 'v0.18.0@' + 'a' * 40
        for change in (dict(creator=None), dict(target_url=url+'1'), dict(state='failure'),
                       dict(description='other'), dict(context='other')):
            responses = iter([contract, dict(combined, **change)])
            with patch.dict(os.environ, env), patch.dict(main.__globals__, api=lambda *_: next(responses),
                                                         verify=lambda _: None), self.assertRaises(SystemExit):
                main('record')

    def test_reject_false_pass_and_disclosure(self):
        probe = runpy.run_path(str(Path(__file__).with_name('codemap.py')))
        expected = dict(repo='.', exists=True, valid=False, stale=True)
        good = json.dumps(expected).encode()
        for code, out, err in [(0, good, b''), (1, good, b'diagnostic'),
                               (1, b'', b''), (1, good + good, b''),
                               (1, good.replace(b'false', b'0'), b''),
                               (1, good.replace(b'"."', b'"/example"'), b''),
                               (1, b'{"repo":"hidden",' + good[1:], b''),
                               (1, json.dumps(dict(expected, error='detail')).encode(), b'')]:
            with self.assertRaises(ValueError):
                probe['validate'](CompletedProcess([], code, out, err), 1, expected)

    def test_eligibility(self):
        exclusions = [dict(draft=True), dict(prerelease=True), dict(tag_name='v1.0.0-beta'),
                      dict(tag_name=''), dict(tag_name='v1.0.0\n'), dict(published_at='2025-01-01T00:00:00Z')]
        self.assertEqual(pending([dict(row, **v) for v in exclusions], []), [])

    def test_backlog(self):
        next_row = dict(row, tag_name='v0.14.1', id=2)
        self.assertEqual(pending([next_row, row, row], []), [module['candidate'](next_row), item])
        self.assertEqual(pending([row, next_row], [receipt]), [module['candidate'](next_row)])

    def test_only_success_skips(self):
        self.assertEqual(pending([row], [receipt]), [])
        self.assertEqual(pending([row], [dict(receipt, state='failure')]), [item])

    def test_refuse_drift(self):
        for change in [dict(id=2), dict(target_commitish='b'*40), dict(target_commitish='main'),
                       dict(tag_name='v1.0.' + '1'*80)]:
            with self.assertRaises(SystemExit):
                pending([dict(row, **change)], [receipt])

    def test_record_requires_integer_release_id(self):
        for bad in (True, 1.0, 0, -1):
            with self.assertRaises(SystemExit):
                module['candidate'](dict(release22, id=bad))
            with patch.dict(verify.__globals__, api=lambda *_: self.fail('unexpected API call')):
                with self.assertRaises(SystemExit):
                    verify(dict(item, release=bad))

    def test_tag_and_main(self):
        for tag, ancestor, ok in [('a', 'a', True), ('b', 'a', False), ('a', 'b', False)]:
            responses = iter([row, dict(object=dict(type='commit', sha=tag*40)),
                              dict(merge_base_commit=dict(sha=ancestor*40))])
            with patch.dict(verify.__globals__, api=lambda *_: next(responses)):
                if ok:
                    verify(item)
                else:
                    with self.assertRaises(SystemExit):
                        verify(item)


if __name__ == '__main__':
    unittest.main()
