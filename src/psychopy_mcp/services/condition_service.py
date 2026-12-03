"""Balanced, reproducible condition-file generation."""
from __future__ import annotations

import csv
import math
import random

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    atomic_write_json,
    read_json,
    read_yaml,
    resolve_project_path,
)
from .stimulus_service import ensure_stimuli

COLUMNS = [
    "trial_index",
    "block",
    "trial_in_block",
    "condition",
    "event_name",
    "event_code",
    "stimulus",
    "correct_key",
    "response_required",
    "stimulus_duration_s",
    "isi_s",
    "response_window_s",
    "frequency_hz",
    "shape",
    "color",
    "size",
    "word",
    "ink_color",
    "ink_rgb",
    "n_level",
    "is_target",
]

EVENT_BY_CONDITION = {
    "standard": "STD_ONSET",
    "deviant": "DEV_ONSET",
    "congruent": "CONGRUENT_ONSET",
    "incongruent": "INCONGRUENT_ONSET",
    "go": "GO_ONSET",
    "nogo": "NOGO_ONSET",
    "target": "TARGET_ONSET",
    "nontarget": "NONTARGET_ONSET",
}


def _allocate(total: int, blocks: int, p: float) -> list[int]:
    """Allocate a count across blocks with largest-remainder rounding."""
    raw = [total / blocks * p for _ in range(blocks)]
    counts = [int(math.floor(x)) for x in raw]
    remainder = total - sum(counts)
    order = sorted(range(blocks), key=lambda i: (raw[i] - counts[i]), reverse=True)
    for i in order[:remainder]:
        counts[i] += 1
    return counts


