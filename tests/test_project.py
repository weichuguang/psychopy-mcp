from __future__ import annotations


def test_create_get_and_list_project(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "p1"
    out = api.create_project("p1", str(path), "auditory_oddball", "one")
    assert out["success"]
    assert (path / "project.json").is_file()
    assert (path / "scripts").is_dir()
    got = api.get_project(str(path))
    assert got["success"]
    assert got["result"]["metadata"]["experiment_type"] == "auditory_oddball"
    listed = api.list_projects(str(root / "projects"))
    assert listed["success"]
    assert any(p["project_name"] == "p1" for p in listed["result"]["projects"])


def test_duplicate_project_is_refused(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "p2"
    assert api.create_project("p2", str(path), "auditory_oddball")["success"]
    again = api.create_project("p2", str(path), "auditory_oddball")
    assert not again["success"]
    assert again["errors"][0]["code"] == "PROJECT_EXISTS"


def test_path_traversal_is_refused(api, workspace):
    _settings, root = workspace
    outside = root.parent / "outside"
    out = api.create_project("escape", str(outside), "auditory_oddball")
    assert not out["success"]
    assert out["errors"][0]["code"] == "PATH_NOT_ALLOWED"


def test_invalid_paradigm_is_refused(api, workspace):
    _settings, root = workspace
    out = api.create_project("bad", str(root / "bad"), "not_a_paradigm")
    assert not out["success"]
    assert out["errors"][0]["code"] == "BAD_PARADIGM"
