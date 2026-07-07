"""
Simple in-process conversation memory, keyed by session_id.

This lets the agent handle follow-up requests like "Now make it more formal"
or "Add a budget section" without the caller having to restate the whole
original request. Kept intentionally simple (in-memory dict) since a durable
store (Redis/DB) is an infra concern outside this challenge's scope.
"""
from collections import defaultdict
from typing import List, Dict

_sessions: Dict[str, List[dict]] = defaultdict(list)
MAX_TURNS_KEPT = 6


def add_turn(session_id: str, request: str, doc_type: str, title: str):
    _sessions[session_id].append({"request": request, "doc_type": doc_type, "title": title})
    _sessions[session_id] = _sessions[session_id][-MAX_TURNS_KEPT:]


def get_history(session_id: str) -> List[dict]:
    return _sessions.get(session_id, [])


def build_context_note(session_id: str) -> str:
    """Returns a short text block summarizing prior turns for prompt injection."""
    history = get_history(session_id)
    if not history:
        return ""
    lines = [f'- Previously requested "{h["title"]}" ({h["doc_type"]}) for: "{h["request"]}"' for h in history]
    return "Conversation history (for context on follow-up requests):\n" + "\n".join(lines)
