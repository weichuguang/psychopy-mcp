"""Render the fixed, audited PsychoPy Coder template from a validated config."""
from __future__ import annotations

import pprint
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, TemplateNotFound

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    atomic_write_text,
    read_yaml,
    resolve_project_path,
    sha256_file,
)
from .config_service import validate_config_dict
from .stimulus_service import ensure_stimuli

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def render_script(config: dict, event_output: dict) -> str:
    etype = config["experiment_type"]
    template_name = f"{etype}.py.j2"
    try:
        template = _env().get_template(template_name)
    except TemplateNotFound as exc:
        raise SecurityError("TEMPLATE_NOT_FOUND", f"No template for {etype}: {template_name}") from exc
    return template.render(
        # repr() keeps the embedded object a Python literal (True/False/None),
        # which is both executable and parseable by ast.literal_eval.
        config_json=pprint.pformat(config, width=100, sort_dicts=False),
        event_output_json=pprint.pformat(event_output, width=100, sort_dicts=False),
    )


def generate_script(settings: Settings, project_path: str, overwrite: bool = False) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml")
        if not config:
            raise SecurityError(
                "CONFIG_NOT_FOUND",
                f"No experiment.yaml in {project}",
                "Call psychopy_create_experiment_config first.",
            )
        checks, overall = validate_config_dict(config, settings)
        if overall == "FAIL":
            return envelope.failure(
                "CONFIG_INVALID",
                "Refusing to generate a script from an invalid configuration",
                hint="; ".join(i["message"] for i in checks if i["status"] == "fail")[:1500],
                action="generate_psychopy_script",
            )
        conditions = project / "conditions.csv"
        if not conditions.is_file():
            raise SecurityError(
                "CONDITIONS_NOT_FOUND",
                f"No conditions.csv in {project}",
                "Call psychopy_generate_condition_file first.",
            )
        ensure_stimuli(project, config)
        event_output = read_yaml(project / "event_output.yaml") or {
            "interface": config.get("output", {}).get("event_interface", "file"),
            "lsl_stream_name": config.get("output", {}).get("lsl_stream_name", "PsychoPy-MCP"),
            "serial_port": config.get("output", {}).get("serial_port", ""),
            "serial_baudrate": config.get("output", {}).get("serial_baudrate", 115200),
            "parallel_address": config.get("output", {}).get("parallel_address", 0),
            "pulse_width_ms": 10.0,
            "enabled": True,
        }
        script_path = project / "scripts" / "experiment.py"
        if script_path.is_file() and not overwrite:
            raise SecurityError(
                "SCRIPT_EXISTS",
                f"experiment.py already exists in {project / 'scripts'}",
                "Set overwrite=true only after explicit user confirmation.",
            )
        code = render_script(config, event_output)
        atomic_write_text(script_path, code)
        return envelope.success(
            "generate_psychopy_script",
            {
                "script_path": str(script_path),
                "template": f"{config['experiment_type']}.py.j2",
                "experiment_type": config["experiment_type"],
                "script_bytes": len(code.encode("utf-8")),
                "config_sha256": sha256_file(project / "experiment.yaml"),
                "conditions_sha256": sha256_file(conditions),
            },
            artifact_list=[envelope.artifact(script_path, "psychopy_script")],
            interpretation_limits=[
                "The generated script is produced from a fixed template and the validated configuration; it does not contain free-form model-written code.",
                "Generation does not prove that the experiment will run correctly; validate and smoke-test it first.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="generate_psychopy_script")
