import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

try:
    from src.adapters.broker.celery_publisher import celery_app
except Exception:
    celery_app = None

try:
    from src.adapters.broker.rabbitmq_event_publisher import (
        RabbitMQEventPublisher,
    )

    _event_publisher_available = True
except Exception:
    _event_publisher_available = False

from src.adapters.backup.cloud_backup_adapter import CloudBackupAdapter
from src.adapters.backup.cloud_restore_adapter import CloudRestoreAdapter
from src.adapters.broker.noop_event_publisher import NoOpEventPublisher
from src.adapters.cache.config_cache import RedisTenantConfigCache
from src.adapters.cognitive.anthropic_adapter import AnthropicLLMAdapter
from src.adapters.cognitive.brave_adapter import BraveSearchAdapter
from src.adapters.cognitive.context_compressor_adapter import (
    HeuristicContextCompressor,
)
from src.adapters.cognitive.corrective_retrieval_adapter import (
    LLMCorrectiveRetrievalAdapter,
)
from src.adapters.cognitive.gateway_router import GatewayRouterAdapter
from src.adapters.cognitive.hf_embedding_adapter import HFEmbeddingAdapter
from src.adapters.cognitive.jev_client import JevClient
from src.adapters.cognitive.jev_decision_adapters import (
    JevCorrectiveRetrievalAdapter,
    JevQueryIntentAdapter,
)
from src.adapters.cognitive.langgraph_orchestrator import LangGraphOrchestrator
from src.adapters.cognitive.local_reranker_adapter import (
    LocalRerankerAdapter,
    vectorized_maxsim,
)
from src.adapters.cognitive.modal_client import ServerlessGpuClientAdapter
from src.adapters.cognitive.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.adapters.cognitive.openai_adapter import OpenAILLMAdapter
from src.adapters.cognitive.query_intent_adapter import LLMQueryIntentAdapter
from src.adapters.cognitive.query_rewriter_adapter import LLMQueryRewriterAdapter
from src.adapters.cognitive.reranker_adapter import CohereRerankerAdapter
from src.adapters.cognitive.self_query_adapter import LLMSelfQueryAdapter
from src.adapters.cognitive.tavily_adapter import TavilySearchAdapter
from src.adapters.cognitive.tei_reranker_adapter import TeiRerankerAdapter
from src.adapters.cognitive.topic_clustering_adapter import TopicClusteringAdapter
from src.adapters.database.admin_repository import SqlAdminRepository
from src.adapters.database.agent_checkpoint_repository import (
    SqlAgentCheckpointRepository,
)
from src.adapters.database.audit_repository import SqlAuditLogRepository
from src.adapters.database.budget_repository import SqlBudgetRepository
from src.adapters.database.config_repository import SqlConfigRegistry
from src.adapters.database.document_repository import SqlDocumentRepository
from src.adapters.database.evaluation_repository import (
    SqlEvalDatasetRepository,
    SqlEvalRunRepository,
    SqlOnlineEvaluationRepository,
)
from src.adapters.database.feedback_repository import SqlFeedbackRepository
from src.adapters.database.graph_repository import PgGraphRepository
from src.adapters.database.guardrail_repository import SqlGuardrailRepository
from src.adapters.database.identity_repository import SqlIdentityProvider
from src.adapters.database.inference_repository import (
    SqlChatSessionRepository,
    SqlInferenceLogWriter,
    SqlPromptTemplateRegistry,
)
from src.adapters.database.quota_repository import SqlQuotaRepository
from src.adapters.database.semantic_cache import PgSemanticCacheAdapter
from src.adapters.database.tenant_lora_repository import SqlTenantLoraRepository
from src.adapters.database.tenant_repository import SqlTenantRegistry
from src.adapters.database.user_repository import SqlUserRepository
from src.adapters.edge_sync.edge_engine_registry import EdgeEngineRegistry
from src.adapters.edge_sync.edge_mutation_reconciler import EdgeMutationReconciler
from src.adapters.edge_sync.edge_sync_adapter import EdgeSyncAdapter
from src.adapters.edge_sync.sqlite_edge_engine import SqliteEdgeEngine
from src.adapters.graph.neo4j_repository import Neo4jGraphRepository
from src.adapters.guardrails.llm_safety_guard import apply_llm_safety_guard
from src.adapters.guardrails.rule_guardrails_adapter import RuleGuardrailsAdapter
from src.adapters.ingestion import dispatcher as ingestion_dispatcher
from src.adapters.ingestion.sync_ingestion_service import (
    ingest_file_sync,  # noqa: F401 — re-exported for routers
)
from src.adapters.notification.logging_adapter import LoggingNotificationAdapter
from src.adapters.sandbox.python_sandbox_adapter import (
    RestrictedPythonSandboxAdapter,
)
from src.adapters.security.encryption_adapter import Aes256FieldEncryptor
from src.adapters.storage.local_storage import LocalStorage
from src.adapters.storage.s3_storage import S3Storage
from src.adapters.telemetry.setup import get_metrics
from src.adapters.vector.keyword_repository import PgKeywordSearchAdapter
from src.adapters.vector.vector_repository import PgVectorSearchAdapter
from src.config import infra, settings
from src.domain.abstractions.batteries import (
    BatteryStatus,
    PlatformBatteryDTO,
)
from src.domain.agentic.execution_engine import AgenticExecutionEngine
from src.domain.agentic.tool_registry import ToolRegistry
from src.domain.backup.backup_service import BackupService
from src.domain.batteries.battery_service import BatteryService
from src.domain.config.config_service import ConfigurationService
from src.domain.consensus.reflection_loop import MultiAgentConsensusEngine
from src.domain.edge_sync.delta_calculator import EdgeDeltaCalculator
from src.domain.edge_sync.fusion_ranker import EdgeFusionRanker
from src.domain.evaluation.evaluator import EvalRunService
from src.domain.guardrails.guardrail_policy_service import GuardrailPolicyService
from src.domain.inference.citation_validator import CitationValidator
from src.domain.inference.orchestrator import InferenceOrchestrator
from src.domain.inference.prompt_builder import PromptBuilder
from src.domain.integrations.slack_service import SlackService
from src.domain.quota.quota_service import QuotaService
from src.domain.retrieval.corrective_retrieval_service import CorrectiveRetrievalService
from src.domain.retrieval.search_service import HybridSearchService
from src.domain.rlm.engine import RlmExecutionEngine


