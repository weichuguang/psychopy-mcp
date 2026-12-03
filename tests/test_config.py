from __future__ import annotations

from psychopy_mcp.schemas.experiment import PARADIGMS


def test_all_paradigms_create_and_validate(api, workspace):
    _settings, root = workspace
    for i, etype in enumerate(PARADIGMS):
        path = root / "projects" / f"cfg_{i}"
        assert api.create_project(etype, str(path), etype)["success"]
        out = api.create_config(str(path), f"Config {etype}", etype, blocks=2, trials_per_block=10,
                                randomization={"seed": 7})
        assert out["success"], (etype, out)
        val = api.validate_config(str(path))
        assert val["success"]
        assert val["result"]["overall"] in ("PASS", "WARNING")


def test_invalid_probabilities_are_refused(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "badprob"
    assert api.create_project("badprob", str(path), "auditory_oddball")["success"]
    out = api.create_config(
        str(path), "Bad probabilities", "auditory_oddball",
        parameters={"standard_probability": 0.9, "deviant_probability": 0.2},
    )
    assert not out["success"]
    assert out["errors"][0]["code"] == "CONFIG_INVALID"


def test_unknown_parameter_is_refused(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "unknown"
    assert api.create_project("unknown", str(path), "auditory_oddball")["success"]
    out = api.create_config(str(path), "Unknown", "auditory_oddball",
                           parameters={"not_a_parameter": 1})
    assert not out["success"]
    assert out["errors"][0]["code"] == "BAD_PARAM"


def test_config_overwrite_guard(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "overwrite"
    assert api.create_project("overwrite", str(path), "auditory_oddball")["success"]
    assert api.create_config(str(path), "One", "auditory_oddball")["success"]
    again = api.create_config(str(path), "Two", "auditory_oddball")
    assert not again["success"]
    assert again["errors"][0]["code"] == "CONFIG_EXISTS"
    replaced = api.create_config(str(path), "Two", "auditory_oddball", overwrite=True)
    assert replaced["success"]
    assert replaced["result"]["config"]["experiment_name"] == "Two"


def test_validate_missing_config(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "empty"
    assert api.create_project("empty", str(path), "auditory_oddball")["success"]
    out = api.validate_config(str(path))
    assert not out["success"]
    assert out["errors"][0]["code"] == "CONFIG_NOT_FOUND"
