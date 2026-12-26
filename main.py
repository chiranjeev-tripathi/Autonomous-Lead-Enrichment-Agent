"""Autonomous lead enrichment agent: command line entry point."""
import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq
from playwright.async_api import async_playwright

from agent.crawler import crawl, normalize_domain
from agent.extractor import confidence, cost, extract, find_linkedin

DEFAULT_DOMAINS = ["postman.com", "supabase.com", "vapi.ai"]
log = logging.getLogger("lead-agent")


async def process(browser, client: Groq, domain: str) -> dict:
    result = {"domain": domain, "status": "failed", "data": None,
              "data_confidence_score": 0.0, "pages_crawled": [], "errors": [],
              "usage": None}
    try:
        site = await asyncio.wait_for(crawl(browser, domain), timeout=150)
        result["pages_crawled"] = site["pages"]
        result["errors"] = site["errors"]
        if not site["text"].strip():
            result["errors"].append("no content could be crawled")
            return result

        data, usage = await asyncio.to_thread(extract, client, domain, site["text"])
        result["usage"] = {**usage, "estimated_cost_usd": cost(usage)}

        # Keep only emails and profile links that were really on the site.
        data.contact_emails = sorted(site["emails"])
        for leader in data.leadership:
            if leader.linkedin_url:
                url = leader.linkedin_url.split("?")[0].rstrip("/")
                leader.linkedin_url = url if url in site["linkedin"] else None
            if not leader.linkedin_url:
                try:
                    leader.linkedin_url = await asyncio.to_thread(
                        find_linkedin, leader, domain.split(".")[0])
                except Exception as error:
                    result["errors"].append(f"search: {error}")

        result["data"] = data.model_dump()
        result["data_confidence_score"] = confidence(data)
        result["status"] = "partial" if result["errors"] else "success"
    except Exception as error:
        result["errors"].append(f"{type(error).__name__}: {error}")
    return result


async def run(domains: list[str], output: Path) -> None:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key.startswith("gsk_"):
        sys.exit("GROQ_API_KEY is missing or not a Groq key (it starts with gsk_).")
    client = Groq(api_key=key, max_retries=5, timeout=60)
    results = []
    async with async_playwright() as playwright:
        channel = os.getenv("BROWSER_CHANNEL", "msedge") or None
        browser = await playwright.chromium.launch(channel=channel, headless=True)
        try:
            for domain in domains:
                log.info("Processing %s", domain)
                result = await process(browser, client, normalize_domain(domain))
                results.append(result)
                output.write_text(json.dumps(results, indent=2, ensure_ascii=False),
                                  encoding="utf-8")
                log.info("%s: %s %s", domain, result["status"], result["errors"][-1:])
        finally:
            await browser.close()
    log.info("Saved %s", output.resolve())


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich company domains.")
    parser.add_argument("--domains", nargs="+", default=DEFAULT_DOMAINS)
    parser.add_argument("--output", type=Path, default=Path("output.json"))
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name(".env"), override=True, encoding="utf-8-sig")
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    asyncio.run(run(args.domains, args.output))


if __name__ == "__main__":
    main()
