"""
ResearchAgent — Reads ideas.md, selects a content pillar probabilistically,
scrapes live news context, and synthesizes a structured research brief via
Gemini 2.5 Flash for the Content Creator Agent.
"""

import json
import logging
import random
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from google import genai

from config.settings import Settings


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_IDEAS_PATH = _PROJECT_ROOT / "ideas.md"
_POST_HISTORY_PATH = _PROJECT_ROOT / "post_history.json"

_GOOGLE_NEWS_RSS = (
    "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
)

_FALLBACK_NEWS_SOURCES = [
    "https://www.ndtv.com/education",
    "https://indianexpress.com/section/education/",
    "https://www.hindustantimes.com/education",
]

_REQUEST_TIMEOUT = 15  # seconds
_MAX_HEADLINES = 10
_DEDUP_WINDOW_DAYS = 30

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)


# ---------------------------------------------------------------------------
# Pillar dataclass-style container
# ---------------------------------------------------------------------------

class Pillar:
    """Holds parsed metadata for a single content pillar."""

    def __init__(
        self,
        name: str,
        weight: float,
        description: str,
        topic_prompts: list[str],
        news_keywords: list[str],
        hashtags: list[str],
    ):
        self.name = name
        self.weight = weight
        self.description = description
        self.topic_prompts = topic_prompts
        self.news_keywords = news_keywords
        self.hashtags = hashtags

    def __repr__(self) -> str:
        return f"Pillar(name={self.name!r}, weight={self.weight})"


# ---------------------------------------------------------------------------
# ResearchAgent
# ---------------------------------------------------------------------------

