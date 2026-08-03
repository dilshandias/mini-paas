import os
import shutil
import stat
import subprocess
from pathlib import Path


class CloneError(Exception):
    pass


def _clear_readonly_and_retry(func, path, exc_info):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_workspace(dest_dir: Path) -> None:
    shutil.rmtree(dest_dir, onerror=_clear_readonly_and_retry)


def clone_repo(repo_url: str, branch: str, dest_dir: Path) -> str:
    dest_dir.parent.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        ["git", "clone", "--branch", branch, "--depth", "1", repo_url, str(dest_dir)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise CloneError(result.stderr.strip())

    sha_result = subprocess.run(
        ["git", "-C", str(dest_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    )
    if sha_result.returncode != 0:
        raise CloneError(sha_result.stderr.strip())

    return sha_result.stdout.strip()
