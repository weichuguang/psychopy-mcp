"""Subprocess-based experiment run management.

The MCP server never executes the experiment loop in its own process.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

try:
    import psutil
except Exception:  # pragma: no cover - psutil is a declared dependency
    psutil = None

from .. import __version__, envelope
from ..config import Settings
from ..schemas.runtime import RunSpec
from ..security import (
    SecurityError,
    atomic_write_json,
    read_json,
    read_yaml,
    resolve_project_path,
    resolve_run_dir,
    safe_name,
    sha256_file,
)
from .config_service import validate_config_dict
from .event_service import validate_event_mapping
from .validation_service import validate_script


def _run_id(subject: str, session: str, run: str) -> str:
    for value, label in ((subject, "subject_id"), (session, "session_id"), (run, "run_number")):
        safe_name(value, label)
    return f"sub-{subject}_ses-{session}_run-{run}"


def _latest_run(project: Path) -> Path:
    runs = project / "runs"
    if not runs.is_dir():
        raise SecurityError("RUN_NOT_FOUND", f"No runs/ directory in {project}")
    candidates = [p for p in runs.iterdir() if p.is_dir()]
    if not candidates:
        raise SecurityError("RUN_NOT_FOUND", f"No runs in {runs}")
    return sorted(candidates, key=lambda p: p.stat().st_mtime)[-1]


def _pid_alive(pid: int) -> bool:
    if not pid:
        return False
    try:
        if psutil is not None:
            return psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _pid_command(pid: int) -> str:
    if psutil is None or not pid:
        return ""
    try:
        return " ".join(psutil.Process(pid).cmdline())
    except Exception:
        return ""


class RuntimeManager:
    def __init__(self, settings: Settings):
        self.s = settings
        self._processes: dict[str, subprocess.Popen] = {}

    # ------------------------------------------------------------------
    def prepare(
        self,
        project_path: str,
        subject_id: str,
        session_id: str = "001",
        run_number: str = "001",
        fullscreen: bool = False,
        smoke: bool = False,
        no_audio: bool = False,
    ) -> dict:
        try:
            project = resolve_project_path(project_path, self.s)
            rid = _run_id(subject_id, session_id, run_number)
            config = read_yaml(project / "experiment.yaml") or {}
            if not config:
                raise SecurityError("CONFIG_NOT_FOUND", f"No experiment.yaml in {project}")
            checks: list[dict] = []
            fail = False

            try:
                _cfg_checks, cfg_overall = validate_config_dict(config, self.s)
                ok = cfg_overall != "FAIL"
                checks.append({
                    "check": "config.valid", "status": "pass" if ok else "fail",
                    "observed": cfg_overall, "expected": "PASS or WARNING",
                    "message": "" if ok else "Configuration validation failed.",
                })
                fail = fail or not ok
            except Exception as exc:
                checks.append({"check": "config.valid", "status": "fail", "observed": str(exc),
                               "expected": "valid", "message": "Configuration could not be validated."})
                fail = True

            conditions = project / "conditions.csv"
            checks.append({
                "check": "conditions.exists",
                "status": "pass" if conditions.is_file() else "fail",
                "observed": str(conditions), "expected": "existing file",
                "message": "" if conditions.is_file() else "conditions.csv is missing.",
            })
            fail = fail or not conditions.is_file()

            script = project / "scripts" / "experiment.py"
            checks.append({
                "check": "script.exists",
                "status": "pass" if script.is_file() else "fail",
                "observed": str(script), "expected": "existing file",
                "message": "" if script.is_file() else "scripts/experiment.py is missing.",
            })
            fail = fail or not script.is_file()

            if script.is_file():
                sv = validate_script(self.s, project_path)
                overall = (sv.get("result") or {}).get("overall", "FAIL") if sv.get("success") else "FAIL"
                ok = overall != "FAIL"
                checks.append({
                    "check": "script.valid", "status": "pass" if ok else "fail",
                    "observed": overall, "expected": "PASS or WARNING",
                    "message": "" if ok else "Script validation failed; run validate_psychopy_script for details.",
                })
                fail = fail or not ok

            mapping = project / "event_mapping.yaml"
            if mapping.is_file():
                em = validate_event_mapping(self.s, project_path)
                overall = (em.get("result") or {}).get("overall", "FAIL") if em.get("success") else "FAIL"
                ok = overall != "FAIL"
                checks.append({
                    "check": "event_mapping.valid", "status": "pass" if ok else "fail",
                    "observed": overall, "expected": "PASS or WARNING",
                    "message": "" if ok else "Event mapping validation failed.",
                })
                fail = fail or not ok
            else:
                checks.append({"check": "event_mapping.exists", "status": "fail",
                               "observed": "missing", "expected": "event_mapping.yaml",
                               "message": "Event mapping is missing."})
                fail = True

            if str(config.get("experiment_type")) == "auditory_oddball":
                p = config.get("parameters", {})
                tones = [
                    project / "stimuli" / f"tone_{int(round(float(p.get(k, 0))))}Hz.wav"
                    for k in ("standard_frequency_hz", "deviant_frequency_hz")
                ]
                missing = [str(x) for x in tones if not x.is_file()]
                checks.append({
                    "check": "stimuli.tones", "status": "pass" if not missing else "fail",
                    "observed": missing or [x.name for x in tones], "expected": "tone files exist",
                    "message": "" if not missing else "Tone files are missing; regenerate the stimulus manifest.",
                })
                fail = fail or bool(missing)

            run_dir = resolve_run_dir(project, rid)
            if run_dir.exists() and (run_dir / "trials.csv").exists():
                checks.append({"check": "run_dir.empty", "status": "fail",
                               "observed": str(run_dir), "expected": "no existing trials.csv",
                               "message": "This run_id already contains data; refusing to overwrite."})
                fail = True
            else:
                run_dir.mkdir(parents=True, exist_ok=True)
                checks.append({"check": "run_dir.writable", "status": "pass",
                               "observed": str(run_dir), "expected": "writable directory"})

            python = Path(self.s.runtime.psychopy_python)
            checks.append({
                "check": "runtime.python", "status": "pass" if python.is_file() else "fail",
                "observed": str(python), "expected": "Python executable",
                "message": "" if python.is_file() else "Configured psychopy_python does not exist.",
            })
            fail = fail or not python.is_file()

            spec = RunSpec(
                run_id=rid,
                subject_id=subject_id,
                session_id=session_id,
                run_number=run_number,
                project_path=str(project),
                script_path=str(script),
                config_path=str(project / "experiment.yaml"),
                conditions_path=str(conditions),
                event_mapping_path=str(mapping),
                fullscreen=bool(fullscreen),
                smoke=bool(smoke),
                no_audio=bool(no_audio),
                authorized_at="",
                created_at=envelope.now_iso(),
                config_sha256=sha256_file(project / "experiment.yaml"),
                script_sha256=sha256_file(script) if script.is_file() else "",
                conditions_sha256=sha256_file(conditions) if conditions.is_file() else "",
                seed=int(config.get("randomization", {}).get("seed", 0)),
            )
            atomic_write_json(run_dir / "run_spec.json", spec.model_dump())
            atomic_write_json(run_dir / "run_metadata.json", {
                "schema_version": "1.0",
                "run_id": rid,
                "status": "prepared",
                "prepared_at": envelope.now_iso(),
                "spec": spec.model_dump(),
                "tool_version": __version__,
                "checks": checks,
                "ready": not fail,
            })
            overall = "FAIL" if fail else "PASS"
            return envelope.success(
                "prepare_experiment_run",
                {
                    "run_id": rid,
                    "run_dir": str(run_dir),
                    "ready": not fail,
                    "overall": overall,
                    "checks": checks,
                    "spec_path": str(run_dir / "run_spec.json"),
                },
                warnings=[c["message"] for c in checks if c["status"] == "fail"],
                artifact_list=[
                    envelope.artifact(run_dir / "run_spec.json", "run_spec"),
                    envelope.artifact(run_dir / "run_metadata.json", "run_metadata"),
                ],
                interpretation_limits=[
                    "A prepared run has passed static checks; it has not executed any trial.",
                ],
            )
        except SecurityError as exc:
            return envelope.failure(exc.code, exc.message, hint=exc.hint, action="prepare_experiment_run")
        except Exception as exc:
            return envelope.failure("PREPARE_FAILED", str(exc), action="prepare_experiment_run")

    # ------------------------------------------------------------------
    def start(
        self,
        project_path: str,
        subject_id: str,
        session_id: str = "001",
        run_number: str = "001",
        authorized: bool = False,
        fullscreen: bool = False,
        smoke: bool = False,
        no_audio: bool = False,
    ) -> dict:
        if not authorized:
            return envelope.failure(
                "AUTHORIZATION_REQUIRED",
                "Starting an experiment requires explicit user authorization",
                hint="Call again with authorized=true only after the user has confirmed the parameters and physical setup.",
                action="start_experiment",
            )
        try:
            project = resolve_project_path(project_path, self.s)
            rid = _run_id(subject_id, session_id, run_number)
            run_dir = resolve_run_dir(project, rid)
            spec_path = run_dir / "run_spec.json"
            if not spec_path.is_file():
                raise SecurityError(
                    "RUN_NOT_PREPARED",
                    f"No run_spec.json for {rid}",
                    "Call psychopy_prepare_experiment_run first.",
                )
            spec = RunSpec.model_validate(read_json(spec_path))
            if not spec.smoke and smoke:
                spec.smoke = True
            controller_path = run_dir / "controller.json"
            controller = read_json(controller_path) or {}
            pid = int(controller.get("pid") or 0)
            if controller.get("status") == "running" and _pid_alive(pid):
                return envelope.failure(
                    "RUN_ALREADY_ACTIVE",
                    f"Run {rid} is already active (pid {pid})",
                    action="start_experiment",
                )
            if (run_dir / "trials.csv").exists():
                raise SecurityError(
                    "RUN_DATA_EXISTS",
                    f"Run {rid} already contains trials.csv",
                    "Prepare a new run_id; this tool never overwrites data.",
                )
            python = Path(self.s.runtime.psychopy_python)
            if not python.is_file():
                raise SecurityError("RUNTIME_MISSING", f"Python executable not found: {python}")
            cmd = [
                str(python), str(project / "scripts" / "experiment.py"),
                "--subject", subject_id, "--session", session_id, "--run", run_number,
                "--data-dir", str(run_dir),
            ]
            if fullscreen or spec.fullscreen:
                cmd.append("--fullscreen")
            if smoke or spec.smoke:
                cmd.append("--smoke")
            if no_audio or spec.no_audio:
                cmd.append("--no-audio")
            log_path = run_dir / "experiment.log"
            log_fh = log_path.open("ab")
            kwargs = {}
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                kwargs["start_new_session"] = True
            proc = subprocess.Popen(
                cmd,
                cwd=str(project),
                stdin=subprocess.DEVNULL,
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                **kwargs,
            )
            log_fh.close()
            self._processes[rid] = proc
            controller = {
                "run_id": rid,
                "pid": proc.pid,
                "status": "running",
                "started_at": envelope.now_iso(),
                "command": cmd,
                "cwd": str(project),
                "log_path": str(log_path),
                "smoke": bool(smoke or spec.smoke),
                "authorized": True,
                "tool_version": __version__,
            }
            atomic_write_json(controller_path, controller)
            # Give the child a moment to fail fast (missing display, bad audio,
            # syntax error) without blocking the MCP call for long.
            time.sleep(1.0)
            rc = proc.poll()
            if rc is not None:
                controller["status"] = "exited"
                controller["returncode"] = rc
                controller["finished_at"] = envelope.now_iso()
                atomic_write_json(controller_path, controller)
                tail = _tail(log_path, 4000)
                return envelope.failure(
                    "RUN_EXITED_EARLY",
                    f"The experiment process exited immediately with code {rc}",
                    hint=tail or "See experiment.log in the run directory.",
                    action="start_experiment",
                )
            return envelope.success(
                "start_experiment",
                {
                    "run_id": rid,
                    "run_dir": str(run_dir),
                    "pid": proc.pid,
                    "status": "running",
                    "log_path": str(log_path),
                    "command": cmd,
                },
                warnings=(
                    ["Smoke mode: this run uses a virtual participant and shortened timings; it is not a real experiment."]
                    if (smoke or spec.smoke) else []
                ),
                artifact_list=[envelope.artifact(controller_path, "controller_state")],
                interpretation_limits=[
                    "The process has started; no trial has necessarily completed yet.",
                    "PsychoPy timestamps are not hardware-verified stimulus onsets.",
                ],
            )
        except SecurityError as exc:
            return envelope.failure(exc.code, exc.message, hint=exc.hint, action="start_experiment")
        except Exception as exc:
            return envelope.failure("START_FAILED", str(exc), action="start_experiment")

    # ------------------------------------------------------------------
    def status(self, project_path: str, run_id: str = "") -> dict:
        try:
            project = resolve_project_path(project_path, self.s)
            run = resolve_run_dir(project, run_id) if run_id else _latest_run(project)
            controller = read_json(run / "controller.json") or {}
            state = read_json(run / "run_state.json") or {}
            pid = int(controller.get("pid") or 0)
            alive = _pid_alive(pid) if pid else False
            status = state.get("status") or controller.get("status") or "unknown"
            if controller.get("status") == "running" and not alive:
                status = "exited_without_final_state"
            return envelope.success(
                "get_experiment_status",
                {
                    "run_id": run.name,
                    "run_dir": str(run),
                    "running": bool(alive and status == "running"),
                    "status": status,
                    "pid": pid or None,
                    "trial_index": state.get("trial_index"),
                    "total_trials": state.get("total_trials"),
                    "started_at": controller.get("started_at"),
                    "updated_at": state.get("updated_at"),
                    "log_path": str(run / "experiment.log"),
                    "message": state.get("message", ""),
                },
                warnings=[] if alive or status in ("finished", "stopped", "error") else
                ["Controller says running, but the process is not alive."],
            )
        except SecurityError as exc:
            return envelope.failure(exc.code, exc.message, hint=exc.hint, action="get_experiment_status")

    # ------------------------------------------------------------------
    def stop(self, project_path: str, run_id: str = "", force: bool = False) -> dict:
        try:
            project = resolve_project_path(project_path, self.s)
            run = resolve_run_dir(project, run_id) if run_id else _latest_run(project)
            controller = read_json(run / "controller.json") or {}
            pid = int(controller.get("pid") or 0)
            if not pid or not _pid_alive(pid):
                return envelope.success(
                    "stop_experiment",
                    {"run_id": run.name, "stopped": False, "reason": "process is not running"},
                    warnings=["No live experiment process was found for this run."],
                )
            cmdline = _pid_command(pid)
            expected_script = str(project / "scripts" / "experiment.py")
            if expected_script not in cmdline:
                return envelope.failure(
                    "PID_MISMATCH",
                    f"PID {pid} does not appear to be this experiment's script",
                    hint="Refusing to terminate a process that does not match the recorded command.",
                    action="stop_experiment",
                )
            (run / "stop.request").write_text(envelope.now_iso(), encoding="utf-8")
            grace = self.s.runtime.stop_grace_seconds
            deadline = time.time() + grace
            while time.time() < deadline and _pid_alive(pid):
                time.sleep(0.2)
            if _pid_alive(pid):
                try:
                    proc = psutil.Process(pid) if psutil is not None else None
                    if proc is not None:
                        proc.terminate()
                    else:
                        os.kill(pid, 15)
                except Exception:
                    pass
                deadline = time.time() + 5
                while time.time() < deadline and _pid_alive(pid):
                    time.sleep(0.2)
            if _pid_alive(pid):
                if not force:
                    return envelope.failure(
                        "STOP_INCOMPLETE",
                        f"Process {pid} did not stop after the graceful and terminate attempts",
                        hint="Set force=true only as a last resort; unsaved trial data may be lost.",
                        action="stop_experiment",
                    )
                try:
                    proc = psutil.Process(pid) if psutil is not None else None
                    if proc is not None:
                        proc.kill()
                    else:
                        os.kill(pid, 9)
                except Exception as exc:
                    return envelope.failure("STOP_FAILED", f"Could not kill process {pid}: {exc}",
                                            action="stop_experiment")
                controller["status"] = "killed"
                method = "kill"
            else:
                controller["status"] = "stopped"
                method = "graceful_or_terminate"
            controller["finished_at"] = envelope.now_iso()
            controller["stop_method"] = method
            atomic_write_json(run / "controller.json", controller)
            return envelope.success(
                "stop_experiment",
                {"run_id": run.name, "stopped": True, "pid": pid, "method": method},
                warnings=["Data already written by the child is preserved."],
                interpretation_limits=[
                    "A graceful stop is preferred; force=true is a last resort and may truncate the run.",
                ],
            )
        except SecurityError as exc:
            return envelope.failure(exc.code, exc.message, hint=exc.hint, action="stop_experiment")

    # ------------------------------------------------------------------
    def log(self, project_path: str, run_id: str = "", tail_chars: int = 6000) -> dict:
        try:
            project = resolve_project_path(project_path, self.s)
            run = resolve_run_dir(project, run_id) if run_id else _latest_run(project)
            log_path = run / "experiment.log"
            state = read_json(run / "run_state.json") or {}
            controller = read_json(run / "controller.json") or {}
            text = _tail(log_path, int(max(500, min(tail_chars, 50000))))
            errors = [
                line for line in text.splitlines()
                if " ERROR " in line or line.startswith("Traceback")
            ]
            return envelope.success(
                "get_experiment_log",
                {
                    "run_id": run.name,
                    "run_dir": str(run),
                    "log_path": str(log_path),
                    "log_tail": text,
                    "error_lines": errors[-20:],
                    "status": state.get("status") or controller.get("status") or "unknown",
                },
                warnings=errors[-5:],
                artifact_list=[envelope.artifact(log_path, "experiment_log")] if log_path.is_file() else [],
            )
        except SecurityError as exc:
            return envelope.failure(exc.code, exc.message, hint=exc.hint, action="get_experiment_log")


def _tail(path: Path, n: int) -> str:
    if not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[-n:]
