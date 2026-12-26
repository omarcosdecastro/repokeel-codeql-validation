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


class Releases(unittest.TestCase):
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
        for tag in ('v0.18.0', 'v0.100.0', 'v1.0.0'):
            self.assertIs(module['requires_v18'](tag), True)
            self.assertEqual(module['context'](tag), 'repokeel/coverage-codemap/' + tag)
            pair = [dict(r, context=r['context'].replace('v0.18.0', tag)) for r in (combined, contract)]
            release = dict(row, tag_name=tag)
            self.assertTrue(pending([release], pair[:1]))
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
        for release, expected in ((row, [receipt]), (release18, [contract, combined])):
            build = module['candidate'](release)
            env = dict(GITHUB_RUN_ID='42', GITHUB_REPOSITORY=module['LAB'],
                       GITHUB_REF='refs/heads/main', BUILD=json.dumps(build))
            if release == release18:
                env['PROBE_PROOF'] = build['tag'] + '@' + build['sha']
            written = []

            def post(path, *args):
                self.assertEqual(path, module['LAB'] + '/statuses/' + module['ANCHOR'])
                result = dict(field.split('=', 1) for field in args[1::2])
                written.append(dict(result, creator=bot))
                return written[-1]

            with patch.dict(os.environ, env), patch('builtins.print'), \
                    patch.dict(main.__globals__, api=post, verify=lambda _: None):
                main('record')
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
        for bad in (True, 1.0):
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
