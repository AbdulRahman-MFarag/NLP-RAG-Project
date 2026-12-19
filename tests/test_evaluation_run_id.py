import re

from agentic_rag.evaluation.harness import run


def test_run_id_is_short_hex(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "qa.jsonl").write_text("", encoding="utf-8")

    run_id = run("baseline", "qa.jsonl", fake_mode=True)

    assert re.fullmatch(r"[0-9a-f]{12}", run_id)
