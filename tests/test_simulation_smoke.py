import unittest

from signalgate.data import load_corpus, tracked_cells, truth_rates
from signalgate.evaluate import aggregate, run_scenario


class TestSimulationSmoke(unittest.TestCase):
    """A few seeded week pairs on the real data: the ordering the report claims must hold."""

    @classmethod
    def setUpClass(cls):
        cls.corpus = load_corpus()
        cls.truth = truth_rates(cls.corpus)
        cls.cells = tracked_cells(cls.corpus)

    def test_corpus_shape(self):
        n = sum(len(a) for p in self.corpus.runs.values() for a in p.values())
        self.assertEqual(n, 1100)
        self.assertEqual(len(self.corpus.runs), 22)  # 11 trades x 2 engines
        self.assertTrue(all(len(a) == 10 for p in self.corpus.runs.values() for a in p.values()))

    def test_aa_and_injected(self):
        scen = {
            "aa": run_scenario(self.corpus, self.cells, self.truth, "aa", None, 4, 0, 1),
            "d30": run_scenario(self.corpus, self.cells, self.truth, "d30", 0.30, 4, 10, 1),
        }
        res = aggregate(scen, len(self.cells), 1)
        aa = res["scenarios"]["aa"]["methods"]
        self.assertGreater(aa["naive"]["false_per_week"]["value"], 15)
        self.assertLess(aa["gate"]["false_per_week"]["value"], 1)
        d30 = res["scenarios"]["d30"]["methods"]
        self.assertGreater(d30["gate"]["recall"]["value"], 0.3)
        self.assertGreater(d30["gate"]["precision"]["value"], d30["naive"]["precision"]["value"])
        cov = res["scenarios"]["aa"]["coverage"]["eb"]["overall"]["value"]
        self.assertGreater(cov, 0.9)


if __name__ == "__main__":
    unittest.main()
