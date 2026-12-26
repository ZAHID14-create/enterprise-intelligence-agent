"""Automated evaluation run and results endpoints."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.evaluation.dataset import get_default_eval_cases
from app.evaluation.runner import EvaluationRunner
from app.schemas.evaluation import EvaluationRunRequest, EvaluationSummaryResponse

router = APIRouter(prefix="/api/evaluation", tags=["Evaluation"])


@router.post("/run", response_model=EvaluationSummaryResponse)
async def run_evaluation(
    body: EvaluationRunRequest, request: Request
) -> EvaluationSummaryResponse:
    settings = request.app.state.settings
    db = request.app.state.db
    emb = request.app.state.embedding_provider

    all_cases = get_default_eval_cases()
    if body.case_ids:
        wanted = set(body.case_ids)
        selected = [c for c in all_cases if c.case_id in wanted]
        if not selected:
            raise HTTPException(status_code=400, detail="No matching evaluation case IDs found.")
    else:
        selected = all_cases

    runner = EvaluationRunner(settings=settings, embedding_provider=emb)
    result = await asyncio.to_thread(
        runner.run_evaluation,
        cases=selected,
        use_ragas_if_available=body.use_ragas_if_available,
    )

    payload = result.model_dump(mode="json")
    db.save_evaluation_run(payload)

    # Also write JSON and Markdown evaluation artifacts to disk
    eval_dir = Path(settings.eval_dir)
    eval_dir.mkdir(parents=True, exist_ok=True)
    (eval_dir / f"{result.run_id}.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (eval_dir / f"{result.run_id}.md").write_text(
        result.report_markdown, encoding="utf-8"
    )
    return result


@router.get("/results")
async def list_evaluation_results(request: Request, limit: int = 25) -> dict:
    db = request.app.state.db
    runs = db.list_evaluation_runs(limit=max(1, min(limit, 100)))
    return {"total": len(runs), "items": runs}


@router.get("/results/{run_id}")
async def get_evaluation_result(run_id: str, request: Request) -> dict:
    db = request.app.state.db
    run = db.get_evaluation_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    return run
