from __future__ import annotations


def test_catalog_and_claims(api):
    cat = api.method_catalog()
    assert cat["success"]
    assert cat["result"]["profiles"]
    assert cat["result"]["claims"] >= 20
    claims = api.protocol_claims()
    assert claims["success"]
    assert claims["result"]["count"] == cat["result"]["claims"]
    topics = api.protocol_claims("TIMING")
    assert topics["success"]
    assert all(c["topic"] == "TIMING" for c in topics["result"]["claims"])


def test_gate_blocks_and_override_requires_reason(api, project):
    blocked = api.method_preflight(str(project), "qc")
    assert not blocked["success"]
    assert blocked["errors"][0]["code"] == "GATE_BLOCKED"
    assert blocked["gate"]["blocked"] is True

    short = api.method_preflight(str(project), "qc", override_gate=True, override_reason="too short")
    assert not short["success"]
    assert short["errors"][0]["code"] == "GATE_OVERRIDE_REASON_REQUIRED"

    ok = api.method_preflight(
        str(project), "qc", override_gate=True,
        override_reason="The user explicitly accepts that no run data exist yet for this dry-run check.",
    )
    assert ok["success"]
    assert ok["result"]["gate"]["override_accepted"] is True


def test_preflight_test_is_static(api, project):
    out = api.preflight_test(str(project))
    assert out["success"]
    assert out["result"]["overall"] in ("PASS", "WARNING")
    checks = {c["check"]: c for c in out["result"]["checks"]}
    assert checks["display.probe"]["status"] == "not_verified"
    assert checks["audio.probe"]["status"] == "not_verified"
