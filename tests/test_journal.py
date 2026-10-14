import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import journal

FIXTURE = journal.ROOT / 'examples/2000-01-15.json'


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(FIXTURE.read_text())

    def invalid(self, edit):
        edit(self.record)
        with self.assertRaises(ValueError):
            journal.validate(self.record)

    def test_fixture(self):
        journal.validate(self.record)

    def test_unknown_field(self):
        self.invalid(lambda r: r.update(raw_conversation='forbidden field'))

    def test_bad_date(self):
        self.invalid(lambda r: r.update(date='2000-02-30'))

    def test_naive_timestamp(self):
        self.invalid(lambda r: r.update(last_updated='2000-01-15T17:00:00'))

    def test_duplicate_ids(self):
        self.invalid(lambda r: r['sources'].append(copy.deepcopy(r['sources'][0])))

    def test_dangling_evidence(self):
        self.invalid(lambda r: r['activities'][0].update(source_ids=['missing:source']))

    def test_verified_requires_note(self):
        self.invalid(lambda r: r['activities'][0].update(evidence_class='independently_verified'))

    def test_authority_requires_evidence(self):
        self.invalid(lambda r: r['activities'][0]['authority'].update(status='explicitly_authorized'))

    def test_missing_locator_requires_limitation(self):
        self.invalid(lambda r: r['sources'][0].update(message_id=None, locator_limitation=None))

    def test_revision_gap(self):
        self.invalid(lambda r: r.update(revision=2))

    def test_no_complete_coverage_claim(self):
        self.invalid(lambda r: r['coverage'].update(complete_chat_coverage_claimed=True))

    def test_complete_is_not_exhaustive(self):
        self.record['status'] = 'complete'
        journal.validate(self.record)

    def test_utc_date_uses_new_york(self):
        # 01:00 UTC on Jan 16 is Jan 15 locally.
        self.record['activities'][0]['occurred_at'] = '2000-01-16T01:00:00Z'
        self.record['last_updated'] = '2000-01-16T02:00:00Z'
        self.record['revisions'][0]['updated_at'] = self.record['last_updated']
        journal.validate(self.record)
        self.record['activities'][0]['occurred_at'] = '2000-01-15T01:00:00Z'
        with self.assertRaises(ValueError):
            journal.validate(self.record)

    def test_dst_boundary(self):
        r = self.record
        r.update(date='2026-03-08', id='journal:2026-03-08', last_updated='2026-03-09T03:59:59Z')
        r['revisions'][0]['updated_at'] = r['last_updated']
        for section in journal.SECTIONS:
            for c in r[section]:
                c['occurred_at'] = '2026-03-08T07:00:00Z'
        journal.validate(r)
        r['activities'][0]['occurred_at'] = '2026-03-08T04:59:59Z'
        with self.assertRaises(ValueError):
            journal.validate(r)

    def test_unknown_time_requires_limitation(self):
        self.invalid(lambda r: r['activities'][0].update(occurred_at=None))

    def test_unknown_time_with_limitation(self):
        self.record['activities'][0].update(occurred_at=None, timestamp_limitation='Operator supplied day only.')
        journal.validate(self.record)

    def test_supplied_entry_and_summary(self):
        path = journal.ROOT / 'entries/2026-10-14.json'
        record = journal.load_records([path])[0]
        self.assertFalse(record['synthetic'])
        self.assertEqual(path.with_suffix('.md').read_text(), journal.summary(record))
        sentinels = [s for s in record['sources'] if s['message_id'].startswith('Sentinel_')]
        self.assertEqual(len(sentinels), 3)
        self.assertTrue(all(s['url'] is None for s in sentinels))
        self.assertEqual(record['outcomes'], [])

    def test_fixture_requires_opt_in(self):
        with self.assertRaises(ValueError):
            journal.load_records([FIXTURE])
        self.assertEqual(len(journal.load_records([FIXTURE], True)), 1)

    def test_duplicate_date_and_filename(self):
        with self.assertRaises(ValueError):
            journal.load_records([FIXTURE, FIXTURE], True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'wrong.json'
            path.write_text(json.dumps(self.record))
            with self.assertRaises(ValueError):
                journal.load_records([path], True)

    def test_summary_is_derived(self):
        self.assertEqual(FIXTURE.with_suffix('.md').read_text(), journal.summary(self.record))
        self.assertIn('SYNTHETIC FIXTURE', journal.summary(self.record))

    def test_rebuild_removes_stale_rows_and_preserves_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'journal.sqlite'
            journal.build_index([self.record], path)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM claims').fetchone()[0], 2)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM edges').fetchone()[0], 2)
            before = path.read_bytes()
            bad = copy.deepcopy(self.record)
            bad['revision'] = 3
            with self.assertRaises(ValueError):
                journal.build_index([bad], path)
            self.assertEqual(path.read_bytes(), before)
            journal.build_index([], path)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM days').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
