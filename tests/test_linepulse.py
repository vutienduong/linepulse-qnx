import csv
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from compare import load, metrics, render  # noqa: E402


class LinePulseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        self.paths = [self.capture(run) for run in ("baseline", "stall")]

    def capture(self, run):
        dst = self.dir / f"{run}.csv"
        with dst.open("w") as f:
            subprocess.run([ROOT / "build/linepulse-host", "--samples", "8", "--period-ms", "15",
                            "--threshold-ms", "10", "--stall-ms", "90", "--run", run],
                           stdout=f, check=True, timeout=8)
        return dst

    def test_capture_columns_and_injection(self):
        a, b = [load(p, run) for p, run in zip(self.paths, ("baseline", "stall"))]
        self.assertEqual(a[0]["source"], "host-posix")
        self.assertEqual(len(a), len(b))
        self.assertEqual(sum(row["injected_stall"] for row in b), 1)
        injected = b[len(b)//3]
        self.assertGreater(injected["lateness_ns"], 50_000_000)
        self.assertGreaterEqual(injected["skipped_after"], 4)
        self.assertGreaterEqual(metrics(b)[2], 1)

    def test_report_cli(self):
        dst = self.dir / "out.html"
        subprocess.run([sys.executable, ROOT / "tools/compare.py", *self.paths, "--out", dst],
                       check=True, timeout=8)
        html = dst.read_text()
        for fragment in ("Linux/POSIX host fallback", "not QNX evidence", "<svg", "Skipped slots"):
            self.assertIn(fragment, html)

    def test_mismatched_source_fails(self):
        a, b = [load(p, run) for p, run in zip(self.paths, ("baseline", "stall"))]
        b[0]["source"] = "qnx-pulse"
        with self.assertRaises(ValueError):
            render(a, b)

    def test_rejects_tampered_sequence(self):
        with self.paths[0].open(newline="") as f:
            reader = csv.DictReader(f)
            rows, fields = list(reader), reader.fieldnames
        rows[2]["sequence"] = 99
        with self.paths[0].open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        with self.assertRaises(ValueError):
            load(self.paths[0], "baseline")

    def test_invalid_cli_args(self):
        for args in (["--period-ms", "junk"], ["--samples", "0"], ["--run", "invalid"]):
            with self.subTest(args=args):
                p = subprocess.run([ROOT / "build/linepulse-host", *args], capture_output=True, timeout=8)
                self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
