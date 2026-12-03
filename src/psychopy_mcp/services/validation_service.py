"""Static and logic validation of generated PsychoPy scripts."""
from __future__ import annotations

import ast
import io
from pathlib import Path

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    read_yaml,
    resolve_project_path,
    sha256_file,
)
from .config_service import validate_config_dict

DANGEROUS_CALLS = {
    "exec",
    "eval",
    "compile",
    "__import__",
    "os.system",
    "os.popen",
    "subprocess.run",
    "subprocess.call",
    "subprocess.check_output",
    "subprocess.Popen",
    "pickle.loads",
    "marshal.loads",
}


def _item(items, check, status, observed="", expected="", message="", remedy=""):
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


def _overall(items):
    statuses = {i["status"] for i in items}
    return "FAIL" if "fail" in statuses else ("WARNING" if "warning" in statuses else "PASS")


def _script_path(project: Path, script_path: str = "") -> Path:
    if not script_path:
        return project / "scripts" / "experiment.py"
    p = Path(script_path).expanduser()
    if not p.is_absolute():
        p = project / p
    return p.resolve()


def _embedded_config(tree: ast.AST) -> dict | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "CONFIG":
                    try:
                        value = ast.literal_eval(node.value)
                    except Exception:
                        return None
                    return value if isinstance(value, dict) else None
    return None


