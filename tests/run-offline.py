"""Run the release tests with disposable data and no deployment configuration."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

RELEASE_TESTS = (
    "test_apex.py",
    "test_auditor_assignment.py",
    "test_automation.py",
    "test_bid_privacy.py",
    "test_cardano.py",
    "test_contract_workspaces.py",
    "test_mvp_readiness.py",
    "test_nexus.py",
    "test_repair.py",
    "test_v1_release.py",
    "test_worker_reliability.py",
    "test_workspace_access.py",
    "test_workspace_refinement.py",
    "test_integrity.py",
    "test_outcomes.py",
)

OS_VARIABLES = {
    "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME",
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL",
}


def main() -> int:
    backend = Path(__file__).resolve().parents[1] / "backend"
    env = {key: value for key, value in os.environ.items() if key.upper() in OS_VARIABLES}
    env.update(
        DATABASE_URL="sqlite://",
        JWT_SECRET="offline-fixture-only",
        PYTHONDONTWRITEBYTECODE="1",
    )

    with TemporaryDirectory(prefix="ct-release-check-") as directory:
        root = Path(directory)
        shutil.copytree(backend / "app", root / "app", ignore=shutil.ignore_patterns("__pycache__"))
        suite = root / "tests"
        suite.mkdir()
        for name in RELEASE_TESTS:
            shutil.copy2(backend / "tests" / name, suite / name)
        print(f"Running {len(RELEASE_TESTS)} offline backend test modules.", flush=True)
        return subprocess.call(
            [sys.executable, "-m", "pytest", "-q", "--confcutdir", str(root), str(suite)],
            cwd=root,
            env=env,
        )


if __name__ == "__main__":
    raise SystemExit(main())
