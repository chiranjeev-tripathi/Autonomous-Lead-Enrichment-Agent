# Autonomous Lead Enrichment Agent

A Python agent that takes company domains, crawls their public websites with a headless browser and extracts structured company information using an LLM.

## Features

- Loads JavaScript-rendered pages with Playwright
- Finds relevant subpages such as about, team, contact and pricing
- Converts HTML to compact markdown to save LLM tokens
- Extracts data with a strict JSON schema (Pydantic + Groq)
- Collects emails directly from page text
- Records errors per site, so one failure does not stop the run
- Logs token usage, with optional cost estimates

## Requirements

- Python 3.10 or newer
- Microsoft Edge (or Playwright's Chromium)
- A Groq API key from https://console.groq.com/keys

## Setup

```bash
git clone https://github.com/chiranjeev-tripathi/Autonomous-Lead-Enrichment-Agent.git
cd Autonomous-Lead-Enrichment-Agent
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your values:

| Variable | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | Yes | Groq API key |
| `LLM_MODEL` | No | Defaults to `openai/gpt-oss-20b` |
| `BROWSER_CHANNEL` | No | Defaults to `msedge` |
| `TAVILY_API_KEY` | No | Enables LinkedIn profile search |
| `LLM_INPUT_PRICE_PER_M` | No | Input price per million tokens |
| `LLM_OUTPUT_PRICE_PER_M` | No | Output price per million tokens |

To use Chromium instead of Edge, run `playwright install chromium` and set `BROWSER_CHANNEL=` (empty).

## Usage

```bash
python main.py --domains postman.com supabase.com vapi.ai --output output.json
```

## Output

Each domain produces:

- Company overview and target audience
- Public contact emails
- Leadership names, roles and LinkedIn URLs, when found
- Data confidence score from 0.0 to 1.0
- Pages crawled, errors and token usage

See [`output.json`](output.json) for a sample run.

## Project Structure

```
├── main.py              # Entry point and orchestration
├── agent/
│   ├── crawler.py       # Browsing, page discovery, HTML cleaning
│   ├── extractor.py     # LLM extraction, search, scoring, cost
│   └── models.py        # Pydantic schemas
├── requirements.txt
├── .env.example
└── output.json
```

## Limitations

- The confidence score measures completeness, not accuracy.
- Some sites do not publish emails or leadership details on the crawled pages.
- Page text is truncated to limit token use.
- Bot protection is reported, not bypassed.
