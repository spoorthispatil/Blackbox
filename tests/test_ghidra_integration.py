"""Module 3 regression tests: Ghidra wiring and real-decompiler quirks.

These run without Ghidra installed; they pin the behaviour that a real Ghidra
12.2 run exposed: the exported prototype can be `undefined f()` while the
decompiled body header carries the real parameters, and the analyzer must pass
the stored binary path (not a placeholder) to the headless tool.
"""

from __future__ import annotations

from pathlib import Path

from backend import function_extractor, ghidra_analyzer, heuristic_engine

REAL_STYLE_FN = {
    "name": "calc",
    "signature": "undefined calc()",
    "decompiled": (
        "\nint calc(int param_1,int param_2)\n\n{\n"
        "  param_1 = param_1 * param_2;\n  if (1000 < param_1) {\n"
        "    param_1 = param_1 - param_1 / 10;\n  }\n  return param_1;\n}\n\n"
    ),
}


def test_effective_signature_falls_back_to_body_header():
    ret, name, params = heuristic_engine.effective_signature(
        REAL_STYLE_FN["signature"], REAL_STYLE_FN["decompiled"]
    )
    assert ret == "int"
    assert name == "calc"
    assert [p[1] for p in params] == ["param_1", "param_2"]


def test_arity_uses_body_header():
    assert function_extractor.arity(REAL_STYLE_FN) == 2


def test_reconstructs_in_place_accumulator_without_compiling_the_wrong_signature():
    result = heuristic_engine.reconstruct(REAL_STYLE_FN)
    assert result["recovered_name"] == "calculate_order_total"
    code = result["code"]
    assert "int calculate_order_total(int unit_price, int quantity)" in code
    assert "int total = unit_price * quantity;" in code
    assert "total = total - total / 10;" in code
    assert "param_" not in code


def test_export_script_is_available():
    script = ghidra_analyzer._export_script()
    assert script.exists()
    assert script.suffix in {".java", ".py"}


def test_analyze_passes_the_stored_binary_path(billing_session, monkeypatch):
    captured: dict[str, str] = {}

    def fake_ghidra(session_id: str, binary: Path) -> dict:
        captured["binary"] = str(binary)
        return {
            "program": "billing",
            "functions": [{"name": "calc", "signature": "int calc(int a,int b)",
                           "decompiled": "int calc(int a,int b)\n{\n  return a * b;\n}"}],
        }

    monkeypatch.setattr(ghidra_analyzer, "analyze_with_ghidra", fake_ghidra)
    data = ghidra_analyzer.analyze(billing_session)
    assert data["engine_used"] == "ghidra"
    assert captured["binary"].endswith("billing")
    assert Path(captured["binary"]).exists()
