from __future__ import annotations

import io
import subprocess
import tarfile
from pathlib import Path, PurePosixPath


class SiteHistoryError(RuntimeError):
    pass


def restore_site_history(
    output_dir: Path,
    *,
    branch: str = "gh-pages-history",
    remote: str = "origin",
    repo_dir: Path = Path("."),
) -> bool:
    output_dir.mkdir(parents=True, exist_ok=True)
    exists = subprocess.run(
        [
            "git",
            "-C",
            str(repo_dir),
            "ls-remote",
            "--exit-code",
            "--heads",
            remote,
            branch,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if exists.returncode != 0:
        return False

    fetched = subprocess.run(
        [
            "git",
            "-C",
            str(repo_dir),
            "fetch",
            "--depth=1",
            remote,
            branch,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if fetched.returncode != 0:
        raise SiteHistoryError(f"无法获取历史分支 {branch}: {fetched.stderr.strip()}")

    archived = subprocess.run(
        ["git", "-C", str(repo_dir), "archive", "--format=tar", "FETCH_HEAD"],
        capture_output=True,
        check=False,
    )
    if archived.returncode != 0:
        raise SiteHistoryError(
            f"无法打包历史分支 {branch}: {archived.stderr.decode(errors='replace').strip()}"
        )

    with tarfile.open(fileobj=io.BytesIO(archived.stdout), mode="r:") as archive:
        _safe_extract(archive, output_dir)
    return True


def _safe_extract(archive: tarfile.TarFile, output_dir: Path) -> None:
    root = output_dir.resolve()
    for member in archive.getmembers():
        member_path = PurePosixPath(member.name)
        if member_path.is_absolute() or ".." in member_path.parts:
            raise SiteHistoryError(f"历史分支包含不安全路径：{member.name}")
        target = (root / Path(*member_path.parts)).resolve()
        if target != root and root not in target.parents:
            raise SiteHistoryError(f"历史分支路径越过输出目录：{member.name}")
    archive.extractall(root)
