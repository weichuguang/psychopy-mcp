from __future__ import annotations

from psychopy_mcp.schemas.experiment import PARADIGMS


def test_all_templates_generate_and_validate(api, workspace):
    _settings, root = workspace
    for i, etype in enumerate(PARADIGMS):
        path = root / "projects" / f"gen_{i}"
        assert api.create_project(etype, str(path), etype)["success"]
        assert api.create_config(str(path), f"Gen {etype}", etype,
                                 blocks=2, trials_per_block=10,
                                 randomization={"seed": 11})["success"]
        assert api.conditions(str(path))["success"]
        out = api.generate_script(str(path), overwrite=True)
        assert out["success"], (etype, out)
        script = (path / "scripts" / "experiment.py").read_text(encoding="utf-8")
        assert "CONFIG = " in script
        assert "EVENT_OUTPUT = " in script
        assert "exec(" not in script
        val = api.validate_script(str(path))
        assert val["success"]
        assert val["result"]["overall"] == "PASS", (etype, val["result"]["checks"])
        logic = api.inspect_logic(str(path))
        assert logic["success"]
        assert logic["result"]["overall"] in ("PASS", "WARNING")
        docs = api.documentation(str(path))
        assert docs["success"]
        assert (path / "docs" / "experiment_documentation.md").is_file()


def test_script_overwrite_guard(api, project):
    again = api.generate_script(str(project))
    assert not again["success"]
    assert again["errors"][0]["code"] == "SCRIPT_EXISTS"
    replaced = api.generate_script(str(project), overwrite=True)
    assert replaced["success"]
