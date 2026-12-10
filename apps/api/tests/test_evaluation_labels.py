"""DP-019: evaluation scores are labeled as deterministic lexical heuristics."""

import pytest

from src.domain.evaluation.nli_evaluator import NliEvaluator
from src.domain.evaluation.online_evaluator import OnlineHallucinationEvaluator
from src.schemas.evaluation import NliEvaluateResponse


def test_nli_result_carries_evaluation_mode_and_metric_kind():
    result = NliEvaluator().evaluate_claims(
        ["The sky is blue."], ["The sky is blue."]
    )

    assert result.evaluation_mode == "deterministic_heuristic"
    assert result.metric_kind == "lexical_support"


@pytest.mark.asyncio
async def test_online_inference_payload_labels_heuristic_scores():
    evaluator = OnlineHallucinationEvaluator()

    payload = await evaluator.evaluate_inference(
        tenant_id="tenant-a",
        query="What color is the sky?",
        answer="The sky is blue.",
        contexts=["The sky is blue during the day."],
    )

    assert payload["evaluation_mode"] == "deterministic_heuristic"
    assert payload["metric_kind"] == "lexical_support"
    assert "faithfulness" in payload
    assert "hallucination_index" in payload


def test_nli_response_defaults_are_labeled():
    response = NliEvaluateResponse(
        total_claims=1,
        entailed_claims=1,
        contradicted_claims=0,
        neutral_claims=0,
        faithfulness_score=1.0,
        hallucination_index=0.0,
        classifications=[],
    )

    dumped = response.model_dump()
    assert dumped["evaluation_mode"] == "deterministic_heuristic"
    assert dumped["metric_kind"] == "lexical_support"
