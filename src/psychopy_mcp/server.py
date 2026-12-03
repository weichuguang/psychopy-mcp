"""PsychoPy-MCP server entry point (MCP Python SDK / FastMCP)."""
from __future__ import annotations

import sys

from mcp.server.fastmcp import FastMCP

from .config import ConfigError, load_settings
from .services import (
    condition_service,
    config_service,
    data_service,
    documentation_service,
    environment_service,
    event_service,
    generation_service,
    methodology_service,
    project_service,
    runtime_service,
    stimulus_service,
    test_service,
    validation_service,
)

INSTRUCTIONS = """PsychoPy-MCP drives a real PsychoPy installation for experiment design, generation, controlled execution and QC.

Rules the caller must respect:
1. Call `psychopy_get_psychopy_environment` first and report what it actually returns.
2. `success=true` only means the operation completed. Read `warnings` and `interpretation_limits`; a successful run is not a scientifically valid experiment.
3. Never present an unimplemented or unverified capability as working. Event hardware, audio timing and display timing are NOT verified unless explicitly measured.
4. Start from a validated configuration. Call `psychopy_create_experiment_config`, then `psychopy_generate_condition_file`, `psychopy_generate_psychopy_script`, `psychopy_validate_psychopy_script`, `psychopy_prepare_experiment_run`, `psychopy_run_experiment_preflight_test`, and only then a smoke test.
5. The generated experiment must come from the fixed template; do not paste arbitrary model-written Python into a live experiment.
6. A real experiment starts only after explicit user authorisation: `authorized=true` on `psychopy_start_experiment`. A smoke test uses a virtual participant and is not a real experiment.
7. Event codes are defined once in `event_mapping.yaml`; confirm the semantic role of each code with the researcher before epoching or analysis.
8. PsychoPy software timestamps are not physical stimulus-onset times. Do not describe them as hardware-verified or millisecond-accurate.
9. Use `psychopy_method_preflight` to inspect protocol gates before a run, and `psychopy_protocol_claims` / `psychopy_method_catalog` to explain why a check exists.
10. Never overwrite existing run data. Use a new run_id.
"""


class Tools:
    def __init__(self, settings):
        self.s = settings
        self.runtime = runtime_service.RuntimeManager(settings)

    # ------------------------------------------------------------ project
    def create_project(self, project_name, project_dir, experiment_type, description=""):
        return project_service.create_project(self.s, project_name, project_dir, experiment_type, description)

    def get_project(self, project_path):
        return project_service.get_project(self.s, project_path)

    def list_projects(self, directory=""):
        return project_service.list_projects(self.s, directory)

    def environment(self):
        return environment_service.get_environment(self.s)

    # ------------------------------------------------------------ config
    def create_config(self, project_path, experiment_name, experiment_type, description="",
                      parameters=None, timing=None, randomization=None, response=None,
                      output=None, events=None, blocks=2, trials_per_block=10, overwrite=False):
        return config_service.create_config(
            self.s, project_path, experiment_name, experiment_type, description,
            parameters=parameters, timing=timing, randomization=randomization,
            response=response, output=output, events=events,
            blocks=blocks, trials_per_block=trials_per_block, overwrite=overwrite,
        )

    def validate_config(self, config_path_or_project):
        return config_service.validate_config(self.s, config_path_or_project)

    def conditions(self, project_path, seed=None, format="csv"):
        return condition_service.generate_conditions(self.s, project_path, seed, format)

    def manifest(self, project_path):
        return stimulus_service.generate_manifest(self.s, project_path)

    # ------------------------------------------------------------ generation
    def generate_script(self, project_path, overwrite=False):
        return generation_service.generate_script(self.s, project_path, overwrite)

    def validate_script(self, project_path, script_path=""):
        return validation_service.validate_script(self.s, project_path, script_path)

    def inspect_logic(self, project_path, script_path=""):
        return validation_service.inspect_logic(self.s, project_path, script_path)

    def documentation(self, project_path):
        return documentation_service.generate_documentation(self.s, project_path)

    # ------------------------------------------------------------ events
    def create_mapping(self, project_path, events=None, device_interface="file",
                       description="", overwrite=False):
        return event_service.create_event_mapping(
            self.s, project_path, events, device_interface, description, overwrite
        )

    def validate_mapping(self, project_path):
        return event_service.validate_event_mapping(self.s, project_path)

    def configure_output(self, project_path, interface="file", lsl_stream_name="PsychoPy-MCP",
                         lsl_stream_type="Markers", serial_port="", serial_baudrate=115200,
                         parallel_address=0, pulse_width_ms=10.0, enabled=True):
        return event_service.configure_event_output(
            self.s, project_path, interface, lsl_stream_name, lsl_stream_type,
            serial_port, serial_baudrate, parallel_address, pulse_width_ms, enabled,
        )

    def send_event(self, project_path, event_name, event_code=None, trial_index=None,
                   condition="", metadata=None, dry_run=True, confirm_hardware=False):
        return event_service.send_event(
            self.s, project_path, event_name, event_code, trial_index, condition,
            metadata, dry_run, confirm_hardware,
        )

    def validate_event_log(self, project_path, run_id=""):
        return event_service.validate_event_log(self.s, project_path, run_id)

    def export_bids(self, project_path, run_id="", subject_id="", task_name=""):
        return event_service.export_bids_events(self.s, project_path, run_id, subject_id, task_name)

    # ------------------------------------------------------------ runtime
    def prepare_run(self, project_path, subject_id, session_id="001", run_number="001",
                    fullscreen=False, smoke=False, no_audio=False):
        return self.runtime.prepare(project_path, subject_id, session_id, run_number,
                                    fullscreen, smoke, no_audio)

    def start_run(self, project_path, subject_id, session_id="001", run_number="001",
                  authorized=False, fullscreen=False, smoke=False, no_audio=False):
        return self.runtime.start(project_path, subject_id, session_id, run_number,
                                  authorized, fullscreen, smoke, no_audio)

    def status(self, project_path, run_id=""):
        return self.runtime.status(project_path, run_id)

    def stop(self, project_path, run_id="", force=False):
        return self.runtime.stop(project_path, run_id, force)

    def log(self, project_path, run_id="", tail_chars=6000):
        return self.runtime.log(project_path, run_id, tail_chars)

    # ------------------------------------------------------------ data / QC
    def inspect_data(self, project_path, run_id=""):
        return data_service.inspect_data(self.s, project_path, run_id)

    def qc(self, project_path, run_id="", fmt="both"):
        return data_service.generate_qc_report(self.s, project_path, run_id, fmt)

    def compare(self, project_path, run_id=""):
        return data_service.compare_spec_and_output(self.s, project_path, run_id)

    # ------------------------------------------------------------ tests
    def preflight_test(self, project_path):
        return test_service.preflight_test(self.s, project_path)

    def smoke_test(self, project_path):
        return test_service.smoke_test(self.s, project_path)

    # ------------------------------------------------------------ methodology
    def method_catalog(self, stage=""):
        return methodology_service.catalog(stage)

    def protocol_claims(self, topic=""):
        return methodology_service.claims(topic)

    def method_preflight(self, project_path, action, params=None, method=None,
                         override_gate=False, override_reason=""):
        return methodology_service.preflight(
            self.s, project_path, action, params, method, override_gate, override_reason
        )


