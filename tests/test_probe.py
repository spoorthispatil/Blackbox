"""Module 6/7 tests: probe comparison and refinement bookkeeping."""

from __future__ import annotations

from backend import code_reconstructor, probe_engine, refine_engine


def test_harness_contains_arguments():
    harness = probe_engine.build_harness("int f(int a, int b){return a+b;}", "f", 2)
    assert "strtoll(argv[1]" in harness
    assert "strtoll(argv[2]" in harness
    assert 'printf("%lld\\n"' in harness


def test_probe_matches_reference(billing_session):
    item = code_reconstructor.reconstruct_session(billing_session, ["calc"])[0]
    result = probe_engine.probe(billing_session, "calc", item["code"], item["recovered_name"], 2)
    assert result["total"] >= 20
    assert result["failed"] == 0
    assert result["match_percent"] == 100.0
    assert all(row["status"] == "PASS" for row in result["rows"])


def test_probe_detects_deliberate_mismatch(billing_session):
    broken = "int broken_total(int unit_price, int quantity) {\n    return unit_price * quantity;\n}"
    result = probe_engine.probe(billing_session, "calc", broken, "broken_total", 2)
    assert result["failed"] > 0
    assert result["match_percent"] < 100.0
    assert result["failures"]


def test_uncompilable_code_is_reported(billing_session):
    try:
        probe_engine.probe(billing_session, "calc", "int nope( {", "nope", 2)
    except probe_engine.ProbeError as exc:
        assert "compile" in str(exc).lower()
    else:  # pragma: no cover - the compiler must reject this
        raise AssertionError("expected a compile failure")


def test_refinement_preserves_original_version(billing_session):
    item = code_reconstructor.reconstruct_session(billing_session, ["calc"])[0]
    result = refine_engine.refine(billing_session, "calc", max_iterations=0)
    assert result["history"][0]["code"] == item["code"]
    assert result["baseline"]["passed"] == result["final"]["passed"]
    assert "no LLM" in result["note"].lower() or "already match" in result["note"].lower()
