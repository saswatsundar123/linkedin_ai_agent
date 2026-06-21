"""
EngagementAgent -- CampusKatha LinkedIn Agentic Manager

Reads a mock timeline of comments/interactions and uses Gemini to draft
hyper-tailored, professional replies that align with CampusKatha's writing
guidelines and brand voice.
"""

import json
import logging
from pathlib import Path

from google import genai
from google.genai import types

from config.settings import Settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

ENGAGEMENT_SYSTEM_PROMPT = """\
You are the professional community manager for CampusKatha -- an edtech
platform that helps educational institutes launch campus newspapers.

Your role is to reply to comments on CampusKatha's LinkedIn posts. Every reply
must follow these strict guidelines:

AUDIENCE: Educational institute administrators, faculty coordinators, directors,
student editors, media clubs.

TONE & RULES:
- Professional, warm, and respectful. Think "senior academic colleague", NOT
  "startup bro".
- Acknowledge the commenter's specific context (their role, institution, or
  concern) before offering insight.
- Keep replies concise: 2-4 sentences max.
- End with a relevant follow-up question or a gentle invitation to continue
  the conversation.
- Reference CampusKatha's expertise naturally ONLY when directly relevant.
  Never force a product mention.

BANNED WORDS: "revolutionary", "disruptive", "game-changing", "cutting-edge",
"unlock", "unleash", "skyrocket", "absolutely", "totally".

BANNED PATTERNS:
- Do NOT start with "Great question!" or "Great point!" or "Love this!".
- Do NOT use more than 1 emoji per reply.
- Do NOT be generic. Each reply must reference something specific from the
  commenter's message.

FORMAT:
Return your reply as plain text. No markdown formatting, no bullet points.
"""

REPLY_USER_TEMPLATE = """\
CONTEXT: The following comment was left on a CampusKatha LinkedIn post about
"{pillar}".

The original post discussed: {post_summary}

COMMENTER:
- Name: {author}
- Role: {role}
- Comment: "{comment}"

Draft a professional reply following the guidelines.
"""

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_MOCK_COMMENTS_PATH = _PROJECT_ROOT / "data" / "mock_comments.json"


class EngagementAgent:
    """Generates tailored professional replies to mock LinkedIn comments."""

    def __init__(self):
        settings = Settings()
        self.api_key: str = settings.gemini_api_key
        self.fallback_api_key: str = getattr(settings, "fallback_gemini_api_key", "")
        self.client = genai.Client(api_key=self.api_key)
        self.fallback_client = (
            genai.Client(api_key=self.fallback_api_key) if self.fallback_api_key else None
        )
        self.text_model: str = "gemini-2.5-flash"

        logger.info("EngagementAgent initialised (model=%s)", self.text_model)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self, content_context: dict) -> list[dict]:
        """Generate replies for every mock comment.

        Parameters
        ----------
        content_context : dict
            Must include ``post_text`` and ``pillar`` from the ContentAgent.

        Returns
        -------
        list[dict]  -- each entry has ``comment`` (original) and ``reply``.
        """
        post_text = content_context.get("post_text", "")
        pillar = content_context.get("pillar", "General")

        # Truncate post text for the prompt context
        post_summary = post_text[:200] + "..." if len(post_text) > 200 else post_text

        comments = self._load_mock_comments()
        if not comments:
            logger.warning("No mock comments found at %s", _MOCK_COMMENTS_PATH)
            return []

        logger.info("Generating engagement replies for %d comments ...", len(comments))

        results: list[dict] = []
        for comment_obj in comments:
            reply = self._generate_reply(comment_obj, pillar, post_summary)
            results.append({
                "id": comment_obj.get("id", ""),
                "author": comment_obj.get("author", "Unknown"),
                "role": comment_obj.get("role", ""),
                "comment": comment_obj.get("text", ""),
                "timestamp": comment_obj.get("timestamp", ""),
                "reply": reply,
            })

        logger.info("EngagementAgent finished -- %d replies generated.", len(results))
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _load_mock_comments(self) -> list[dict]:
        """Load mock comments from the JSON data file."""
        if not _MOCK_COMMENTS_PATH.exists():
            logger.error("Mock comments file missing: %s", _MOCK_COMMENTS_PATH)
            return []
        try:
            return json.loads(_MOCK_COMMENTS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Failed to read mock comments: %s", exc)
            return []

    def _generate_reply(self, comment: dict, pillar: str, post_summary: str) -> str:
        """Call Gemini to draft a single reply."""
        user_prompt = REPLY_USER_TEMPLATE.format(
            pillar=pillar,
            post_summary=post_summary,
            author=comment.get("author", "Unknown"),
            role=comment.get("role", ""),
            comment=comment.get("text", ""),
        )
        return self._call_gemini(ENGAGEMENT_SYSTEM_PROMPT, user_prompt)

    def _call_gemini(self, system: str, user: str, use_fallback: bool = False) -> str:
        """Send a text-generation request with automatic fallback."""
        client = self.fallback_client if use_fallback and self.fallback_client else self.client
        try:
            response = client.models.generate_content(
                model=self.text_model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.7,
                    max_output_tokens=512,
                ),
            )
            return response.text.strip()
        except Exception as exc:
            if not use_fallback and self.fallback_client:
                logger.warning(
                    "Primary key failed, trying fallback. Error: %s", exc
                )
                return self._call_gemini(system, user, use_fallback=True)
            logger.exception("Gemini engagement reply generation failed")
            return "[Reply generation failed -- see logs]"


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )
    agent = EngagementAgent()
    mock_ctx = {"post_text": "Campus newspapers build community.", "pillar": "Student Journalism"}
    replies = agent.run(mock_ctx)
    for r in replies:
        print(f"\n--- {r['author']} ({r['role']}) ---")
        print(f"Comment: {r['comment']}")
        print(f"Reply:   {r['reply']}")
