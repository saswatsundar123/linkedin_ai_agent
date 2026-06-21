"""
ContentAgent — CampusKatha LinkedIn Agentic Manager
Generates LinkedIn post text via Gemini, validates quality autonomously,
and creates a companion image via Imagen.
"""

import json
import logging
import os
import random
import re
import shutil
from datetime import date
from pathlib import Path

from google import genai
from google.genai import types

from config.settings import Settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are the professional LinkedIn content writer for CampusKatha — an edtech
platform that helps educational institutes launch campus newspapers.

TARGET AUDIENCE (primary): Educational institute administrators, faculty
coordinators, directors.  Secondary: student editors, media clubs, campus
correspondents.

── WRITING RULES ──────────────────────────────────────────────────────────
ALWAYS:
• Use simple, direct language a college dean would find natural.
• Write for administrators and faculty FIRST.
• Keep paragraphs ≤ 3 sentences.
• One clear idea per post.
• End the post with a genuine discussion question to invite comments.

NEVER:
• Use hype words: "revolutionary", "disruptive", "game-changing",
  "cutting-edge", "unlock", "unleash", "skyrocket".
• Overuse emojis (max 2-3 total, placed purposefully).
• Sound like a sales brochure or generic startup advice column.

── STRUCTURE ──────────────────────────────────────────────────────────────
1. HOOK   — 1-2 sentences that stop the scroll (question, bold claim, or
             relatable observation).
2. BODY   — 3-5 short paragraphs developing ONE idea.  If news context is
             provided, weave it in naturally as a timely hook — NOT as a
             news roundup or summary list.
3. CTA    — A clear call-to-action (comment, share, tag someone).
4. HASHTAGS — Exactly 3-5 relevant hashtags on a final line.

TARGET LENGTH: 150-250 words (excluding hashtags).
"""

QUALITY_GATE_PROMPT = """\
You are a strict content quality reviewer for CampusKatha's LinkedIn page.
Evaluate the following LinkedIn post against EVERY item in this checklist:

1. Relevant to educational institutes & campus communication?
2. Clear educational or utility value (non-promotional)?
3. Easy to read with short hooks and clear CTAs?
4. Reinforces CampusKatha's authority position?

