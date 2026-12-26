"""Automated evaluation runner (Ragas when installed + LLM key available; transparent local grounding metrics otherwise)."""

from __future__ import annotations

import logging
import math
import re
import uuid
from typing import Optional

from app.core.config import Settings
from app.core.database import utc_now_iso
from app.evaluation.dataset import EvaluationTestCase, get_default_eval_cases
from app.rag.embeddings import EmbeddingProvider
from app.schemas.evaluation import EvaluationCaseResult, EvaluationSummaryResponse

logger = logging.getLogger(__name__)

_STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "for", "of", "to", "in", "on", "with",
        "is", "are", "was", "were", "be", "by", "as", "at", "that", "this",
        "it", "from", "has", "have", "had", "not", "their", "its", "while",
    }
)


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9%.]+", text.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


class EvaluationRunner:
    """Executes real, reproducible RAG/Agent evaluation metrics without fabricating scores."""

    def __init__(
        self,
        settings: Settings,
        embedding_provider: Optional[EmbeddingProvider] = None,
    ) -> None:
        self.settings = settings
        self.embedding_provider = embedding_provider

    def run_evaluation(
        self,
        cases: Optional[list[EvaluationTestCase]] = None,
        use_ragas_if_available: bool = True,
    ) -> EvaluationSummaryResponse:
        selected = cases or get_default_eval_cases()
        run_id = f"eval_{uuid.uuid4().hex[:10]}"

        # Attempt Ragas only when explicitly requested, installed, and LLM credentials are set
        if use_ragas_if_available and self.settings.llm_configured:
            try:
                return self._run_ragas(run_id, selected)
            except Exception as exc:
                logger.warning("Ragas evaluation unavailable or failed (%s); running local grounding metrics.", exc)

        return self._run_local_grounding(run_id, selected)

    def _run_ragas(
        self, run_id: str, cases: list[EvaluationTestCase]
    ) -> EvaluationSummaryResponse:
        from datasets import Dataset
        from ragas import evaluate
        from ragas.metrics import (
            answer_relevancy,
            context_precision,
            context_recall,
            faithfulness,
        )

        dataset = Dataset.from_dict(
            {
                "question": [c.question for c in cases],
                "answer": [c.candidate_answer for c in cases],
                "contexts": [c.retrieved_contexts for c in cases],
                "ground_truth": [c.expected_answer for c in cases],
            }
        )
        result = evaluate(
            dataset=dataset,
            metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
        )
        df = result.to_pandas()

        case_results: list[EvaluationCaseResult] = []
        for idx, case in enumerate(cases):
            row = df.iloc[idx]
            case_results.append(
                EvaluationCaseResult(
                    case_id=case.case_id,
                    question=case.question,
                    category=case.category,
                    generated_answer=case.candidate_answer,
                    retrieved_contexts=case.retrieved_contexts,
                    expected_answer=case.expected_answer,
                    faithfulness=round(float(row.get("faithfulness", 0.0)), 4),
                    answer_relevance=round(float(row.get("answer_relevancy", 0.0)), 4),
                    context_precision=round(float(row.get("context_precision", 0.0)), 4),
                    context_recall=round(float(row.get("context_recall", 0.0)), 4),
                    notes="Evaluated via Ragas LLM-as-judge.",
                )
            )

        return _aggregate_response(
            run_id=run_id,
            engine="ragas",
            llm_backed=True,
            case_results=case_results,
            note="Executed with Ragas LLM-as-judge metrics (faithfulness, answer_relevancy, context_precision, context_recall).",
        )

    def _run_local_grounding(
        self, run_id: str, cases: list[EvaluationTestCase]
    ) -> EvaluationSummaryResponse:
        """Real, reproducible non-LLM evaluation combining token grounding and semantic cosine similarity."""
        has_embeddings = False
        emb_provider = self.embedding_provider
        if emb_provider is not None:
            try:
                _ = emb_provider.embed_query("healthcheck")
                has_embeddings = True
            except Exception:
                has_embeddings = False

        case_results: list[EvaluationCaseResult] = []
        for case in cases:
            context_joined = " ".join(case.retrieved_contexts)
            ans_tokens = _tokenize(case.candidate_answer)
            ctx_tokens = _tokenize(context_joined)
            q_tokens = _tokenize(case.question)
            exp_tokens = _tokenize(case.expected_answer)

            # Faithfulness proxy: fraction of candidate answer content tokens grounded in retrieved context
            faith_lex = len(ans_tokens & ctx_tokens) / max(1, len(ans_tokens))
            # Context recall proxy: fraction of expected-answer tokens present in retrieved context
            recall_lex = len(exp_tokens & ctx_tokens) / max(1, len(exp_tokens))
            # Context precision proxy: fraction of contexts sharing substantive tokens with expected answer
            relevant_ctx = sum(
                1 for ctx in case.retrieved_contexts if len(_tokenize(ctx) & exp_tokens) >= 2
            )
            precision_lex = relevant_ctx / max(1, len(case.retrieved_contexts))
            # Answer relevance proxy: token overlap with question + embedding similarity when available
            rel_lex = len(ans_tokens & (q_tokens | exp_tokens)) / max(1, len(q_tokens | exp_tokens))

            if has_embeddings and emb_provider is not None:
                vecs = emb_provider.embed_documents(
                    [case.question, case.candidate_answer, context_joined, case.expected_answer]
                )
                q_vec, a_vec, c_vec, e_vec = vecs
                faith_score = 0.55 * faith_lex + 0.45 * _cosine(a_vec, c_vec)
                rel_score = 0.45 * _cosine(q_vec, a_vec) + 0.55 * _cosine(e_vec, a_vec)
                recall_score = 0.55 * recall_lex + 0.45 * _cosine(e_vec, c_vec)
                note = "Computed with Sentence Transformers cosine similarity + lexical token grounding (no LLM API key configured for Ragas judge)."
            else:
                faith_score = faith_lex
                rel_score = rel_lex
                recall_score = recall_lex
                note = "Computed with lexical token grounding only (embeddings/LLM judge unavailable in current environment)."

            case_results.append(
                EvaluationCaseResult(
                    case_id=case.case_id,
                    question=case.question,
                    category=case.category,
                    generated_answer=case.candidate_answer,
                    retrieved_contexts=case.retrieved_contexts,
                    expected_answer=case.expected_answer,
                    faithfulness=round(max(0.0, min(1.0, faith_score)), 4),
                    answer_relevance=round(max(0.0, min(1.0, rel_score)), 4),
                    context_precision=round(max(0.0, min(1.0, precision_lex)), 4),
                    context_recall=round(max(0.0, min(1.0, recall_score)), 4),
                    notes=note,
                )
            )

        engine = "local_embedding_grounding" if has_embeddings else "local_lexical_grounding"
        return _aggregate_response(
            run_id=run_id,
            engine=engine,
            llm_backed=False,
            case_results=case_results,
            note=(
                f"Executed via '{engine}' (non-LLM real computation). "
                "Install backend/requirements-eval.txt and set GEMINI_API_KEY/OPENAI_API_KEY to enable Ragas LLM-as-judge scoring."
            ),
        )


