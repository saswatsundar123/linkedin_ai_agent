"""
OrchestratorAgent -- Central coordinator for the CampusKatha Agentic Manager.
Executes the pipeline: Research -> Content -> Engagement, logs history,
and compiles the self-contained HTML preview dashboard.
"""

import json
import logging
from datetime import datetime
from pathlib import Path

from config.settings import Settings
from agents.research_agent import ResearchAgent
from agents.content_agent import ContentAgent
from agents.engagement_agent import EngagementAgent

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_HISTORY_FILE = _PROJECT_ROOT / "post_history.json"


class OrchestratorAgent:
    """Coordinates the Research -> Content -> Engagement pipeline."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.research_agent = ResearchAgent(settings=self.settings)
        self.content_agent = ContentAgent()
        self.engagement_agent = EngagementAgent()

    def run(self) -> dict:
        """Run the full pipeline and return compiled context.

        Returns
        -------
        dict with research_ctx, content_ctx, engagement_replies, and metadata.
        """
        logger.info("=" * 60)
        logger.info("  CampusKatha Orchestrator Pipeline Started")
        logger.info("=" * 60)

        # -- Stage 1: Research --
        logger.info("[STAGE 1] Research ...")
        try:
            research_ctx = self.research_agent.run()
            logger.info(
                "Research complete: Pillar='%s', Topic='%s'",
                research_ctx.get("pillar"),
                research_ctx.get("topic"),
            )
        except Exception as e:
            logger.exception("Pipeline failed at Research stage: %s", e)
            return {"error": f"Research failed: {e}"}

        # -- Stage 2: Content Generation --
        logger.info("[STAGE 2] Content Generation ...")
        try:
            content_ctx = self.content_agent.run(research_ctx)
            logger.info(
                "Content complete: Quality='%s', Attempts=%d",
                content_ctx.get("quality_score"),
                content_ctx.get("generation_attempts", 0),
            )
        except Exception as e:
            logger.exception("Pipeline failed at Content stage: %s", e)
            return {"error": f"Content generation failed: {e}"}

        # -- Stage 3: Engagement Reply Generation --
        logger.info("[STAGE 3] Engagement Replies ...")
        try:
            engagement_replies = self.engagement_agent.run(content_ctx)
            logger.info(
                "Engagement complete: %d replies generated.",
                len(engagement_replies),
            )
        except Exception as e:
            logger.exception("Pipeline failed at Engagement stage: %s", e)
            engagement_replies = []

        # -- Stage 4: Save History --
        logger.info("[STAGE 4] Saving History ...")
        self._append_history({
            "date": datetime.now().strftime("%Y-%m-%d"),
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pillar": research_ctx.get("pillar", ""),
            "topic": research_ctx.get("topic", ""),
            "news_hook": "Used" if research_ctx.get("source_headlines") else "None",
            "post_text_preview": content_ctx.get("post_text", "")[:100] + "...",
            "image_path": content_ctx.get("image_path", ""),
            "quality_score": content_ctx.get("quality_score", ""),
            "engagement_replies_count": len(engagement_replies),
        })

        logger.info("=" * 60)
        logger.info("  CampusKatha Orchestrator Pipeline Finished Successfully")
        logger.info("=" * 60)

        return {
            "research_ctx": research_ctx,
            "content_ctx": content_ctx,
            "engagement_replies": engagement_replies,
        }

    # ------------------------------------------------------------------
    # History persistence
    # ------------------------------------------------------------------

    def _append_history(self, record: dict) -> None:
        """Append a run record to post_history.json."""
        history = []
        if _HISTORY_FILE.exists():
            try:
                history = json.loads(_HISTORY_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                logger.warning("Could not read post_history.json, starting fresh.")

        history.append(record)

        try:
            _HISTORY_FILE.write_text(
                json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            logger.info("History record appended successfully.")
        except Exception as e:
            logger.error("Failed to write to post_history.json: %s", e)