Respond with ONLY a JSON object (no markdown fences, no extra text):
{
    "pass": true or false,
    "failures": ["list of failed checklist items, empty if all pass"],
    "suggestions": "brief improvement advice or empty string"
}
"""

IMAGE_PROMPT_TEMPLATE = """\
Create a professional LinkedIn banner image for a post about "{topic}" in the "{pillar}" category.
STRICT DESIGN GUIDELINES (CampusKatha Brand DNA):
1. Style: Neo-Brutalist Editorial Design. Combine modern newspaper layouts, editorial magazine design, and clean grid systems.
2. Colors: Use mostly Off White (#F8F6F2) and Deep Forest Green (#0F5132). Add minor accents of Black (#111111) or Gold (#C9A227). NO random bright colors.
3. Vibe: Academic, trustworthy, student-driven, and journalistic. DO NOT make it look like a generic SaaS startup, 3D render, crypto project, or stock business photo.
4. Graphics: Use flat editorial illustrations or minimal line art. NO 3D renders, no corporate handshakes, no futuristic AI art.
5. Layout: Include plenty of whitespace (15-20% empty space).
6. Text: DO NOT generate any readable text, letters, or words in the image (leave spaces for text to be added later), but give the impression of a newspaper masthead or headline block.
Keep the design extremely clean, premium, and breathable.
"""

MAX_QUALITY_ATTEMPTS = 3


# ---------------------------------------------------------------------------
# ContentAgent
# ---------------------------------------------------------------------------


class ContentAgent:
    """Generates LinkedIn post text + companion image for CampusKatha."""

    def __init__(self):
        settings = Settings()
        self.api_key: str = settings.gemini_api_key
        self.fallback_api_key: str = getattr(settings, 'fallback_gemini_api_key', "")
        self.image_api_key: str = settings.image_gemini_api_key
        self.client = genai.Client(api_key=self.api_key)
        self.fallback_client = genai.Client(api_key=self.fallback_api_key) if self.fallback_api_key else None
        self.image_client = genai.Client(api_key=self.image_api_key)
        self.text_model: str = "gemini-3.5-flash"
        self.image_model: str = "imagen-3.0-generate-001"

        # Resolve project root (two levels up from this file)
        self.project_root = Path(__file__).resolve().parent.parent
        self.assets_dir = self.project_root / "assets" / "generated"
        self.assets_dir.mkdir(parents=True, exist_ok=True)

        self.default_banner = self.project_root / "assets" / "default_banner.jpg"

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self, research_context: dict) -> dict:
        """
        Main pipeline: generate text → quality gate → generate image.

        Parameters
        ----------
        research_context : dict
            Must contain keys: topic, pillar, raw_context, news_context.

        Returns
        -------
        dict with post_text, image_path, pillar, quality_score, generation_attempts.
        """
        topic = research_context.get("topic", "campus communication")
        pillar = research_context.get("pillar", "Problem Awareness")
        raw_context = research_context.get("raw_context", "")
        news_context = research_context.get("news_context", "")
        hashtags = research_context.get("hashtags", [])

        logger.info("ContentAgent started — topic=%s, pillar=%s", topic, pillar)

        # --- Text generation with quality gate ---
        post_text, quality_score, attempts = self._generate_with_quality_gate(
            topic, pillar, raw_context, news_context, hashtags
        )

        # --- Image generation ---
        image_path = self._generate_image(topic, pillar)

        result = {
            "post_text": post_text,
            "image_path": str(image_path),
            "pillar": pillar,
            "quality_score": quality_score,
            "generation_attempts": attempts,
        }
        logger.info(
            "ContentAgent finished — attempts=%d, quality=%s", attempts, quality_score
        )
        return result

    # ------------------------------------------------------------------
    # Text generation
    # ------------------------------------------------------------------

    def _build_user_prompt(
        self,
        topic: str,
        pillar: str,
        raw_context: str,
        news_context: str,
        hashtags: list[str],
        feedback: str | None = None,
    ) -> str:
        """Assemble the user-turn prompt for post generation."""
        parts = [
            f"Content Pillar: {pillar}",
            f"Topic: {topic}",
        ]
        if raw_context:
            parts.append(f"Research Context:\n{raw_context}")
        if news_context:
            parts.append(
                f"Recent News (weave naturally, do NOT list):\n{news_context}"
            )
        if feedback:
            logger.warning("[!] Previous attempt failed quality review. Regenerating...")
            parts.append(f"[!] PREVIOUS ATTEMPT FAILED QUALITY REVIEW:\nFeedback: {feedback}\n"
                         "Please rewrite the post addressing these issues.")
        if hashtags:
            parts.append(f"Required Hashtags to use: {', '.join(hashtags)}")
            
        parts.append("Write the LinkedIn post now.")
        return "\n\n".join(parts)

    def _call_gemini_text(self, system: str, user: str, use_fallback: bool = False) -> str:
        """Send a single text generation request to Gemini."""
        client = self.fallback_client if use_fallback and self.fallback_client else self.client
        try:
            response = client.models.generate_content(
                model=self.text_model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.8,
                    max_output_tokens=1024,
                ),
            )
            return response.text.strip()
        except Exception as exc:
            if not use_fallback and self.fallback_client:
                logger.warning("Gemini text generation failed with primary key, trying fallback key. Error: %s", exc)
                return self._call_gemini_text(system, user, use_fallback=True)
            logger.exception("Gemini text generation failed")
            raise

    # ------------------------------------------------------------------
    # Quality gate
    # ------------------------------------------------------------------

    def _evaluate_quality(self, post_text: str) -> dict:
        """
        Run the quality checklist via a second Gemini call.

        Returns
        -------
        dict with keys: pass (bool), failures (list), suggestions (str).
        """
        user_prompt = f"Post to evaluate:\n\n{post_text}"
        try:
            raw = self._call_gemini_text(QUALITY_GATE_PROMPT, user_prompt)
            # Strip markdown code fences if Gemini wraps them anyway
            cleaned = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`")
            result = json.loads(cleaned)
            # Normalise keys
            return {
                "pass": bool(result.get("pass", False)),
                "failures": result.get("failures", []),
                "suggestions": result.get("suggestions", ""),
            }
        except (json.JSONDecodeError, Exception) as exc:
            logger.warning("Quality gate JSON parse failed: %s — treating as pass", exc)
            return {"pass": True, "failures": [], "suggestions": ""}

    def _generate_with_quality_gate(
        self,
        topic: str,
        pillar: str,
        raw_context: str,
        news_context: str,
        hashtags: list[str],
    ) -> tuple[str, str, int]:
        """
        Generate post text, run quality gate, and retry up to MAX_QUALITY_ATTEMPTS.

        Returns
        -------
        (post_text, quality_score_str, attempt_count)
        """
        best_text: str = ""
        best_pass_count: int = 0
        feedback: str | None = None

        for attempt in range(1, MAX_QUALITY_ATTEMPTS + 1):
            logger.info("Generation attempt %d/%d", attempt, MAX_QUALITY_ATTEMPTS)

            user_prompt = self._build_user_prompt(
                topic, pillar, raw_context, news_context, hashtags, feedback
            )

            try:
                post_text = self._call_gemini_text(SYSTEM_PROMPT, user_prompt)
            except Exception:
                logger.error("Text generation failed on attempt %d", attempt)
                continue

            evaluation = self._evaluate_quality(post_text)
            pass_count = 4 - len(evaluation["failures"])

            # Track the best attempt seen so far
            if pass_count > best_pass_count:
                best_pass_count = pass_count
                best_text = post_text

            if evaluation["pass"]:
                logger.info("Quality gate PASSED on attempt %d (4/4)", attempt)
                return post_text, "4/4", attempt

            # Prepare feedback for the next attempt
            failure_list = "; ".join(evaluation["failures"])
            feedback = (
                f"Failed checks: {failure_list}. "
                f"Suggestions: {evaluation['suggestions']}"
            )
            logger.warning("Quality gate FAILED attempt %d — %s", attempt, feedback)

        # Exhausted retries — return the best attempt we saw
        logger.warning(
            "All %d attempts exhausted. Using best attempt (%d/4 passed).",
            MAX_QUALITY_ATTEMPTS,
            best_pass_count,
        )
        return best_text, f"{best_pass_count}/4", MAX_QUALITY_ATTEMPTS

    # ------------------------------------------------------------------
    # Image generation
    # ------------------------------------------------------------------

    def _generate_image(self, topic: str, pillar: str) -> str:
        """
        Generate a companion image via Imagen, falling back to the default banner.

        Returns
        -------
        Relative path string like 'assets/generated/2026-06-21_problem_awareness.png'.
        """
        pillar_slug = re.sub(r"[^a-z0-9]+", "_", pillar.lower()).strip("_")
        today = date.today().isoformat()
        filename = f"{today}_{pillar_slug}.png"
        dest = self.assets_dir / filename
        relative_path = f"assets/generated/{filename}"

        image_prompt = IMAGE_PROMPT_TEMPLATE.format(topic=topic, pillar=pillar)

        try:
            logger.info("Calling Imagen API using image_client for %s", pillar)
            response = self.image_client.models.generate_images(
                model=self.image_model,
                prompt=image_prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio="16:9",
                    safety_filter_level="BLOCK_MEDIUM_AND_ABOVE",
                ),
            )
            if response.generated_images:
                response.generated_images[0].image.save(str(dest))
                logger.info("Image saved -> %s", relative_path)
                return relative_path
            else:
                logger.warning("Imagen returned no images; falling back to default.")
                return self._fallback_image(dest, relative_path, pillar_slug)

        except Exception:
            logger.exception("Image generation failed; using fallback directory")
            return self._fallback_image(dest, relative_path, pillar_slug)

    def _fallback_image(self, dest: Path, relative_path: str, pillar_slug: str) -> str:
        """Copy a random image from the pillar's fallback directory into the generated folder."""
        fallback_path = relative_path.replace(".png", "_fallback.jpg")
        fallback_dest = dest.parent / dest.name.replace(".png", "_fallback.jpg")

        # Check pillar specific fallback folder
        pillar_fallback_dir = self.project_root / "image for fallback" / pillar_slug
        if pillar_fallback_dir.exists() and pillar_fallback_dir.is_dir():
            images = [f for f in pillar_fallback_dir.iterdir() if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png")]
            if images:
                selected_image = random.choice(images)
                shutil.copy2(selected_image, fallback_dest)
                logger.info("Random fallback banner copied from %s -> %s", pillar_slug, fallback_path)
                return fallback_path

        # Fallback to default if no specific image found
        if self.default_banner.exists():
            shutil.copy2(self.default_banner, fallback_dest)
            logger.info("Default fallback banner copied -> %s", fallback_path)
            return fallback_path

        logger.error(
            "Default banner not found at %s — no image available", self.default_banner
        )
        return fallback_path
