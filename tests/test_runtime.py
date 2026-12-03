from __future__ import annotations


def test_prepare_and_authorization_gate(api, project):
    out = api.prepare_run(str(project), "001", "001", "001", smoke=True, no_audio=True)
    assert out["success"], out
    assert out["result"]["ready"] is True
    assert (project / "runs" / "sub-001_ses-001_run-001" / "run_spec.json").is_file()

    unauth = api.start_run(str(project), "001", "001", "001", authorized=False,
                           smoke=True, no_audio=True)
    assert not unauth["success"]
    assert unauth["errors"][0]["code"] == "AUTHORIZATION_REQUIRED"

    status = api.status(str(project), "sub-001_ses-001_run-001")
    assert status["success"]
    assert status["result"]["running"] is False


def test_start_without_prepare_is_refused(api, project):
    out = api.start_run(str(project), "002", "001", "001", authorized=True,
                        smoke=True, no_audio=True)
    assert not out["success"]
    assert out["errors"][0]["code"] == "RUN_NOT_PREPARED"
