"""Reference source schema regressions."""
import unittest
from tools.fetch_de_ni_references import municipal_key


class OfficialStreetKeyTests(unittest.TestCase):
    def test_components_and_full_keys(self):
        keys=['03241001','03159016','03241002']
        self.assertEqual(municipal_key('241','001',keys),'03241001')
        self.assertEqual(municipal_key('03241','03241001',keys),'03241001')
        self.assertEqual(municipal_key('159','16',keys),'03159016')

    def test_unknown_or_conflicting_key(self):
        with self.assertRaises(ValueError):
            municipal_key('241','03159016',['03241001','03159016'])
        with self.assertRaises(ValueError):
            municipal_key('241','999',['03241001'])

if __name__=='__main__':
    unittest.main()
