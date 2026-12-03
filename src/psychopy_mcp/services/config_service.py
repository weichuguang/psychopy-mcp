"""Create, persist and validate structured experiment configurations."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .. import envelope
from ..config import Settings
from ..schemas.experiment import (
    PARADIGMS,
    ExperimentConfig,
    default_events,
    default_parameters,
    default_response,
    default_timing,
)
from ..security import (
    SecurityError,
    atomic_write_yaml,
    read_json,
    read_yaml,
    resolve_input_path,
    resolve_project_path,
    sha256_file,
)

SUPPORTED_SHAPES = {"circle", "square", "triangle", "cross", "diamond", "rect"}
REQUIRED_EVENTS = {
    "auditory_oddball": ["STD_ONSET", "DEV_ONSET", "RESPONSE", "BLOCK_START", "BLOCK_END"],
    "visual_oddball": ["STD_ONSET", "DEV_ONSET", "RESPONSE", "BLOCK_START", "BLOCK_END"],
    "stroop": ["CONGRUENT_ONSET", "INCONGRUENT_ONSET", "RESPONSE", "BLOCK_START", "BLOCK_END"],
    "go_nogo": ["GO_ONSET", "NOGO_ONSET", "RESPONSE", "BLOCK_START", "BLOCK_END"],
    "nback": ["TARGET_ONSET", "NONTARGET_ONSET", "RESPONSE", "BLOCK_START", "BLOCK_END"],
}


def _item(
    items: list[dict],
    check: str,
    status: str,
    observed: Any = "",
    expected: Any = "",
    message: str = "",
    remedy: str = "",
) -> None:
    items.append(
        {
            "check": check,
            "status": status,
            "observed": observed,
            "expected": expected,
            "message": message,
            "remedy": remedy,
        }
    )


def _overall(items: list[dict]) -> str:
    statuses = {i["status"] for i in items}
    if "fail" in statuses:
        return "FAIL"
    if "warning" in statuses:
        return "WARNING"
    return "PASS"


def _is_close(a: float, b: float, tol: float = 1e-6) -> bool:
    return abs(float(a) - float(b)) <= tol


def build_config_dict(
    experiment_type: str,
    experiment_name: str,
    description: str = "",
    *,
    parameters: dict | None = None,
    timing: dict | None = None,
    randomization: dict | None = None,
    response: dict | None = None,
    output: dict | None = None,
    events: dict | None = None,
    blocks: int = 2,
    trials_per_block: int = 10,
) -> dict:
    if experiment_type not in PARADIGMS:
        raise SecurityError(
            "BAD_PARADIGM",
            f"Unsupported experiment_type: {experiment_type}",
            "Supported: " + ", ".join(PARADIGMS),
        )
    params = default_parameters(experiment_type)
    if parameters:
        unknown = set(parameters) - set(params)
        if unknown:
            raise SecurityError(
                "BAD_PARAM",
                f"Unknown paradigm parameters: {sorted(unknown)}",
                "Known parameters: " + ", ".join(sorted(params)),
            )
        params.update(parameters)
    timing_data = default_timing(experiment_type)
    timing_data.update(timing or {})
    randomization_data = {"seed": 20260101, "method": "within_block", "constraints": {}}
    randomization_data.update(randomization or {})
    response_data = default_response(experiment_type)
    response_data.update(response or {})
    return {
        "schema_version": "1.0",
        "experiment_name": experiment_name,
        "experiment_type": experiment_type,
        "description": description,
        "parameters": params,
        "timing": timing_data,
        "randomization": randomization_data,
        "response": response_data,
        "output": output or {},
        "events": events or default_events(experiment_type),
        "blocks": int(blocks),
        "trials_per_block": int(trials_per_block),
        "version": "0.1.0",
        "created_at": envelope.now_iso(),
    }


def create_config(
    settings: Settings,
    project_path: str,
    experiment_name: str,
    experiment_type: str,
    description: str = "",
    parameters: dict | None = None,
    timing: dict | None = None,
    randomization: dict | None = None,
    response: dict | None = None,
    output: dict | None = None,
    events: dict | None = None,
    blocks: int = 2,
    trials_per_block: int = 10,
    overwrite: bool = False,
) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        if (project / "experiment.yaml").is_file() and not overwrite:
            raise SecurityError(
                "CONFIG_EXISTS",
                f"experiment.yaml already exists in {project}",
                "Set overwrite=true only if the user explicitly asked to replace it.",
            )
        raw = build_config_dict(
            experiment_type,
            experiment_name,
            description,
            parameters=parameters,
            timing=timing,
            randomization=randomization,
            response=response,
            output=output,
            events=events,
            blocks=blocks,
            trials_per_block=trials_per_block,
        )
        try:
            config = ExperimentConfig.model_validate(raw)
        except ValidationError as exc:
            return envelope.failure(
                "CONFIG_INVALID",
                "The requested configuration is not valid",
                hint=str(exc.errors())[:1500],
                action="create_experiment_config",
            )
        cfg = config.model_dump()
        cfg["created_at"] = envelope.now_iso()
        checks, overall = validate_config_dict(cfg, settings)
        if overall == "FAIL":
            return envelope.failure(
                "CONFIG_INVALID",
                "The requested configuration failed validation",
                hint="; ".join(i["message"] for i in checks if i["status"] == "fail")[:1500],
                action="create_experiment_config",
            )
        atomic_write_yaml(project / "experiment.yaml", cfg)
        atomic_write_yaml(
            project / "event_mapping.yaml",
            {
                "schema_version": "1.0",
                "events": cfg["events"],
                "device_interface": cfg.get("output", {}).get("event_interface", "file"),
                "description": f"Unified event mapping for {cfg['experiment_name']}",
            },
        )
        _update_project_status(project, "configured", cfg)
        return envelope.success(
            "create_experiment_config",
            {
                "config": cfg,
                "validation": {"overall": overall, "checks": checks},
                "config_path": str(project / "experiment.yaml"),
                "event_mapping_path": str(project / "event_mapping.yaml"),
            },
            warnings=[i["message"] for i in checks if i["status"] == "warning"],
            artifact_list=[
                envelope.artifact(project / "experiment.yaml", "experiment_config"),
                envelope.artifact(project / "event_mapping.yaml", "event_mapping"),
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="create_experiment_config")


def _update_project_status(project: Path, status: str, config: dict | None = None) -> None:
    meta_path = project / "project.json"
    meta = read_json(meta_path) or {}
    meta["status"] = status
    if config:
        meta["experiment_name"] = config.get("experiment_name")
        meta["experiment_type"] = config.get("experiment_type")
    from ..security import atomic_write_json

    atomic_write_json(meta_path, meta)


def load_config(project: Path) -> dict:
    cfg = read_yaml(project / "experiment.yaml")
    if not cfg:
        raise SecurityError(
            "CONFIG_NOT_FOUND",
            f"No experiment.yaml in {project}",
            "Call psychopy_create_experiment_config first.",
        )
    return cfg


def validate_config_dict(config: dict, settings: Settings) -> tuple[list[dict], str]:
    """Validate a config dictionary. Returns (checks, PASS/WARNING/FAIL)."""
    items: list[dict] = []
    try:
        model = ExperimentConfig.model_validate(config)
    except ValidationError as exc:
        for err in exc.errors():
            _item(
                items,
                "schema:" + ".".join(str(x) for x in err.get("loc", [])),
                "fail",
                observed=err.get("input"),
                expected=err.get("msg"),
                message=f"{err.get('msg')} at {err.get('loc')}",
                remedy="Fix the field type or value.",
            )
        return items, "FAIL"

    cfg = model.model_dump()
    etype = cfg["experiment_type"]
    p = cfg["parameters"]
    t = cfg["timing"]
    r = cfg["response"]
    events = cfg["events"]

    # ---------------- common timing / size checks
    sc = settings.science
    if not (sc.min_stimulus_duration_s <= t["stimulus_duration_s"] <= sc.max_stimulus_duration_s):
        _item(items, "timing.stimulus_duration_s", "fail", t["stimulus_duration_s"],
              f"[{sc.min_stimulus_duration_s}, {sc.max_stimulus_duration_s}]",
              "Stimulus duration is outside the configured range.")
    else:
        _item(items, "timing.stimulus_duration_s", "pass", t["stimulus_duration_s"])
    if not (sc.min_isi_s <= t["isi_min_s"] <= t["isi_max_s"] <= sc.max_isi_s):
        _item(items, "timing.isi", "fail", [t["isi_min_s"], t["isi_max_s"]],
              f"[{sc.min_isi_s}, {sc.max_isi_s}] with min <= max",
              "Inter-stimulus interval is outside the permitted range or reversed.")
    else:
        _item(items, "timing.isi", "pass", [t["isi_min_s"], t["isi_max_s"]])
    if not (sc.min_response_window_s <= t["response_window_s"] <= sc.max_response_window_s):
        _item(items, "timing.response_window_s", "fail", t["response_window_s"],
              f"[{sc.min_response_window_s}, {sc.max_response_window_s}]",
              "Response window is outside the permitted range.")
    else:
        _item(items, "timing.response_window_s", "pass", t["response_window_s"])

    if not (sc.min_blocks <= cfg["blocks"] <= settings.runtime.max_blocks):
        _item(items, "blocks", "fail", cfg["blocks"], f"[{sc.min_blocks}, {settings.runtime.max_blocks}]",
              "Block count is outside the permitted range.")
    else:
        _item(items, "blocks", "pass", cfg["blocks"])
    total_trials = cfg["blocks"] * cfg["trials_per_block"]
    if not (sc.min_trials_per_block <= cfg["trials_per_block"] <= sc.max_trials_per_block):
        _item(items, "trials_per_block", "fail", cfg["trials_per_block"],
              f"[{sc.min_trials_per_block}, {sc.max_trials_per_block}]",
              "Trials per block is outside the permitted range.")
    elif total_trials > settings.runtime.max_trials:
        _item(items, "total_trials", "fail", total_trials, settings.runtime.max_trials,
              "Total trial count exceeds the configured maximum.")
    else:
        _item(items, "total_trials", "pass", total_trials)

    seed = cfg["randomization"]["seed"]
    if not isinstance(seed, int) or seed < 0:
        _item(items, "randomization.seed", "fail", seed, "non-negative integer",
              "A non-negative random seed is required for reproducibility.")
    else:
        _item(items, "randomization.seed", "pass", seed)

    if r["required"]:
        if not r["keys"]:
            _item(items, "response.keys", "fail", r["keys"], "non-empty list",
                  "Response is required but no keys are defined.")
        else:
            _item(items, "response.keys", "pass", r["keys"])
        if not r.get("response_condition"):
            _item(items, "response.response_condition", "fail", "", "non-empty",
                  "Specify which condition requires a response.")
        else:
            _item(items, "response.response_condition", "pass", r["response_condition"])

    # ---------------- event mapping
    required = REQUIRED_EVENTS[etype]
    missing = [name for name in required if name not in events]
    if missing:
        _item(items, "events.required", "fail", sorted(events), required,
              "Required event names are missing: " + ", ".join(missing))
    else:
        _item(items, "events.required", "pass", len(events), "contains " + ", ".join(required))
    codes = list(events.values())
    if len(codes) != len(set(codes)):
        _item(items, "events.unique_codes", "fail", codes, "unique codes",
              "Duplicate event codes would make the event log ambiguous.")
    else:
        _item(items, "events.unique_codes", "pass", len(codes))
    if any(not (1 <= int(c) <= 255) for c in codes):
        _item(items, "events.code_range", "fail", codes, "1..255",
              "Event codes must fit an 8-bit trigger line.")
    else:
        _item(items, "events.code_range", "pass", codes)

    # ---------------- paradigm-specific checks
    if etype in ("auditory_oddball", "visual_oddball"):
        _check_probabilities(items, p, "standard_probability", "deviant_probability")
        maxc = int(p.get("max_consecutive_deviants", 3))
        if maxc < 1:
            _item(items, "parameters.max_consecutive_deviants", "fail", maxc, ">= 1",
                  "The randomization constraint is not meaningful.")
        else:
            _item(items, "parameters.max_consecutive_deviants", "pass", maxc)
    if etype == "auditory_oddball":
        sf, df = float(p["standard_frequency_hz"]), float(p["deviant_frequency_hz"])
        if not (20 <= sf <= 20000 and 20 <= df <= 20000):
            _item(items, "parameters.frequency", "fail", [sf, df], "20..20000 Hz",
                  "Frequency is outside the audible range.")
        elif _is_close(sf, df):
            _item(items, "parameters.frequency", "fail", [sf, df], "different frequencies",
                  "Standard and deviant tones must differ.")
        else:
            _item(items, "parameters.frequency", "pass", [sf, df])
        if not (0 < float(p.get("tone_amplitude", 0.6)) <= 1):
            _item(items, "parameters.tone_amplitude", "fail", p.get("tone_amplitude"), "(0, 1]",
                  "Tone amplitude must be in (0, 1].")
        else:
            _item(items, "parameters.tone_amplitude", "pass", p.get("tone_amplitude"))
    if etype == "visual_oddball":
        for key in ("standard_shape", "deviant_shape"):
            if p.get(key) not in SUPPORTED_SHAPES:
                _item(items, f"parameters.{key}", "fail", p.get(key), sorted(SUPPORTED_SHAPES),
                      "Unsupported shape.")
            else:
                _item(items, f"parameters.{key}", "pass", p.get(key))
        for key in ("standard_size", "deviant_size"):
            if float(p.get(key, 0)) <= 0:
                _item(items, f"parameters.{key}", "fail", p.get(key), "> 0", "Size must be positive.")
            else:
                _item(items, f"parameters.{key}", "pass", p.get(key))
    if etype == "stroop":
        colors, words = p.get("colors", []), p.get("words", [])
        if len(colors) != len(words) or len(colors) < 2:
            _item(items, "parameters.colors_words", "fail", [colors, words],
                  "equal-length lists with >= 2 entries",
                  "Each colour needs a matching word and response key.")
        else:
            _item(items, "parameters.colors_words", "pass", len(colors))
        rgb = p.get("color_rgb", {})
        missing_rgb = [c for c in colors if c not in rgb]
        if missing_rgb:
            _item(items, "parameters.color_rgb", "fail", missing_rgb, "one RGB triplet per colour",
                  "Colour definitions are incomplete.")
        else:
            _item(items, "parameters.color_rgb", "pass", len(rgb))
        if len(r["keys"]) < len(colors):
            _item(items, "response.keys", "fail", len(r["keys"]), f">= {len(colors)}",
                  "Stroop needs one response key per colour.")
        prob = float(p.get("congruent_probability", 0.5))
        if not (0 <= prob <= 1):
            _item(items, "parameters.congruent_probability", "fail", prob, "0..1",
                  "Probability must be in [0, 1].")
        else:
            _item(items, "parameters.congruent_probability", "pass", prob)
    if etype == "go_nogo":
        _check_probabilities(items, p, "go_probability", "nogo_probability")
        for key in ("go_shape", "nogo_shape"):
            if p.get(key) not in SUPPORTED_SHAPES:
                _item(items, f"parameters.{key}", "fail", p.get(key), sorted(SUPPORTED_SHAPES),
                      "Unsupported shape.")
            else:
                _item(items, f"parameters.{key}", "pass", p.get(key))
    if etype == "nback":
        n = int(p.get("n_level", 2))
        letters = p.get("letters", [])
        if not (1 <= n <= 4):
            _item(items, "parameters.n_level", "fail", n, "1..4", "N-back level is out of range.")
        else:
            _item(items, "parameters.n_level", "pass", n)
        if len(set(letters)) <= n:
            _item(items, "parameters.letters", "fail", letters, f"> {n} distinct letters",
                  "The letter pool must be larger than n.")
        else:
            _item(items, "parameters.letters", "pass", len(set(letters)))
        prob = float(p.get("match_probability", 0.3))
        if not (0 <= prob <= 1):
            _item(items, "parameters.match_probability", "fail", prob, "0..1",
                  "Probability must be in [0, 1].")
        else:
            _item(items, "parameters.match_probability", "pass", prob)

    return items, _overall(items)


def _check_probabilities(items: list[dict], p: dict, key_a: str, key_b: str) -> None:
    try:
        a, b = float(p[key_a]), float(p[key_b])
    except (KeyError, TypeError, ValueError):
        _item(items, "parameters.probabilities", "fail", p, "two numeric probabilities",
              "Probability parameters are missing or non-numeric.")
        return
    if not (0 < a < 1 and 0 < b < 1) or not _is_close(a + b, 1.0, 1e-6):
        _item(items, "parameters.probabilities", "fail", {key_a: a, key_b: b},
              "0 < p < 1 and p_a + p_b = 1",
              "Probabilities must be strictly positive and sum to one.")
    else:
        _item(items, "parameters.probabilities", "pass", {key_a: a, key_b: b})


def validate_config(settings: Settings, config_path_or_project: str) -> dict:
    try:
        raw_path = resolve_input_path(config_path_or_project, settings)
        if raw_path.is_dir():
            project = raw_path
            cfg_path = project / "experiment.yaml"
            if not cfg_path.is_file():
                raise SecurityError("CONFIG_NOT_FOUND", f"No experiment.yaml in {project}")
        else:
            project = raw_path.parent
            cfg_path = raw_path
        cfg = read_yaml(cfg_path)
        if not isinstance(cfg, dict):
            raise SecurityError("CONFIG_INVALID", f"Could not parse YAML config: {cfg_path}")
        checks, overall = validate_config_dict(cfg, settings)

        # Cross-check conditions if they already exist.
        conditions = project / "conditions.csv"
        if conditions.is_file():
            try:
                import pandas as pd

                df = pd.read_csv(conditions)
                expected = int(cfg.get("blocks", 0)) * int(cfg.get("trials_per_block", 0))
                if len(df) != expected:
                    _item(checks, "conditions.row_count", "fail", len(df), expected,
                          "conditions.csv does not match blocks × trials_per_block.",
                          "Regenerate the condition file.")
                else:
                    _item(checks, "conditions.row_count", "pass", len(df))
            except Exception as exc:  # pragma: no cover - defensive
                _item(checks, "conditions.readable", "warning", str(exc), "readable CSV",
                      "The condition file could not be read.")
        else:
            _item(checks, "conditions.exists", "warning", "missing", "conditions.csv",
                  "Conditions have not been generated yet.")
        overall = _overall(checks)
        return envelope.success(
            "validate_experiment_config",
            {
                "valid": overall != "FAIL",
                "overall": overall,
                "checks": checks,
                "config_path": str(cfg_path),
                "config_sha256": sha256_file(cfg_path),
            },
            warnings=[i["message"] for i in checks if i["status"] == "warning"],
            artifact_list=[envelope.artifact(cfg_path, "experiment_config")],
            interpretation_limits=[
                "A PASS verdict means the configuration is internally consistent and within configured bounds.",
                "It does not mean the chosen paradigm, parameters or contrasts are appropriate for the research question.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="validate_experiment_config")
