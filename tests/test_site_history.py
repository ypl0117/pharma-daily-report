import json
import shutil
import subprocess
from pathlib import Path

from pharma_daily.pipeline import run_pipeline
from pharma_daily.site_history import restore_site_history


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def test_clean_checkout_restores_history_branch_then_adds_next_day(
    tmp_path,
    monkeypatch,
):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(origin)], check=True)

    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-b", "gh-pages-history", str(seed)], check=True)
    _git(seed, "config", "user.name", "Test")
    _git(seed, "config", "user.email", "test@example.com")
    _git(seed, "remote", "add", "origin", str(origin))

    monkeypatch.setenv("PHARMA_DAILY_DATA_DIR", str(tmp_path / "seed-data"))
    monkeypatch.setenv("PHARMA_DAILY_OUTPUT_DIR", str(seed))
    monkeypatch.setenv("PHARMA_DAILY_CACHE_DIR", str(tmp_path / "seed-cache"))
    run_pipeline(
        report_date_value="2026-12-25",
        offline=True,
        fixture_path="tests/fixtures/documents.json",
        skip_notify=True,
    )
    _git(seed, "add", "-A")
    _git(seed, "commit", "-m", "Publish first day")
    _git(seed, "push", "-u", "origin", "gh-pages-history")

    clean = tmp_path / "clean-checkout"
    subprocess.run(["git", "init", "-b", "main", str(clean)], check=True)
    _git(clean, "remote", "add", "origin", str(origin))
    restored = restore_site_history(
        clean / "output",
        repo_dir=clean,
    )
    assert restored
    assert (clean / "output" / "2026-12-25" / "report.json").exists()

    second_fixture = tmp_path / "documents-2026-12-26.json"
    payload = json.loads(Path("tests/fixtures/documents.json").read_text(encoding="utf-8"))
    for item in payload:
        item["published_at"] = item["published_at"].replace("2026-12-24", "2026-12-25")
    second_fixture.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    monkeypatch.setenv("PHARMA_DAILY_DATA_DIR", str(tmp_path / "clean-data"))
    monkeypatch.setenv("PHARMA_DAILY_OUTPUT_DIR", str(clean / "output"))
    monkeypatch.setenv("PHARMA_DAILY_CACHE_DIR", str(tmp_path / "clean-cache"))
    run_pipeline(
        report_date_value="2026-12-26",
        offline=True,
        fixture_path=second_fixture,
        skip_notify=True,
    )

    assert (clean / "output" / "2026-12-25" / "report.json").exists()
    assert (clean / "output" / "2026-12-26" / "report.json").exists()
    index = (clean / "output" / "index.html").read_text(encoding="utf-8")
    assert "2026-12-25" in index
    assert "2026-12-26" in index
    assert "20261226" in (clean / "output" / "latest.html").read_text(encoding="utf-8")


def test_restore_returns_false_when_history_branch_is_absent(tmp_path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(origin)], check=True)
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True)
    _git(repo, "remote", "add", "origin", str(origin))
    assert not restore_site_history(repo / "output", repo_dir=repo)
