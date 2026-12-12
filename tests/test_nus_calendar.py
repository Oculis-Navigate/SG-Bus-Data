import datetime as dt
import json
import unittest

from tools.nus_calendar import BASELINE, compare


class AcademicDates(unittest.TestCase):
    def setUp(self):
        self.starts = json.loads(BASELINE.read_bytes())['starts']
        self.feed = {key: {str(i): {'start': list(map(int, date.split('-')))}
                           for i, date in enumerate(dates, 1)} for key, dates in self.starts.items()}
        self.year = int(max(self.starts)[:4]) + 1
        self.june = dt.date(self.year, 6, 30)

    def test_existing_year_correction(self):
        self.assertEqual(compare(self.starts, self.feed, self.june), self.starts)
        self.feed[max(self.starts)]['2']['start'][2] += 7
        self.assertNotEqual(compare(self.starts, self.feed, self.june), self.starts)

    def test_july_requires_rollover(self):
        july = dt.date(self.year, 7, 1)
        with self.assertRaisesRegex(ValueError, 'Missing academic year'):
            compare(self.starts, self.feed, july)
        key = f'{self.year}/{self.year + 1}'
        self.feed[key] = {}
        for i, month in enumerate([8, 1, 5, 6], 1):
            day = dt.date(self.year + int(i > 1), month, 1)
            self.feed[key][str(i)] = {'start': [day.year, month, 1 + (-day.weekday()) % 7]}
        self.assertIn(key, compare(self.starts, self.feed, july))

    def test_reject_invalid_order_and_partial_data(self):
        semesters = self.feed[max(self.starts)]
        semesters['3'] = semesters['2']
        with self.assertRaisesRegex(ValueError, 'Review semester'):
            compare(self.starts, self.feed, self.june)
        del semesters['3']
        with self.assertRaisesRegex(ValueError, 'Unexpected semesters'):
            compare(self.starts, self.feed, self.june)
