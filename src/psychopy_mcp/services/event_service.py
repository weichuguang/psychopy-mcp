"""Event mapping, event-output configuration, log verification and BIDS export."""
from __future__ import annotations

import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path

from .. import envelope
from ..config import Settings
from ..schemas.events import EventMapping, EventOutputConfig
from ..security import (
    SecurityError,
    atomic_write_json,
    atomic_write_yaml,
    read_json,
    read_yaml,
    resolve_project_path,
    resolve_run_dir,
    sha256_file,
)
from .config_service import REQUIRED_EVENTS

INTERFACES = ("file", "lsl", "serial", "parallel")


def _item(items, check, status, observed="", expected="", message="", remedy=""):
    items.append({
        "check": check, "status": status, "observed": observed,
        "expected": expected, "message": message, "remedy": remedy,
    })


def _overall(items):
    statuses = {i["status"] for i in items}
    return "FAIL" if "fail" in statuses else ("WARNING" if "warning" in statuses else "PASS")


def capability(interface: str) -> dict:
    if interface == "file":
        return {"available": True, "detail": "Built-in TSV event log."}
    if interface == "lsl":
        ok = importlib.util.find_spec("pylsl") is not None
        return {"available": ok, "detail": "pylsl importable" if ok else "pylsl is not installed"}
    if interface == "serial":
        ok = importlib.util.find_spec("serial") is not None
        return {"available": ok, "detail": "pyserial importable" if ok else "pyserial is not installed"}
    if interface == "parallel":
        try:
            from psychopy import parallel  # noqa: F401

            return {"available": True, "detail": "psychopy.parallel importable; port I/O not tested"}
        except Exception as exc:
            return {"available": False, "detail": f"psychopy.parallel unavailable: {exc}"}
    return {"available": False, "detail": f"Unknown interface: {interface}"}


