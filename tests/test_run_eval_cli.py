from agentic_rag.evaluation import run_eval


def test_run_eval_parser_accepts_contract_options(monkeypatch, capsys):
    monkeypatch.setattr(
        "sys.argv",
        [
            "agentic-rag-eval",
            "run",
            "--graph",
            "baseline",
            "--dataset",
            "data/eval/qa.jsonl",
            "--split",
            "held_out",
            "--limit",
            "2",
        ],
    )
    monkeypatch.setattr(run_eval, "run", lambda *args, **kwargs: "run-123")

    run_eval.main()
    assert capsys.readouterr().out.strip() == "run-123"


def test_run_parser_has_explicit_fake_mode():
    arguments = run_eval.parse_arguments(["run", "--fake"])

    assert arguments.fake is True


def test_report_parser_accepts_run_ids_and_fake_judge():
    arguments = run_eval.parse_arguments(
        [
            "report",
            "--agentic-run",
            "agentic-123",
            "--baseline-run",
            "baseline-456",
            "--fake-judge",
        ]
    )

    assert arguments.agentic_run == "agentic-123"
    assert arguments.baseline_run == "baseline-456"
    assert arguments.fake_judge is True


def test_judge_parser_accepts_fake_mode():
    arguments = run_eval.parse_arguments(["judge", "run-123", "--fake"])

    assert arguments.run_id == "run-123"
    assert arguments.fake is True
