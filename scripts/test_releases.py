# Author: Marcos de Castro
# X/Twitter: @oMarcosdeCastro
import runpy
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
