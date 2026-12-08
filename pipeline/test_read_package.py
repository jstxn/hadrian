"""uv run python -m unittest"""
import json
import unittest
import zipfile
from pathlib import Path

from read_package import load_zip, read_package

SAMPLE = Path(__file__).parent / "fixtures" / "cable-guide-fixture.zip"
BOM, MODEL = "input/CG-100_rev-A_bom.csv", "input/CG-101_rev-A.step"


class ReadPackage(unittest.TestCase):
    def setUp(self):
        self.files = load_zip(SAMPLE)

    def test_the_sample_reads_to_its_expected_document(self):
        with zipfile.ZipFile(SAMPLE) as package:
            expected = json.loads(package.read("expected/expected.normalized.json"))
        self.maxDiff = None
        self.assertEqual(read_package(self.files), expected)

    def test_a_disagreement_between_the_files_is_listed(self):
        cases = [  # the file changed, what is swapped in it, and how the issue must start
            (BOM, b"CG-101,A,", b"CG-101,B,", "Revision: "),  # the parts list names another revision
            (MODEL, b"(100.,", b"(101.,", "Length: "),        # the model is 1 mm longer than drawn
            (MODEL, b",15.)", b",16.)", "Hole F1: "),          # the model's big hole is 2 mm wider than drawn
        ]
        for path, old, new, start in cases:
            with self.subTest(start):
                self.assertIn(old, self.files[path])
                issues = read_package({**self.files, path: self.files[path].replace(old, new)})["issues"]
                self.assertEqual([start], [issue[:len(start)] for issue in issues])

    def test_a_package_without_its_model_is_refused_in_plain_words(self):
        del self.files[MODEL]
        with self.assertRaisesRegex(ValueError, r"expected one model \(STEP\), found 0"):
            read_package(self.files)


if __name__ == "__main__":
    unittest.main()
