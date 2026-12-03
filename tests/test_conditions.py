from __future__ import annotations

import csv


def _rows(project):
    with (project / "conditions.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def test_oddball_counts_and_reproducibility(api, project):
    first = _rows(project)
    assert len(first) == 20
    counts = {}
    for row in first:
        counts[row["condition"]] = counts.get(row["condition"], 0) + 1
    assert counts == {"standard": 16, "deviant": 4}
    api.conditions(str(project))
    second = _rows(project)
    assert [r["stimulus"] for r in first] == [r["stimulus"] for r in second]
    assert [r["isi_s"] for r in first] == [r["isi_s"] for r in second]


def test_seed_changes_order(api, project):
    first = [r["condition"] for r in _rows(project)]
    api.conditions(str(project), seed=999)
    second = [r["condition"] for r in _rows(project)]
    assert first != second


def test_max_consecutive_deviants(api, project):
    rows = _rows(project)
    run = 0
    for row in rows:
        run = run + 1 if row["condition"] == "deviant" else 0
        assert run <= 3


def test_xlsx_also_writes_csv(api, project):
    out = api.conditions(str(project), format="xlsx")
    assert out["success"]
    assert (project / "conditions.xlsx").is_file()
    assert (project / "conditions.csv").is_file()


def test_stroop_keys_and_nback_targets(api, workspace):
    _settings, root = workspace
    for etype in ("stroop", "nback"):
        path = root / "projects" / f"cond_{etype}"
        assert api.create_project(etype, str(path), etype)["success"]
        assert api.create_config(str(path), etype, etype, blocks=2, trials_per_block=10,
                                 randomization={"seed": 3})["success"]
        out = api.conditions(str(path))
        assert out["success"]
        rows = _rows(path)
        if etype == "stroop":
            assert all(r["correct_key"] in {"r", "g", "b", "y"} for r in rows)
            assert {r["condition"] for r in rows} == {"congruent", "incongruent"}
        else:
            targets = [r for r in rows if r["condition"] == "target"]
            assert targets
            assert all(r["correct_key"] == "space" for r in targets)
