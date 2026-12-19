"""Small invariant tests for the offline experiment."""
import json
from pathlib import Path
import sys
import unittest
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import study
from extract import match


class PilotTests(unittest.TestCase):
    def test_one_to_one_without_class_information(self):
        self.assertEqual(match(np.array([[.99, .51], [.50, .49]])), {0: 1, 1: 0})
        self.assertEqual(match(np.empty((2, 0))), {})
        self.assertEqual(match(np.array([[.49]])), {})

    def test_consensus_requires_three_unique_labels(self):
        labels = {part: ["Class A"] for part in ("Head", "Body", "Tail")}
        self.assertEqual(study.unanimous(labels), "Class A")
        for head in ([], ["Class B"], ["Class A", "Class A"]):
            self.assertIsNone(study.unanimous(dict(labels, Head=head)))

    def test_holds_and_rejections_are_accounted_for(self):
        a, b, c, reject = study.GRADES
        rows = [dict(group=i, truth=t, before=p, after=q)
                for i, (t, p, q) in enumerate([(a, a, b), (a, b, study.HOLD),
                                               (b, a, b), (c, c, reject), (reject, study.HOLD, reject)])]
        result = study.metrics(rows, "after", "before")
        self.assertEqual(result["accuracy"], 2/5)
        self.assertEqual(result["graded_accuracy"], 2/4)
        self.assertEqual(result["false_rejection_rate"], 1/4)
        self.assertEqual(result["rejected_recall"], 1)
        self.assertEqual(result["ungraded_rate"], 1/5)
        self.assertEqual(result["corrected"], 2)
        self.assertEqual(result["harmed"], 2)
        self.assertEqual(result["both_wrong"], 1)
        self.assertEqual(result["new_holds"], 1)
        self.assertEqual(result["released_holds"], 1)
        self.assertEqual(result["accuracy_delta"], 0)

    def test_only_train_allowed(self):
        for split in ("val", "test"):
            with self.assertRaises(ValueError):
                study.fit([dict(split=split)])

    def test_no_measurement_preserves_grade(self):
        models = {key: dict(keys=["absent"]) for key in study.FAMILIES}
        for prediction in ("Class C", study.HOLD):
            row = dict(group=1, image=1, annotation=1, truth="Class A")
            if prediction != study.HOLD:
                row["prediction"] = prediction
            scored = study.body_decisions(row, models)
            self.assertTrue(all(scored[name] == prediction for name in study.BODY_ARMS))

    def test_duplicate_capture_or_pixel_hash_is_rejected(self):
        for k in ("pixels", "image", "group", "sha256"):
            first = {i: 0 for i in ("pixels", "image", "group", "sha256")}
            second = {i: int(i != k) for i in first}
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                study.verify([first, second], False)

    def test_validation_selection_is_stable(self):
        rows = {n: dict(macro_f1=.4, accuracy=.7) for n in study.ARMS}
        self.assertEqual(study.rank(rows, study.ARMS), "100_0")
        self.assertEqual(study.rank(rows, study.CUTOFFS), "60_40")
        rows["cut_50"]["macro_f1"] = .5
        self.assertEqual(study.rank(rows, study.ARMS), "cut_50")

    def test_saved_results_reconcile(self):
        report = json.loads((HERE/"metrics.json").read_text())
        results = report["test"]
        for key in ("body", "complete_body", "agreement", "cutoff_vs_current"):
            comparison = results[key]
            baseline = next(iter(comparison.values()))
            for name, stats in comparison.items():
                with self.subTest(scope=key, arm=name):
                    cm = np.array(stats["confusion"])
                    self.assertEqual(cm.sum(), stats["n"])
                    self.assertEqual(cm.trace(), stats["correct"])
                    self.assertEqual(cm[:, -1].sum(), stats["ungraded"])
                    self.assertEqual(stats["correct"] - baseline["correct"],
                                     stats["corrected"] - stats["harmed"])


if __name__ == "__main__":
    unittest.main()