def _shuffle_with_run_limit(items: list[str], max_run: int, rng: random.Random, target: str) -> list[str]:
    if max_run <= 0 or not items:
        return items
    for _ in range(500):
        rng.shuffle(items)
        run = best = 0
        for value in items:
            run = run + 1 if value == target else 0
            best = max(best, run)
        if best <= max_run:
            return items
    # Deterministic fallback: spread target items evenly.
    targets = [i for i, v in enumerate(items) if v == target]
    out = [v for v in items if v != target]
    if not targets:
        return out
    step = max(1, len(out) // len(targets))
    for pos, _ in enumerate(targets):
        out.insert(min(len(out), pos * step), target)
    return out


def _base_row(config: dict, trial_index: int, block: int, trial_in_block: int, condition: str) -> dict:
    timing = config["timing"]
    return {
        "trial_index": trial_index,
        "block": block,
        "trial_in_block": trial_in_block,
        "condition": condition,
        "event_name": EVENT_BY_CONDITION[condition],
        "event_code": int(config["events"][EVENT_BY_CONDITION[condition]]),
        "stimulus": "",
        "correct_key": "",
        "response_required": 0,
        "stimulus_duration_s": float(timing["stimulus_duration_s"]),
        "isi_s": "",
        "response_window_s": float(timing["response_window_s"]),
        "frequency_hz": "",
        "shape": "",
        "color": "",
        "size": "",
        "word": "",
        "ink_color": "",
        "ink_rgb": "",
        "n_level": "",
        "is_target": "",
    }


def _sample_isi(config: dict, rng: random.Random) -> float:
    timing = config["timing"]
    lo, hi = float(timing["isi_min_s"]), float(timing["isi_max_s"])
    return round(rng.uniform(lo, hi), 6) if hi > lo else round(lo, 6)


def _oddball_rows(config: dict, rng: random.Random) -> list[dict]:
    etype = config["experiment_type"]
    p = config["parameters"]
    blocks = int(config["blocks"])
    per_block = int(config["trials_per_block"])
    p_dev = float(p["deviant_probability"])
    # Allocate within each block so the realised probabilities stay close to
    # the requested ratio even when blocks are short.
    base_dev = int(round(per_block * p_dev))
    if per_block >= 2:
        base_dev = max(1, min(per_block - 1, base_dev))
    else:
        base_dev = per_block
    max_run = int(p.get("max_consecutive_deviants", 3))
    rows: list[dict] = []
    trial_index = 1
    for block in range(1, blocks + 1):
        n_dev = base_dev
        conditions = ["deviant"] * n_dev + ["standard"] * (per_block - n_dev)
        conditions = _shuffle_with_run_limit(conditions, max_run, rng, "deviant")
        for j, cond in enumerate(conditions, 1):
            row = _base_row(config, trial_index, block, j, cond)
            row["isi_s"] = _sample_isi(config, rng)
            if etype == "auditory_oddball":
                freq = float(p["standard_frequency_hz"] if cond == "standard" else p["deviant_frequency_hz"])
                row["frequency_hz"] = int(round(freq))
                row["stimulus"] = f"stimuli/tone_{int(round(freq))}Hz.wav"
            else:
                shape = p["standard_shape"] if cond == "standard" else p["deviant_shape"]
                color = p["standard_color"] if cond == "standard" else p["deviant_color"]
                size = p["standard_size"] if cond == "standard" else p["deviant_size"]
                row.update({"shape": shape, "color": color, "size": size})
                row["stimulus"] = f"{shape}:{color}:{size}"
            if cond == "deviant" and config["response"]["required"]:
                row["correct_key"] = config["response"]["correct_key"]
                row["response_required"] = 1
                row["is_target"] = 1
            rows.append(row)
            trial_index += 1
    return rows


def _stroop_rows(config: dict, rng: random.Random) -> list[dict]:
    p = config["parameters"]
    colors = list(p["colors"])
    words = list(p["words"])
    rgb = p["color_rgb"]
    keys = list(config["response"]["keys"])
    key_by_color = {color: keys[i % len(keys)] for i, color in enumerate(colors)}
    blocks = int(config["blocks"])
    per_block = int(config["trials_per_block"])
    total = blocks * per_block
    n_cong = int(round(total * float(p["congruent_probability"])))
    n_cong = max(1, min(total - 1, n_cong)) if total >= 2 else total
    cong_counts = _allocate(n_cong, blocks, 1.0)
    rows: list[dict] = []
    trial_index = 1
    for block in range(1, blocks + 1):
        n_c = min(per_block, cong_counts[block - 1])
        flags = ["congruent"] * n_c + ["incongruent"] * (per_block - n_c)
        rng.shuffle(flags)
        # Balance ink colours within the block.
        inks = [colors[i % len(colors)] for i in range(per_block)]
        rng.shuffle(inks)
        for j, (cond, ink) in enumerate(zip(flags, inks), 1):
            row = _base_row(config, trial_index, block, j, cond)
            row["isi_s"] = _sample_isi(config, rng)
            if cond == "congruent":
                word = ink.upper()
            else:
                alternatives = [w for w in words if w.upper() != ink.upper()]
                word = rng.choice(alternatives)
            row.update(
                {
                    "stimulus": f"{word}:{ink}",
                    "word": word,
                    "ink_color": ink,
                    "ink_rgb": ",".join(str(float(x)) for x in rgb[ink]),
                    "correct_key": key_by_color[ink],
                    "response_required": 1 if config["response"]["required"] else 0,
                    "is_target": 1,
                }
            )
            rows.append(row)
            trial_index += 1
    return rows


def _go_nogo_rows(config: dict, rng: random.Random) -> list[dict]:
    p = config["parameters"]
    blocks = int(config["blocks"])
    per_block = int(config["trials_per_block"])
    total = blocks * per_block
    n_go = int(round(total * float(p["go_probability"])))
    n_go = max(1, min(total - 1, n_go)) if total >= 2 else total
    go_counts = _allocate(n_go, blocks, 1.0)
    max_run = int(p.get("max_consecutive_nogo", 3))
    rows: list[dict] = []
    trial_index = 1
    for block in range(1, blocks + 1):
        n_g = min(per_block, go_counts[block - 1])
        conditions = ["go"] * n_g + ["nogo"] * (per_block - n_g)
        conditions = _shuffle_with_run_limit(conditions, max_run, rng, "nogo")
        for j, cond in enumerate(conditions, 1):
            row = _base_row(config, trial_index, block, j, cond)
            row["isi_s"] = _sample_isi(config, rng)
            shape = p["go_shape"] if cond == "go" else p["nogo_shape"]
            color = p["go_color"] if cond == "go" else p["nogo_color"]
            row.update(
                {
                    "stimulus": f"{shape}:{color}",
                    "shape": shape,
                    "color": color,
                    "size": p.get("shape_size", 0.15),
                }
            )
            if cond == "go" and config["response"]["required"]:
                row["correct_key"] = config["response"]["correct_key"]
                row["response_required"] = 1
                row["is_target"] = 1
            rows.append(row)
            trial_index += 1
    return rows


def _nback_rows(config: dict, rng: random.Random) -> list[dict]:
    p = config["parameters"]
    n = int(p["n_level"])
    letters = list(p["letters"])
    total = int(config["blocks"]) * int(config["trials_per_block"])
    if total <= n:
        raise SecurityError("BAD_PARAMS", f"N-back needs more than n={n} trials; got {total}")
    sequence: list[str] = []
    is_target: list[bool] = []
    for i in range(total):
        if i < n:
            sequence.append(rng.choice(letters))
            is_target.append(False)
        else:
            target = rng.random() < float(p["match_probability"])
            if target:
                sequence.append(sequence[i - n])
            else:
                sequence.append(rng.choice([x for x in letters if x != sequence[i - n]]))
            is_target.append(target)
    if not any(is_target[n:]):
        idx = rng.randrange(n, total)
        sequence[idx] = sequence[idx - n]
        is_target[idx] = True
    if all(is_target[n:]):
        idx = rng.randrange(n, total)
        sequence[idx] = rng.choice([x for x in letters if x != sequence[idx - n]])
        is_target[idx] = False
    per_block = int(config["trials_per_block"])
    rows: list[dict] = []
    for i, letter in enumerate(sequence):
        block = i // per_block + 1
        trial_in_block = i % per_block + 1
        cond = "target" if is_target[i] else "nontarget"
        row = _base_row(config, i + 1, block, trial_in_block, cond)
        row["isi_s"] = _sample_isi(config, rng)
        row.update(
            {
                "stimulus": letter,
                "n_level": n,
                "is_target": 1 if is_target[i] else 0,
            }
        )
        if is_target[i] and config["response"]["required"]:
            row["correct_key"] = config["response"]["correct_key"]
            row["response_required"] = 1
        rows.append(row)
    return rows


def generate_rows(config: dict, seed: int | None = None) -> list[dict]:
    rng = random.Random(int(seed if seed is not None else config["randomization"]["seed"]))
    etype = config["experiment_type"]
    if etype in ("auditory_oddball", "visual_oddball"):
        rows = _oddball_rows(config, rng)
    elif etype == "stroop":
        rows = _stroop_rows(config, rng)
    elif etype == "go_nogo":
        rows = _go_nogo_rows(config, rng)
    elif etype == "nback":
        rows = _nback_rows(config, rng)
    else:  # pragma: no cover - guarded by the schema
        raise SecurityError("BAD_PARADIGM", f"Unsupported experiment_type: {etype}")
    return rows


def summarise(rows: list[dict]) -> dict:
    by_condition: dict[str, int] = {}
    by_event: dict[str, int] = {}
    for row in rows:
        by_condition[row["condition"]] = by_condition.get(row["condition"], 0) + 1
        by_event[row["event_name"]] = by_event.get(row["event_name"], 0) + 1
    return {
        "trials": len(rows),
        "by_condition": by_condition,
        "by_event": by_event,
        "expected_events": sum(by_event.values()),
    }


def generate_conditions(settings: Settings, project_path: str, seed: int | None = None, fmt: str = "csv") -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml")
        if not config:
            raise SecurityError(
                "CONFIG_NOT_FOUND",
                f"No experiment.yaml in {project}",
                "Call psychopy_create_experiment_config first.",
            )
        if fmt not in ("csv", "xlsx"):
            raise SecurityError("BAD_PARAMS", "fmt must be 'csv' or 'xlsx'")
        ensure_stimuli(project, config)
        rows = generate_rows(config, seed)
        csv_path = project / "conditions.csv"
        artifact_list = []
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        artifact_list.append(envelope.artifact(csv_path, "conditions_csv"))
        if fmt == "xlsx":
            import pandas as pd

            xlsx_path = project / "conditions.xlsx"
            pd.DataFrame(rows, columns=COLUMNS).to_excel(xlsx_path, index=False)
            artifact_list.append(envelope.artifact(xlsx_path, "conditions_xlsx"))
        summary = summarise(rows)
        meta_path = project / "project.json"
        meta = read_json(meta_path) or {}
        meta["status"] = "conditions_generated"
        meta["condition_seed"] = int(seed if seed is not None else config["randomization"]["seed"])
        atomic_write_json(meta_path, meta)
        return envelope.success(
            "generate_condition_file",
            {
                "seed": int(seed if seed is not None else config["randomization"]["seed"]),
                "columns": COLUMNS,
                **summary,
                "conditions_path": str(csv_path),
                "warnings": [
                    "Condition order is generated once and stored; the generated script reads this file in order.",
                ],
            },
            warnings=[
                "Condition order is fixed by this file. Re-running the generator with a different seed changes the order."
            ]
            if seed is not None
            else [],
            artifact_list=artifact_list,
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="generate_condition_file")
    except Exception as exc:  # pragma: no cover - defensive
        return envelope.failure("CONDITION_GENERATION_FAILED", str(exc), action="generate_condition_file")