class ResearchAgent:
    """Selects a content pillar, gathers live news context, and produces a
    structured research brief for downstream content generation.

    Usage
    -----
    >>> agent = ResearchAgent()
    >>> brief = agent.run()
    >>> print(brief["topic"])
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.pillars: list[Pillar] = []
        self._parse_ideas()

    # ------------------------------------------------------------------
    # ideas.md parser
    # ------------------------------------------------------------------

    def _parse_ideas(self) -> None:
        """Parse ideas.md into a list of Pillar objects."""
        if not _IDEAS_PATH.exists():
            raise FileNotFoundError(
                f"ideas.md not found at {_IDEAS_PATH}. "
                "Ensure the file exists in the project root."
            )

        text = _IDEAS_PATH.read_text(encoding="utf-8")

        # Split by H3 headers that look like pillar definitions:
        # ### 1. Problem Awareness (25%)
        pillar_pattern = re.compile(
            r"^### \d+\.\s+(.+?)\s*\((\d+)%\)",
            re.MULTILINE,
        )
        matches = list(pillar_pattern.finditer(text))

        for idx, match in enumerate(matches):
            name = match.group(1).strip()
            weight = int(match.group(2)) / 100.0

            # Slice section text until the next pillar header (or end)
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            section = text[start:end]

            # Extract description (text before **Topic Prompts:**)
            desc_match = re.search(r"^(.+?)(?=\*\*Topic Prompts)", section, re.DOTALL)
            description = desc_match.group(1).strip() if desc_match else ""

            # Extract numbered topic prompts
            topic_prompts = re.findall(
                r'^\d+\.\s+"(.+?)"', section, re.MULTILINE
            )

            # Extract news scraping keywords (lines starting with - `)
            news_keywords = re.findall(
                r"^-\s+`(.+?)`", section, re.MULTILINE
            )

            # Extract hashtags
            hashtags = re.findall(r"`(#\w+)`", section)

            self.pillars.append(
                Pillar(
                    name=name,
                    weight=weight,
                    description=description,
                    topic_prompts=topic_prompts,
                    news_keywords=news_keywords,
                    hashtags=hashtags,
                )
            )

        if not self.pillars:
            raise ValueError(
                "No content pillars parsed from ideas.md. "
                "Check that the file follows the expected H3 header format."
            )

    # ------------------------------------------------------------------
    # Pillar selection (weighted random)
    # ------------------------------------------------------------------

    def _select_pillar(self) -> Pillar:
        """Pick a pillar using the distribution weights from ideas.md."""
        weights = [p.weight for p in self.pillars]
        return random.choices(self.pillars, weights=weights, k=1)[0]

    # ------------------------------------------------------------------
    # News scraping
    # ------------------------------------------------------------------

    def _fetch_google_news_rss(self, query: str) -> list[dict[str, str]]:
        """Fetch headlines from Google News RSS for a given query string."""
        headlines: list[dict[str, str]] = []
        url = _GOOGLE_NEWS_RSS.format(query=requests.utils.quote(query))
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": _USER_AGENT},
                timeout=_REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            for item in root.iter("item"):
                title_el = item.find("title")
                link_el = item.find("link")
                pub_date_el = item.find("pubDate")
                if title_el is not None and title_el.text:
                    headlines.append(
                        {
                            "title": title_el.text.strip(),
                            "link": link_el.text.strip() if link_el is not None and link_el.text else "",
                            "published": pub_date_el.text.strip() if pub_date_el is not None and pub_date_el.text else "",
                        }
                    )
                if len(headlines) >= _MAX_HEADLINES:
                    break
        except Exception:
            # Silently degrade — caller handles empty results
            pass
        return headlines

    def _fetch_fallback_headlines(self) -> list[dict[str, str]]:
        """Scrape headlines from fallback education news sites."""
        headlines: list[dict[str, str]] = []
        for site_url in _FALLBACK_NEWS_SOURCES:
            try:
                resp = requests.get(
                    site_url,
                    headers={"User-Agent": _USER_AGENT},
                    timeout=_REQUEST_TIMEOUT,
                )
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")

                # Generic headline extraction: look for common patterns
                for tag in soup.find_all(["h2", "h3", "h4"], limit=5):
                    link_tag = tag.find("a")
                    title_text = tag.get_text(strip=True)
                    href = ""
                    if link_tag and link_tag.get("href"):
                        href = link_tag["href"]
                        if href.startswith("/"):
                            # Build absolute URL
                            from urllib.parse import urljoin
                            href = urljoin(site_url, href)
                    if title_text and len(title_text) > 15:
                        headlines.append(
                            {
                                "title": title_text,
                                "link": href,
                                "published": "",
                            }
                        )
                    if len(headlines) >= _MAX_HEADLINES:
                        break
            except Exception:
                continue
            if len(headlines) >= _MAX_HEADLINES:
                break
        return headlines

    def _gather_news(self, pillar: Pillar) -> list[dict[str, str]]:
        """Try Google News RSS for each keyword; fall back to site scraping."""
        all_headlines: list[dict[str, str]] = []

        for keyword in pillar.news_keywords:
            results = self._fetch_google_news_rss(keyword)
            all_headlines.extend(results)
            if len(all_headlines) >= _MAX_HEADLINES:
                break

        # Deduplicate by title
        seen_titles: set[str] = set()
        unique: list[dict[str, str]] = []
        for h in all_headlines:
            norm = h["title"].lower().strip()
            if norm not in seen_titles:
                seen_titles.add(norm)
                unique.append(h)

        # If RSS yielded nothing, try fallback scraping
        if not unique:
            unique = self._fetch_fallback_headlines()

        return unique[:_MAX_HEADLINES]

    # ------------------------------------------------------------------
    # Deduplication against post history
    # ------------------------------------------------------------------

    def _load_recent_topics(self) -> list[str]:
        """Return topic strings from the last 30 days of post_history.json."""
        if not _POST_HISTORY_PATH.exists():
            return []
        try:
            history = json.loads(_POST_HISTORY_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(days=_DEDUP_WINDOW_DAYS)
        recent: list[str] = []
        for entry in history:
            ts_str = entry.get("timestamp", "")
            try:
                ts = datetime.fromisoformat(ts_str)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                # Can't parse — include it conservatively
                recent.append(entry.get("topic", ""))
                continue
            if ts >= cutoff:
                recent.append(entry.get("topic", ""))
        return [t for t in recent if t]

    # ------------------------------------------------------------------
    # Gemini synthesis
    # ------------------------------------------------------------------

    def _synthesize_brief(
        self,
        pillar: Pillar,
        seed_topic: str,
        headlines: list[dict[str, str]],
        recent_topics: list[str],
    ) -> str:
        """Use Gemini to create a focused research brief from seed + news."""
        headlines_text = "\n".join(
            f"- {h['title']}" + (f" ({h['link']})" if h.get("link") else "")
            for h in headlines
        )
        if not headlines_text:
            headlines_text = "(No live news headlines available today.)"

        recent_text = "\n".join(f"- {t}" for t in recent_topics) if recent_topics else "(None)"

        prompt = f"""You are a LinkedIn content research assistant for CampusKatha, 
