"""Standalone evaluation CLI script generating JSON and Markdown reports."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.evaluation.dataset import get_default_eval_cases
from app.evaluation.runner import EvaluationRunner
from app.rag.embeddings import SentenceTransformerEmbeddingProvider


def main() -> None:
    settings = get_settings()
    emb = SentenceTransformerEmbeddingProvider(settings.embedding_model)
    runner = EvaluationRunner(settings=settings, embedding_provider=emb)
    result = runner.run_evaluation(cases=get_default_eval_cases(), use_ragas_if_available=True)

    out_dir = Path(settings.eval_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{result.run_id}.json"
    md_path = out_dir / f"{result.run_id}.md"
    json_path.write_text(json.dumps(result.model_dump(mode="json"), indent=2), encoding="utf-8")
    md_path.write_text(result.report_markdown, encoding="utf-8")

    print(result.report_markdown)
    print(f"\nSaved JSON: {json_path}\nSaved Report: {md_path}")


if __name__ == "__main__":
    main()
