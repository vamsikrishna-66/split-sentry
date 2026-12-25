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


class TestKeepSizes(unittest.TestCase):
    def test_rebalance_and_recheck(self):
        rows = list(map(json.loads, Path("balanced.jsonl").read_text().splitlines()))
        keys = ["speaker", "clip"]
        report, fixed = audit(rows, keys, keep_sizes=True)
        self.assertEqual(report["moves"], {"c": "train", "d": "test"})
        self.assertEqual(report["rebalanced"], [{"ids": ["d"], "target": "test"}])
        self.assertEqual(report["original"], report["projected"])
        self.assertEqual(audit(fixed, keys, keep_sizes=True)[1], fixed)
        self.assertEqual(rows[2]["split"], "test")

    def test_move_intact_group(self):
        rows = [dict(id=str(i), split=s, key=k)
                for i, (s, k) in enumerate(zip("aaabbbb", "xxxxxyy"))]
        report, _ = audit(rows, ["key"], keep_sizes=False)
        self.assertEqual(len(report["moves"]), 2)
        rows.append(dict(id="7", split="b", key="y"))
        report, fixed = audit(rows, ["key"], keep_sizes=True)
        self.assertEqual([r["split"] for r in fixed], list("bbbbbaaa"))
        self.assertEqual(len(report["moves"]), 6)

    def test_only_two_splits(self):
        for splits in ("a", "abc"):
            rows = [dict(id=s, split=s, key=s) for s in splits]
            with self.assertRaisesRegex(ValueError, "exactly two"):
                audit(rows, ["key"], keep_sizes=True)

    def test_cli(self):
        import subprocess
        import sys
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "result.jsonl"
            def run(source, *args):
                return subprocess.run(
                    [sys.executable, "sentry.py", source, "--keys", "speaker", "clip",
                     "--keep-sizes", *args], capture_output=True, text=True)

            bad = run("sample.jsonl", "--write", output)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("cannot preserve", bad.stderr)
            self.assertFalse(output.exists())
            self.assertEqual(run("balanced.jsonl").returncode, 1)
            self.assertEqual(run("balanced.jsonl", "--write", output).returncode, 0)
            self.assertEqual(run(output).returncode, 0)
            saved = output.read_bytes()
            self.assertEqual(run("balanced.jsonl", "--write", output).returncode, 2)
            self.assertEqual(output.read_bytes(), saved)

    def test_exact_minimum_or_infeasible(self):
        from itertools import combinations

        rng = Random(25)
        for _ in range(300):
            splits = list("ab") + rng.choices("ab", k=6)
            rows = [dict(id=str(i), split=s, speaker=str(rng.randrange(9)),
                         clip=str(rng.randrange(9))) for i, s in enumerate(splits)]
            pairs = [(i, j) for i in range(8) for j in range(i)
                     if any(rows[i][k] == rows[j][k] for k in ("speaker", "clip"))]
            costs = [sum((i in a) != (s == "a") for i, s in enumerate(splits))
                     for a in combinations(range(8), splits.count("a"))
                     if all((i in a) == (j in a) for i, j in pairs)]
            if not costs:
                with self.assertRaisesRegex(ValueError, "cannot preserve"):
                    audit(rows, self.keys_for_test, keep_sizes=True)
                continue
            report, fixed = audit(rows, self.keys_for_test, keep_sizes=True)
            self.assertEqual(len(report["moves"]), min(costs))
            self.assertEqual(sorted(r["split"] for r in fixed), sorted(splits))
            self.assertTrue(all(fixed[i]["split"] == fixed[j]["split"] for i, j in pairs))

    keys_for_test = ["speaker", "clip"]