def _aggregate_response(
    run_id: str,
    engine: str,
    llm_backed: bool,
    case_results: list[EvaluationCaseResult],
    note: str,
) -> EvaluationSummaryResponse:
    n = max(1, len(case_results))
    avg_f = round(sum(c.faithfulness for c in case_results) / n, 4)
    avg_r = round(sum(c.answer_relevance for c in case_results) / n, 4)
    prec_vals = [c.context_precision for c in case_results if c.context_precision is not None]
    rec_vals = [c.context_recall for c in case_results if c.context_recall is not None]
    avg_p = round(sum(prec_vals) / len(prec_vals), 4) if prec_vals else None
    avg_c = round(sum(rec_vals) / len(rec_vals), 4) if rec_vals else None

    components = [avg_f, avg_r]
    if avg_p is not None:
        components.append(avg_p)
    if avg_c is not None:
        components.append(avg_c)
    overall = round(sum(components) / len(components), 4)

    created_at = utc_now_iso()
    md_lines = [
        f"# EIA Evaluation Report — `{run_id}`",
        "",
        f"- **Engine**: `{engine}` (LLM-backed: `{llm_backed}`)",
        f"- **Executed At**: {created_at}",
        f"- **Test Cases**: {len(case_results)}",
        f"- **Faithfulness**: {avg_f:.2%}",
        f"- **Answer Relevance**: {avg_r:.2%}",
        f"- **Context Precision**: {f'{avg_p:.2%}' if avg_p is not None else 'N/A'}",
        f"- **Context Recall**: {f'{avg_c:.2%}' if avg_c is not None else 'N/A'}",
        f"- **Overall Score**: {overall:.2%}",
        "",
        f"> {note}",
        "",
        "## Per-Case Results",
        "",
        "| Case | Category | Faithfulness | Relevance | Precision | Recall |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in case_results:
        p = f"{c.context_precision:.2%}" if c.context_precision is not None else "N/A"
        rc = f"{c.context_recall:.2%}" if c.context_recall is not None else "N/A"
        md_lines.append(
            f"| {c.case_id} | {c.category} | {c.faithfulness:.2%} | {c.answer_relevance:.2%} | {p} | {rc} |"
        )

    return EvaluationSummaryResponse(
        run_id=run_id,
        engine=engine,
        llm_backed=llm_backed,
        faithfulness_score=avg_f,
        answer_relevance_score=avg_r,
        context_precision_score=avg_p,
        context_recall_score=avg_c,
        overall_score=overall,
        case_count=len(case_results),
        results=case_results,
        summary=note,
        report_markdown="\n".join(md_lines),
        created_at=created_at,
    )
