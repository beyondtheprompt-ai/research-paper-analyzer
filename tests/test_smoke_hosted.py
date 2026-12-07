import unittest

from scripts.smoke_hosted import find_expected_source


class HostedSmokeEvidenceTests(unittest.TestCase):
    def test_expected_phrase_and_page_are_both_required(self):
        brief = {'findings': [
            {'source': {'page': 1, 'excerpt': 'Error fell 18 percent.'}},
            {'source': {'page': 17, 'excerpt': 'Error fell 81 percent.'}},
        ]}
        with self.assertRaisesRegex(RuntimeError, 'expected passage'):
            find_expected_source(brief, 17, 'fell 18 percent')
        brief['findings'].append({'source': {'page': 17, 'excerpt': 'Error fell\n18 percent.'}})
        self.assertEqual(find_expected_source(brief, 17, 'FELL 18 PERCENT'), 17)

    def test_missing_findings_and_blank_expectation_fail_closed(self):
        with self.assertRaises(RuntimeError):
            find_expected_source({'findings': []}, 17, 'fell 18 percent')
        with self.assertRaises(ValueError):
            find_expected_source({'findings': []}, 17, ' ')