a platform that helps educational institutes run campus newspapers.

CONTENT PILLAR: {pillar.name}
PILLAR DESCRIPTION: {pillar.description}
SEED TOPIC IDEA: {seed_topic}

RECENT LIVE NEWS HEADLINES (India education sector):
{headlines_text}

TOPICS ALREADY POSTED IN LAST 30 DAYS (avoid repeating):
{recent_text}

YOUR TASK:
1. Combine the seed topic idea with any relevant news headlines to create a
   timely, specific angle for a LinkedIn post.
2. Write a structured research brief with:
   - **Refined Topic**: A clear, specific post topic (1 sentence)
   - **Key Angle**: The unique perspective or hook (2-3 sentences)
   - **Supporting Context**: Relevant facts, statistics, or news references (3-5 bullet points)
   - **Suggested Opening Hook**: A strong first line for the post (1 sentence)
   - **Target Reader Reaction**: What the reader should think/feel/do after reading

RULES:
- Write for educational institute administrators and faculty, not consumers.
- Keep language simple and direct. No jargon or buzzwords.
- Do NOT repeat any topic from the "already posted" list.
- If no news headlines are relevant, rely solely on the seed topic.
"""

        try:
            client = genai.Client(api_key=self.settings.gemini_api_key)
            fallback_client = genai.Client(api_key=self.settings.fallback_gemini_api_key) if getattr(self.settings, 'fallback_gemini_api_key', None) else None
            
            try:
                response = client.models.generate_content(
                    model="gemini-3.5-flash",
                    contents=prompt,
                )
            except Exception as exc:
                if fallback_client:
                    response = fallback_client.models.generate_content(
                        model="gemini-3.5-flash",
                        contents=prompt,
                    )
                else:
                    raise exc

            return response.text or "(Gemini returned empty response)"
        except Exception as exc:
            return (
                f"(Gemini synthesis unavailable: {exc})\n\n"
                f"Fallback — use seed topic directly:\n{seed_topic}"
            )

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def run(self) -> dict[str, Any]:
        """Execute the full research pipeline and return a structured brief.

        Returns
        -------
        dict with keys:
            topic       – The refined topic string
            pillar      – Name of the selected content pillar
            raw_context – The seed topic prompt from ideas.md
            news_context– Gemini-synthesized research brief
            source_headlines – List of headline dicts from news scraping
            timestamp   – ISO-8601 timestamp of this research run
        """
        # 1. Select pillar probabilistically
        pillar = self._select_pillar()

        # 2. Pick a random seed topic from the pillar
        if pillar.topic_prompts:
            seed_topic = random.choice(pillar.topic_prompts)
        else:
            seed_topic = f"General topic about {pillar.name}: {pillar.description}"

        # 3. Gather live news
        headlines = self._gather_news(pillar)

        # 4. Load recent post history for deduplication
        recent_topics = self._load_recent_topics()

        # 5. Synthesize via Gemini
        brief = self._synthesize_brief(pillar, seed_topic, headlines, recent_topics)

        # 6. Extract refined topic from the brief (first line after "Refined Topic")
        refined_match = re.search(
            r"\*\*Refined Topic\*\*:?\s*(.+)", brief
        )
        refined_topic = (
            refined_match.group(1).strip() if refined_match else seed_topic
        )

        timestamp = datetime.now(timezone.utc).isoformat()

        return {
            "topic": refined_topic,
            "pillar": pillar.name,
            "raw_context": seed_topic,
            "news_context": brief,
            "source_headlines": headlines,
            "hashtags": pillar.hashtags,
            "timestamp": timestamp,
        }


# ---------------------------------------------------------------------------
# CLI entry point for standalone testing
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("  CampusKatha Research Agent — Standalone Run")
    print("=" * 60)

    agent = ResearchAgent()
    result = agent.run()

    print(f"\n[Pillar] : {result['pillar']}")
    print(f"> Topic: {result['topic']}")
    print(f"- Pillar: {result['pillar']}")
    print(f"* Context length: {len(result['raw_context'])} chars")
    
    if result.get('source_headlines'):
        print("\nNews Headlines Found:")
        for h in result['source_headlines']:
            print(f"  * {h['title']}")
    print(f"\n--- Synthesized Brief ---\n{result['news_context']}")
    print(f"\n--- Hashtags ---\n{', '.join(result.get('hashtags', []))}")
    print("=" * 60)
