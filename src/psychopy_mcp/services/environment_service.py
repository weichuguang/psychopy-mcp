"""Read-only report of the local PsychoPy environment.

This tool deliberately does not import the GUI/audio modules or open a device.
Those operations can block on a headless machine or during audio-driver
initialisation; the smoke test is the place where display and audio are probed.
"""
from __future__ import annotations

import importlib.metadata
import importlib.util
import platform
import sys

from .. import __version__, envelope
from ..config import Settings

CORE_MODULES = [
    "psychopy.visual",
    "psychopy.sound",
    "psychopy.core",
    "psychopy.event",
    "psychopy.hardware.keyboard",
    "psychopy.data",
    "psychopy.gui",
    "psychopy.logging",
    "psychopy.monitors",
]

OPTIONAL_MODULES = [
    "psychopy.parallel",
    "psychopy.iohub",
    "pylsl",
    "serial",
]


def _spec(name: str) -> dict:
    try:
        found = importlib.util.find_spec(name) is not None
        return {"importable": found, "detail": "module spec found" if found else "not installed"}
    except Exception as exc:
        return {"importable": False, "detail": str(exc)}


def get_environment(settings: Settings) -> dict:
    modules = {name: _spec(name) for name in CORE_MODULES}
    optional = {name: _spec(name) for name in OPTIONAL_MODULES}
    missing = [name for name, info in modules.items() if not info["importable"]]

    psychopy_version = None
    version_error = ""
    try:
        psychopy_version = importlib.metadata.version("psychopy")
    except Exception as exc:
        version_error = str(exc)

    result = {
        "python": sys.version,
        "python_executable": sys.executable,
        "psychopy_python": str(settings.runtime.psychopy_python),
        "psychopy": psychopy_version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "modules": modules,
        "optional_modules": optional,
        "display": {
            "probe": "not_probed",
            "note": "This status call does not open a window. The smoke test performs the display probe.",
        },
        "audio": {
            "probe": "not_probed",
            "note": "This status call does not open an audio device. A real auditory run must verify the audio backend.",
        },
        "tool_version": __version__,
    }
    warnings = []
    if missing:
        warnings.append("Missing core PsychoPy modules: " + ", ".join(missing))
    if psychopy_version is None:
        warnings.append("PsychoPy package metadata could not be read: " + version_error)
    return envelope.success(
        "get_psychopy_environment",
        result,
        warnings=warnings,
        interpretation_limits=[
            "Importability is not evidence of valid experimental timing.",
            "Display and audio devices are not probed by this call; use a smoke test or a real run to verify them.",
        ],
    )
