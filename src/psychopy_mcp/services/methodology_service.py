"""Protocol knowledge tools and preflight gates."""
from __future__ import annotations

from .. import envelope
from ..config import Settings
from ..methodology import load_catalog, summary
from ..security import (
    SecurityError,
    atomic_write_json,
    read_yaml,
    resolve_project_path,
)
from .config_service import validate_config_dict
from .event_service import capability

ACTIONS = ("create_config", "generate_conditions", "generate_script", "validate_script",
           "start_run", "event_output", "qc", "export_bids")


def catalog(stage: str = "") -> dict:
    try:
        cat = load_catalog()
        profiles = [
            p for p in sorted(cat["profiles"].values(), key=lambda x: x["id"])
            if not stage or p["stage"] == stage
        ]
        if stage and not profiles:
            return envelope.failure(
                "BAD_PARAMS", f"No method profile for stage: {stage}",
                hint="Available stages: " + ", ".join(cat["stages"]),
                action="method_catalog",
            )
        return envelope.success(
            "method_catalog",
            {**summary(), "profiles": profiles},
            interpretation_limits=[
                "Method profiles describe the checks the server applies; they are not a complete analysis plan.",
            ],
        )
    except Exception as exc:
        return envelope.failure("CATALOG_ERROR", str(exc), action="method_catalog")


def claims(topic: str = "") -> dict:
    try:
        cat = load_catalog()
        wanted = topic.upper()
        if wanted and wanted not in cat["topics"]:
            return envelope.failure(
                "BAD_PARAMS", f"Unknown topic: {topic}",
                hint="Available topics: " + ", ".join(cat["topics"]),
                action="protocol_claims",
            )
        items = [
            c for c in sorted(cat["claims"].values(), key=lambda x: x["id"])
            if not wanted or c["topic"] == wanted
        ]
        return envelope.success(
            "protocol_claims",
            {
                "catalog_version": cat["version"],
                "baseline": cat["baseline"],
                "topics": cat["topics"],
                "count": len(items),
                "claims": items,
            },
        )
    except Exception as exc:
        return envelope.failure("CLAIMS_ERROR", str(exc), action="protocol_claims")


def _check(claim_ids, check, status, observed="", remedy=""):
    return {
        "claim_ids": claim_ids,
        "check": check,
        "status": status,
        "observed": observed,
        "remedy": remedy,
    }


def _gate_add(gate, claim_ids, check, status, observed="", remedy=""):
    gate["items"].append(_check(claim_ids, check, status, observed, remedy))