def create_event_mapping(
    settings: Settings,
    project_path: str,
    events: dict[str, int] | None = None,
    device_interface: str = "file",
    description: str = "",
    overwrite: bool = False,
) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml") or {}
        if events is None:
            if not config:
                raise SecurityError("CONFIG_NOT_FOUND", f"No experiment.yaml in {project}")
            events = dict(config["events"])
        if config and events != config.get("events"):
            raise SecurityError(
                "EVENT_MAPPING_MISMATCH",
                "The supplied event mapping differs from experiment.yaml",
                "Update the experiment configuration first; the generated script reads its embedded CONFIG.",
            )
        if device_interface not in INTERFACES:
            raise SecurityError("BAD_INTERFACE", f"interface must be one of {INTERFACES}")
        model = EventMapping(
            events=events,
            device_interface=device_interface,
            description=description or "Unified event mapping",
        )
        path = project / "event_mapping.yaml"
        if path.is_file() and not overwrite:
            existing = read_yaml(path) or {}
            if existing.get("events") == model.events:
                return envelope.success(
                    "create_event_mapping",
                    {"event_mapping_path": str(path), "events": model.events},
                    warnings=["An identical event_mapping.yaml already exists; it was not rewritten."],
                    artifact_list=[envelope.artifact(path, "event_mapping")],
                )
            raise SecurityError(
                "EVENT_MAPPING_EXISTS",
                f"event_mapping.yaml already exists in {project}",
                "Set overwrite=true only after explicit user confirmation.",
            )
        atomic_write_yaml(path, model.model_dump())
        return envelope.success(
            "create_event_mapping",
            {
                "event_mapping_path": str(path),
                "events": model.events,
                "count": len(model.events),
                "device_interface": model.device_interface,
            },
            artifact_list=[envelope.artifact(path, "event_mapping")],
            interpretation_limits=[
                "Event codes are logistics, not semantics: a code is only meaningful once its role is documented and verified.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="create_event_mapping")


def validate_event_mapping(settings: Settings, project_path: str) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        path = project / "event_mapping.yaml"
        if not path.is_file():
            raise SecurityError("EVENT_MAPPING_NOT_FOUND", f"No event_mapping.yaml in {project}")
        mapping = EventMapping.model_validate(read_yaml(path))
        config = read_yaml(project / "experiment.yaml") or {}
        checks: list[dict] = []
        names = list(mapping.events)
        codes = list(mapping.events.values())
        if len(names) != len(set(names)):
            _item(checks, "mapping.unique_names", "fail", names, "unique names")
        else:
            _item(checks, "mapping.unique_names", "pass", len(names))
        if len(codes) != len(set(codes)):
            _item(checks, "mapping.unique_codes", "fail", codes, "unique codes")
        else:
            _item(checks, "mapping.unique_codes", "pass", len(codes))
        if any(not (0 <= int(c) <= 255) for c in codes):
            _item(checks, "mapping.code_range", "fail", codes, "0..255")
        else:
            _item(checks, "mapping.code_range", "pass", codes)
        if config:
            required = REQUIRED_EVENTS.get(config.get("experiment_type"), [])
            missing = [n for n in required if n not in mapping.events]
            if missing:
                _item(checks, "mapping.required", "fail", missing, required,
                      "The mapping is missing events required by this paradigm.")
            else:
                _item(checks, "mapping.required", "pass", len(required))
            if mapping.events != config.get("events"):
                _item(checks, "mapping.matches_config", "fail", mapping.events, config.get("events"),
                      "event_mapping.yaml and experiment.yaml disagree.",
                      "Regenerate the mapping from the configuration.")
            else:
                _item(checks, "mapping.matches_config", "pass", "identical")
            ifaces = {
                str(mapping.device_interface),
                str(config.get("output", {}).get("event_interface", "file")),
            }
            _item(checks, "mapping.interface", "pass" if len(ifaces) == 1 else "warning",
                  sorted(ifaces), "consistent interface")
        else:
            _item(checks, "mapping.config", "warning", "missing", "experiment.yaml",
                  "There is no experiment configuration to compare against.")
        cap = capability(mapping.device_interface)
        _item(checks, "mapping.capability", "pass" if cap["available"] else "warning",
              cap, "interface importable", "Hardware delivery is not verified by importability alone.")
        overall = _overall(checks)
        return envelope.success(
            "validate_event_mapping",
            {"valid": overall != "FAIL", "overall": overall, "checks": checks,
             "mapping_path": str(path), "device_interface": mapping.device_interface,
             "capability": cap},
            warnings=[i["message"] for i in checks if i["status"] in ("warning", "fail")],
            artifact_list=[envelope.artifact(path, "event_mapping")],
            interpretation_limits=[
                "Passing this check means the mapping is internally consistent; it does not mean a device received any event.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="validate_event_mapping")
    except Exception as exc:
        return envelope.failure("EVENT_MAPPING_INVALID", str(exc), action="validate_event_mapping")


def configure_event_output(
    settings: Settings,
    project_path: str,
    interface: str = "file",
    lsl_stream_name: str = "PsychoPy-MCP",
    lsl_stream_type: str = "Markers",
    serial_port: str = "",
    serial_baudrate: int = 115200,
    parallel_address: int = 0,
    pulse_width_ms: float = 10.0,
    enabled: bool = True,
) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        if interface not in INTERFACES:
            raise SecurityError("BAD_INTERFACE", f"interface must be one of {INTERFACES}")
        if interface == "serial" and not serial_port:
            raise SecurityError("BAD_PARAMS", "serial_port is required for interface='serial'")
        cfg = EventOutputConfig(
            interface=interface,
            lsl_stream_name=lsl_stream_name,
            lsl_stream_type=lsl_stream_type,
            serial_port=serial_port,
            serial_baudrate=int(serial_baudrate),
            parallel_address=int(parallel_address),
            pulse_width_ms=float(pulse_width_ms),
            enabled=bool(enabled),
        )
        path = project / "event_output.yaml"
        atomic_write_yaml(path, cfg.model_dump())
        cap = capability(interface)
        warnings = []
        if not cap["available"]:
            warnings.append(
                f"Interface '{interface}' is not currently available: {cap['detail']}. "
                "The generated script will fall back to the file log."
            )
        if interface != "file":
            warnings.append(
                "Hardware event delivery has not been verified. Importability is not evidence of millisecond synchronisation."
            )
        return envelope.success(
            "configure_event_output",
            {
                "event_output_path": str(path),
                "config": cfg.model_dump(),
                "capability_available": cap["available"],
                "capability_detail": cap["detail"],
                "hardware_verified": False,
            },
            warnings=warnings,
            artifact_list=[envelope.artifact(path, "event_output_config")],
            interpretation_limits=[
                "This tool writes a configuration. It does not test the external device, its latency, or its clock.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="configure_event_output")
    except Exception as exc:
        return envelope.failure("BAD_EVENT_OUTPUT", str(exc), action="configure_event_output")


def _event_test_log(project: Path) -> Path:
    path = project / "docs" / "event_test_log.tsv"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def send_event(
    settings: Settings,
    project_path: str,
    event_name: str,
    event_code: int | None = None,
    trial_index: int | None = None,
    condition: str = "",
    metadata: dict | None = None,
    dry_run: bool = True,
    confirm_hardware: bool = False,
) -> dict:
    """Interface test only; the real-time send happens inside the generated script."""
    try:
        project = resolve_project_path(project_path, settings)
        mapping = EventMapping.model_validate(read_yaml(project / "event_mapping.yaml") or {})
        if event_name not in mapping.events:
            raise SecurityError(
                "UNKNOWN_EVENT",
                f"Event is not in event_mapping.yaml: {event_name}",
                "Available: " + ", ".join(sorted(mapping.events)),
            )
        resolved_code = int(event_code if event_code is not None else mapping.events[event_name])
        if not (0 <= resolved_code <= 255):
            raise SecurityError("BAD_EVENT_CODE", "event_code must be in [0, 255]")
        log_path = _event_test_log(project)
        write_header = not log_path.is_file()
        out_cfg = EventOutputConfig.model_validate(read_yaml(project / "event_output.yaml") or {})
        if not dry_run and not confirm_hardware:
            raise SecurityError(
                "CONFIRMATION_REQUIRED",
                "Sending to event-output hardware requires confirm_hardware=true",
                "Only do this when the user has authorised the physical device.",
            )
        status = "dry_run"
        detail = "No interface was opened."
        if not dry_run:
            if out_cfg.interface == "lsl":
                try:
                    from pylsl import StreamInfo, StreamOutlet

                    info = StreamInfo(
                        name=out_cfg.lsl_stream_name, type=out_cfg.lsl_stream_type,
                        channel_count=1, nominal_srate=0, channel_format="int32",
                        source_id="psychopy_mcp_test",
                    )
                    StreamOutlet(info).push_sample([resolved_code])
                    status = "lsl_sent_unverified"
                    detail = "Pushed one sample; external receipt was not verified."
                except Exception as exc:
                    raise SecurityError("EVENT_OUTPUT_FAILED", f"LSL send failed: {exc}") from exc
            elif out_cfg.interface == "serial":
                try:
                    import serial

                    with serial.Serial(out_cfg.serial_port, out_cfg.serial_baudrate, timeout=0.2) as ser:
                        ser.write(bytes([resolved_code & 0xFF]))
                    status = "serial_sent_unverified"
                    detail = "Wrote one byte; device receipt was not verified."
                except Exception as exc:
                    raise SecurityError("EVENT_OUTPUT_FAILED", f"Serial send failed: {exc}") from exc
            elif out_cfg.interface == "parallel":
                try:
                    from psychopy import core, parallel

                    parallel.setData(resolved_code & 0xFF)
                    core.wait(float(out_cfg.pulse_width_ms) / 1000.0)
                    parallel.setData(0)
                    status = "parallel_sent_unverified"
                    detail = "Pulsed the parallel port; device receipt was not verified."
                except Exception as exc:
                    raise SecurityError("EVENT_OUTPUT_FAILED", f"Parallel send failed: {exc}") from exc
            else:
                status = "file_test"
                detail = "File interface has no external device; the test event was logged."
        with log_path.open("a", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, delimiter="\t")
            if write_header:
                writer.writerow(["timestamp", "event_name", "event_code", "trial_index",
                                 "condition", "dry_run", "status", "detail", "metadata"])
            writer.writerow([
                envelope.now_iso(), event_name, resolved_code, trial_index if trial_index is not None else "",
                condition, int(bool(dry_run)), status, detail, json.dumps(metadata or {}, ensure_ascii=False),
            ])
        return envelope.success(
            "send_event",
            {
                "event_name": event_name,
                "event_code": resolved_code,
                "dry_run": bool(dry_run),
                "status": status,
                "detail": detail,
                "log_path": str(log_path),
                "hardware_verified": False,
            },
            warnings=[
                "This is an interface test, not a real-time experiment event.",
                "Delivery to an external recording system is not verified by this tool.",
            ] if not dry_run else ["Dry run: nothing was sent to hardware."],
            artifact_list=[envelope.artifact(log_path, "event_test_log")],
            interpretation_limits=[
                "A successful send only means the call did not raise. It does not establish timing or receipt.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="send_event")


def _latest_run(project: Path) -> Path:
    runs = project / "runs"
    if not runs.is_dir():
        raise SecurityError("RUN_NOT_FOUND", f"No runs/ directory in {project}")
    candidates = [p for p in runs.iterdir() if p.is_dir() and (p / "events.tsv").is_file()]
    if not candidates:
        raise SecurityError("RUN_NOT_FOUND", f"No completed run with events.tsv in {runs}")
    return sorted(candidates, key=lambda p: p.stat().st_mtime)[-1]


def _get_run(project: Path, run_id: str) -> Path:
    if run_id:
        run = resolve_run_dir(project, run_id)
        if not run.is_dir():
            raise SecurityError("RUN_NOT_FOUND", f"No such run: {run}")
        return run
    return _latest_run(project)


def _read_events(run: Path) -> list[dict]:
    path = run / "events.tsv"
    if not path.is_file():
        raise SecurityError("EVENTS_NOT_FOUND", f"No events.tsv in {run}")
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def _read_trials(run: Path) -> list[dict]:
    path = run / "trials.csv"
    if not path.is_file():
        raise SecurityError("TRIALS_NOT_FOUND", f"No trials.csv in {run}")
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def validate_event_log(settings: Settings, project_path: str, run_id: str = "") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        run = _get_run(project, run_id)
        events = _read_events(run)
        trials = _read_trials(run)
        mapping = EventMapping.model_validate(read_yaml(project / "event_mapping.yaml") or {})
        checks: list[dict] = []
        expected = Counter(t["event_name"] for t in trials)
        blocks = {t["block"] for t in trials}
        expected["BLOCK_START"] = len(blocks)
        expected["BLOCK_END"] = len(blocks)
        actual = Counter(e["event_name"] for e in events)
        missing = {k: v - actual.get(k, 0) for k, v in expected.items() if actual.get(k, 0) < v}
        extra = {k: actual[k] - v for k, v in expected.items() if actual[k] > v}
        if missing:
            _item(checks, "events.missing", "fail", missing, "no missing deterministic events")
        else:
            _item(checks, "events.missing", "pass", "none")
        if extra:
            _item(checks, "events.extra", "fail", extra, "no extra deterministic events")
        else:
            _item(checks, "events.extra", "pass", "none")
        unknown = sorted({e["event_name"] for e in events if e["event_name"] not in mapping.events})
        if unknown:
            _item(checks, "events.unknown_names", "fail", unknown, "all names mapped")
        else:
            _item(checks, "events.unknown_names", "pass", "none")
        wrong_codes = [
            e for e in events
            if e["event_name"] in mapping.events and int(e["event_code"]) != int(mapping.events[e["event_name"]])
        ]
        if wrong_codes:
            _item(checks, "events.codes", "fail", wrong_codes[:5], "codes match event_mapping.yaml")
        else:
            _item(checks, "events.codes", "pass", len(events))
        duplicates = [
            key for key, count in Counter(
                (e["event_name"], e["trial_index"]) for e in events if e["trial_index"]
            ).items() if count > 1
        ]
        if duplicates:
            _item(checks, "events.duplicates", "fail", duplicates[:8], "one event per trial/type")
        else:
            _item(checks, "events.duplicates", "pass", "none")
        onset_values = []
        order_ok = True
        last_trial = -1
        for e in events:
            if e.get("onset_time") not in ("", None):
                try:
                    onset_values.append(float(e["onset_time"]))
                except ValueError:
                    order_ok = False
            if e.get("trial_index"):
                try:
                    ti = int(e["trial_index"])
                except ValueError:
                    order_ok = False
                    continue
                if ti < last_trial:
                    order_ok = False
                last_trial = ti
        if not order_ok:
            _item(checks, "events.order", "fail", "trials out of order", "monotonic trial order")
        else:
            _item(checks, "events.order", "pass", "monotonic")
        if any(b < a for a, b in zip(onset_values, onset_values[1:])):
            _item(checks, "events.timestamps", "fail", "non-monotonic onset_time", "non-decreasing")
        else:
            _item(checks, "events.timestamps", "pass", len(onset_values), "non-decreasing")
        opportunities = sum(1 for t in trials if str(t.get("response_required")) == "1")
        responses = actual.get("RESPONSE", 0)
        _item(checks, "events.responses", "pass" if responses <= opportunities else "warning",
              responses, f"<= {opportunities} response events",
              "Response omissions are behavioural and are reported, not treated as missing triggers.")
        overall = _overall(checks)
        report = {
            "overall": overall,
            "checks": checks,
            "expected_deterministic": dict(expected),
            "actual": dict(actual),
            "missing": missing,
            "extra": extra,
            "run_dir": str(run),
            "events_sha256": sha256_file(run / "events.tsv"),
        }
        out = run / "event_validation.json"
        atomic_write_json(out, report)
        return envelope.success(
            "validate_event_log",
            report,
            warnings=[i["message"] for i in checks if i["status"] in ("warning", "fail")],
            artifact_list=[envelope.artifact(out, "event_validation")],
            interpretation_limits=[
                "This verifies the software event log against the executed trials, not against an external recording device.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="validate_event_log")
    except Exception as exc:
        return envelope.failure("EVENT_LOG_INVALID", str(exc), action="validate_event_log")


def export_bids_events(
    settings: Settings,
    project_path: str,
    run_id: str = "",
    subject_id: str = "",
    task_name: str = "",
) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        run = _get_run(project, run_id)
        meta = read_json(run / "run_metadata.json") or {}
        sub = subject_id or meta.get("subject_id") or "001"
        task = task_name or str(meta.get("config", {}).get("experiment_type", "experiment"))
        events = _read_events(run)
        trials = {str(t["trial_index"]): t for t in _read_trials(run)}
        rows = []
        for e in events:
            trial = trials.get(str(e.get("trial_index", "")), {})
            extra = {}
            if e.get("extra"):
                try:
                    extra = json.loads(e["extra"])
                except json.JSONDecodeError:
                    extra = {}
            onset = float(e.get("onset_time") or e.get("software_timestamp") or 0.0)
            duration = 0.0
            if e.get("event_name") in {"STD_ONSET", "DEV_ONSET", "GO_ONSET", "NOGO_ONSET",
                                       "CONGRUENT_ONSET", "INCONGRUENT_ONSET",
                                       "TARGET_ONSET", "NONTARGET_ONSET"}:
                try:
                    duration = float(trial.get("stimulus_duration_s", 0.0))
                except (TypeError, ValueError):
                    duration = 0.0
            rows.append({
                "onset": round(onset, 6),
                "duration": round(duration, 6),
                "trial_type": e.get("event_name", ""),
                "response_time": round(float(extra.get("rt", 0.0)), 6) if extra.get("rt") else "",
                "event_code": int(e.get("event_code", 0)),
                "trial_index": e.get("trial_index", ""),
                "block": e.get("block", ""),
                "condition": e.get("condition", ""),
                "response_key": extra.get("key", ""),
                "correct": extra.get("correct", ""),
                "onset_source": "psychopy_software_clock",
                "hardware_verified": "false",
            })
        name = f"sub-{sub}_task-{task}_events.tsv"
        tsv = run / name
        with tsv.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else [
                "onset", "duration", "trial_type", "response_time", "event_code",
                "trial_index", "block", "condition", "response_key", "correct",
                "onset_source", "hardware_verified",
            ], delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
        sidecar = {
            "onset": {"Description": "Event time on the PsychoPy software clock, in seconds from experiment start.",
                      "Units": "s"},
            "duration": {"Description": "Stimulus duration for onset events; 0 for instantaneous markers.", "Units": "s"},
            "trial_type": {"Description": "Event name from event_mapping.yaml."},
            "event_code": {"Description": "Numeric trigger code."},
            "onset_source": {"Description": "Always 'psychopy_software_clock' in this version."},
            "hardware_verified": {"Description": "False: physical onset and external-device receipt were not independently verified."},
            "TimeSource": "PsychoPy software clock (not hardware verified)",
            "BIDSCompliance": "Partial: columns follow BIDS events conventions, but the dataset is not a complete BIDS dataset.",
        }
        json_path = run / f"sub-{sub}_task-{task}_events.json"
        atomic_write_json(json_path, sidecar)
        return envelope.success(
            "export_bids_events",
            {
                "events_tsv": str(tsv),
                "events_json": str(json_path),
                "rows": len(rows),
                "subject_id": sub,
                "task_name": task,
                "time_source": "psychopy_software_clock",
                "hardware_verified": False,
            },
            warnings=[
                "These onsets are PsychoPy software timestamps. They are not external-device event times.",
                "This is a BIDS-style export, not a complete BIDS dataset.",
            ],
            artifact_list=[
                envelope.artifact(tsv, "bids_events_tsv"),
                envelope.artifact(json_path, "bids_events_json"),
            ],
            interpretation_limits=[
                "Do not treat these onsets as acquisition-system timestamps without an explicit clock-alignment validation.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="export_bids_events")
    except Exception as exc:
        return envelope.failure("BIDS_EXPORT_FAILED", str(exc), action="export_bids_events")
