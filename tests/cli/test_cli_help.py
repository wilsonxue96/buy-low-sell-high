"""CLI tests — verify --help works for all new commands."""
import subprocess
import sys
import os

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def run_cli(args):
    return subprocess.run(
        [sys.executable, "-m"] + args,
        capture_output=True, text=True, cwd=ROOT, timeout=30,
    )


class TestCliHelp:
    def test_train_help(self):
        r = run_cli(["cli.train", "--help"])
        assert r.returncode == 0
        assert "cross-sectional" in r.stdout

    def test_predict_help(self):
        r = run_cli(["cli.predict", "--help"])
        assert r.returncode == 0
        assert "rank" in r.stdout

    def test_env_help(self):
        r = run_cli(["cli.env", "--help"])
        assert r.returncode == 0

    def test_data_help(self):
        r = run_cli(["cli.data", "--help"])
        assert r.returncode == 0
        assert "update" in r.stdout
