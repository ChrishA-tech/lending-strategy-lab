import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot = (ROOT / 'data/benchmark.js').read_text().strip()
        cls.data = json.loads(snapshot.removeprefix('const BENCHMARK = ').removesuffix(';'))

    def test_quality_audit_reconciles(self):
        audit = self.data['audit']
        self.assertEqual(audit['sourceRows'], audit['eligibleRows'] +
                         audit['excludedInvalid'] + audit['excludedImmature'])

    def test_aggregation_reconciles(self):
        self.assertEqual(sum(x['count'] for x in self.data['bands']), self.data['test'])
        self.assertEqual(sum(x['count'] for x in self.data['vintages']), self.data['test'])
        self.assertEqual([x['quarter'] for x in self.data['vintages']], ['2020Q1', '2020Q2'])

    def test_cumulative_curves(self):
        for vintage in self.data['vintages']:
            for key in ('actual', 'predicted', 'baseline'):
                values = vintage[key]
                self.assertEqual(len(values), 12)
                self.assertEqual(values, sorted(values))
                self.assertTrue(all(0 <= value <= 1 for value in values))
