"""
CampusKatha LinkedIn Agentic Manager -- Entry Point

Runs the full pipeline (Research -> Content -> Engagement) and compiles
a self-contained HTML preview dashboard: simulated_feed_preview.html
"""

import base64
import html
import logging
import mimetypes
import sys
from datetime import datetime
from pathlib import Path

from config.settings import Settings
from agents.orchestrator import OrchestratorAgent

_PROJECT_ROOT = Path(__file__).resolve().parent


def _embed_image_base64(image_path: str) -> str:
    """Convert a local image file to an inline base64 data URI.

    Returns a placeholder SVG if the file doesn't exist.
    """
    resolved = _PROJECT_ROOT / image_path
    if not resolved.exists():
        # Return a placeholder
        return (
            "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
            "width='800' height='450' viewBox='0 0 800 450'%3E"
            "%3Crect width='800' height='450' fill='%230F5132'/%3E"
            "%3Ctext x='400' y='225' font-family='Inter,sans-serif' "
            "font-size='24' fill='%23F8F6F2' text-anchor='middle' "
            "dominant-baseline='middle'%3EImage Asset%3C/text%3E%3C/svg%3E"
        )
    mime = mimetypes.guess_type(str(resolved))[0] or "image/png"
    data = base64.b64encode(resolved.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def _build_engagement_html(replies: list[dict]) -> str:
    """Generate the engagement replies section of the dashboard."""
    if not replies:
        return '<p class="empty-state">No engagement replies generated.</p>'

    cards = []
    for r in replies:
        author = html.escape(r.get("author", "Unknown"))
        role = html.escape(r.get("role", ""))
        comment = html.escape(r.get("comment", ""))
        reply = html.escape(r.get("reply", ""))
        ts = html.escape(r.get("timestamp", ""))
        initials = "".join(w[0] for w in author.split() if w)[:2].upper()

        cards.append(f"""
        <div class="comment-card">
          <div class="comment-header">
            <div class="avatar">{initials}</div>
            <div class="comment-meta">
              <span class="comment-author">{author}</span>
              <span class="comment-role">{role}</span>
              <span class="comment-time">{ts}</span>
            </div>
          </div>
          <div class="comment-body">{comment}</div>
          <div class="reply-block">
            <div class="reply-label">CampusKatha Reply</div>
            <div class="reply-body">{reply}</div>
          </div>
        </div>""")

    return "\n".join(cards)


def _compile_preview_html(pipeline_output: dict) -> str:
    """Compile a self-contained, lightweight HTML preview."""
    content = pipeline_output.get("content_ctx", {})
    replies = pipeline_output.get("engagement_replies", [])

    post_text = html.escape(content.get("post_text", ""))
    image_path = content.get("image_path", "")
    image_data_uri = _embed_image_base64(image_path)
    timestamp = datetime.now().strftime("%B %d, %Y at %I:%M %p IST")
    engagement_html = _build_engagement_html(replies)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CampusKatha -- Feed Preview</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg: #f3f2ef; --surface: #ffffff;
    --border: #e0dfdc; --text: #000000; --text-muted: #666666;
    --green: #0F5132; --gold: #C9A227; --cream: #F8F6F2;
    --link: #0a66c2;
  }}
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{
    font-family: 'Inter', -apple-system, sans-serif;
    background: var(--bg); color: var(--text);
    line-height: 1.5; min-height: 100vh;
    padding-top: 24px; padding-bottom: 40px;
  }}
  .container {{ max-width: 600px; margin: 0 auto; padding: 0 16px; }}
  
  .header {{
    text-align: center; margin-bottom: 24px;
  }}
  .header h1 {{ font-size: 20px; color: var(--green); }}
  .header p {{ font-size: 13px; color: var(--text-muted); margin-top: 4px; }}

  /* --- Post Preview --- */
  .post-preview {{ 
    background: var(--surface); border-radius: 8px; 
    overflow: hidden; border: 1px solid var(--border);
    margin-bottom: 24px;
  }}
  .post-header {{
    display: flex; align-items: center; gap: 12px; padding: 16px;
  }}
  .post-avatar {{
    width: 48px; height: 48px; border-radius: 50%;
    background: var(--green); display: flex; align-items: center;
    justify-content: center; font-weight: 700; font-size: 18px;
    color: var(--cream); flex-shrink: 0;
  }}
  .post-author-name {{ font-weight: 600; font-size: 14px; color: var(--text); }}
  .post-author-tagline {{ font-size: 12px; color: var(--text-muted); }}
  .post-time {{ font-size: 12px; color: var(--text-muted); }}
  .post-body {{
    padding: 0 16px 16px; font-size: 14px;
    color: var(--text);
    white-space: pre-wrap;
    word-wrap: break-word;
  }}
  .post-image {{ width: 100%; height: auto; display: block; }}
  .post-actions {{
    display: flex; gap: 24px; padding: 12px 16px;
    border-top: 1px solid var(--border); color: var(--text-muted); 
    font-size: 14px; font-weight: 600;
  }}

  /* --- Comments --- */
  .comments-section {{
    background: var(--surface); border-radius: 8px;
    border: 1px solid var(--border); padding: 16px;
  }}
  .comments-title {{ font-size: 16px; font-weight: 600; margin-bottom: 16px; }}
  
  .comment-card {{ margin-bottom: 24px; }}
  .comment-card:last-child {{ margin-bottom: 0; }}
  .comment-header {{ display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }}
  .avatar {{
    width: 32px; height: 32px; border-radius: 50%;
    background: #e0e0e0; display: flex; align-items: center;
    justify-content: center; font-weight: 600; font-size: 12px;
    color: #666; flex-shrink: 0;
  }}
  .comment-meta {{ display: flex; flex-direction: column; }}
  .comment-author {{ font-weight: 600; font-size: 13px; color: var(--text); }}
  .comment-role {{ font-size: 12px; color: var(--text-muted); }}
  .comment-body {{ font-size: 13px; color: var(--text); padding-left: 40px; margin-bottom: 8px; }}
  
  .reply-block {{
    background: var(--bg); border-radius: 0 8px 8px 8px; 
    padding: 12px; margin-left: 40px; border-left: 3px solid var(--green);
  }}
  .reply-label {{
    font-size: 11px; font-weight: 600; color: var(--green);
    margin-bottom: 4px; display: flex; align-items: center; gap: 4px;
  }}
  .reply-body {{ font-size: 13px; color: var(--text); }}
