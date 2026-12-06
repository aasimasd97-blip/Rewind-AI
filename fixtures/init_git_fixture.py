"""Initialize real Git commit history for fixture 09_git_regression."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def ensure_git_regression_fixture(target_dir: Path | None = None) -> Path:
    repo_dir = target_dir or (
        Path(__file__).resolve().parent / "demo_projects" / "09_git_regression"
    )
    if (repo_dir / ".git").exists():
        shutil.rmtree(repo_dir / ".git", ignore_errors=True)

    repo_dir.mkdir(parents=True, exist_ok=True)
    converter = repo_dir / "converter.py"
    tests = repo_dir / "test_converter.py"

    # Commit 1: working version
    converter.write_text(
        'def normalize_amount(cents: int) -> float:\n'
        '    return cents / 100.0\n\n\n'
        'if __name__ == "__main__":\n'
        '    print("Normalized:", normalize_amount(199))\n',
        encoding="utf-8",
    )
    tests.write_text(
        'from converter import normalize_amount\n\n\n'
        'def test_normalize_amount():\n'
        '    assert normalize_amount(199) == 1.99\n'
        '    assert normalize_amount(250) == 2.5\n',
        encoding="utf-8",
    )

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repo_dir), *args],
            check=True,
            capture_output=True,
            text=True,
        )

    git("init")
    git("config", "user.name", "Rewind Fixture Bot")
    git("config", "user.email", "fixture@rewind.local")
    git("add", ".")
    git("commit", "-m", "feat: initial working currency converter")

    # Commit 2: regression
    converter.write_text(
        'def normalize_amount(cents: int) -> float:\n'
        '    # Regression introduced: integer division instead of / 100.0\n'
        '    return cents // 100\n\n\n'
        'if __name__ == "__main__":\n'
        '    print("Normalized:", normalize_amount(199))\n',
        encoding="utf-8",
    )
    git("add", "converter.py")
    git("commit", "-m", "refactor: optimize converter division")
    return repo_dir


if __name__ == "__main__":
    p = ensure_git_regression_fixture()
    print(f"Initialized Git fixture at {p}")
