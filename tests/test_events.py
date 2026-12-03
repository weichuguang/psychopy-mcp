from __future__ import annotations


def test_event_mapping_exists_and_validates(api, project):
    out = api.validate_mapping(str(project))
    assert out["success"]
    assert out["result"]["overall"] == "PASS"
    assert out["result"]["device_interface"] == "file"


def test_duplicate_event_codes_are_rejected(api, project):
    out = api.create_mapping(
        str(project),
        events={"A": 1, "B": 1, "C": 2, "BLOCK_START": 10, "BLOCK_END": 20},
        overwrite=True,
    )
    assert not out["success"]


def test_send_event_dry_run(api, project):
    out = api.send_event(str(project), "DEV_ONSET", dry_run=True)
    assert out["success"]
    assert out["result"]["dry_run"] is True
    assert (project / "docs" / "event_test_log.tsv").is_file()
    hardware = api.send_event(str(project), "DEV_ONSET", dry_run=False)
    assert not hardware["success"]
    assert hardware["errors"][0]["code"] == "CONFIRMATION_REQUIRED"


def test_event_log_without_run_is_reported(api, project):
    out = api.validate_event_log(str(project))
    assert not out["success"]
    assert out["errors"][0]["code"] == "RUN_NOT_FOUND"
