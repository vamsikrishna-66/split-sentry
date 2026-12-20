import json
import unittest
from pathlib import Path
from random import Random

from sentry import audit


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.rows = list(map(json.loads, Path("sample.jsonl").read_text().splitlines()))
        self.keys = ["speaker", "clip"]

    def test_chain(self):
        report, fixed = audit(self.rows, self.keys)
        self.assertEqual(report["moves"], {"a": "test", "b": "test"})
        self.assertEqual(len(report["conflicts"][0]["links"]), 3)
        self.assertFalse(audit(fixed, self.keys)[0]["moves"])
        self.assertEqual(self.rows[0]["split"], "train")

    def test_empty_partition(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            audit(self.rows[:4], self.keys, True)

    def test_namespace(self):
        self.rows[-1]["clip"] = "58"
        self.assertEqual(audit(self.rows, self.keys)[0]["groups"], 3)

    def test_duplicates(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            audit(self.rows * 2, self.keys)

    def test_typo(self):
        with self.assertRaisesRegex(ValueError, "no values"):
            audit(self.rows, ["speker"])

    def test_random_against_exhaustive_minimum(self):
        rng = Random(17)
        for _ in range(100):
            rows = [dict(id=str(i), split=rng.choice("ab"),
                         speaker=str(rng.randrange(5)), clip=str(rng.randrange(6)))
                    for i in range(7)]
            report, fixed = audit(rows, self.keys)
            pairs = [(i, j) for i in range(7) for j in range(i)
                     if any(rows[i][k] == rows[j][k] for k in self.keys)]
            best = min(sum(r["split"] != "ab"[(mask >> i) & 1]
                           for i, r in enumerate(rows)) for mask in range(128)
                       if all(((mask >> i) ^ (mask >> j)) & 1 == 0 for i, j in pairs))
            self.assertEqual(len(report["moves"]), best)
            self.assertTrue(all(fixed[i]["split"] == fixed[j]["split"] for i, j in pairs))