class Container:
    def __init__(self) -> None:
        self._cache: dict[str, Any] = {}
        self._build()

    def _build(self) -> None:
        # --- Repositories ---
        self._cache["admin_repository"] = SqlAdminRepository()
        self._cache["audit_logger"] = SqlAuditLogRepository()
        self._cache["tenant_registry"] = SqlTenantRegistry()
        self._cache["identity_provider"] = SqlIdentityProvider()
        self._cache["user_repository"] = SqlUserRepository()
        self._cache["document_repository"] = SqlDocumentRepository()
        self._cache["quota_service"] = QuotaService(repository=SqlQuotaRepository())
        config_registry = SqlConfigRegistry()
        self._cache["config_service"] = ConfigurationService(
            registry=config_registry,
            cache=RedisTenantConfigCache(),
            env_secrets=dict(os.environ),
        )

        # --- Storage ---
        if settings.STORAGE_PROVIDER == "s3":
            self._cache["local_storage"] = S3Storage(
                bucket_name=settings.STORAGE_BUCKET,
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_REGION,
                endpoint_url=settings.S3_ENDPOINT_URL,
            )
        else:
            self._cache["local_storage"] = LocalStorage(
                fallback_url=settings.REMOTE_STORAGE_FALLBACK_URL,
                internal_key=settings.INTERNAL_API_KEY,
                hmac_key=settings.STORAGE_HMAC_KEY,
            )

        # --- LLM / Embedding ---
        # Sync cognitive keys from settings to os.environ for LiteLLM / external inference SDKs
        for key_name in (
            "OPENAI_API_KEY",
            "GEMINI_API_KEY",
            "ANTHROPIC_API_KEY",
            "GROQ_API_KEY",
            "MISTRAL_API_KEY",
            "COHERE_API_KEY",
        ):
            val = getattr(settings, key_name, "")
            if val and not os.environ.get(key_name):
                os.environ[key_name] = val

        openai_adapter = OpenAILLMAdapter(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
        )
        anthropic_adapter = AnthropicLLMAdapter(
            api_key=settings.ANTHROPIC_API_KEY
            or os.environ.get("ANTHROPIC_API_KEY", ""),
        )
        serverless_gpu_client = ServerlessGpuClientAdapter(
            endpoint_url=settings.MODAL_ENDPOINT_URL or settings.BENTOML_ENDPOINT_URL,
            api_key=settings.MODAL_API_KEY,
            base_model=settings.SERVERLESS_BASE_MODEL,
            gpu_tier=settings.SERVERLESS_GPU_TIER,
            scaledown_window_sec=settings.SERVERLESS_IDLE_TIMEOUT_SEC,
        )
        tenant_lora_repository = SqlTenantLoraRepository()
        gateway_router = GatewayRouterAdapter(
            openai_adapter=openai_adapter,
            anthropic_adapter=anthropic_adapter,
            serverless_gpu_client=serverless_gpu_client,
            tenant_lora_repo=tenant_lora_repository,
        )
        self._cache["serverless_gpu_client"] = serverless_gpu_client
        self._cache["tenant_lora_repository"] = tenant_lora_repository
        self._cache["gateway_router"] = gateway_router
        self._cache["llm_provider"] = gateway_router

        self._cache["embedder"] = (
            HFEmbeddingAdapter(
                api_key=os.environ.get("HF_API_KEY")
                or os.environ.get("HF_API_TOKEN")
                or "",
                model=os.environ.get("EMBEDDING_MODEL", "BAAI/bge-base-en-v1.5"),
            )
            if os.environ.get("EMBEDDING_PROVIDER") == "hf"
            else OllamaEmbeddingAdapter(
                base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
                model=os.environ.get("EMBEDDING_MODEL", "nomic-embed-text"),
            )
        )

        llm = self._cache["llm_provider"]
        embedder = self._cache["embedder"]

        # --- Graph Repository ---
        pg_graph = PgGraphRepository()
        if (
            infra.neo4j_viable
            or getattr(settings, "GRAPH_ENGINE", "postgres") == "neo4j"
        ):
            self._cache["graph_repository"] = Neo4jGraphRepository(
                uri=getattr(settings, "NEO4J_URI", "bolt://localhost:7687"),
                user=getattr(settings, "NEO4J_USER", "neo4j"),
                password=getattr(settings, "NEO4J_PASSWORD", "password"),
                fallback_repo=pg_graph,
            )
        else:
            self._cache["graph_repository"] = pg_graph

        # --- Search ---
        if settings.COHERE_API_KEY:
            reranker_instance = CohereRerankerAdapter(api_key=settings.COHERE_API_KEY)
        elif getattr(settings, "TEI_RERANK_URL", None):
            reranker_instance = TeiRerankerAdapter(endpoint_url=settings.TEI_RERANK_URL)
        else:
            reranker_instance = LocalRerankerAdapter()

        keyword_search_instance = PgKeywordSearchAdapter()

        def web_search_factory(name: str, key: str) -> Any:
            if name == "brave":
                return BraveSearchAdapter(api_key=key)
            return TavilySearchAdapter(api_key=key)

        # --- System 1 Fast-Path Decision Plane (Battery #33 - TypeSafe Jev) ---
        jev_client = JevClient(
            api_key=settings.JEV_API_KEY,
            base_url=settings.JEV_BASE_URL,
            timeout_sec=settings.JEV_TIMEOUT_MS / 1000.0,
        )
        self._cache["jev_client"] = jev_client

        llm_intent_classifier = LLMQueryIntentAdapter(llm=llm)
        if settings.ENABLE_SYSTEM_ONE_INTENT and settings.JEV_API_KEY:
            intent_classifier = JevQueryIntentAdapter(
                jev_client=jev_client,
                fallback=llm_intent_classifier,
            )
        else:
            intent_classifier = llm_intent_classifier

        from src.domain.retrieval.colbert_onnx_engine import NeuralColbertEngine

        colbert_engine = NeuralColbertEngine(
            prefer_neural=settings.ENABLE_NEURAL_COLBERT,
            require_neural=settings.ENABLE_NEURAL_COLBERT,
            maxsim_fn=vectorized_maxsim,
        )

        self._cache["search_service"] = HybridSearchService(
            vector_search=PgVectorSearchAdapter(),
            keyword_search=keyword_search_instance,
            embedder=embedder,
            reranker=reranker_instance,
            cache_provider=PgSemanticCacheAdapter(),
            web_search=TavilySearchAdapter(api_key=settings.TAVILY_API_KEY)
            if settings.TAVILY_API_KEY
            else None,
            brave_search=BraveSearchAdapter(api_key=settings.BRAVE_API_KEY)
            if settings.BRAVE_API_KEY
            else None,
            self_query=LLMSelfQueryAdapter(llm=llm),
            query_rewriter=LLMQueryRewriterAdapter(llm=llm),
            query_intent_classifier=intent_classifier,
            web_search_factory=web_search_factory,
            graph_repository=self._cache["graph_repository"],
            colbert_engine=colbert_engine,
            lora_repository=tenant_lora_repository,
        )

        # --- Inference ---
        session_repo = SqlChatSessionRepository()
        template_registry = SqlPromptTemplateRegistry()
        log_writer = SqlInferenceLogWriter()
        budget_repo = SqlBudgetRepository()

        self._cache["session_repo"] = session_repo
        self._cache["template_registry"] = template_registry
        self._cache["log_writer"] = log_writer
        self._cache["budget_repo"] = budget_repo
        self._cache["feedback_repo"] = SqlFeedbackRepository()

        self._cache["inference_orchestrator"] = InferenceOrchestrator(
            llm_provider=llm,
            prompt_builder=PromptBuilder(
                template_registry=template_registry,
            ),
            citation_validator=CitationValidator(),
            session_repo=session_repo,
            log_writer=log_writer,
            metrics_registry=get_metrics(),
            notification_provider=LoggingNotificationAdapter(),
            document_repository=self._cache["document_repository"],
            budget_repository=budget_repo,
        )

        self._cache["llm_safety_guard"] = apply_llm_safety_guard

        # --- Evaluation ---
        eval_dataset_repo = SqlEvalDatasetRepository()
        eval_run_repo = SqlEvalRunRepository()
        online_eval_repo = SqlOnlineEvaluationRepository()
        from src.domain.evaluation.online_evaluator import OnlineHallucinationEvaluator

        self._cache["eval_dataset_repo"] = eval_dataset_repo
        self._cache["eval_run_repo"] = eval_run_repo
        self._cache["online_eval_repo"] = online_eval_repo
        self._cache["online_evaluator"] = OnlineHallucinationEvaluator(
            repository=online_eval_repo
        )

        self._cache["eval_service"] = EvalRunService(
            eval_dataset_repo=eval_dataset_repo,
            eval_run_repo=eval_run_repo,
            search_service=self._cache["search_service"],
            inference_orchestrator=self._cache["inference_orchestrator"],
        )

        # --- Corrective Retrieval ---
        llm_corrective = LLMCorrectiveRetrievalAdapter(llm=llm)
        if settings.ENABLE_SYSTEM_ONE_CRAG and settings.JEV_API_KEY:
            corrective_provider = JevCorrectiveRetrievalAdapter(
                jev_client=self._cache["jev_client"],
                fallback=llm_corrective,
            )
        else:
            corrective_provider = llm_corrective

        self._cache["corrective_provider"] = corrective_provider
        self._cache["corrective_service"] = CorrectiveRetrievalService(
            search_service=self._cache["search_service"],
            orchestrator=self._cache["inference_orchestrator"],
            corrective_provider=corrective_provider,
        )

        # --- Event Bus ---
        # RabbitMQ is not part of the supported topology. It is opt-in only;
        # the API otherwise publishes through the NoOp publisher.
        if (
            settings.EVENT_PUBLISHER == "rabbitmq"
            and infra.broker_enabled
            and _event_publisher_available
        ):
            self._cache["event_publisher"] = RabbitMQEventPublisher(
                amqp_url=settings.RABBITMQ_URL,
            )
        else:
            self._cache["event_publisher"] = NoOpEventPublisher()

        # --- Agentic Engine (Milestone 91 LangGraph & HITL) ---
        tool_reg = ToolRegistry()
        checkpointer = SqlAgentCheckpointRepository()
        orchestrator = LangGraphOrchestrator(
            llm_provider=llm,
            tool_registry=tool_reg,
            checkpointer=checkpointer,
        )
        self._cache["tool_registry"] = tool_reg
        self._cache["agent_checkpointer"] = checkpointer
        self._cache["agent_orchestrator"] = orchestrator
        self._cache["agentic_engine"] = AgenticExecutionEngine(
            graph_orchestrator=orchestrator,
            checkpointer=checkpointer,
            tool_registry=tool_reg,
        )

        # --- RLM Engine ---
        sandbox = RestrictedPythonSandboxAdapter()
        self._cache["python_sandbox"] = sandbox
        self._cache["rlm_engine"] = RlmExecutionEngine(
            llm_provider=llm,
            sandbox_provider=sandbox,
            search_service=self._cache["search_service"],
        )

        # --- Consensus Engine ---
        self._cache["consensus_engine"] = MultiAgentConsensusEngine(
            default_llm=llm,
            search_service=self._cache["search_service"],
        )

        # --- Security & Compression ---
        self._cache["context_compressor"] = HeuristicContextCompressor()
        self._cache["field_encryptor"] = Aes256FieldEncryptor(
            master_key=settings.KEY_ENCRYPTION_KEY
        )

        from src.adapters.database.compliance_repository import SqlComplianceRepository
        from src.domain.compliance.certificate_service import (
            ComplianceCertificateService,
        )
        from src.domain.compliance.pii_anonymizer import PiiAnonymizer
        from src.domain.compliance.purge_service import HardPurgeService
        from src.domain.compliance.retention_worker import RetentionWorker

        compliance_repo = SqlComplianceRepository()
        certificate_service = ComplianceCertificateService(
            signing_key=settings.SECRET_KEY
        )
        pii_anonymizer = PiiAnonymizer()
        hard_purge_service = HardPurgeService(
            compliance_repo=compliance_repo,
            graph_repository=self._cache["graph_repository"],
            storage_provider=self._cache["local_storage"],
            certificate_service=certificate_service,
            cache_provider=self._cache["search_service"].cache_provider,
        )
        retention_worker = RetentionWorker(
            purge_service=hard_purge_service,
            compliance_repo=compliance_repo,
        )

        self._cache["compliance_repo"] = compliance_repo
        self._cache["compliance_certificate_service"] = certificate_service
        self._cache["pii_anonymizer"] = pii_anonymizer
        self._cache["hard_purge_service"] = hard_purge_service
        self._cache["retention_worker"] = retention_worker

        # --- Commercial Payments & Billing ---
        from src.adapters.database.payment_repository import SqlPaymentRepository
        from src.domain.billing.payment_service import PaymentService

        payment_repo = SqlPaymentRepository()
        payment_service = PaymentService(
            payment_repository=payment_repo,
            tenant_registry=self._cache["tenant_registry"],
        )
        self._cache["payment_repo"] = payment_repo
        self._cache["payment_service"] = payment_service

        # --- Enterprise n8n & Workflow Automation ---
        from src.domain.workflow.n8n_dispatcher import N8nWebhookDispatcher

        n8n_dispatcher = N8nWebhookDispatcher()
        self._cache["n8n_dispatcher"] = n8n_dispatcher

        # --- Milestone 69: Contextual Header Generator ---
        from src.adapters.cognitive.contextual_header_adapter import (
            ContextualHeaderGeneratorAdapter,
        )

        contextual_header_generator = ContextualHeaderGeneratorAdapter(
            api_key=settings.OPENAI_API_KEY
            if hasattr(settings, "OPENAI_API_KEY")
            else "",
            base_url=settings.OPENAI_BASE_URL
            if hasattr(settings, "OPENAI_BASE_URL")
            else "",
        )
        self._cache["contextual_header_generator"] = contextual_header_generator

        # --- Milestone 70: ColBERT MaxSim Late-Interaction Reranker ---
        from src.adapters.cognitive.local_reranker_adapter import (
            ColBertMaxSimRerankerAdapter,
        )

        colbert_reranker = ColBertMaxSimRerankerAdapter()
        self._cache["colbert_reranker"] = colbert_reranker

        # --- Milestone 81: HDBSCAN Topic Clustering & Knowledge Gap Detection ---
        self._cache["topic_clusterer"] = TopicClusteringAdapter()

        # --- Milestone 82: 2D/3D Embedding Space Projection ---
        from src.adapters.cognitive.embedding_projection_adapter import (
            EmbeddingProjectionAdapter,
        )

        self._cache["embedding_projector"] = EmbeddingProjectionAdapter()

        # --- Milestone 83: Telemetry Anomaly Sentinel & Quota Abuse Guard ---
        from src.adapters.cognitive.anomaly_detector_adapter import (
            AnomalyDetectorAdapter,
        )
        from src.adapters.database.anomaly_repository import SqlAnomalyRepository
        from src.domain.telemetry.alert_service import AlertService
        from src.domain.telemetry.anomaly_sentinel_service import AnomalySentinelService

        anomaly_detector = AnomalyDetectorAdapter()
        anomaly_repo = SqlAnomalyRepository()
        alert_svc = AlertService()
        self._cache["anomaly_detector"] = anomaly_detector
        self._cache["anomaly_repository"] = anomaly_repo
        self._cache["alert_service"] = alert_svc
        self._cache["anomaly_sentinel_service"] = AnomalySentinelService(
            detector=anomaly_detector,
            repository=anomaly_repo,
            alert_service=alert_svc,
            inference_repo=log_writer,
        )

        def _resolve_battery_statuses() -> dict[str, BatteryStatus]:
            statuses: dict[str, BatteryStatus] = {}
            infra_cap = infra
            if not infra_cap.neo4j_viable:
                statuses["neo4j_cypher_graph"] = BatteryStatus.STANDBY
            else:
                repo = self._cache.get("graph_repository")
                if repo and hasattr(repo, "_driver") and repo._driver is not None:
                    statuses["neo4j_cypher_graph"] = BatteryStatus.ACTIVE
                elif getattr(settings, "GRAPH_ENGINE", "postgres") == "neo4j":
                    statuses["neo4j_cypher_graph"] = BatteryStatus.ACTIVE
                else:
                    statuses["neo4j_cypher_graph"] = BatteryStatus.STANDBY

            if settings.MODAL_ENDPOINT_URL or settings.BENTOML_ENDPOINT_URL:
                statuses["serverless_gpu_vllm"] = BatteryStatus.ACTIVE
            else:
                statuses["serverless_gpu_vllm"] = BatteryStatus.STANDBY

            return statuses

        def _resolve_custom_batteries() -> list[PlatformBatteryDTO]:
            mgr = self._cache.get("plugin_manager")
            if not mgr:
                return []
            return [
                PlatformBatteryDTO(
                    id=m.id,
                    name=m.name,
                    category=m.category,
                    status=BatteryStatus.ACTIVE,
                    algorithm_foundation=m.algorithm_foundation,
                    milestone=f"{m.id} ({m.version})",
                    latency_profile=m.latency_profile,
                    description=m.description,
                    health_check_endpoint=f"/v1/plugins/{m.id}/health",
                )
                for m in mgr.get_active_custom_manifests()
            ]

        self._cache["battery_service"] = BatteryService(
            status_resolver=_resolve_battery_statuses,
            custom_batteries_provider=_resolve_custom_batteries,
        )

        if settings.ENABLE_CLOUD_BACKUP:
            backup_master_key = (
                settings.BACKUP_ENCRYPTION_KEY or settings.KEY_ENCRYPTION_KEY
            )
            cloud_backup = CloudBackupAdapter(
                master_key=backup_master_key, storage=self._cache.get("s3_storage")
            )
            cloud_restore = CloudRestoreAdapter(
                master_key=backup_master_key, storage=self._cache.get("s3_storage")
            )
            self._cache["backup_service"] = BackupService(
                backup_adapter=cloud_backup,
                restore_adapter=cloud_restore,
            )
        else:
            # scripts/backup-db.sh is the canonical, pooler-safe backup path.
            self._cache["backup_service"] = None

        # --- Milestone 89: Geo-Distributed Edge Router & Read-Replicas ---
        from src.adapters.database.read_replica_adapter import ReadReplicaAdapter
        from src.domain.abstractions.edge_router import RegionCode
        from src.domain.routing.edge_router_service import EdgeRouterService

        configured_regions = {RegionCode(settings.PRIMARY_REGION)}
        if settings.REPLICA_US_EAST_DATABASE_URL:
            configured_regions.add(RegionCode.US_EAST)
        if settings.REPLICA_EU_CENTRAL_DATABASE_URL:
            configured_regions.add(RegionCode.EU_CENTRAL)
        if settings.REPLICA_AP_SOUTH_DATABASE_URL:
            configured_regions.add(RegionCode.AP_SOUTH)

        edge_router = EdgeRouterService(
            configured_regions=configured_regions,
            primary_region=RegionCode(settings.PRIMARY_REGION),
        )
        replica_adapter = ReadReplicaAdapter(
            router_service=edge_router,
        )
        self._cache["edge_router_service"] = edge_router
        self._cache["read_replica_adapter"] = replica_adapter
        self._cache["slack_service"] = SlackService()

        rule_guardrails_adapter = RuleGuardrailsAdapter()
        guardrail_repo = SqlGuardrailRepository()
        self._cache["rule_guardrails_adapter"] = rule_guardrails_adapter
        self._cache["guardrail_repository"] = guardrail_repo
        self._cache["guardrail_policy_service"] = GuardrailPolicyService(
            adapter=rule_guardrails_adapter,
            repository=guardrail_repo,
        )

        # --- Milestone 98: Sovereign Edge SQLite / Turso Vector Synchronization & Offline-First Edge Agent ---
        edge_delta_calc = EdgeDeltaCalculator()
        edge_ranker = EdgeFusionRanker()
        sqlite_engine = SqliteEdgeEngine(ranker=edge_ranker)
        edge_engine_registry = EdgeEngineRegistry(
            base_dir=settings.EDGE_ENGINE_DIR,
            max_tenants=8,
            ranker=edge_ranker,
        )
        edge_sync = EdgeSyncAdapter(
            delta_calculator=edge_delta_calc, edge_engine=sqlite_engine
        )
        edge_reconciler = EdgeMutationReconciler()

        self._cache["edge_delta_calculator"] = edge_delta_calc
        self._cache["edge_fusion_ranker"] = edge_ranker
        self._cache["sqlite_edge_engine"] = sqlite_engine
        self._cache["edge_engine_registry"] = edge_engine_registry
        self._cache["edge_sync_adapter"] = edge_sync
        self._cache["edge_mutation_reconciler"] = edge_reconciler

        # --- Milestone 103: Universal Model Context Protocol (MCP) Server ---
        from src.adapters.mcp.battery_mcp_adapter import BatteryMcpAdapter

        self._cache["battery_mcp_adapter"] = BatteryMcpAdapter(self)

        # --- Milestone 108: Cognitive Agent Memory Consolidation & Experience Distillation ---
        from src.adapters.database.cognitive_memory_repository import (
            PgCognitiveMemoryRepository,
        )
        from src.domain.memory.engine import CognitiveMemoryEngine

        cognitive_memory = CognitiveMemoryEngine(
            vector_dim=768,
            repository=PgCognitiveMemoryRepository(),
            embedder=embedder,
        )
        self._cache["cognitive_memory"] = cognitive_memory

        # --- Milestone 105: Smart Tool Gateway & Multi-Model Economic Orchestrator ---
        from src.domain.agentic.smart_tool_router import SmartToolRouter

        smart_tool_router = SmartToolRouter()
        self._cache["smart_tool_router"] = smart_tool_router

        # --- Milestone 104: Autonomous Multi-Turn ReAct Tool Loop & Self-Healing Execution Engine ---
        from src.domain.agentic.react_engine import ReActExecutionEngine

        self._cache["react_engine"] = ReActExecutionEngine(
            llm_provider=llm,
            tool_registry=self._cache["tool_registry"],
            orchestrator=smart_tool_router,
            memory_engine=cognitive_memory,
        )

        # --- Milestone 113: Multimodal Vision GraphRAG & Schematic Ingestion ---
        from src.adapters.cognitive.vision_parser_adapter import VisionParserAdapter
        from src.domain.vision.multimodal_graph_service import MultimodalGraphService
        from src.domain.vision.schematic_extractor import DomainSchematicExtractor

        schematic_extractor_engine = DomainSchematicExtractor()
        schematic_extractor = VisionParserAdapter(extractor=schematic_extractor_engine)
        multimodal_graph_service = MultimodalGraphService(
            graph_repository=self._cache.get("graph_repository")
        )
        self._cache["schematic_extractor"] = schematic_extractor
        self._cache["multimodal_graph_service"] = multimodal_graph_service

        # --- Signed Merkle Vector Attestation & Verifiable Grounding (M118) ---
        from src.adapters.security.merkle_attestation_adapter import (
            SignedMerkleAttestationAdapter,
        )

        merkle_attestation_adapter = SignedMerkleAttestationAdapter()
        self._cache["merkle_attestation_adapter"] = merkle_attestation_adapter

        # --- Enterprise Identity Federation & RB-VAC (M119) ---
        from src.adapters.security.identity_federation_adapter import (
            IdentityFederationAdapter,
        )

        identity_federation_adapter = IdentityFederationAdapter()
        self._cache["identity_federation_adapter"] = identity_federation_adapter

    def reset(self) -> None:
        self._cache.clear()
        self._build()

    @contextmanager
    def override(self, name: str, instance: Any) -> Iterator[None]:
        old = self._cache.get(name)
        self._cache[name] = instance
        try:
            yield
        finally:
            if old is not None:
                self._cache[name] = old
            else:
                self._cache.pop(name, None)

    def __getattr__(self, name: str) -> Any:
        if name in self._cache:
            return self._cache[name]
        raise AttributeError(f"Container has no attribute {name!r}")


