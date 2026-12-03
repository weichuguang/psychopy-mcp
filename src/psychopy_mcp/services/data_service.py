"""Behavioural data inspection, QC reporting and design-vs-output comparison."""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    atomic_write_json,
    atomic_write_text,
    read_json,
    read_yaml,
    resolve_project_path,
    sha256_file,
)
from .event_service import _get_run, _read_events, validate_event_log

REQUIRED_TRIAL_COLUMNS = {
    "trial_index", "block", "condition", "event_name", "event_code",
    "stimulus", "response_required", "rt", "response_key", "correct",
    "stimulus_duration_s", "isi_s",
}


def _item(items, check, status, observed="", expected="", message="", remedy=""):
    items.append({
        "check": check, "status": status, "observed": observed,
        "expected": expected, "message": message, "remedy": remedy,
    })


def _overall(items, hardware_check: bool = True) -> str:
    statuses = {i["status"] for i in items}
    if "fail" in statuses:
        return "FAIL"
    if "warning" in statuses or (hardware_check and "not_verified" in statuses):
        return "WARNING"
    return "PASS"


def _read_tsv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def _load_trials(run: Path) -> pd.DataFrame:
    path = run / "trials.csv"
    if not path.is_file():
        raise SecurityError("DATA_NOT_FOUND", f"No trials.csv in {run}")
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except Exception as exc:
        raise SecurityError("DATA_UNREADABLE", f"Could not read trials.csv: {exc}") from exc


def _numeric(series) -> pd.Series:
    if series is None:
        return pd.Series(dtype=float)
    return pd.to_numeric(series, errors="coerce")