def preflight(
    settings: Settings,
    project_path: str,
    action: str,
    params: dict | None = None,
    method: str | None = None,
    override_gate: bool = False,
    override_reason: str = "",
) -> dict:
    try:
        if action not in ACTIONS:
            raise SecurityError(
                "BAD_PARAMS", f"Unknown preflight action: {action}",
                "Available actions: " + ", ".join(ACTIONS),
            )
        if method:
            cat = load_catalog()
            if method not in cat["profiles"]:
                raise SecurityError("METHOD_NOT_FOUND", f"No method profile: {method}")
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml") or {}
        params = params or {}
        gate = {
            "action": action,
            "method_id": method,
            "catalog_version": "2026.12",
            "items": [],
            "blocked": False,
        }

        if action == "create_config":
            etype = params.get("experiment_type") or config.get("experiment_type")
            if not etype:
                _gate_add(gate, ["GEN-01"], "config.experiment_type", "blocked",
                          "missing", "Supply experiment_type or create the project config first.")
            else:
                _gate_add(gate, ["GEN-01"], "config.experiment_type", "pass", etype)
            if config:
                checks, overall = validate_config_dict(config, settings)
                for item in checks:
                    if item["status"] == "fail":
                        _gate_add(gate, ["RANDOM-01", "EVENT-01"], item["check"], "blocked",
                                  item["observed"], item["remedy"])
                if overall != "FAIL":
                    _gate_add(gate, ["RANDOM-01"], "config.valid", "pass", overall)
            else:
                _gate_add(gate, ["GEN-01"], "config.exists", "advisory",
                          "no experiment.yaml yet", "Create the project config first.")

        elif action == "generate_conditions":
            if not config:
                _gate_add(gate, ["RANDOM-01"], "config.exists", "blocked", "missing",
                          "Create experiment.yaml first.")
            else:
                checks, overall = validate_config_dict(config, settings)
                for item in checks:
                    if item["status"] == "fail":
                        _gate_add(gate, ["RANDOM-01"], item["check"], "blocked", item["observed"], item["remedy"])
                _gate_add(gate, ["RANDOM-01"], "randomization.seed",
                          "pass" if "seed" in config.get("randomization", {}) else "blocked",
                          config.get("randomization", {}).get("seed"))
                if (project / "conditions.csv").is_file():
                    _gate_add(gate, ["RANDOM-02"], "conditions.exists", "advisory",
                              "conditions.csv already exists", "Generation will replace it only when explicitly requested.")

        elif action == "generate_script":
            if not config:
                _gate_add(gate, ["GEN-01"], "config.exists", "blocked", "missing",
                          "Create experiment.yaml first.")
            else:
                checks, overall = validate_config_dict(config, settings)
                for item in checks:
                    if item["status"] == "fail":
                        _gate_add(gate, ["GEN-01"], item["check"], "blocked", item["observed"], item["remedy"])
                _gate_add(gate, ["GEN-01"], "conditions.exists",
                          "pass" if (project / "conditions.csv").is_file() else "blocked",
                          "present" if (project / "conditions.csv").is_file() else "missing",
                          "Generate conditions.csv first.")

        elif action == "validate_script":
            script = project / "scripts" / "experiment.py"
            _gate_add(gate, ["GEN-02"], "script.exists",
                      "pass" if script.is_file() else "blocked",
                      "present" if script.is_file() else "missing",
                      "Generate the script first.")

        elif action == "start_run":
            if not config:
                _gate_add(gate, ["RUNTIME-01"], "config.exists", "blocked", "missing")
            else:
                checks, overall = validate_config_dict(config, settings)
                for item in checks:
                    if item["status"] == "fail":
                        _gate_add(gate, ["RUNTIME-01"], item["check"], "blocked", item["observed"], item["remedy"])
                _gate_add(gate, ["RUNTIME-01"], "conditions.exists",
                          "pass" if (project / "conditions.csv").is_file() else "blocked", "checked")
                _gate_add(gate, ["GEN-01"], "script.exists",
                          "pass" if (project / "scripts" / "experiment.py").is_file() else "blocked", "checked")
                _gate_add(gate, ["RUNTIME-02"], "authorization",
                          "advisory", "the start tool requires authorized=true",
                          "Obtain explicit user confirmation before starting.")
                subject = str(params.get("subject_id", ""))
                run_number = str(params.get("run_number", ""))
                if subject and run_number:
                    run_dir = project / "runs" / f"sub-{subject}_ses-{params.get('session_id', '001')}_run-{run_number}"
                    if (run_dir / "trials.csv").exists():
                        _gate_add(gate, ["DATA-02"], "run_data.overwrite", "blocked",
                                  str(run_dir), "Choose a new run_id; existing data must not be overwritten.")

        elif action == "event_output":
            iface = str(params.get("interface") or "file")
            cap = capability(iface)
            _gate_add(gate, ["EVENT-04"], "interface.known",
                      "blocked" if iface not in ("file", "lsl", "serial", "parallel") else "pass", iface)
            _gate_add(gate, ["EVENT-04", "QC-01"], "interface.available",
                      "pass" if cap["available"] else "advisory", cap["detail"],
                      "Install the optional dependency or use the file interface.")

        elif action == "qc":
            has_data = any((project / "runs").glob("*/trials.csv")) if (project / "runs").is_dir() else False
            _gate_add(gate, ["QC-01"], "run.data", "pass" if has_data else "blocked",
                      "found" if has_data else "no trials.csv in runs/",
                      "Complete a run before generating QC.")

        elif action == "export_bids":
            has_events = any((project / "runs").glob("*/events.tsv")) if (project / "runs").is_dir() else False
            _gate_add(gate, ["BIDS-01"], "run.events", "pass" if has_events else "blocked",
                      "found" if has_events else "no events.tsv in runs/",
                      "Complete a run before exporting events.")

        gate["blocked"] = any(i["status"] == "blocked" for i in gate["items"])
        gate["advisory"] = [i for i in gate["items"] if i["status"] == "advisory"]
        out_dir = project / "docs"
        out_dir.mkdir(exist_ok=True)
        gate_path = out_dir / f"method_preflight_{action}.json"

        if gate["blocked"] and not override_gate:
            out = envelope.failure(
                "GATE_BLOCKED",
                "Protocol preflight found blocking conditions; no action was executed",
                hint="Review the gate items and fix the blocked conditions. Override only on explicit user request.",
                action="method_preflight",
            )
            out["gate"] = gate
            out["interpretation_limits"] = [
                "No computation was performed: this was a dry run.",
                "Overriding a gate does not make the underlying condition disappear.",
            ]
            atomic_write_json(gate_path, gate)
            return out
        if gate["blocked"] and override_gate:
            if len(override_reason.strip()) < 20:
                return envelope.failure(
                    "GATE_OVERRIDE_REASON_REQUIRED",
                    "An override reason of at least 20 characters is required",
                    hint="Explain why proceeding despite the blocked checks is acceptable; the reason is recorded.",
                    action="method_preflight",
                )
            gate["override_accepted"] = True
            gate["override_reason"] = override_reason.strip()
            gate["override_at"] = envelope.now_iso()
        else:
            gate["override_accepted"] = False
        atomic_write_json(gate_path, gate)
        return envelope.success(
            "method_preflight",
            {
                "gate": gate,
                "gate_passed": not gate["blocked"] or gate.get("override_accepted", False),
                "gate_path": str(gate_path),
            },
            warnings=[i["observed"] for i in gate["items"] if i["status"] == "advisory"],
            artifact_list=[envelope.artifact(gate_path, "method_preflight")],
            interpretation_limits=[
                "A preflight applies documented checks to the current configuration; it does not execute the action.",
                "Passing the gate does not establish that the experiment is scientifically valid.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="method_preflight")
    except Exception as exc:
        return envelope.failure("PREFLIGHT_ERROR", str(exc), action="method_preflight")
