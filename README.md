# Autonomous Document Agent

A FastAPI-based autonomous agent that takes a natural-language request, plans
its own execution steps, drafts content, self-checks its own work, and
produces a polished Word (.docx) document — all without a hardcoded template
per document type.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# edit .env and paste your Groq API key (get one free at console.groq.com)
uvicorn main:app --reload
```

Server runs at `http://localhost:8000`. Interactive API docs at
`http://localhost:8000/docs`.

## Usage

```bash
curl -X POST http://localhost:8000/agent \
  -H "Content-Type: application/json" \
  -d '{"request": "Create meeting minutes for a product sync between engineering and design about the Q3 roadmap."}'
```

Response includes the agent's self-generated task list, its assumptions,
QA/self-check results, and a `download_url` for the generated `.docx`.

Fetch the document:
```bash
curl -O http://localhost:8000/download/<filename>.docx
```

## Two Test Cases

**1. Standard business request:**
> "Create meeting minutes for a product sync between engineering and design
> about the Q3 roadmap."

**2. Complex/ambiguous request (forces the agent to plan and assume):**
> "We need something for the client about our new AI feature — make it look
> good, cover timeline and cost, we don't have exact numbers yet."

The second case has no specified doc type, no real numbers, and vague scope —
the planner must classify the doc type itself, decide sections, and the
writer must generate plausible mock data while the agent explicitly logs its
assumptions in the output document itself (see the "Agent Assumptions" block
on the title page of the generated .docx).

## Architecture

```
POST /agent
    │
    ▼
[1] planner.py     → classifies doc type, produces TODO list + sections + assumptions
    │
    ▼
[2] writer.py      → drafts content per section (paragraph / bullets / table), mock data allowed
    │
    ▼
[3] reflection.py  → self-check: are all sections present? thin? off-topic?
    │
    ▼ (only if issues found)
[4] reflection.py  → repair_draft(): re-drafts only the flagged sections
    │
    ▼
[5] doc_builder.py → assembles python-docx Word document (title page, TOC-style headings, tables)
    │
    ▼
[6] memory.py      → stores this turn so follow-up requests in the same session_id have context
    │
    ▼
Response: JSON with task_log, assumptions, QA result, download_url
```

Each stage is its own module — swappable independently (e.g. you could
replace `writer.py` with a RAG-based version without touching the planner
or doc builder).

## The Mandatory Engineering Improvement: Reflection / Self-Check

**What:** After the writer drafts all sections, `reflection.py` makes a
dedicated LLM call whose only job is QA — checking for missing sections,
suspiciously thin content, or sections that drift from the original request.
If it finds problems, `repair_draft()` re-runs the writer *only* for the
flagged sections and merges the fix back into the draft, rather than
regenerating the whole document from scratch.

**Why this one:** LLM outputs are non-deterministic — the same prompt can
occasionally skip a section or produce a placeholder-y paragraph. Shipping
that straight to a Word doc means the user only discovers the gap after
opening the file. A dedicated verification pass catches this before the
document is finalized, the same way a golden-QA eval harness catches
regressions before they reach a demo.

**How it improves the agent:** Concretely, it converts "hope the LLM did a
complete job" into a checked guarantee: every generated document either
passes QA or has been through one targeted repair pass, and the QA result
(`qa_passed`, `qa_issues`) is returned transparently in the API response so
the caller can see exactly what happened — not a silent black box.

## Other Guardrails / Error Handling

- **Request validation:** Pydantic validator rejects empty, too-short (<8
  chars), or too-long (>4000 chars) requests before any LLM call is made —
  saves a wasted API call on garbage input.
- **Retry + model fallback (`llm_client.py`):** every LLM call retries with
  exponential backoff on the primary model (`llama-3.3-70b-versatile`), then
  falls back to a smaller/faster model (`llama-3.1-8b-instant`) if the
  primary is rate-limited or erroring — common on free-tier API keys.
- **JSON repair pass:** if the LLM returns malformed JSON, one repair prompt
  asks it to fix its own output before giving up.
- **Stage-isolated error handling in `main.py`:** each pipeline stage
  (`plan`, `draft`, `check`, `repair`, `assemble`) is wrapped so a failure
  in one produces a clear HTTP error instead of a stack trace, and a QA-stage
  failure specifically is non-fatal (falls back to the unchecked draft rather
  than failing the whole request).

## Suggested Debugging Insight for the Video

While building this, a real issue worth mentioning: the LLM occasionally
returns JSON wrapped in markdown code fences (```json ... ```) or with a
trailing comma, which breaks `json.loads()`. Root cause: models trained on
markdown-heavy data default to fencing code blocks even when instructed to
return raw JSON. Fix: added a repair pass in `call_llm_json()` that, on a
parse failure, sends the broken output back to the model with an explicit
"fix this JSON" instruction rather than crashing the whole pipeline.

## Suggested Tradeoff Discussion for the Video

**Autonomous Planning vs. Deterministic Workflows** — the planner lets the
LLM decide the document type and section structure rather than hardcoding a
template per doc type (proposal template, minutes template, etc.). This
makes the agent genuinely general-purpose and able to handle ambiguous or
novel requests, but it costs predictability: two runs of the same ambiguous
request can produce different section structures. The mitigation used here
is a middle ground — the LLM plans freely, but `planner.py` enforces a
minimum viable shape (`setdefault` fallbacks) so the output is never
malformed, and the reflection stage catches structural gaps after the fact.
A fully deterministic system (fixed templates per doc type) would be more
predictable and easier to test, but would fail on requests that don't fit a
known template — which is exactly the "complex/ambiguous" test case this
challenge requires the agent to handle.