def inspect_data(settings: Settings, project_path: str, run_id: str = "") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        run = _get_run(project, run_id)
        trials = _load_trials(run)
        issues: list[dict] = []
        checks: list[dict] = []

        def add(check, status, observed="", expected="", message="", remedy=""):
            item = {"check": check, "status": status, "observed": observed,
                    "expected": expected, "message": message, "remedy": remedy}
            checks.append(item)
            if status in ("fail", "warning"):
                issues.append(item)

        missing_cols = sorted(REQUIRED_TRIAL_COLUMNS - set(trials.columns))
        if missing_cols:
            add("trials.columns", "fail", missing_cols, sorted(REQUIRED_TRIAL_COLUMNS),
                "trials.csv is missing required columns.")
        else:
            add("trials.columns", "pass", len(trials.columns))

        events = _read_events(run) if (run / "events.tsv").is_file() else []
        responses = _read_tsv(run / "responses.tsv")
        meta = read_json(run / "run_metadata.json") or {}
        if events:
            add("events.exists", "pass", len(events))
        else:
            add("events.exists", "fail", "missing", "events.tsv", "The event log is missing.")
        if responses:
            add("responses.exists", "pass", len(responses))
        else:
            add("responses.exists", "warning", "empty", "responses.tsv",
                "No responses were recorded; this is expected only if the task has no response trials.")

        if meta.get("subject_id"):
            add("metadata.subject", "pass", meta.get("subject_id"))
        else:
            add("metadata.subject", "warning", "missing", "subject_id",
                "The run metadata lacks a participant identifier.")
        add("metadata.environment", "pass" if meta.get("psychopy") else "warning",
            {"psychopy": meta.get("psychopy"), "python": meta.get("python")},
            "recorded versions", "Version provenance is missing." if not meta.get("psychopy") else "")

        if trials["trial_index"].duplicated().any():
            dup = trials.loc[trials["trial_index"].duplicated(), "trial_index"].tolist()
            add("trials.duplicates", "fail", dup[:10], "unique trial_index")
        else:
            add("trials.duplicates", "pass", len(trials))
        add("trials.count", "pass", len(trials), "reported only",
            "Counts are compared with the design in compare_experiment_spec_and_output.")

        condition_counts = {str(k): int(v) for k, v in trials["condition"].value_counts().items()}
        add("trials.conditions", "pass", condition_counts)

        required = trials[_numeric(trials["response_required"]).fillna(0).astype(int) == 1]
        responded = required[_numeric(required.get("rt")).notna()] if not required.empty else required
        if not required.empty:
            miss = required[~_numeric(required["rt"]).notna()]
            rate = 1.0 - len(miss) / len(required)
            add("responses.completeness", "pass" if len(miss) == 0 else "warning",
                {"required": len(required), "missing": len(miss), "rate": round(rate, 4)},
                "no missing responses", "Missing responses are behavioural omissions, not trigger failures.")
            correct = _numeric(required.get("correct"))
            accuracy = float((correct == 1).sum()) / len(required) if len(required) else None
            add("responses.accuracy", "pass" if accuracy is not None else "warning",
                round(accuracy, 4) if accuracy is not None else None, "computed over response trials")
        else:
            add("responses.completeness", "not_verified", "no response trials", "not applicable")

        rt = _numeric(required["rt"]).dropna() if not required.empty else pd.Series(dtype=float)
        if len(rt):
            bad = int(((rt < 0) | (rt > float(read_yaml(project / "experiment.yaml")["timing"]["response_window_s"]) + 0.5)).sum())
            add("responses.rt", "pass" if bad == 0 else "warning",
                {"n": len(rt), "mean": round(float(rt.mean()), 4),
                 "sd": round(float(rt.std(ddof=1)), 4) if len(rt) > 1 else None,
                 "median": round(float(rt.median()), 4),
                 "min": round(float(rt.min()), 4), "max": round(float(rt.max()), 4),
                 "out_of_window": bad},
                "RT within the response window")
        else:
            add("responses.rt", "not_verified", "no RT values", "not applicable")

        if events:
            wrong = [e for e in events if e.get("output_status") in ("output_error", "error")]
            add("events.output_status", "pass" if not wrong else "fail",
                {"errors": len(wrong)}, "no event-output errors")
        else:
            add("events.output_status", "not_verified", "no events", "event log")

        # Timing: captured software onset versus planned onset.
        planned = _numeric(trials.get("planned_onset", pd.Series(dtype=float)))
        actual = _numeric(trials.get("actual_onset", pd.Series(dtype=float)))
        valid = planned.notna() & actual.notna()
        if valid.any():
            err = (actual[valid] - planned[valid]).abs()
            add("timing.onset_error", "pass" if float(err.max()) <= 0.1 else "warning",
                {"n": int(valid.sum()), "mean_abs_s": round(float(err.mean()), 4),
                 "max_abs_s": round(float(err.max()), 4)},
                "software onset close to the plan",
                "Large deviations may reflect display or CPU scheduling, not necessarily a script bug.")
        else:
            add("timing.onset_error", "not_verified", "no onset values", "planned vs actual onset")
        add("timing.hardware_verified", "not_verified", "false", "independent measurement",
            "No photodiode, microphone, LSL receiver or hardware trigger monitor was used.")

        overall = _overall(checks)
        result = {
            "overall": overall,
            "checks": checks,
            "issues": issues,
            "metrics": {
                "trials": len(trials),
                "conditions": condition_counts,
                "events": len(events),
                "responses": len(responses),
                "response_required": len(required),
                "accuracy": round(accuracy, 4) if "accuracy" in locals() and accuracy is not None else None,
            },
            "run_dir": str(run),
        }
        out = run / "data_inspection.json"
        atomic_write_json(out, result)
        return envelope.success(
            "inspect_experiment_data",
            result,
            warnings=[i["message"] for i in issues],
            artifact_list=[envelope.artifact(out, "data_inspection")],
            interpretation_limits=[
                "Behavioural log checks do not validate the physical stimulus or the neural data.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="inspect_experiment_data")
    except Exception as exc:
        return envelope.failure("DATA_INSPECTION_FAILED", str(exc), action="inspect_experiment_data")


def generate_qc_report(settings: Settings, project_path: str, run_id: str = "", fmt: str = "both") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        run = _get_run(project, run_id)
        inspection = inspect_data(settings, project_path, run_id)
        if not inspection.get("success"):
            return inspection
        cfg = read_yaml(project / "experiment.yaml") or {}
        meta = read_json(run / "run_metadata.json") or {}
        trials = _load_trials(run)
        checks: list[dict] = list((inspection.get("result") or {}).get("checks", []))

        # Event integrity via the dedicated verifier.
        ev = validate_event_log(settings, project_path, run.name if run_id else run.name)
        ev_result = ev.get("result") or {}
        if ev.get("success"):
            add = {
                "check": "events.integrity",
                "status": "pass" if ev_result.get("overall") == "PASS" else
                          ("warning" if ev_result.get("overall") == "WARNING" else "fail"),
                "observed": {"overall": ev_result.get("overall"),
                             "missing": ev_result.get("missing"), "extra": ev_result.get("extra")},
                "expected": "no missing or extra deterministic events",
                "message": "" if ev_result.get("overall") == "PASS" else "Event integrity issues were found.",
                "remedy": "Inspect events.tsv and the generated script.",
            }
            checks.append(add)
        else:
            checks.append({
                "check": "events.integrity", "status": "fail",
                "observed": ev.get("errors"), "expected": "valid event log",
                "message": "The event log could not be verified.", "remedy": "Run validate_event_log.",
            })

        # Log errors.
        log_path = run / "experiment.log"
        log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
        error_lines = [line for line in log_text.splitlines() if " ERROR " in line or line.startswith("Traceback")]
        checks.append({
            "check": "log.errors", "status": "pass" if not error_lines else "fail",
            "observed": len(error_lines), "expected": 0,
            "message": "" if not error_lines else "Errors were written to experiment.log.",
            "remedy": "Read get_experiment_log.",
        })

        # File integrity.
        file_hashes = {}
        for name in ("trials.csv", "events.tsv", "responses.tsv", "experiment.log", "run_metadata.json"):
            path = run / name
            if path.is_file():
                file_hashes[name] = sha256_file(path)
        checks.append({
            "check": "files.sha256", "status": "pass", "observed": file_hashes,
            "expected": "recorded hashes", "message": "",
        })

        # Timing and frame information.
        planned = _numeric(trials.get("planned_onset", pd.Series(dtype=float)))
        actual = _numeric(trials.get("actual_onset", pd.Series(dtype=float)))
        valid = planned.notna() & actual.notna()
        timing = {}
        if valid.any():
            err = (actual[valid] - planned[valid]).abs()
            timing = {"mean_abs_onset_error_s": round(float(err.mean()), 4),
                      "max_abs_onset_error_s": round(float(err.max()), 4)}
        frames = _numeric(trials.get("frame", pd.Series(dtype=float))).dropna()
        checks.append({
            "check": "timing.software", "status": "pass" if timing and timing["max_abs_onset_error_s"] <= 0.1 else "warning",
            "observed": timing, "expected": "software onset error <= 0.1 s",
            "message": "" if timing else "No onset values were available.",
        })
        checks.append({
            "check": "timing.hardware", "status": "not_verified",
            "observed": "software clock only", "expected": "independent photodiode/microphone/hardware monitor",
            "message": "Physical stimulus onset and external-device receipt were not independently verified.",
            "remedy": "Use a photodiode, microphone, LSL receiver or trigger monitor for timing validation.",
        })
        checks.append({
            "check": "frames.drop", "status": "not_verified",
            "observed": {"frame_values": len(frames)}, "expected": "frame-level drop analysis",
            "message": "Frame values are recorded, but dropped-frame analysis requires display-refresh data not collected here.",
        })

        not_performed = [
            "Physical stimulus onset measured with a photodiode or microphone",
            "Hardware trigger latency and external-device receipt",
            "Clock alignment with EEG/MEG/fNIRS acquisition",
            "Neural/physiological data quality after acquisition",
            "Participant compliance or strategy beyond behavioural logs",
        ]
        overall = _overall(checks, hardware_check=True)
        report = {
            "overall": overall,
            "run_id": run.name,
            "experiment_name": cfg.get("experiment_name"),
            "experiment_type": cfg.get("experiment_type"),
            "environment": {
                "psychopy": meta.get("psychopy"),
                "python": meta.get("python"),
                "platform": meta.get("platform"),
            },
            "metrics": (inspection.get("result") or {}).get("metrics", {}),
            "timing": timing,
            "checks": checks,
            "checks_not_performed": not_performed,
            "verification_status": "software_only",
            "files": file_hashes,
            "generated_at": envelope.now_iso(),
        }
        json_path = run / "qc_report.json"
        md_path = run / "qc_report.md"
        atomic_write_json(json_path, report)
        lines = [
            f"# QC report — {run.name}",
            "",
            f"- Overall: **{overall}**",
            f"- Experiment: {cfg.get('experiment_name')} ({cfg.get('experiment_type')})",
            f"- PsychoPy: {meta.get('psychopy')} / Python {meta.get('python')}",
            "- Verification: software-only (hardware timing not verified)",
            "",
            "## Checks",
            "",
            "| Check | Status | Observed | Expected |",
            "|---|---|---|---|",
        ]
        for c in checks:
            obs = str(c.get("observed", "")).replace("|", "\\|")[:160]
            exp = str(c.get("expected", "")).replace("|", "\\|")[:120]
            lines.append(f"| {c['check']} | {c['status']} | {obs} | {exp} |")
        lines += ["", "## Checks not performed", ""]
        lines += [f"- {x}" for x in not_performed]
        lines += ["", "## Interpretation boundary", "",
                  "A PASS in this report means the software log is internally consistent. "
                  "It does not mean the physical timing or the scientific result is valid. "
                  "Any use with EEG/MEG/fNIRS requires independent timing verification."]
        atomic_write_text(md_path, "\n".join(lines) + "\n")
        artifact_list = [
            envelope.artifact(json_path, "qc_report_json"),
            envelope.artifact(md_path, "qc_report_markdown"),
        ]
        return envelope.success(
            "generate_experiment_qc_report",
            report,
            warnings=[c["message"] for c in checks if c["status"] in ("warning", "fail", "not_verified")],
            artifact_list=artifact_list,
            interpretation_limits=[
                "QC is software-only: physical stimulus timing and external-device receipt are not verified.",
                "A missing hardware verification is reported as not_verified, never as PASS.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="generate_experiment_qc_report")
    except Exception as exc:
        return envelope.failure("QC_FAILED", str(exc), action="generate_experiment_qc_report")


def compare_spec_and_output(settings: Settings, project_path: str, run_id: str = "") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        run = _get_run(project, run_id)
        cfg = read_yaml(project / "experiment.yaml") or {}
        trials = _load_trials(run)
        events = _read_events(run)
        meta = read_json(run / "run_metadata.json") or {}
        smoke_timing = meta.get("smoke_timing") or {}
        with (project / "conditions.csv").open("r", encoding="utf-8-sig", newline="") as fh:
            conditions = list(csv.DictReader(fh))
        checks: list[dict] = []
        expected_total = int(cfg.get("blocks", 0)) * int(cfg.get("trials_per_block", 0))
        subset = bool(meta.get("smoke_subset"))
        if len(trials) == expected_total:
            _item(checks, "trials.count", "pass", len(trials), expected_total)
        elif subset and len(trials) < expected_total:
            _item(checks, "trials.count", "warning", len(trials), expected_total,
                  "Smoke runs may execute a subset of the design.")
        else:
            _item(checks, "trials.count", "fail", len(trials), expected_total,
                  "Executed trial count differs from blocks × trials_per_block.")
        cond_expected = Counter(c["condition"] for c in conditions)
        cond_actual = Counter(str(x) for x in trials["condition"])
        if cond_expected == cond_actual:
            _item(checks, "conditions.counts", "pass", dict(cond_actual))
        elif subset and all(cond_actual[k] <= cond_expected[k] for k in cond_actual):
            _item(checks, "conditions.counts", "warning", dict(cond_actual), dict(cond_expected),
                  "Smoke runs may execute only part of the design.")
        else:
            _item(checks, "conditions.counts", "fail", dict(cond_actual), dict(cond_expected),
                  "Condition counts differ between conditions.csv and trials.csv.")
        planned_order = [c["event_name"] for c in conditions[:len(trials)]]
        actual_order = [str(x) for x in trials["event_name"]]
        if planned_order == actual_order:
            _item(checks, "events.order", "pass", len(actual_order))
        else:
            _item(checks, "events.order", "fail", "order differs", "same order as conditions.csv",
                  "The executed event order does not match the condition file.")
        expected_events = Counter(planned_order)
        blocks = {c["block"] for c in conditions[:len(trials)]}
        expected_events["BLOCK_START"] = len(blocks)
        expected_events["BLOCK_END"] = len(blocks)
        actual_events = Counter(e["event_name"] for e in events)
        missing = {k: v - actual_events.get(k, 0) for k, v in expected_events.items() if actual_events.get(k, 0) < v}
        extra = {k: actual_events[k] - v for k, v in expected_events.items() if actual_events[k] > v}
        if not missing and not extra:
            _item(checks, "events.counts", "pass", dict(actual_events))
        else:
            _item(checks, "events.counts", "fail", {"missing": missing, "extra": extra},
                  dict(expected_events), "Event counts differ from the design.")
        # Parameter fidelity.  Smoke runs intentionally shorten timing, so the
        # comparison uses the smoke overrides recorded in run_metadata.json.
        expected_stim = smoke_timing.get("stimulus_duration_s", cfg.get("timing", {}).get("stimulus_duration_s"))
        isi_lo = float(smoke_timing.get("isi_min_s", cfg.get("timing", {}).get("isi_min_s", 0.0)))
        isi_hi = float(smoke_timing.get("isi_max_s", cfg.get("timing", {}).get("isi_max_s", 0.0)))
        for col, expected in (("stimulus_duration_s", expected_stim), ("isi_s", None)):
            if expected is not None and col in trials:
                values = _numeric(trials[col]).dropna()
                ok = bool(len(values)) and bool(np.allclose(values, float(expected), atol=1e-3))
                _item(checks, f"parameters.{col}", "pass" if ok else "fail",
                      {"mean": round(float(values.mean()), 4) if len(values) else None},
                      float(expected), "Executed parameter differs from the design.")
            elif col in trials:
                values = _numeric(trials[col]).dropna()
                ok = bool(len(values)) and bool(values.min() >= isi_lo - 1e-3 and values.max() <= isi_hi + 1e-3)
                _item(checks, f"parameters.{col}", "pass" if ok else "warning",
                      {"min": round(float(values.min()), 4) if len(values) else None,
                       "max": round(float(values.max()), 4) if len(values) else None},
                      [isi_lo, isi_hi], "Executed ISI lies outside the configured range.")
        overall = _overall(checks)
        result = {"overall": overall, "checks": checks, "run_dir": str(run)}
        out = run / "spec_output_comparison.json"
        atomic_write_json(out, result)
        return envelope.success(
            "compare_experiment_spec_and_output",
            result,
            warnings=[i["message"] for i in checks if i["status"] in ("warning", "fail")],
            artifact_list=[envelope.artifact(out, "spec_output_comparison")],
            interpretation_limits=[
                "This compares the design file with the behavioural output; it does not validate the physical display or audio timing.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="compare_experiment_spec_and_output")
    except Exception as exc:
        return envelope.failure("COMPARISON_FAILED", str(exc), action="compare_experiment_spec_and_output")
