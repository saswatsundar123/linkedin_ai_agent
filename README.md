# CampusKatha LinkedIn Agentic Manager

An autonomous AI-powered content staging pipeline that researches trending education topics, generates branded posts, drafts tailored engagement replies, and compiles a production-grade simulation dashboard.

Built as a Capstone Project using multi-agent architecture with Google Gemini.

## Architecture

```mermaid
graph LR
    A[Research Agent] --> B[Content Agent]
    B --> C[Engagement Agent]
    C --> D[HTML Feed Preview]
    B --> F[Quality Gate]
    F -->|Fail| B
```

### Agents

| Agent | Role |
|---|---|
| **Research Agent** | Scrapes Google News RSS + education sites, selects content pillar, synthesizes brief via Gemini |
| **Content Agent** | Generates LinkedIn post text with quality gate loop (max 3 attempts), handles image generation with fallback |
| **Engagement Agent** | Reads a set of mock comments and drafts hyper-tailored, professional replies for community management |
| **Orchestrator** | Coordinates the 3-stage pipeline and saves post history |

## Quick Start

### 1. Clone & Install
```bash
git clone https://github.com/saswatsundar123/linkedin_ai_agent.git
cd linkedin_ai_agent
pip install -r requirements.txt
```

### 2. Configure
```bash
cp .env.example .env
# Edit .env with your real values
```

Required environment variables:
- `GEMINI_API_KEY` — Google Gemini API key (for text generation)
- `IMAGE_GEMINI_API_KEY` — Separate Gemini key for image generation
- `FALLBACK_GEMINI_API_KEY` — Backup key to prevent rate limit failures
- `LINKEDIN_ORGANIZATION_SLUG` — Your company page slug or numeric ID (e.g., `117114391`)

### 3. Run Pipeline
```bash
python app.py
```
This will run the entire architecture locally and instantly generate `simulated_feed_preview.html` with your new post and engagement replies!

## Simulated Feed Preview

Rather than posting fragile browser automation, this project embraces an **Enterprise-Grade Staging Workflow**. Running the pipeline generates a local, portable HTML file (`simulated_feed_preview.html`) that simulates a live LinkedIn feed.

It includes:
1. The correctly formatted post text (preserving all spacing)
2. The auto-generated banner image
3. The mock community comments paired with the Engagement Agent's auto-replies.

## Project Structure

```text
.
├── app.py                    # Entry point & HTML Preview Compiler
├── config/
│   └── settings.py           # Environment config loader
├── agents/
│   ├── orchestrator.py       # Pipeline coordinator
│   ├── research_agent.py     # News scraping + topic selection
│   ├── content_agent.py      # Post generation + quality gate
│   └── engagement_agent.py   # Tailored reply generator
├── data/
│   └── mock_comments.json    # Source data for the Engagement Agent
├── ideas.md                  # Content pillars & topic bank
├── post_history.json         # Auto-maintained post log
├── image for fallback/       # Categorized fallback images by pillar
├── .github/workflows/
│   └── run-agent.yml         # CI/CD Workflow (Manual Dispatch)
└── .env.example              # Template for environment variables
```

## Content Strategy

Posts follow a weighted distribution across 7 pillars:
1. **Problem Awareness** (25%) — Pain points in campus communication
2. **Institutional Branding** (20%) — Success stories & best practices
3. **Student Journalism** (15%) — Campus media & editorial culture
4. **CampusKatha Product Education** (15%) — Feature highlights
5. **Founder Journey** (10%) — Behind-the-scenes startup stories
6. **Campus Success Stories** (10%) — Real-world implementations
7. **Future of Campus Communication** (5%) — Trends & predictions

## License

MIT
