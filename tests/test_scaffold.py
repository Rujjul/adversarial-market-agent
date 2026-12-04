import subprocess
import sys


def test_main_import_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "src.main"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "strategy=" in result.stdout