def build_server() -> FastMCP:
    settings = load_settings()
    api = Tools(settings)
    mcp = FastMCP(
        name="psychopy-mcp",
        instructions=INSTRUCTIONS,
    )

    # ------------------------------------------------------------ project
    @mcp.tool()
    def psychopy_create_experiment_project(project_name: str, project_dir: str,
                                           experiment_type: str, description: str = "") -> dict:
        """Create a new experiment project directory. Never overwrites an existing project.

        Args:
            project_name: Safe short name (letters, digits, dot, underscore, hyphen).
            project_dir: Absolute directory under an allowed root (new or empty).
            experiment_type: auditory_oddball, visual_oddball, stroop, go_nogo or nback.
            description: Optional human description stored in project.json.
        """
        return api.create_project(project_name, project_dir, experiment_type, description)

    @mcp.tool()
    def psychopy_get_experiment_project(project_path: str) -> dict:
        """Return project metadata, files, configuration summary and runs."""
        return api.get_project(project_path)

    @mcp.tool()
    def psychopy_list_experiment_projects(directory: str = "") -> dict:
        """List experiment projects under the allowed roots (or a specific allowed directory)."""
        return api.list_projects(directory)

    @mcp.tool()
    def psychopy_get_psychopy_environment() -> dict:
        """Report Python, PsychoPy, operating system, key modules, display and audio probes. Run this first."""
        return api.environment()

    # ------------------------------------------------------------ config
    @mcp.tool()
    def psychopy_create_experiment_config(project_path: str, experiment_name: str,
                                          experiment_type: str, description: str = "",
                                          parameters: dict | None = None,
                                          timing: dict | None = None,
                                          randomization: dict | None = None,
                                          response: dict | None = None,
                                          output: dict | None = None,
                                          events: dict | None = None,
                                          blocks: int = 2, trials_per_block: int = 10,
                                          overwrite: bool = False) -> dict:
        """Create and validate experiment.yaml plus the unified event mapping.

        Args:
            project_path: Existing project directory.
            experiment_name: Human-readable experiment name.
            experiment_type: One of the five supported paradigms.
            description: Optional purpose statement.
            parameters: Paradigm-specific overrides; unknown keys are rejected.
            timing: stimulus_duration_s, isi_min_s, isi_max_s, response_window_s overrides.
            randomization: seed, method, constraints overrides.
            response: required, keys, correct_key, response_condition overrides.
            output: window/event-output overrides.
            events: Event mapping overrides; must include the paradigm's required events.
            blocks: Number of blocks.
            trials_per_block: Trials per block.
            overwrite: Replace an existing experiment.yaml only with explicit confirmation.
        """
        return api.create_config(
            project_path, experiment_name, experiment_type, description,
            parameters, timing, randomization, response, output, events,
            blocks, trials_per_block, overwrite,
        )

    @mcp.tool()
    def psychopy_validate_experiment_config(config_path_or_project: str) -> dict:
        """Validate an experiment.yaml file or a project directory; returns PASS/WARNING/FAIL checks."""
        return api.validate_config(config_path_or_project)

    @mcp.tool()
    def psychopy_generate_condition_file(project_path: str, seed: int | None = None,
                                         format: str = "csv") -> dict:
        """Generate a balanced, reproducible conditions.csv (and optionally conditions.xlsx).

        Args:
            project_path: Existing project directory with experiment.yaml.
            seed: Optional seed override; defaults to randomization.seed.
            format: 'csv' or 'xlsx'. CSV is always written because the runtime reads it.
        """
        return api.conditions(project_path, seed, format)

    @mcp.tool()
    def psychopy_generate_stimulus_manifest(project_path: str) -> dict:
        """Generate the stimulus manifest with real paths, sizes and SHA-256 values."""
        return api.manifest(project_path)

    # ------------------------------------------------------------ generation
    @mcp.tool()
    def psychopy_generate_psychopy_script(project_path: str, overwrite: bool = False) -> dict:
        """Render the fixed, audited PsychoPy Coder script from the validated config.

        Args:
            project_path: Existing project with experiment.yaml, conditions.csv and event_output.yaml.
            overwrite: Replace scripts/experiment.py only with explicit confirmation.
        """
        return api.generate_script(project_path, overwrite)

    @mcp.tool()
    def psychopy_validate_psychopy_script(project_path: str, script_path: str = "") -> dict:
        """Statically validate the generated script: AST, pyflakes, dangerous calls, APIs and config match."""
        return api.validate_script(project_path, script_path)

    @mcp.tool()
    def psychopy_inspect_experiment_logic(project_path: str, script_path: str = "") -> dict:
        """Inspect design and script logic: trial coverage, event order, response logging, loops and overwrite guards."""
        return api.inspect_logic(project_path, script_path)

    @mcp.tool()
    def psychopy_generate_experiment_documentation(project_path: str) -> dict:
        """Generate docs/experiment_documentation.md with procedure, stimuli, events, data files and caveats."""
        return api.documentation(project_path)

    # ------------------------------------------------------------ events
    @mcp.tool()
    def psychopy_create_event_mapping(project_path: str, events: dict | None = None,
                                      device_interface: str = "file", description: str = "",
                                      overwrite: bool = False) -> dict:
        """Create the unified event mapping. Codes must be unique and in 0-255."""
        return api.create_mapping(project_path, events, device_interface, description, overwrite)

    @mcp.tool()
    def psychopy_validate_event_mapping(project_path: str) -> dict:
        """Check unique names/codes, required events, consistency with config and interface capability."""
        return api.validate_mapping(project_path)

    @mcp.tool()
    def psychopy_configure_event_output(project_path: str, interface: str = "file",
                                        lsl_stream_name: str = "PsychoPy-MCP",
                                        lsl_stream_type: str = "Markers",
                                        serial_port: str = "", serial_baudrate: int = 115200,
                                        parallel_address: int = 0, pulse_width_ms: float = 10.0,
                                        enabled: bool = True) -> dict:
        """Write event_output.yaml. Hardware capability is checked, but delivery is NOT verified."""
        return api.configure_output(
            project_path, interface, lsl_stream_name, lsl_stream_type,
            serial_port, serial_baudrate, parallel_address, pulse_width_ms, enabled,
        )

    @mcp.tool()
    def psychopy_send_event(project_path: str, event_name: str, event_code: int | None = None,
                            trial_index: int | None = None, condition: str = "",
                            metadata: dict | None = None, dry_run: bool = True,
                            confirm_hardware: bool = False) -> dict:
        """Interface test only: log or send one event. Real-time sending happens inside the generated script.

        Args:
            dry_run: If true (default), nothing is sent to hardware.
            confirm_hardware: Required for non-dry-run hardware sends; only after user authorisation.
        """
        return api.send_event(project_path, event_name, event_code, trial_index,
                              condition, metadata, dry_run, confirm_hardware)

    @mcp.tool()
    def psychopy_validate_event_log(project_path: str, run_id: str = "") -> dict:
        """Verify expected vs actual events, codes, duplicates, order and timestamps in a completed run."""
        return api.validate_event_log(project_path, run_id)

    @mcp.tool()
    def psychopy_export_bids_events(project_path: str, run_id: str = "", subject_id: str = "",
                                    task_name: str = "") -> dict:
        """Export BIDS-style events.tsv/json labelled as PsychoPy software-clock onsets (not hardware verified)."""
        return api.export_bids(project_path, run_id, subject_id, task_name)

    # ------------------------------------------------------------ runtime
    @mcp.tool()
    def psychopy_prepare_experiment_run(project_path: str, subject_id: str,
                                        session_id: str = "001", run_number: str = "001",
                                        fullscreen: bool = False, smoke: bool = False,
                                        no_audio: bool = False) -> dict:
        """Run static preflight checks and create runs/<id>/run_spec.json without executing a trial."""
        return api.prepare_run(project_path, subject_id, session_id, run_number,
                               fullscreen, smoke, no_audio)

    @mcp.tool()
    def psychopy_start_experiment(project_path: str, subject_id: str,
                                  session_id: str = "001", run_number: str = "001",
                                  authorized: bool = False, fullscreen: bool = False,
                                  smoke: bool = False, no_audio: bool = False) -> dict:
        """Start the experiment in a separate process. A real run requires authorized=true.

        Authorization must come from the user after confirming parameters and physical setup.
        """
        return api.start_run(project_path, subject_id, session_id, run_number,
                             authorized, fullscreen, smoke, no_audio)

    @mcp.tool()
    def psychopy_get_experiment_status(project_path: str, run_id: str = "") -> dict:
        """Return running state, process liveness, trial progress and log location."""
        return api.status(project_path, run_id)

    @mcp.tool()
    def psychopy_stop_experiment(project_path: str, run_id: str = "", force: bool = False) -> dict:
        """Request a graceful stop, then terminate; force=true is a last resort."""
        return api.stop(project_path, run_id, force)

    @mcp.tool()
    def psychopy_get_experiment_log(project_path: str, run_id: str = "",
                                    tail_chars: int = 6000) -> dict:
        """Return the experiment log tail and detected error lines."""
        return api.log(project_path, run_id, tail_chars)

    # ------------------------------------------------------------ data / QC
    @mcp.tool()
    def psychopy_inspect_experiment_data(project_path: str, run_id: str = "") -> dict:
        """Inspect trials, conditions, responses, event counts, RT ranges and missing fields."""
        return api.inspect_data(project_path, run_id)

    @mcp.tool()
    def psychopy_generate_experiment_qc_report(project_path: str, run_id: str = "",
                                               format: str = "both") -> dict:
        """Generate Markdown and JSON QC reports. Hardware timing is reported as not_verified, never PASS."""
        return api.qc(project_path, run_id, format)

    @mcp.tool()
    def psychopy_run_experiment_preflight_test(project_path: str) -> dict:
        """Static preflight only: no window, no audio, no child process, no real experiment."""
        return api.preflight_test(project_path)

    @mcp.tool()
    def psychopy_run_experiment_smoke_test(project_path: str) -> dict:
        """Run a short virtual-participant integration test, then inspect data, events and QC."""
        return api.smoke_test(project_path)

    @mcp.tool()
    def psychopy_compare_experiment_spec_and_output(project_path: str, run_id: str = "") -> dict:
        """Compare designed trials/conditions/events/parameters with the actual output."""
        return api.compare(project_path, run_id)

    # ------------------------------------------------------------ methodology
    @mcp.tool()
    def psychopy_method_catalog(stage: str = "") -> dict:
        """List protocol profiles (parameters, checks, claims) filtered by stage."""
        return api.method_catalog(stage)

    @mcp.tool()
    def psychopy_protocol_claims(topic: str = "") -> dict:
        """List versioned protocol claims with risk and source locator."""
        return api.protocol_claims(topic)

    @mcp.tool()
    def psychopy_method_preflight(project_path: str, action: str,
                                  params: dict | None = None, method: str | None = None,
                                  override_gate: bool = False,
                                  override_reason: str = "") -> dict:
        """Dry-run protocol gates for an action. Blocked actions must not be silently retried.

        Args:
            action: create_config, generate_conditions, generate_script, validate_script,
                start_run, event_output, qc or export_bids.
            params: Extra parameters for the action.
            method: Optional method profile ID.
            override_gate: Proceed despite blocked checks only on explicit user request.
            override_reason: Required (>= 20 characters) when overriding; recorded in docs/.
        """
        return api.method_preflight(project_path, action, params, method,
                                    override_gate, override_reason)

    return mcp


def main() -> int:
    try:
        load_settings()
    except ConfigError as exc:
        print(f"[psychopy-mcp] configuration error: {exc}", file=sys.stderr)
        return 2
    build_server().run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
