"""Automated preflight, smoke test and spec-vs-output comparison wrappers."""
from __future__ import annotations

import time
from pathlib import Path

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    atomic_write_json,
    read_yaml,
    resolve_project_path,
    sha256_file,
)
from .config_service import validate_config_dict
from .data_service import compare_spec_and_output, generate_qc_report, inspect_data
from .event_service import validate_event_log, validate_event_mapping
from .runtime_service import RuntimeManager, _run_id
from .validation_service import inspect_logic, validate_script


def preflight_test(settings: Settings, project_path: str) -> dict:
    """Static preflight: no window, no audio, no child process."""
    try:
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml") or {}
        if not config:
            raise SecurityError("CONFIG_NOT_FOUND", f"No experiment.yaml in {project}")
        checks: list[dict] = []
        cfg_checks, cfg_overall = validate_config_dict(config, settings)
        checks.append({
            "check": "config.valid", "status": "pass" if cfg_overall != "FAIL" else "fail",
            "observed": cfg_overall, "expected": "PASS or WARNING",
            "message": "" if cfg_overall != "FAIL" else "Configuration validation failed.",
        })
        for path, name in ((project / "conditions.csv", "conditions.exists"),
                           (project / "scripts" / "experiment.py", "script.exists"),
                           (project / "event_mapping.yaml", "event_mapping.exists")):
            checks.append({
                "check": name, "status": "pass" if path.is_file() else "fail",
                "observed": str(path), "expected": "existing file",
                "message": "" if path.is_file() else f"{path.name} is missing.",
            })
        if (project / "scripts" / "experiment.py").is_file():
            sv = validate_script(settings, project_path)
            overall = (sv.get("result") or {}).get("overall", "FAIL")
            checks.append({
                "check": "script.valid", "status": "pass" if overall != "FAIL" else "fail",
                "observed": overall, "expected": "PASS or WARNING",
                "message": "" if overall != "FAIL" else "Static script validation failed.",
            })
            lv = inspect_logic(settings, project_path)
            lo = (lv.get("result") or {}).get("overall", "FAIL")
            checks.append({
                "check": "logic.valid", "status": "pass" if lo != "FAIL" else "fail",
                "observed": lo, "expected": "PASS or WARNING",
                "message": "" if lo != "FAIL" else "Logic inspection failed.",
            })
        if (project / "event_mapping.yaml").is_file():
            em = validate_event_mapping(settings, project_path)
            eo = (em.get("result") or {}).get("overall", "FAIL")
            checks.append({
                "check": "event_mapping.valid", "status": "pass" if eo != "FAIL" else "fail",
                "observed": eo, "expected": "PASS or WARNING",
                "message": "" if eo != "FAIL" else "Event mapping validation failed.",
            })
        python = Path(settings.runtime.psychopy_python)
        checks.append({
            "check": "runtime.python", "status": "pass" if python.is_file() else "fail",
            "observed": str(python), "expected": "Python executable",
            "message": "" if python.is_file() else "Configured Python is missing.",
        })
        checks.append({
            "check": "display.probe", "status": "not_verified",
            "observed": "not probed", "expected": "graphical session available",
            "message": "Preflight does not open a window; the smoke test performs the actual display probe.",
        })
        checks.append({
            "check": "audio.probe", "status": "not_verified",
            "observed": "not probed", "expected": "audio device available",
            "message": "Preflight does not play audio; real auditory runs need a verified audio backend.",
        })
        statuses = {c["status"] for c in checks}
        overall = "FAIL" if "fail" in statuses else ("WARNING" if ("warning" in statuses or "not_verified" in statuses) else "PASS")
        out = project / "docs" / "preflight_report.json"
        report = {"overall": overall, "checks": checks, "config_checks": cfg_checks,
                  "config_sha256": sha256_file(project / "experiment.yaml"),
                  "generated_at": envelope.now_iso()}
        atomic_write_json(out, report)
        return envelope.success(
            "run_experiment_preflight_test",
            {"ready": overall != "FAIL", **report},
            warnings=[c["message"] for c in checks if c["status"] in ("warning", "fail", "not_verified")],
            artifact_list=[envelope.artifact(out, "preflight_report")],
            interpretation_limits=[
                "Preflight is static. It does not prove that a window, display refresh, audio device or hardware trigger works.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="run_experiment_preflight_test")
    except Exception as exc:
        return envelope.failure("PREFLIGHT_FAILED", str(exc), action="run_experiment_preflight_test")


def _next_smoke_run(project: Path) -> str:
    for i in range(1, 100):
        candidate = f"{i:03d}"
        run_dir = project / "runs" / _run_id("smoke", "001", candidate)
        if not (run_dir / "trials.csv").exists():
            return candidate
    raise SecurityError("SMOKE_RUNS_EXHAUSTED", "Could not find a free smoke-test run id")


def smoke_test(settings: Settings, project_path: str) -> dict:
    """Run a short, virtual-participant experiment and verify its output."""
    try:
        project = resolve_project_path(project_path, settings)
        run_number = _next_smoke_run(project)
        manager = RuntimeManager(settings)
        prep = manager.prepare(
            project_path, "smoke", "001", run_number,
            fullscreen=False, smoke=True, no_audio=True,
        )
        if not prep.get("success"):
            return prep
        if not (prep.get("result") or {}).get("ready"):
            return envelope.failure(
                "SMOKE_PREPARE_FAILED",
                "Smoke-test preflight did not pass",
                hint=str((prep.get("result") or {}).get("checks"))[:1500],
                action="run_experiment_smoke_test",
            )
        started = manager.start(
            project_path, "smoke", "001", run_number,
            authorized=True, fullscreen=False, smoke=True, no_audio=True,
        )
        if not started.get("success"):
            return started
        run_id = (started.get("result") or {}).get("run_id")
        deadline = time.time() + settings.runtime.smoke_timeout_seconds
        final = {}
        while time.time() < deadline:
            st = manager.status(project_path, run_id)
            final = st.get("result") or {}
            if not final.get("running") and final.get("status") in ("finished", "stopped", "error",
                                                                      "exited_without_final_state"):
                break
            time.sleep(0.5)
        else:
            manager.stop(project_path, run_id, force=True)
            return envelope.failure(
                "SMOKE_TIMEOUT",
                f"Smoke test exceeded {settings.runtime.smoke_timeout_seconds}s and was stopped",
                hint=(manager.log(project_path, run_id).get("result") or {}).get("log_tail", ""),
                action="run_experiment_smoke_test",
            )
        log = manager.log(project_path, run_id)
        log_tail = (log.get("result") or {}).get("log_tail", "")
        if final.get("status") != "finished":
            return envelope.failure(
                "SMOKE_RUN_FAILED",
                f"Smoke run ended with status: {final.get('status')}",
                hint=log_tail[-3000:],
                action="run_experiment_smoke_test",
            )
        data = inspect_data(settings, project_path, run_id)
        events = validate_event_log(settings, project_path, run_id)
        qc = generate_qc_report(settings, project_path, run_id)
        comparison = compare_spec_and_output(settings, project_path, run_id)
        results = {
            "run_id": run_id,
            "status": final.get("status"),
            "data_inspection": (data.get("result") or {}).get("overall"),
            "event_validation": (events.get("result") or {}).get("overall"),
            "qc": (qc.get("result") or {}).get("overall"),
            "comparison": (comparison.get("result") or {}).get("overall"),
            "log_tail": log_tail[-2000:],
            "artifacts": {
                "qc_report": (qc.get("result") or {}).get("files"),
                "run_dir": (final.get("run_dir") or ""),
            },
        }
        hard_fail = any(
            results[k] == "FAIL"
            for k in ("data_inspection", "event_validation", "qc", "comparison")
        )
        if hard_fail:
            return envelope.failure(
                "SMOKE_ASSERTION_FAILED",
                "The smoke run completed, but one or more verification stages returned FAIL",
                hint=str(results)[:3000],
                action="run_experiment_smoke_test",
            )
        return envelope.success(
            "run_experiment_smoke_test",
            {
                **results,
                "note": "Virtual participant, shortened timings, no audio; this is an integration test, not a real experiment.",
                "hardware_verified": False,
            },
            warnings=[
                "Smoke test uses a virtual participant and shortened timings.",
                "QC is expected to be WARNING while hardware timing is unverified.",
            ],
            interpretation_limits=[
                "A smoke PASS means the software pipeline works end to end; it says nothing about physical timing or scientific validity.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="run_experiment_smoke_test")
    except Exception as exc:
        return envelope.failure("SMOKE_FAILED", str(exc), action="run_experiment_smoke_test")
