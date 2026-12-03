from __future__ import annotations


def test_dangerous_call_is_rejected(api, project):
    script = project / "scripts" / "experiment.py"
    bad = project / "scripts" / "bad_exec.py"
    bad.write_text(script.read_text(encoding="utf-8") + "\nexec('1 + 1')\n", encoding="utf-8")
    out = api.validate_script(str(project), "scripts/bad_exec.py")
    assert out["success"]
    assert out["result"]["overall"] == "FAIL"
    checks = {c["check"]: c for c in out["result"]["checks"]}
    assert checks["security.dangerous_calls"]["status"] == "fail"


def test_undefined_name_is_rejected(api, project):
    script = project / "scripts" / "experiment.py"
    bad = project / "scripts" / "bad_name.py"
    bad.write_text(script.read_text(encoding="utf-8") + "\nVALUE = missing_name\n", encoding="utf-8")
    out = api.validate_script(str(project), "scripts/bad_name.py")
    assert out["success"]
    assert out["result"]["overall"] == "FAIL"
    checks = {c["check"]: c for c in out["result"]["checks"]}
    assert checks["static.undefined_names"]["status"] == "fail"


def test_missing_script_is_reported(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "nogen"
    assert api.create_project("nogen", str(path), "auditory_oddball")["success"]
    out = api.validate_script(str(path))
    assert out["success"]
    assert out["result"]["overall"] == "FAIL"
