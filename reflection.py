"""
THE MANDATORY ENGINEERING IMPROVEMENT: Reflection / Self-Check.

After the writer drafts content, the agent checks its own work against the
plan before returning it to the user:
  - Are all planned sections present?
  - Is any section suspiciously empty/thin?
  - Does content actually address the original user request?

If problems are found, the agent attempts ONE self-correction pass by
re-prompting the writer with the specific gaps identified, rather than
silently shipping an incomplete document. This mirrors a golden-QA /
eval-harness pattern: don't trust the first generation, verify it.
"""
from llm_client import call_llm_json

REFLECTION_SYSTEM_PROMPT = """You are the quality-control module of an autonomous
AI agent. You are given the original user request, the planned sections, and
the drafted content for those sections.

Check the draft for:
1. Missing sections (present in the plan but not in the draft)
2. Thin/empty sections (content that is trivially short or a placeholder)
3. Sections that don't actually address the original user request

Respond ONLY with a JSON object of this exact shape:
{
  "passed": true | false,
  "issues": ["string describing issue 1", ...],
  "missing_sections": ["heading", ...]
}

If there are no issues, return "passed": true and empty arrays.
"""


def self_check(user_request: str, plan: dict, draft: dict) -> dict:
    drafted_headings = [s["heading"] for s in draft.get("sections", [])]
    user_prompt = (
        f"Original user request:\n\"\"\"{user_request}\"\"\"\n\n"
        f"Planned sections: {plan['sections']}\n"
        f"Drafted section headings: {drafted_headings}\n"
        f"Drafted content (JSON): {draft}\n\n"
        "Perform the QA check now."
    )
    result = call_llm_json(REFLECTION_SYSTEM_PROMPT, user_prompt, max_tokens=800)
    result.setdefault("passed", True)
    result.setdefault("issues", [])
    result.setdefault("missing_sections", [])
    return result


def repair_draft(user_request: str, plan: dict, draft: dict, check: dict):
    """
    One self-correction pass: re-run the writer only for the sections flagged
    as missing or thin, then merge the repaired sections back in.
    """
    from writer import draft_content  # local import avoids circular import

    if not check["missing_sections"] and not check["issues"]:
        return draft

    # Re-draft focusing explicitly on the flagged gaps.
    gap_plan = dict(plan)
    gap_plan["sections"] = check["missing_sections"] or plan["sections"]
    gap_plan["assumptions"] = plan["assumptions"] + [
        f"QA flagged issue and this section was regenerated: {i}" for i in check["issues"]
    ]

    repaired = draft_content(user_request, gap_plan)

    existing = {s["heading"]: s for s in draft.get("sections", [])}
    for s in repaired.get("sections", []):
        existing[s["heading"]] = s  # overwrite/add repaired sections

    # Reassemble in original planned order.
    ordered_sections = [existing[h] for h in plan["sections"] if h in existing]
    return {"sections": ordered_sections}
