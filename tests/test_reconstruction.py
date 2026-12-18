"""Module 4/5 tests: reconstruction quality on the known billing example."""

from __future__ import annotations

from backend import code_reconstructor, heuristic_engine, summarizer, test_generator

BILLING_FN = {
    "name": "calc",
    "signature": "int calc(int param_1,int param_2)",
    "decompiled": (
        "int calc(int param_1,int param_2)\n\n{\n  int iVar1;\n  \n"
        "  iVar1 = param_1 * param_2;\n  if (1000 < iVar1) {\n"
        "    iVar1 = iVar1 - (iVar1 * 10) / 100;\n  }\n  return iVar1;\n}\n"
    ),
}


def test_signature_parsing():
    ret, name, params = heuristic_engine.parse_signature(BILLING_FN["signature"])
    assert ret == "int"
    assert name == "calc"
    assert [p[1] for p in params] == ["param_1", "param_2"]


def test_meaningful_names_and_discount_logic():
    result = heuristic_engine.reconstruct(BILLING_FN)
    assert result["recovered_name"] == "calculate_order_total"
    assert "unit_price" in result["code"] and "quantity" in result["code"]
    assert "1000" in result["code"]
    assert "(total * 10) / 100" in result["code"].replace("total", "total")
    assert result["engine"] == "heuristic"
    assert result["summary"].lower().startswith("this function multiplies")


def test_generated_code_compiles():
    from backend import probe_engine

    result = heuristic_engine.reconstruct(BILLING_FN)
    ok, message = probe_engine.compile_only(result["code"], result["recovered_name"], 2)
    assert ok, message


def test_required_test_cases_are_generated():
    cases = test_generator.generate_cases(BILLING_FN, use_llm=False)
    inputs = {tuple(c["inputs"]) for c in cases}
    for required in [(200, 6), (10, 100), (11, 91), (0, 0), (1, 1), (50, 21), (-5, 300), (1000, 1)]:
        assert required in inputs
    assert len(cases) >= 20


def test_reconstruction_is_written_to_session(billing_session):
    items = code_reconstructor.reconstruct_session(billing_session, ["calc"])
    assert any(item["recovered_name"] == "calculate_order_total" for item in items)
    assert code_reconstructor.find_recovered(billing_session, "calc") is not None
    summaries = summarizer.summarize_session(billing_session)
    assert summaries[0]["summary"]
