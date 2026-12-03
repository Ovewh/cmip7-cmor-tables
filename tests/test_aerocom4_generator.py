"""The AEROCOM4 tables and mapping are up to date with the generator's inputs."""

import subprocess
import sys

from conftest import REPO_ROOT

GENERATOR = REPO_ROOT / "scripts" / "build_aerocom4_tables.py"


def test_generator_check_passes():
    """`build_aerocom4_tables.py --check` exits 0 only if regenerating would change nothing.

    It must leave hand-filled entries alone, so running it on a finished
    repository is a no-op.
    """
    assert GENERATOR.exists(), "scripts/build_aerocom4_tables.py is missing"
    result = subprocess.run(
        [sys.executable, str(GENERATOR), "--check"],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
