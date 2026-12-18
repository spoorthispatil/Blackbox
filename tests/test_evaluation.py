"""Module 9/10 tests: QA retrieval, BLEU/cosine and evaluation output."""

from __future__ import annotations

from backend import code_reconstructor, evaluation, question_answering


def test_bleu_identical_is_one():
    code = "int f(int a){return a*2;}"
    assert evaluation.bleu(code, code) == 1.0


def test_bleu_unrelated_is_low():
    assert evaluation.bleu("int f(int a){return a*2;}", "while (x) { y = z; }") < 0.2


def test_cosine_behaviour():
    assert evaluation.cosine_text("discount on the order total", "discount on the order total") == 1.0
    assert evaluation.cosine_text("discount", "unrelated sentence") < 0.2


def test_readability_counts_comments():
    metrics = evaluation.readability("int f(void) {\n  /* note */\n  return 1;\n}")
    assert metrics["comments"] == 1
    assert metrics["unknown_symbols"] == 0


def test_ground_truth_lookup():
    truth = evaluation.ground_truth_for("billing")
    assert truth and truth["function"] == "calc"


def test_qa_is_grounded_in_recovered_code(billing_session):
    code_reconstructor.reconstruct_session(billing_session, ["calc"])
    result = question_answering.ask(billing_session, "Which function applies the discount?", record=False)
    assert result["sources"]
    assert "discount" in result["answer"].lower()


def test_qa_refuses_unknown_information(billing_session):
    code_reconstructor.reconstruct_session(billing_session, ["calc"])
    result = question_answering.ask(billing_session, "Does this program send emails?", record=False)
    assert result["grounded"] is False
    assert "does not contain" in result["answer"].lower()


def test_evaluation_report(billing_session):
    code_reconstructor.reconstruct_session(billing_session, ["calc"])
    items = code_reconstructor.get_recovered(billing_session)
    item = items[0]
    from backend import probe_engine

    probe_engine.probe(billing_session, "calc", item["code"], item["recovered_name"], 2)
    result = evaluation.evaluate_session(billing_session)
    assert result["functional"]["match_percent"] == 100.0
    assert result["naming"]["available"]
    assert 0.0 <= result["code_quality"]["bleu"] <= 1.0
    assert 0.0 <= result["summaries"]["items"][0]["cosine_similarity"] <= 1.0
    report = evaluation.render_report(result)
    assert "Functional equivalence" in report
