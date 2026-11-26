"""Celery task for asynchronous NLI inference evaluation."""

from celery import Task

from workers.src.celery_app import celery_app


@celery_app.task(
    bind=True,
    base=Task,
    max_retries=2,
    default_retry_delay=15,
    acks_late=True,
)
def evaluate_inference_nli(
    self,
    tenant_id: str,
    query: str,
    answer: str,
    contexts: list[str],
) -> dict:
    """Asynchronously evaluate inference response using Tier 1/2 NLI and SLM judge."""
    from src.domain.evaluation.nli_evaluator import NliEvaluator

    evaluator = NliEvaluator()
    claims = evaluator.extract_claims(answer)
    res = evaluator.evaluate_claims(claims, contexts)

    return {
        "tenant_id": tenant_id,
        "total_claims": res.total_claims,
        "entailed_claims": res.entailed_claims,
        "contradicted_claims": res.contradicted_claims,
        "faithfulness_score": res.faithfulness_score,
        "hallucination_index": res.hallucination_index,
    }