def _call_name(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def validate_script(settings: Settings, project_path: str, script_path: str = "") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        script = _script_path(project, script_path)
        checks: list[dict] = []
        if not script.is_file():
            _item(checks, "script.exists", "fail", str(script), "existing file",
                  "The script does not exist.", "Call psychopy_generate_psychopy_script first.")
            return envelope.success(
                "validate_psychopy_script",
                {"valid": False, "overall": "FAIL", "checks": checks, "script_path": str(script)},
                warnings=[checks[0]["message"]],
            )
        code = script.read_text(encoding="utf-8")
        _item(checks, "script.exists", "pass", str(script), "existing file")
        if not (project / "conditions.csv").is_file():
            _item(checks, "conditions.exists", "fail", "missing", "conditions.csv",
                  "The script reads conditions.csv, which is missing.",
                  "Call psychopy_generate_condition_file first.")
        else:
            _item(checks, "conditions.exists", "pass", str(project / "conditions.csv"))

        try:
            tree = ast.parse(code, filename=str(script))
            _item(checks, "syntax.ast", "pass", "parsed", "valid Python", )
        except SyntaxError as exc:
            _item(checks, "syntax.ast", "fail", f"line {exc.lineno}: {exc.msg}", "valid Python",
                  "The generated script has a syntax error.")
            return envelope.success(
                "validate_psychopy_script",
                {"valid": False, "overall": "FAIL", "checks": checks, "script_path": str(script)},
                warnings=["Syntax error: " + str(exc)],
                artifact_list=[envelope.artifact(script, "psychopy_script")],
            )

        # Pyflakes: syntax, undefined names and other static issues.
        pyflakes_messages: list[str] = []
        try:
            from pyflakes.api import check as pyflakes_check
            from pyflakes.reporter import Reporter

            out, err = io.StringIO(), io.StringIO()
            pyflakes_check(code, str(script), Reporter(out, err))
            pyflakes_messages = [
                line for line in (out.getvalue() + err.getvalue()).splitlines() if line.strip()
            ]
        except Exception as exc:  # pragma: no cover - only on a broken pyflakes install
            _item(checks, "static.pyflakes", "warning", str(exc), "pyflakes run",
                  "Pyflakes could not run; only AST checks were applied.")
        if pyflakes_messages:
            undefined = [m for m in pyflakes_messages if "undefined name" in m]
            if undefined:
                _item(checks, "static.undefined_names", "fail", undefined[:8],
                      "no undefined names", "Names are used before definition.")
            else:
                _item(checks, "static.undefined_names", "pass", "none", "no undefined names")
            other = [m for m in pyflakes_messages if "undefined name" not in m]
            if other:
                _item(checks, "static.pyflakes_other", "warning", other[:8], "clean",
                      "Non-fatal static warnings.")
        else:
            _item(checks, "static.undefined_names", "pass", "none", "no undefined names")

        dangerous = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = _call_name(node.func)
                if name in DANGEROUS_CALLS:
                    dangerous.append(f"line {getattr(node, 'lineno', '?')}: {name}()")
        if dangerous:
            _item(checks, "security.dangerous_calls", "fail", dangerous[:8],
                  "no exec/eval/shell calls",
                  "The generated template must not execute arbitrary code or shell commands.")
        else:
            _item(checks, "security.dangerous_calls", "pass", "none", "no exec/eval/shell calls")

        required = [
            ("visual.Window", "visual.Window"),
            ("core.Clock", "core.Clock"),
            ("response collection", "waitKeys"),
            ("events.tsv", "events.tsv"),
            ("trials.csv", "trials.csv"),
            ("responses.tsv", "responses.tsv"),
            ("window close", "win.close"),
            ("exception cleanup", "finally"),
        ]
        missing = [label for label, marker in required if marker not in code]
        if missing:
            _item(checks, "script.required_apis", "fail", missing, [r[0] for r in required],
                  "Required runtime elements are missing.")
        else:
            _item(checks, "script.required_apis", "pass", len(required), "all present")

        embedded = _embedded_config(tree)
        config = read_yaml(project / "experiment.yaml") or {}
        if embedded is None:
            _item(checks, "script.embedded_config", "fail", "not found", "CONFIG dictionary",
                  "The script does not embed a literal CONFIG dictionary.")
        else:
            _item(checks, "script.embedded_config", "pass", "found", "CONFIG dictionary")
            mismatches = []
            for key in ("experiment_type", "blocks", "trials_per_block", "events"):
                if embedded.get(key) != config.get(key):
                    mismatches.append(key)
            if mismatches:
                _item(checks, "script.config_matches", "fail", mismatches, "embedded == experiment.yaml",
                      "The script was generated from a different configuration.")
            else:
                _item(checks, "script.config_matches", "pass", "matched", "embedded == experiment.yaml")
            events = embedded.get("events", {})
            if len(set(events.values())) != len(events):
                _item(checks, "script.event_codes_unique", "fail", events, "unique codes",
                      "Embedded event codes are not unique.")
            else:
                _item(checks, "script.event_codes_unique", "pass", len(events), "unique codes")
            etype = embedded.get("experiment_type")
            if etype == "auditory_oddball":
                p = embedded.get("parameters", {})
                expected_files = [
                    project / "stimuli" / f"tone_{int(round(float(p[k])))}Hz.wav"
                    for k in ("standard_frequency_hz", "deviant_frequency_hz")
                ]
                absent = [str(x) for x in expected_files if not x.is_file()]
                if absent:
                    _item(checks, "script.stimuli_exist", "fail", absent, "existing tone files",
                          "Auditory stimuli are missing.", "Regenerate the stimulus manifest.")
                else:
                    _item(checks, "script.stimuli_exist", "pass", [x.name for x in expected_files])

        # Cross-check the configuration itself.
        if config:
            cfg_checks, cfg_overall = validate_config_dict(config, settings)
            if cfg_overall == "FAIL":
                _item(checks, "config.valid", "fail",
                      [i["message"] for i in cfg_checks if i["status"] == "fail"][:5],
                      "valid configuration", "The configuration would not pass validation.")
            else:
                _item(checks, "config.valid", "pass", cfg_overall, "PASS or WARNING")
        else:
            _item(checks, "config.valid", "fail", "missing", "experiment.yaml",
                  "The configuration is missing.")

        overall = _overall(checks)
        return envelope.success(
            "validate_psychopy_script",
            {
                "valid": overall != "FAIL",
                "overall": overall,
                "checks": checks,
                "script_path": str(script),
                "script_sha256": sha256_file(script),
            },
            warnings=[i["message"] for i in checks if i["status"] in ("warning", "fail")],
            artifact_list=[envelope.artifact(script, "psychopy_script")],
            interpretation_limits=[
                "A static PASS does not prove that the experiment runs or that its timing is valid.",
                "Pyflakes and AST checks cannot detect experimental-design errors.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="validate_psychopy_script")


def inspect_logic(settings: Settings, project_path: str, script_path: str = "") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        script = _script_path(project, script_path)
        config = read_yaml(project / "experiment.yaml") or {}
        conditions = project / "conditions.csv"
        checks: list[dict] = []
        if not config:
            _item(checks, "config.exists", "fail", "missing", "experiment.yaml",
                  "The configuration is missing.")
            return envelope.success(
                "inspect_experiment_logic",
                {"overall": "FAIL", "checks": checks},
                warnings=["Configuration missing."],
            )
        total = int(config["blocks"]) * int(config["trials_per_block"])
        _item(checks, "design.total_trials", "pass" if total > 0 else "fail", total, "> 0")
        _item(checks, "design.blocks", "pass" if int(config["blocks"]) > 0 else "fail",
              config["blocks"], "> 0")
        if conditions.is_file():
            import csv

            with conditions.open("r", encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            if len(rows) != total:
                _item(checks, "conditions.row_count", "fail", len(rows), total,
                      "conditions.csv does not contain blocks × trials_per_block rows.")
            else:
                _item(checks, "conditions.row_count", "pass", len(rows))
            names = {r.get("event_name") for r in rows}
            missing = [n for n in names if n not in config["events"]]
            if missing:
                _item(checks, "conditions.event_names", "fail", missing, "names in event mapping",
                      "conditions.csv references events that are not mapped.")
            else:
                _item(checks, "conditions.event_names", "pass", sorted(names))
            required = [r for r in rows if str(r.get("response_required")) == "1"]
            bad_keys = [r["trial_index"] for r in required if not r.get("correct_key")]
            if bad_keys:
                _item(checks, "conditions.response_keys", "fail", bad_keys[:10], "correct_key for response trials",
                      "Some response trials have no correct key.")
            else:
                _item(checks, "conditions.response_keys", "pass", len(required), "all response trials mapped")
            blank_stim = [r["trial_index"] for r in rows if not r.get("stimulus")]
            if blank_stim:
                _item(checks, "conditions.stimulus", "fail", blank_stim[:10], "non-empty stimulus",
                      "Some trials have no stimulus.")
            else:
                _item(checks, "conditions.stimulus", "pass", len(rows))
        else:
            _item(checks, "conditions.exists", "fail", "missing", "conditions.csv",
                  "The condition file is missing.")

        if script.is_file():
            code = script.read_text(encoding="utf-8")
            try:
                tree = ast.parse(code)
                infinite = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.While):
                        test = node.test
                        if isinstance(test, ast.Constant) and test.value is True:
                            if not any(isinstance(n, ast.Break) for n in ast.walk(node)):
                                infinite.append(getattr(node, "lineno", "?"))
                if infinite:
                    _item(checks, "script.infinite_loop", "fail", infinite, "no unbreakable while True",
                          "An unbreakable while True loop was found.")
                else:
                    _item(checks, "script.infinite_loop", "pass", "none")
                has_finally = any(isinstance(n, ast.Try) and n.finalbody for n in ast.walk(tree))
                _item(checks, "script.exception_cleanup", "pass" if has_finally else "fail",
                      has_finally, "try/finally")
                has_loop = any(isinstance(n, (ast.For, ast.While)) for n in ast.walk(tree))
                _item(checks, "script.loop", "pass" if has_loop else "fail", has_loop, "trial loop")
            except SyntaxError as exc:
                _item(checks, "script.syntax", "fail", str(exc), "valid Python")
            if "RESPONSE" not in code:
                _item(checks, "script.response_logging", "fail", "missing", "RESPONSE event",
                      "The script does not log response events.")
            else:
                _item(checks, "script.response_logging", "pass", "present")
            if "refuse" not in code.lower() and "exists()" not in code:
                _item(checks, "script.overwrite_guard", "warning", "not found", "data overwrite guard",
                      "No obvious guard against overwriting existing run data.")
            else:
                _item(checks, "script.overwrite_guard", "pass", "present")
        else:
            _item(checks, "script.exists", "warning", "missing", "scripts/experiment.py",
                  "The script has not been generated yet.")
        overall = _overall(checks)
        return envelope.success(
            "inspect_experiment_logic",
            {"overall": overall, "checks": checks, "script_path": str(script)},
            warnings=[i["message"] for i in checks if i["status"] in ("warning", "fail")],
            interpretation_limits=[
                "Logic inspection is heuristic. It cannot prove that the design answers the research question.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="inspect_experiment_logic")
