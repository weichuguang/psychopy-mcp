from __future__ import annotations

import csv
import json
from pathlib import Path


def _read_conditions(project: Path):
    with (project / "conditions.csv").open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _make_run(project: Path, run_id: str = "sub-001_ses-001_run-001", drop_event: str | None = None):
    rows = _read_conditions(project)
    run = project / "runs" / run_id
    run.mkdir(parents=True, exist_ok=True)
    trial_fields = [
        "trial_index", "block", "trial_in_block", "condition", "stimulus",
        "event_name", "event_code", "planned_onset", "actual_onset", "rt",
        "response_key", "correct", "response_required", "frame", "isi_s",
        "stimulus_duration_s", "frequency_hz", "shape", "color", "size",
        "word", "ink_color", "n_level", "is_target", "event_output_status",
    ]
    event_fields = [
        "event_name", "event_code", "trial_index", "block", "condition",
        "planned_time", "software_timestamp", "onset_time", "frame",
        "output_method", "output_status", "extra",
    ]
    trials = []
    events = []
    responses = []
    t = 0.0
    current_block = None
    for row in rows:
        block = row["block"]
        if block != current_block:
            if current_block is not None:
                events.append({
                    "event_name": "BLOCK_END", "event_code": "20", "trial_index": "",
                    "block": current_block, "condition": "", "planned_time": t,
                    "software_timestamp": t, "onset_time": t, "frame": "1",
                    "output_method": "file", "output_status": "file", "extra": "",
                })
            current_block = block
            events.append({
                "event_name": "BLOCK_START", "event_code": "10", "trial_index": "",
                "block": block, "condition": "", "planned_time": t,
                "software_timestamp": t, "onset_time": t, "frame": "1",
                "output_method": "file", "output_status": "file", "extra": "",
            })
        onset = t + 0.1
        rw = row["response_required"] == "1"
        rt = 0.3 if rw else ""
        correct = 1 if rw else ""
        trials.append({
            "trial_index": row["trial_index"], "block": block,
            "trial_in_block": row["trial_in_block"], "condition": row["condition"],
            "stimulus": row["stimulus"], "event_name": row["event_name"],
            "event_code": row["event_code"], "planned_onset": round(t, 6),
            "actual_onset": round(onset, 6), "rt": rt,
            "response_key": "space" if rw else "", "correct": correct,
            "response_required": row["response_required"], "frame": "2",
            "isi_s": row["isi_s"], "stimulus_duration_s": row["stimulus_duration_s"],
            "frequency_hz": row["frequency_hz"], "shape": row["shape"],
            "color": row["color"], "size": row["size"], "word": row["word"],
            "ink_color": row["ink_color"], "n_level": row["n_level"],
            "is_target": row["is_target"], "event_output_status": "file",
        })
        if not (drop_event and row["event_name"] == drop_event and row["trial_index"] == "1"):
            events.append({
                "event_name": row["event_name"], "event_code": row["event_code"],
                "trial_index": row["trial_index"], "block": block,
                "condition": row["condition"], "planned_time": round(t, 6),
                "software_timestamp": round(onset, 6), "onset_time": round(onset, 6),
                "frame": "2", "output_method": "file", "output_status": "file",
                "extra": "",
            })
        if rw:
            events.append({
                "event_name": "RESPONSE", "event_code": "3",
                "trial_index": row["trial_index"], "block": block,
                "condition": row["condition"], "planned_time": round(t, 6),
                "software_timestamp": round(onset + 0.3, 6),
                "onset_time": round(onset, 6), "frame": "2",
                "output_method": "file", "output_status": "file",
                "extra": json.dumps({"key": "space", "rt": 0.3, "correct": 1}),
            })
            responses.append({
                "trial_index": row["trial_index"], "block": block,
                "condition": row["condition"], "key": "space", "rt": 0.3,
                "correct": 1, "onset_time": round(onset, 6),
                "response_time": round(onset + 0.3, 6),
            })
        t += 0.5
    if current_block is not None:
        events.append({
            "event_name": "BLOCK_END", "event_code": "20", "trial_index": "",
            "block": current_block, "condition": "", "planned_time": t,
            "software_timestamp": t, "onset_time": t, "frame": "1",
            "output_method": "file", "output_status": "file", "extra": "",
        })
    with (run / "trials.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=trial_fields)
        writer.writeheader()
        writer.writerows(trials)
    with (run / "events.tsv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=event_fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(events)
    with (run / "responses.tsv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(responses[0].keys()), delimiter="\t")
        writer.writeheader()
        writer.writerows(responses)
    (run / "run_metadata.json").write_text(json.dumps({
        "run_id": run_id,
        "subject_id": "001",
        "smoke": False,
        "psychopy": "2025.1.1",
        "python": "3.10.11",
        "platform": "test",
        "executed_trials": len(trials),
    }), encoding="utf-8")
    (run / "experiment.log").write_text("2026-01-01 INFO experiment finished\n", encoding="utf-8")
    return run


def test_inspection_and_qc_on_synthetic_run(api, project):
    run = _make_run(project)
    out = api.inspect_data(str(project), run.name)
    assert out["success"]
    assert out["result"]["overall"] in ("WARNING", "PASS")
    checks = {c["check"]: c for c in out["result"]["checks"]}
    assert checks["timing.hardware_verified"]["status"] == "not_verified"
    ev = api.validate_event_log(str(project), run.name)
    assert ev["success"]
    assert ev["result"]["overall"] == "PASS"
    qc = api.qc(str(project), run.name)
    assert qc["success"]
    assert qc["result"]["overall"] == "WARNING"
    assert (run / "qc_report.json").is_file()
    assert (run / "qc_report.md").is_file()
    cmp = api.compare(str(project), run.name)
    assert cmp["success"]
    assert cmp["result"]["overall"] == "PASS", cmp["result"]["checks"]


def test_missing_event_is_detected(api, project):
    run = _make_run(project, "sub-001_ses-001_run-002")
    events_path = run / "events.tsv"
    lines = events_path.read_text(encoding="utf-8").splitlines()
    kept = []
    removed = False
    for line in lines:
        if not removed and line.startswith("DEV_ONSET\t"):
            removed = True
            continue
        kept.append(line)
    assert removed
    assert len(kept) == len(lines) - 1
    events_path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    ev = api.validate_event_log(str(project), run.name)
    assert ev["success"]
    assert ev["result"]["overall"] == "FAIL"
    assert ev["result"]["missing"]


def test_bids_export_labels_software_time(api, project):
    run = _make_run(project, "sub-001_ses-001_run-003")
    out = api.export_bids(str(project), run.name, subject_id="001", task_name="oddball")
    assert out["success"]
    assert out["result"]["time_source"] == "psychopy_software_clock"
    assert out["result"]["hardware_verified"] is False
    assert (run / "sub-001_task-oddball_events.tsv").is_file()
    assert (run / "sub-001_task-oddball_events.json").is_file()