container = Container()

admin_repository = container.admin_repository
audit_logger = container.audit_logger
config_service = container.config_service
document_repository = container.document_repository

# Ingestion dispatch module (bounded inline pool + optional Celery).
dispatcher = ingestion_dispatcher
embedder = container.embedder
eval_dataset_repo = container.eval_dataset_repo
eval_run_repo = container.eval_run_repo
eval_service = container.eval_service
feedback_repo = container.feedback_repo
identity_provider = container.identity_provider
inference_orchestrator = container.inference_orchestrator
llm_provider = container.llm_provider
local_storage = container.local_storage
log_writer = container.log_writer
search_service = container.search_service
session_repo = container.session_repo
template_registry = container.template_registry
tenant_registry = container.tenant_registry
user_repository = container.user_repository

corrective_provider = container.corrective_provider
corrective_service = container.corrective_service
event_publisher = container.event_publisher
llm_safety_guard = container.llm_safety_guard
graph_repository = container.graph_repository

online_eval_repo = container.online_eval_repo
online_evaluator = container.online_evaluator
quota_service = container.quota_service
pii_anonymizer = container.pii_anonymizer
hard_purge_service = container.hard_purge_service
retention_worker = container.retention_worker
payment_repo = container.payment_repo
payment_service = container.payment_service
n8n_dispatcher = container.n8n_dispatcher
contextual_header_generator = container.contextual_header_generator
colbert_reranker = container.colbert_reranker
topic_clusterer = container.topic_clusterer
embedding_projector = container.embedding_projector
anomaly_detector = container.anomaly_detector
anomaly_repository = container.anomaly_repository
alert_service = container.alert_service
anomaly_sentinel_service = container.anomaly_sentinel_service
battery_service = container.battery_service
backup_service = container.backup_service
compliance_certificate_service = container.compliance_certificate_service
edge_router_service = container.edge_router_service
read_replica_adapter = container.read_replica_adapter
slack_service = container.slack_service
gateway_router = container.gateway_router
budget_repo = container.budget_repo
rule_guardrails_adapter = container.rule_guardrails_adapter
guardrail_policy_service = container.guardrail_policy_service
serverless_gpu_client = container.serverless_gpu_client
tenant_lora_repository = container.tenant_lora_repository
edge_delta_calculator = container.edge_delta_calculator
edge_fusion_ranker = container.edge_fusion_ranker
sqlite_edge_engine = container.sqlite_edge_engine
edge_engine_registry = container.edge_engine_registry
edge_sync_adapter = container.edge_sync_adapter
edge_mutation_reconciler = container.edge_mutation_reconciler
battery_mcp_adapter = container.battery_mcp_adapter
react_engine = container.react_engine
smart_tool_router = container.smart_tool_router
cognitive_memory = container.cognitive_memory
schematic_extractor = container.schematic_extractor
multimodal_graph_service = container.multimodal_graph_service
merkle_attestation_adapter = container.merkle_attestation_adapter
identity_federation_adapter = container.identity_federation_adapter
