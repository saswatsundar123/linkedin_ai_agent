# CampusKatha LinkedIn Agentic Manager

An autonomous AI-powered LinkedIn content manager that researches trending education topics, generates branded posts, and publishes them to a company page — all without human intervention.

Built as a Capstone Project using multi-agent architecture with Google Gemini.

## Architecture

```mermaid
graph LR
    A[Research Agent] --> B[Content Agent]
    B --> C{Publisher}
    C -->|Browser Mode| D[Playwright Agent]
    C -->|API Mode| E[LinkedIn API Agent]
    B --> F[Quality Gate]
    F -->|Fail| B
```

### Agents

| Agent | Role |
|---|---|
| **Research Agent** | Scrapes Google News RSS + education sites, selects content pillar, synthesizes brief via Gemini |
| **Content Agent** | Generates LinkedIn post text with quality gate loop (max 3 attempts), handles image generation with fallback |
| **Publisher Agent** | Posts to LinkedIn via Playwright browser automation OR LinkedIn API |
| **Orchestrator** | Coordinates the pipeline and saves post history |

## Quick Start

### 1. Clone & Install
```bash
git clone https://github.com/your-username/campuskatha-linkedin-manager.git
cd campuskatha-linkedin-manager
pip install -r requirements.txt
playwright install --with-deps chromium
```

### 2. Configure
```bash
cp .env.example .env
# Edit .env with your real values
```

Required environment variables:
- `GEMINI_API_KEY` — Google Gemini API key (for text generation)
- `IMAGE_GEMINI_API_KEY` — Separate Gemini key for image generation
- `LINKEDIN_ORGANIZATION_SLUG` — Your company page slug or numeric ID (e.g., `117114391`)

### 3. Authenticate with LinkedIn

**For Browser Mode (default):**
```bash
python login_setup.py
```
This opens a visible browser. Log into LinkedIn manually, then press ENTER. Your session cookies are saved to `linkedin_state.json`.

**For API Mode (if you have LinkedIn API access):**
Set these in `.env`:
```env
PUBLISHER_MODE=api
LINKEDIN_ACCESS_TOKEN=your_oauth2_token
```

### 4. Run
```bash
# Dry run (no actual posting)
python app.py --dry-run

# Live run (visible browser for debugging)
# Set HEADLESS=false in .env first
python app.py

# Production run (headless)
# Set DRY_RUN=false and HEADLESS=true in .env
python app.py
```

## Production Deployment (GitHub Actions)

The included workflow runs the agent daily at **9:00 AM IST**.

### Setup GitHub Secrets

| Secret | Value |
|---|---|
| `GEMINI_API_KEY` | Your primary Gemini API key |
| `FALLBACK_GEMINI_API_KEY` | Backup Gemini API key |
| `IMAGE_GEMINI_API_KEY` | Gemini key for image generation |
| `LINKEDIN_ORGANIZATION_SLUG` | Company page slug or numeric ID |
| `LINKEDIN_STATE_B64` | Base64-encoded `linkedin_state.json` |

To generate `LINKEDIN_STATE_B64` (PowerShell):
```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes('linkedin_state.json'))
```

### Manual Trigger
Go to **Actions** > **CampusKatha Agentic Manager Daily Run** > **Run workflow**

## Project Structure

```
.
├── app.py                    # Entry point
├── config/
│   └── settings.py           # Environment config loader
├── agents/
│   ├── orchestrator.py       # Pipeline coordinator
│   ├── research_agent.py     # News scraping + topic selection
│   ├── content_agent.py      # Post generation + quality gate
│   ├── publisher_agent.py    # Playwright browser publisher
│   └── api_publisher_agent.py # LinkedIn API publisher (alternative)
├── ideas.md                  # Content pillars & topic bank
├── post_history.json         # Auto-maintained post log
├── login_setup.py            # One-time LinkedIn auth setup
├── image for fallback/       # Categorized fallback images by pillar
├── .github/workflows/
│   └── run-agent.yml         # Daily CI/CD pipeline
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
