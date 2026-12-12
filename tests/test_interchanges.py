import csv
from pathlib import Path
import unittest


class InterchangeReview(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'interchanges' / 'nus-lta.csv'
        with path.open(encoding='utf-8', newline='') as source:
            reader = csv.reader(source, strict=True)
            self.assertEqual(next(reader), ['nus_stop', 'lta_stop', 'review'])
            self.rows = list(reader)

    def test_unique_stops_and_valid_review_states(self):
        self.assertTrue(self.rows)
        seen = set()
        for stop, lta, state in self.rows:
            with self.subTest(stop=stop):
                self.assertRegex(stop, r'^[A-Z0-9]+(?:-[A-Z0-9]+)*$')
                self.assertNotIn(stop, seen)
                seen.add(stop)
                if state in {'candidate', 'check_stand'}:
                    self.assertRegex(lta, r'^[0-9]{5}$')
                else:
                    self.assertIn(state, {'unpaired', 'unresolved'})
                    self.assertEqual(lta, '')

    def test_opposite_stands_are_not_merged(self):
        links = {stop: lta for stop, lta, _ in self.rows if lta}
        for stop, lta in links.items():
            self.assertNotEqual(links.get(stop + '-OPP'), lta, stop)
