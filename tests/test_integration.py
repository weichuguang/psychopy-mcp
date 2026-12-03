from __future__ import annotations

import pytest


@pytest.mark.smoke
def test_smoke_test_runs_end_to_end(api, project):
    out = api.smoke_test(str(project))
    assert out["success"], out
    result = out["result"]
    assert result["status"] == "finished"
    assert result["data_inspection"] in ("PASS", "WARNING")
    assert result["event_validation"] == "PASS"
    assert result["qc"] in ("PASS", "WARNING")
    assert result["comparison"] == "PASS"
    assert result["hardware_verified"] is False
