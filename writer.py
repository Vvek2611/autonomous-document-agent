"""
Execution stage of the agent: drafts content for every section identified
by the planner, using mock/plausible data where the request doesn't supply
real data (explicitly allowed by the challenge spec).
"""
from llm_client import call_llm_json

WRITER_SYSTEM_PROMPT = """You are the drafting module of an autonomous AI agent.
You are given a user's original request, the document type, and a list of
section headings that were already decided by the planning module.

For EACH section heading, write polished, professional business content.
- Use mock/plausible data (numbers, names, dates) if the request doesn't supply
  real data — clearly this is acceptable for a demo document.
- Where a section naturally contains a list (e.g. action items, risks,
  requirements), return it as a list of short bullet strings instead of one
  paragraph blob.
- Where a section naturally contains tabular data (e.g. a budget, a timeline,
  attendee list), return it as a table with "headers" and "rows".
- Keep tone professional and concise. No filler.

Respond ONLY with a JSON object of this exact shape:
{
  "sections": [
    {
      "heading": "string (must match one of the given section headings)",
      "type": "paragraph" | "bullets" | "table",
      "content": "string"                      // if type == paragraph
                  or ["bullet 1", "bullet 2"]   // if type == bullets
                  or {"headers": [...], "rows": [[...], [...]]}  // if type == table
    },
    ...
  ]
}
"""


def draft_content(user_request: str, plan: dict) -> dict:
    user_prompt = (
        f"Original user request:\n\"\"\"{user_request}\"\"\"\n\n"
        f"Document type: {plan['doc_type']}\n"
        f"Assumptions already made: {plan['assumptions']}\n"
        f"Sections to draft, in order: {plan['sections']}\n\n"
        "Draft the JSON content now, one entry per section, in the same order."
    )
    draft = call_llm_json(WRITER_SYSTEM_PROMPT, user_prompt, max_tokens=3000)
    draft.setdefault("sections", [])
    return draft
