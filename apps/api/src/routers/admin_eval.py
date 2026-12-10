"""Admin API routes."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    status,
)
from pydantic import BaseModel, Field

from src.adapters.api.security import verify_admin_key
from src.container import (
    audit_logger,
    config_service,
    eval_dataset_repo,
    eval_run_repo,
    eval_service,
    online_eval_repo,
)
from src.domain.abstractions.experiment import ExperimentConfig
from src.schemas.evaluation import (
    AddEvalQuestionRequest,
    BulkImportQuestionsRequest,
    CreateEvalDatasetRequest,
    NliClassificationDTO,
    NliEvaluateRequest,
    NliEvaluateResponse,
    RegressionGateRequest,
    RegressionGateResponse,
    SelfTuningReportDTO,
    SlmClaimAnalysisDTO,
    SlmJudgeRequest,
    SlmJudgeResponse,
    SynthesizeDatasetRequest,
    SynthesizeDatasetResponse,
    TriggerSelfTuneRequest,
)
from src.schemas.experiment import (
    CreateExperimentRequest,
    ExperimentMetricsResponse,
    UpdateExperimentRequest,
    UpdateExperimentStatusRequest,
    VariantMetricItem,
)

router = APIRouter()

@router.get(
    "/tenants/{tenantId}/eval-datasets",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def list_eval_datasets(tenantId: str) -> Any:
    datasets = await eval_dataset_repo.list_datasets(tenantId)
    return [d.model_dump() for d in datasets]


@router.post(
    "/tenants/{tenantId}/eval-datasets",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def create_eval_dataset(tenantId: str, body: CreateEvalDatasetRequest) -> Any:
    from src.domain.abstractions.evaluation import EvalDataset

    dataset = await eval_dataset_repo.create_dataset(
        EvalDataset(
            tenant_id=tenantId,
            name=body.name,
            description=body.description,
        )
    )
    return dataset.model_dump()


@router.delete(
    "/tenants/{tenantId}/eval-datasets/{datasetId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def delete_eval_dataset(tenantId: str, datasetId: str) -> Any:
    deleted = await eval_dataset_repo.delete_dataset(tenantId, datasetId)
    if not deleted:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return {"status": "deleted"}


@router.get(
    "/tenants/{tenantId}/eval-datasets/{datasetId}/questions",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def list_eval_questions(tenantId: str, datasetId: str) -> Any:
    questions = await eval_dataset_repo.list_questions(datasetId)
    return [q.model_dump() for q in questions]


@router.post(
    "/tenants/{tenantId}/eval-datasets/{datasetId}/questions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def add_eval_question(
    tenantId: str, datasetId: str, body: AddEvalQuestionRequest
) -> Any:
    from src.domain.abstractions.evaluation import EvalQuestion

    question = await eval_dataset_repo.add_question(
        EvalQuestion(
            dataset_id=datasetId,
            question=body.question,
            ground_truth_answer=body.ground_truth_answer,
            relevant_chunk_ids=body.relevant_chunk_ids,
        )
    )
    return question.model_dump()


@router.post(
    "/tenants/{tenantId}/eval-datasets/{datasetId}/import",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def bulk_import_questions(
    tenantId: str, datasetId: str, body: BulkImportQuestionsRequest
) -> Any:
    from src.domain.abstractions.evaluation import EvalQuestion

    imported = []
    for q in body.questions:
        question = await eval_dataset_repo.add_question(
            EvalQuestion(
                dataset_id=datasetId,
                question=q.question,
                ground_truth_answer=q.ground_truth_answer,
                relevant_chunk_ids=q.relevant_chunk_ids,
            )
        )
        imported.append(question)
    return {"imported": len(imported)}


@router.post(
    "/tenants/{tenantId}/eval-datasets/{datasetId}/run",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_admin_key)],
)
async def trigger_eval_run(
    tenantId: str, datasetId: str, background_tasks: BackgroundTasks
) -> Any:
    background_tasks.add_task(
        eval_service.run_evaluation, tenantId, datasetId, "manual"
    )
    return {"status": "accepted"}


@router.get(
    "/tenants/{tenantId}/eval-runs",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def list_eval_runs(tenantId: str) -> Any:
    runs = await eval_run_repo.list_runs(tenantId)
    return [r.model_dump() for r in runs]


@router.get(
    "/tenants/{tenantId}/eval-runs/{runId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_eval_run(tenantId: str, runId: str) -> Any:
    run = await eval_run_repo.get_run(tenantId, runId)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    return run.model_dump()


@router.get(
    "/tenants/{tenantId}/eval-runs/{runId}/results",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_eval_run_results(tenantId: str, runId: str) -> Any:
    results = await eval_run_repo.list_results(runId)
    return [r.model_dump() for r in results]


@router.get(
    "/tenants/{tenantId}/evaluation/online/summary",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_online_evaluation_summary(tenantId: str) -> Any:
    return await online_eval_repo.get_online_summary(tenantId)


@router.get(
    "/tenants/{tenantId}/evaluation/online/logs",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def list_online_evaluation_logs(
    tenantId: str,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Any:
    logs, total = await online_eval_repo.list_online_logs(
        tenantId, limit=limit, offset=offset
    )
    return {"items": logs, "total": total, "limit": limit, "offset": offset}


@router.get(
    "/tenants/{tenantId}/evaluation/online/logs/{evalId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_online_evaluation_log(tenantId: str, evalId: str) -> Any:
    log = await online_eval_repo.get_online_log(tenantId, evalId)
    if not log:
        raise HTTPException(status_code=404, detail="Evaluation record not found.")
    return log


class AdminGroundingDiffRequest(BaseModel):
    answer: str
    contexts: list[str] = Field(default_factory=list)


@router.post(
    "/tenants/{tenantId}/evaluation/grounding-diff",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def compute_admin_grounding_diff(
    tenantId: str,
    payload: AdminGroundingDiffRequest,
) -> Any:
    from sqlalchemy import text

    from src.adapters.database.connection import tenant_session
    from src.domain.evaluation.nli_evaluator import NliEvaluator

    contexts = list(payload.contexts) if payload.contexts else []
    if not contexts:
        try:
            async with tenant_session(tenant_id=tenantId) as session:
                res = await session.execute(
                    text(
                        "SELECT content FROM document_chunks WHERE tenant_id = CAST(:tenant_id AS uuid) ORDER BY created_at DESC LIMIT 15"
                    ),
                    {"tenant_id": tenantId},
                )
                contexts = [row[0] for row in res.fetchall() if row[0]]
        except Exception:
            contexts = []

    nli = NliEvaluator()
    claims = nli.extract_claims(payload.answer)
    res = nli.evaluate_claims(claims, contexts)
    return {
        "tenant_id": tenantId,
        "total_claims": res.total_claims,
        "entailed_claims": res.entailed_claims,
        "contradicted_claims": res.contradicted_claims,
        "neutral_claims": res.neutral_claims,
        "evaluation_mode": res.evaluation_mode,
        "metric_kind": res.metric_kind,
        "faithfulness_score": res.faithfulness_score,
        "hallucination_index": res.hallucination_index,
        "claims": [
            {
                "claim": c.claim,
                "premise": c.premise,
                "status": c.status,
                "entailment_prob": c.entailment_prob,
                "contradiction_prob": c.contradiction_prob,
                "neutral_prob": c.neutral_prob,
            }
            for c in res.classifications
        ],
    }


@router.get(
    "/tenants/{tenantId}/experiments",
    status_code=status.HTTP_200_OK,
    response_model=list[ExperimentConfig],
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_experiments(tenantId: str) -> list[ExperimentConfig]:
    config = await config_service.get_tenant_config(tenantId)
    return config.experiments or []


@router.post(
    "/tenants/{tenantId}/experiments",
    status_code=status.HTTP_201_CREATED,
    response_model=ExperimentConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_create_experiment(
    tenantId: str,
    payload: CreateExperimentRequest,
) -> ExperimentConfig:
    config = await config_service.get_tenant_config(tenantId)
    exp_id = f"exp_{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC).isoformat()

    new_exp = ExperimentConfig(
        id=exp_id,
        name=payload.name,
        description=payload.description,
        status="draft",
        variants=payload.variants,
        created_at=now,
        updated_at=now,
    )

    if not config.experiments:
        config.experiments = []
    config.experiments.append(new_exp)

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId,
        "experiment.created",
        f"Created experiment '{payload.name}' ({exp_id})",
    )
    return new_exp


@router.get(
    "/tenants/{tenantId}/experiments/{experimentId}",
    status_code=status.HTTP_200_OK,
    response_model=ExperimentConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_experiment(tenantId: str, experimentId: str) -> ExperimentConfig:
    config = await config_service.get_tenant_config(tenantId)
    for exp in config.experiments or []:
        if exp.id == experimentId:
            return exp
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Experiment '{experimentId}' not found.",
    )


@router.put(
    "/tenants/{tenantId}/experiments/{experimentId}",
    status_code=status.HTTP_200_OK,
    response_model=ExperimentConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_update_experiment(
    tenantId: str,
    experimentId: str,
    payload: UpdateExperimentRequest,
) -> ExperimentConfig:
    config = await config_service.get_tenant_config(tenantId)
    target: ExperimentConfig | None = None
    for exp in config.experiments or []:
        if exp.id == experimentId:
            target = exp
            break

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Experiment '{experimentId}' not found.",
        )

    if payload.name is not None:
        target.name = payload.name
    if payload.description is not None:
        target.description = payload.description
    if payload.variants is not None:
        target.variants = payload.variants
    target.updated_at = datetime.now(UTC).isoformat()

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId, "experiment.updated", f"Updated experiment '{experimentId}'"
    )
    return target


@router.post(
    "/tenants/{tenantId}/experiments/{experimentId}/status",
    status_code=status.HTTP_200_OK,
    response_model=ExperimentConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_update_experiment_status(
    tenantId: str,
    experimentId: str,
    payload: UpdateExperimentStatusRequest,
) -> ExperimentConfig:
    config = await config_service.get_tenant_config(tenantId)
    target: ExperimentConfig | None = None
    for exp in config.experiments or []:
        if exp.id == experimentId:
            target = exp
            break

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Experiment '{experimentId}' not found.",
        )

    target.status = payload.status
    target.updated_at = datetime.now(UTC).isoformat()

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId,
        "experiment.status_changed",
        f"Changed experiment '{experimentId}' status to '{payload.status}'",
    )
    return target


@router.delete(
    "/tenants/{tenantId}/experiments/{experimentId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_delete_experiment(tenantId: str, experimentId: str) -> dict[str, str]:
    config = await config_service.get_tenant_config(tenantId)
    original_count = len(config.experiments or [])
    config.experiments = [e for e in (config.experiments or []) if e.id != experimentId]

    if len(config.experiments) == original_count:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Experiment '{experimentId}' not found.",
        )

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId, "experiment.deleted", f"Deleted experiment '{experimentId}'"
    )
    return {"status": "deleted", "experimentId": experimentId}


@router.get(
    "/tenants/{tenantId}/experiments/{experimentId}/metrics",
    status_code=status.HTTP_200_OK,
    response_model=ExperimentMetricsResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_experiment_metrics(
    tenantId: str,
    experimentId: str,
) -> ExperimentMetricsResponse:
    config = await config_service.get_tenant_config(tenantId)
    target: ExperimentConfig | None = None
    for exp in config.experiments or []:
        if exp.id == experimentId:
            target = exp
            break

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Experiment '{experimentId}' not found.",
        )

    # Fetch inference logs for metric calculation
    from sqlalchemy import select

    from src.adapters.database.connection import tenant_session
    from src.adapters.database.models import InferenceLogDb

    variant_metrics: list[VariantMetricItem] = []
    total_exp_requests = 0

    async with tenant_session(tenant_id=tenantId, bypass_rls=True) as session:
        stmt = select(InferenceLogDb).where(
            InferenceLogDb.tenant_id == uuid.UUID(tenantId),
            InferenceLogDb.notes.like(f"%experiment={experimentId}%"),
        )
        logs = (await session.execute(stmt)).scalars().all()
        total_exp_requests = len(logs)

        for v in target.variants:
            v_logs = [
                log for log in logs if log.notes and f"variant={v.id}" in log.notes
            ]
            v_count = len(v_logs)
            v_tokens = sum(
                (log.prompt_tokens or 0) + (log.completion_tokens or 0)
                for log in v_logs
            )
            latencies = [
                float(log.latency_ms) for log in v_logs if log.latency_ms is not None
            ]

            avg_latency = (sum(latencies) / v_count) if v_count and latencies else 0.0
            if latencies:
                sorted_lat = sorted(latencies)
                p95_idx = int(len(sorted_lat) * 0.95)
                p95_latency = sorted_lat[min(p95_idx, len(sorted_lat) - 1)]
            else:
                p95_latency = 0.0

            variant_metrics.append(
                VariantMetricItem(
                    variantId=v.id,
                    variantName=v.name or v.id,
                    trafficPct=v.traffic_pct,
                    totalRequests=v_count,
                    totalTokens=v_tokens,
                    avgLatencyMs=round(avg_latency, 2),
                    p95LatencyMs=round(p95_latency, 2),
                    avgFeedbackRating=0.0,
                    errorRate=0.0,
                )
            )

    return ExperimentMetricsResponse(
        experimentId=target.id,
        experimentName=target.name or target.id,
        status=target.status,
        totalExperimentRequests=total_exp_requests,
        variants=variant_metrics,
    )


@router.post(
    "/tenants/{tenantId}/eval/self-tune",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=SelfTuningReportDTO,
)
async def trigger_self_tune(
    tenantId: str, payload: TriggerSelfTuneRequest
) -> SelfTuningReportDTO:
    """Analyze evaluation telemetry and dynamically compute/apply self-tuning parameter adjustments."""
    from src.container import container
    from src.domain.evaluation.online_evaluator import QualityMetrics
    from src.domain.evaluation.self_tuner import SelfTuningEngine

    tuner = SelfTuningEngine()
    config_service = container.configuration_service
    tenant_cfg = await config_service.get_tenant_config(tenantId)

    # Query live evaluation telemetry from online_eval_repo with resilient fallback
    metric_sample = QualityMetrics(
        context_precision=0.75,
        answer_relevance=0.85,
        faithfulness=0.80,
    )
    try:
        online_summary = await online_eval_repo.get_online_summary(tenantId)
        if online_summary and online_summary.get("total_evaluations", 0) > 0:
            metric_sample = QualityMetrics(
                context_precision=float(online_summary["avg_context_precision"]),
                answer_relevance=float(online_summary["avg_faithfulness"]),
                faithfulness=float(online_summary["avg_faithfulness"]),
            )
    except Exception:
        pass

    if payload.apply_changes:
        report = await tuner.tune_and_apply(tenantId, [metric_sample], config_service)
    else:
        current_settings = {
            "top_k": tenant_cfg.retrieval_settings.top_k,
            "reranking_threshold": tenant_cfg.retrieval_settings.reranking_threshold,
            "rrf_k": getattr(tenant_cfg.retrieval_settings, "rrf_k", 60),
            "enable_hybrid": tenant_cfg.feature_flags.enable_hybrid_search,
            "enable_reranking": tenant_cfg.feature_flags.enable_reranking,
            "enable_graph_search": tenant_cfg.feature_flags.enable_graph_rag,
        }
        report = tuner.calculate_tuning(tenantId, [metric_sample], current_settings)

    return SelfTuningReportDTO(
        tenant_id=report.tenant_id,
        status=report.status,
        current_settings=report.current_settings,
        recommended_settings=report.recommended_settings,
        adjustments=report.adjustments,
        average_faithfulness=report.average_faithfulness,
        average_precision=report.average_precision,
        hallucination_index=report.hallucination_index,
        confidence_score=report.confidence_score,
    )


@router.post(
    "/eval/nli",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=NliEvaluateResponse,
)
async def evaluate_nli_claims(payload: NliEvaluateRequest) -> NliEvaluateResponse:
    """Evaluate semantic Natural Language Inference (NLI) claim entailment against premises."""
    from src.domain.evaluation.nli_evaluator import NliEvaluator

    evaluator = NliEvaluator()
    res = evaluator.evaluate_claims(payload.claims, payload.contexts)

    return NliEvaluateResponse(
        total_claims=res.total_claims,
        entailed_claims=res.entailed_claims,
        contradicted_claims=res.contradicted_claims,
        neutral_claims=res.neutral_claims,
        faithfulness_score=res.faithfulness_score,
        hallucination_index=res.hallucination_index,
        classifications=[
            NliClassificationDTO(
                claim=c.claim,
                premise=c.premise,
                entailment_prob=c.entailment_prob,
                contradiction_prob=c.contradiction_prob,
                neutral_prob=c.neutral_prob,
                status=c.status,
            )
            for c in res.classifications
        ],
    )


@router.post(
    "/eval/slm-judge",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=SlmJudgeResponse,
)
async def evaluate_slm_judge(payload: SlmJudgeRequest) -> SlmJudgeResponse:
    """Run structured SLM-as-a-judge reasoning to verify answer grounding."""
    from src.domain.evaluation.slm_judge import SlmJudgeEngine

    judge = SlmJudgeEngine()
    result = await judge.judge_response(
        query=payload.query,
        answer=payload.answer,
        contexts=payload.contexts,
    )

    return SlmJudgeResponse(
        verdict=result.verdict,
        faithfulness_score=result.faithfulness_score,
        claim_analyses=[
            SlmClaimAnalysisDTO(
                claim=a.claim,
                status=a.status,
                evidence_span=a.evidence_span,
                confidence=a.confidence,
                rationale=a.rationale,
            )
            for a in result.claim_analyses
        ],
        reasoning=result.reasoning,
        latency_ms=result.latency_ms,
    )


@router.post(
    "/tenants/{tenantId}/datasets/synthesize",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
    response_model=SynthesizeDatasetResponse,
)
async def synthesize_golden_dataset(
    tenantId: str,
    payload: SynthesizeDatasetRequest,
) -> SynthesizeDatasetResponse:
    """Synthesize high-coverage golden benchmark Q&A pairs from document chunks."""
    from datetime import UTC, datetime

    from src.domain.evaluation.synthetic_generator import SyntheticDatasetGenerator

    generator = SyntheticDatasetGenerator()
    candidates = await generator.synthesize_from_chunks(
        chunks=payload.chunks, count_per_chunk=payload.count_per_chunk
    )
    dataset, questions = generator.format_dataset(tenantId, payload.name, candidates)

    try:
        await eval_dataset_repo.create_dataset(dataset)
        for q in questions:
            await eval_dataset_repo.add_question(q)
    except Exception:
        pass

    return SynthesizeDatasetResponse(
        dataset_id=dataset.dataset_id,
        tenant_id=dataset.tenant_id,
        name=dataset.name,
        question_count=len(questions),
        questions=[
            {
                "question_id": q.question_id,
                "question": q.question,
                "ground_truth_answer": q.ground_truth_answer,
                "relevant_chunk_ids": q.relevant_chunk_ids,
            }
            for q in questions
        ],
        created_at=dataset.created_at or datetime.now(UTC).isoformat(),
    )


@router.post(
    "/tenants/{tenantId}/eval/regression-gate",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=RegressionGateResponse,
)
async def run_regression_gate(
    tenantId: str,
    payload: RegressionGateRequest,
) -> RegressionGateResponse:
    """Evaluate cognitive accuracy scores against CI/CD regression gate thresholds."""
    from src.domain.abstractions.evaluation import (
        AggregateScores,
        DeepEvalScores,
        RagasScores,
        RegressionGateThresholds,
    )
    from src.domain.evaluation.regression_gate import RegressionGateEngine

    engine = RegressionGateEngine()
    agg_scores = AggregateScores(
        ragas=RagasScores(
            faithfulness=payload.faithfulness,
            context_precision=payload.context_precision,
            answer_relevancy=payload.answer_relevancy,
        ),
        deepeval=DeepEvalScores(
            hallucination=payload.hallucination,
        ),
    )

    thresh = RegressionGateThresholds(
        min_faithfulness=payload.thresholds.get("min_faithfulness", 0.90),
        min_context_precision=payload.thresholds.get("min_context_precision", 0.85),
        min_answer_relevancy=payload.thresholds.get("min_answer_relevancy", 0.85),
        max_hallucination=payload.thresholds.get("max_hallucination", 0.10),
    )

    report = engine.evaluate_gate(agg_scores, thresholds=thresh)

    return RegressionGateResponse(
        passed=report.passed,
        scores=report.scores,
        thresholds=report.thresholds,
        violations=report.violations,
        summary_markdown=report.summary_markdown,
        timestamp=report.timestamp,
    )


