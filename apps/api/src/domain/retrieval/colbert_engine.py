"""ColBERT Lexical Late-Interaction Token-Level MaxSim Engine.

Hexagonal boundary rule: Pure mathematical domain logic.
Only standard library modules allowed. Zero database, framework, numpy, or HTTP imports.
"""

import re

from src.domain.abstractions.retrieval import SearchResult


def tokenize_technical_terms(text: str) -> list[str]:
    """Tokenize text preserving code identifiers, camelCase, snake_case, and alphanumeric tags."""
    if not text:
        return []

    # Replace markdown symbols and punctuation except underscores and hyphens
    cleaned = re.sub(r"[^\w\-\.]", " ", text)
    raw_tokens = cleaned.split()

    tokens: list[str] = []
    for token in raw_tokens:
        clean_tok = token.strip(".-").lower()
        if not clean_tok:
            continue
        tokens.append(clean_tok)

        # Decompose camelCase (e.g. calcQuote -> calc, quote)
        camel_parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)", token)
        if len(camel_parts) > 1:
            for part in camel_parts:
                p_lower = part.lower()
                if p_lower and p_lower not in tokens:
                    tokens.append(p_lower)

        # Decompose snake_case or hyphenated (e.g. tenant_id -> tenant, id)
        if "_" in token or "-" in token:
            sub_parts = re.split(r"[_\-]+", token)
            for sub in sub_parts:
                s_lower = sub.lower()
                if s_lower and s_lower not in tokens:
                    tokens.append(s_lower)

    return tokens


def _char_bigrams(token: str) -> set[str]:
    """Return character bigrams for morphological token similarity."""
    if len(token) < 2:
        return {token} if token else set()
    return {token[i : i + 2] for i in range(len(token) - 1)}


def _token_similarity(q_token: str, d_token: str) -> float:
    """Compute bounded [0.0, 1.0] lexical similarity via character-bigram Dice coefficient."""
    if q_token == d_token:
        return 1.0
    q_bg = _char_bigrams(q_token)
    d_bg = _char_bigrams(d_token)
    if not q_bg or not d_bg:
        return 0.0
    overlap = len(q_bg & d_bg)
    return (2.0 * overlap) / (len(q_bg) + len(d_bg))


def compute_colbert_maxsim(query_tokens: list[str], doc_tokens: list[str]) -> float:
    """Compute lexical late-interaction MaxSim between query tokens and document tokens.

    MaxSim(Q, D) = (1 / |Q|) * Σ_{q in Q} max_{d in D} (LexSim(q, d))
    """
    if not query_tokens or not doc_tokens:
        return 0.0

    capped_doc = doc_tokens[:256]
    doc_token_set = set(capped_doc)
    unique_doc_tokens = list(dict.fromkeys(capped_doc))

    query_scores: list[float] = []
    for q_token in query_tokens[:32]:
        if q_token in doc_token_set:
            query_scores.append(1.0)
            continue
        max_sim = 0.0
        for d_token in unique_doc_tokens:
            sim = _token_similarity(q_token, d_token)
            if sim > max_sim:
                max_sim = sim
                if max_sim >= 0.99:
                    break
        query_scores.append(max_sim)

    return sum(query_scores) / len(query_scores) if query_scores else 0.0


class BatchColbertMaxSimEngine:
    """Batch lexical MaxSim late-interaction reranker."""

    def __init__(
        self, dim: int = 128, max_query_len: int = 32, max_doc_len: int = 256
    ) -> None:
        self.dim = dim
        self.max_query_len = max_query_len
        self.max_doc_len = max_doc_len

    def batch_maxsim(
        self,
        query_tokens: list[str],
        doc_token_batches: list[list[str]],
    ) -> list[float]:
        """Compute MaxSim scores for a single query across multiple candidate documents."""
        if not query_tokens or not doc_token_batches:
            return [0.0] * len(doc_token_batches)

        q_capped = query_tokens[: self.max_query_len]
        scores: list[float] = []
        for doc_tokens in doc_token_batches:
            if not doc_tokens:
                scores.append(0.0)
                continue
            d_capped = doc_tokens[: self.max_doc_len]
            doc_set = set(d_capped)
            unique_doc = list(dict.fromkeys(d_capped))

            q_scores: list[float] = []
            for q_tok in q_capped:
                if q_tok in doc_set:
                    q_scores.append(1.0)
                    continue
                max_sim = 0.0
                for d_tok in unique_doc:
                    sim = _token_similarity(q_tok, d_tok)
                    if sim > max_sim:
                        max_sim = sim
                        if max_sim >= 0.99:
                            break
                q_scores.append(max_sim)

            scores.append(sum(q_scores) / len(q_scores) if q_scores else 0.0)

        return scores


def score_colbert_maxsim(
    query: str,
    candidates: list[SearchResult],
    top_n: int = 10,
    threshold: float = 0.0,
    initial_weight: float = 0.4,
    maxsim_weight: float = 0.6,
) -> list[SearchResult]:
    """Rerank search candidate results using ColBERT MaxSim late interaction."""
    if not candidates or not query.strip():
        return candidates[:top_n]

    q_tokens = tokenize_technical_terms(query)
    if not q_tokens:
        return candidates[:top_n]

    doc_batches = [tokenize_technical_terms(cand.content) for cand in candidates]
    engine = BatchColbertMaxSimEngine()
    maxsim_scores = engine.batch_maxsim(q_tokens, doc_batches)

    scored: list[tuple[SearchResult, float]] = []
    for cand, maxsim in zip(candidates, maxsim_scores, strict=False):
        initial_score = max(0.0, min(1.0, cand.score))
        fused_score = round(
            initial_weight * initial_score + maxsim_weight * maxsim,
            6,
        )

        if fused_score >= threshold:
            scored.append((cand.model_copy(update={"score": fused_score}), fused_score))

    # Sort descending by fused late-interaction score
    scored.sort(key=lambda x: x[1], reverse=True)

    results = [s[0] for s in scored[:top_n]]
    return results if results else candidates[:top_n]