</style>
</head>
<body>

<div class="container">
  <div class="header">
    <h1>CampusKatha Preview</h1>
    <p>Generated: {timestamp}</p>
  </div>

  <div class="post-preview">
    <div class="post-header">
      <div class="post-avatar">CK</div>
      <div>
        <div class="post-author-name">CampusKatha</div>
        <div class="post-author-tagline">Helping institutes launch campus newspapers</div>
        <div class="post-time">Just now</div>
      </div>
    </div>
    <div class="post-body">{post_text}</div>
    <img src="{image_data_uri}" alt="Post banner" class="post-image">
    <div class="post-actions">
      <span>Like</span><span>Comment</span><span>Repost</span><span>Send</span>
    </div>
  </div>

  <div class="comments-section">
    <div class="comments-title">Engagement Replies ({len(replies)})</div>
    {engagement_html}
  </div>
</div>

</body>
</html>"""


def main():
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    logger = logging.getLogger("app")

    try:
        settings = Settings()
        settings.display()

        logger.info("Starting CampusKatha Agentic Pipeline ...")
        orchestrator = OrchestratorAgent(settings=settings)
        result = orchestrator.run()

        if "error" in result:
            logger.error("Pipeline returned an error: %s", result["error"])
            sys.exit(1)

        # -- Compile preview dashboard --
        logger.info("[COMPILE] Building simulated_feed_preview.html ...")
        html_content = _compile_preview_html(result)

        output_path = _PROJECT_ROOT / "simulated_feed_preview.html"
        output_path.write_text(html_content, encoding="utf-8")
        logger.info("Preview dashboard saved -> %s", output_path)

        logger.info("=" * 60)
        logger.info("  DONE. Open simulated_feed_preview.html to review.")
        logger.info("=" * 60)

    except Exception as e:
        logger.error("Fatal error during execution: %s", e, exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
