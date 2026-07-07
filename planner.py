"""
Planning stage of the agent.

Takes a raw natural-language request and produces:
  1. A classification of what kind of document is being asked for
  2. A self-generated TODO / execution plan (list of steps)
  3. Any assumptions the agent had to make to resolve ambiguity

This is where "autonomous planning" lives: the agent decides its own steps
rather than following a hardcoded workflow for a hardcoded doc type.
"""
from llm_client import call_llm_json

PLANNER_SYSTEM_PROMPT = """You are the planning module of an autonomous AI agent.

Your job: given a user's natural language request for a business document,
you must:
1. Classify the target document type (e.g. "project_proposal", "meeting_minutes",
   "business_report", "technical_design", "sop", "product_spec", or a sensible
   custom label if none fit).
2. Identify any ambiguity, missing information, or conflicting requirements in
   the request, and state the reasonable assumptions you will make to resolve them.
3. Produce a step-by-step execution plan (a TODO list) the agent will follow to
   research/draft/assemble the document. Steps should be concrete and ordered,
   e.g. "Define document sections", "Draft executive summary", "Generate mock
   data for X", "Assemble into Word document", "Self-check for missing sections".
4. Propose the section headings the final document should contain, in order.

Respond ONLY with a JSON object of this exact shape:
{
  "doc_type": "string",
  "title": "string - a suitable title for the document",
  "assumptions": ["string", ...],
  "plan": ["step 1", "step 2", ...],
  "sections": ["Section Heading 1", "Section Heading 2", ...]
}
"""


def create_plan(user_request: str) -> dict:
    user_prompt = f"User request:\n\"\"\"{user_request}\"\"\"\n\nProduce the JSON plan now."
    plan = call_llm_json(PLANNER_SYSTEM_PROMPT, user_prompt, max_tokens=1200)

    # Guardrail: enforce minimum viable plan shape even if the LLM is sloppy.
    plan.setdefault("doc_type", "business_report")
    plan.setdefault("title", "Generated Document")
    plan.setdefault("assumptions", [])
    plan.setdefault("plan", ["Draft document content", "Assemble Word document"])
    plan.setdefault("sections", ["Overview", "Details", "Conclusion"])
    return plan
