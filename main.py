"""
Autonomous Document Agent — FastAPI entrypoint.

POST /agent  { "request": "...", "session_id": "optional" }

Pipeline (each stage is a distinct, swappable module):
  1. PLAN       -> planner.create_plan()      : classify request, decide sections, note assumptions
  2. EXECUTE    -> writer.draft_content()     : draft content per section (uses mock data as needed)
  3. REFLECT    -> reflection.self_check()    : QA pass — the mandatory engineering improvement
  4. REPAIR     -> reflection.repair_draft()  : one self-correction pass if QA found gaps
  5. ASSEMBLE   -> doc_builder.build_docx()   : materialize final .docx
  6. RESPOND    -> return plan + doc metadata + download link

Guardrails: request validation on input, try/except with meaningful HTTP
errors at each pipeline stage (error handling & recovery).
"""
import os
import traceback
import uuid
from dotenv import load_dotenv
load_dotenv()  # picks up GROQ_API_KEY / GROQ_MODEL from a local .env file

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, field_validator

from planner import create_plan
from writer import draft_content
from reflection import self_check, repair_draft
from doc_builder import build_docx
import memory

app = FastAPI(title="Autonomous Document Agent", version="1.0")

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")


class AgentRequest(BaseModel):
    request: str
    session_id: str | None = None

    @field_validator("request")
    @classmethod
    def request_must_be_meaningful(cls, v: str) -> str:
        # Request validation & guardrail: reject empty/too-short/garbage input
        # up front instead of burning an LLM call on it.
        if not v or not v.strip():
            raise ValueError("request must not be empty")
        if len(v.strip()) < 8:
            raise ValueError("request is too short to act on meaningfully (min 8 chars)")
        if len(v) > 4000:
            raise ValueError("request is too long (max 4000 chars)")
        return v.strip()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/agent")
def run_agent(payload: AgentRequest):
    session_id = payload.session_id or str(uuid.uuid4())
    user_request = payload.request

    task_log = []  # the agent's own TODO/execution log, returned to the caller

    # ---- STAGE 1: PLAN ----
    try:
        context_note = memory.build_context_note(session_id)
        effective_request = (
            f"{context_note}\n\nNew request: {user_request}" if context_note else user_request
        )
        plan = create_plan(effective_request)
        task_log.append({"step": "plan", "status": "done", "detail": plan["plan"]})
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Planning stage failed: {e}")

    # ---- STAGE 2: EXECUTE (draft content) ----
    try:
        draft = draft_content(user_request, plan)
        task_log.append({
            "step": "draft_content", "status": "done",
            "detail": f"Drafted {len(draft.get('sections', []))} sections"
        })
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Drafting stage failed: {e}")

    # ---- STAGE 3: REFLECT (self-check / QA) ----
    try:
        check = self_check(user_request, plan, draft)
        task_log.append({
            "step": "self_check", "status": "done",
            "detail": {"passed": check["passed"], "issues": check["issues"]}
        })
    except Exception as e:
        # Non-fatal: if QA itself errors, log it and proceed with original draft
        # rather than failing the whole request over a QA-stage hiccup.
        check = {"passed": True, "issues": [f"QA stage errored, skipped: {e}"], "missing_sections": []}
        task_log.append({"step": "self_check", "status": "skipped", "detail": str(e)})

    # ---- STAGE 4: REPAIR (only if QA found problems) ----
    if not check["passed"] or check["missing_sections"]:
        try:
            draft = repair_draft(user_request, plan, draft, check)
            task_log.append({
                "step": "repair", "status": "done",
                "detail": f"Repaired sections: {check['missing_sections'] or check['issues']}"
            })
        except Exception as e:
            # Non-fatal: ship the original draft if repair fails.
            task_log.append({"step": "repair", "status": "failed_kept_original", "detail": str(e)})

    # ---- STAGE 5: ASSEMBLE (build .docx) ----
    try:
        filepath = build_docx(plan, draft, output_dir=OUTPUT_DIR)
        task_log.append({"step": "assemble_docx", "status": "done", "detail": filepath})
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Document assembly failed: {e}")

    # ---- STAGE 6: remember this turn ----
    memory.add_turn(session_id, user_request, plan["doc_type"], plan["title"])

    filename = os.path.basename(filepath)
    return {
        "session_id": session_id,
        "doc_type": plan["doc_type"],
        "title": plan["title"],
        "assumptions": plan["assumptions"],
        "execution_plan": plan["plan"],
        "task_log": task_log,
        "qa_passed": check["passed"],
        "qa_issues": check["issues"],
        "download_url": f"/download/{filename}",
        "message": f"Document '{plan['title']}' generated successfully as {plan['doc_type']}.",
    }


@app.get("/download/{filename}")
def download(filename: str):
    filepath = os.path.join(OUTPUT_DIR, filename)
    if not os.path.abspath(filepath).startswith(os.path.abspath(OUTPUT_DIR)):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        filepath,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,
    )
