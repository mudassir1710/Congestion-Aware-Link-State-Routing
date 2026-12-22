import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

from experiment_output import HISTORICAL, output_directory


class OutputTests(unittest.TestCase):
    def scratch_directory(self):
        # Use normal inherited directory permissions on Windows.
        root = Path(tempfile.gettempdir()).resolve() / f"routing-test-{uuid4().hex}"
        root.mkdir()
        self.addCleanup(root.rmdir)
        return root

    def test_protected_root_and_alias(self):
        for path in (HISTORICAL, HISTORICAL / "corrected" / ".."):
            with self.assertRaisesRegex(ValueError, "protected"):
                output_directory(path, ["hotspot.csv"])

    def test_collision_preserves_both_files(self):
        root = self.scratch_directory()
        names = ["a.csv", "a.png"]
        self.assertEqual(output_directory(root, names), root)
        for name in names:
            (root / name).write_bytes(b"preserve")
            self.addCleanup((root / name).unlink)
        second = output_directory(root, names)
        self.assertEqual(second.parent, root)
        self.assertTrue(second.is_dir())
        self.addCleanup(second.rmdir)
        for name in names:
            (second / name).write_bytes(b"new data")
            self.addCleanup((second / name).unlink)
            self.assertEqual((root / name).read_bytes(), b"preserve")

    def test_headless_custom_destination_preserves_history(self):
        def hashes():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in HISTORICAL.iterdir() if p.suffix in (".csv", ".png")}

        before = hashes()
        self.assertEqual(len(before), 12)
        temp = self.scratch_directory()
        cmd = [sys.executable, "-B", str(HISTORICAL.parent / "run_experiments.py"),
               "--no-show", "--output-dir", str(temp)]
        for name in ("static_baseline.csv", "static_baseline.png"):
            self.addCleanup((temp / name).unlink, missing_ok=True)
        subprocess.run(cmd, check=True, cwd=temp, capture_output=True, timeout=90)
        for name in ("static_baseline.csv", "static_baseline.png"):
            self.assertGreater((temp / name).stat().st_size, 0)
        self.assertEqual(hashes(), before)
