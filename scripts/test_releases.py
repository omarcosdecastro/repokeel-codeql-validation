# Author: Marcos de Castro
# X/Twitter: @oMarcosdeCastro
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
receipt = dict(context=module['PREFIX'] + item['tag'], state='success', description=module['identity'](item))


class Releases(unittest.TestCase):
    def test_contract_upgrade(self):
        for tag in ['v0.16.0', 'v0.16.1', 'v0.100.0', 'v1.0.0']:
            release = dict(row, tag_name=tag)
            old = dict(receipt, context=module['PREFIX'] + tag)
            new = dict(receipt, context=module['COMBINED'] + tag)
            self.assertEqual(pending([release], [old]), [module['candidate'](release)])
            self.assertEqual(pending([release], [old, new]), [])
            self.assertTrue(pending([release], [old, dict(new, state='failure')]))
            for record in (old, new):
                with self.assertRaises(SystemExit):
                    pending([release], [dict(record, description='drift')])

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
