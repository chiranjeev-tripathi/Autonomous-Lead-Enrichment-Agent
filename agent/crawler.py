"""Fetch pages with a headless browser and reduce them to compact text."""
import asyncio
import re
from urllib import robotparser
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from markdownify import markdownify
from playwright.async_api import Browser, Page

KEYWORDS = ["about", "team", "company", "leadership", "contact", "pricing"]
BLOCK_MARKERS = ["verify you are human", "just a moment", "access denied"]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp")
MAX_PAGES, PAGE_CHARS, TOTAL_CHARS = 6, 4000, 14000


def normalize_domain(value: str) -> str:
    value = value.strip().lower()
    host = urlparse(value if "://" in value else f"https://{value}").netloc
    return host.removeprefix("www.")


def rank_links(links: list[str], domain: str) -> list[str]:
    """Keep same-site links that match a keyword, best keyword first."""
    scored = {}
    for link in links:
        url = link.split("#")[0].split("?")[0].rstrip("/")
        parsed = urlparse(url)
        host = parsed.netloc.lower().removeprefix("www.")
        if host != domain and not host.endswith("." + domain):
            continue
        for rank, word in enumerate(KEYWORDS):
            if word in parsed.path.lower():
                scored[url] = (rank, len(parsed.path))
                break
    return sorted(scored, key=scored.get)


def parse_page(html: str, base_url: str) -> dict:
    """Collect links and emails from the full page, then strip boilerplate."""
    soup = BeautifulSoup(html, "html.parser")
    links = [urljoin(base_url, a["href"]) for a in soup.find_all("a", href=True)]
    mailtos = " ".join(a for a in links if a.startswith("mailto:"))
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    emails = {
        e.lower() for e in EMAIL_RE.findall(soup.get_text(" ") + " " + mailtos)
        if not e.lower().endswith(IMAGE_SUFFIXES)
    }
    linkedin = {u.split("?")[0].rstrip("/") for u in links if "linkedin.com/in/" in u}
    # Keep profile links visible to the LLM so it can match them to names.
    for tag in soup(["svg", "iframe", "nav", "header", "footer", "form", "img"]):
        tag.decompose()
    for a in soup.find_all("a", href=True):
        if "linkedin.com/in/" not in a["href"]:
            a.unwrap()
    text = markdownify(str(soup.body or soup))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return {"links": links, "emails": emails, "linkedin": linkedin, "text": text}


async def load(page: Page, url: str) -> str:
    """Load one page with one retry. Raise on HTTP errors and bot blocks."""
    for attempt in range(2):
        try:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            break
        except Exception:
            if attempt:
                raise
            await asyncio.sleep(2)
    if response and response.status >= 400:
        raise RuntimeError(f"HTTP {response.status}")
    try:
        await page.wait_for_load_state("networkidle", timeout=5000)
    except Exception:
        pass  # Some sites never go idle; use what has rendered.
    title = (await page.title()).lower()
    if any(marker in title for marker in BLOCK_MARKERS):
        raise RuntimeError("blocked by bot protection")
    return await page.content()


async def load_robots(page: Page, domain: str) -> robotparser.RobotFileParser:
    robots = robotparser.RobotFileParser()
    lines: list[str] = []
    try:
        response = await page.request.get(f"https://{domain}/robots.txt", timeout=10000)
        if response.ok:
            lines = (await response.text()).splitlines()
    except Exception:
        pass
    robots.parse(lines)
    return robots


async def crawl(browser: Browser, domain: str) -> dict:
    result = {"pages": [], "errors": [], "emails": set(), "linkedin": set(), "text": ""}
    context = await browser.new_context()
    try:
        page = await context.new_page()
        robots = await load_robots(page, domain)
        queue = [f"https://{domain}"]
        seen: set[str] = set()
        blocks: list[str] = []
        first = True
        while queue and len(result["pages"]) < MAX_PAGES and len(seen) < 12:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            if not robots.can_fetch("*", url):
                result["errors"].append(f"{url}: disallowed by robots.txt")
                continue
            try:
                data = parse_page(await load(page, url), page.url)
                result["pages"].append(url)
                result["emails"] |= data["emails"]
                result["linkedin"] |= data["linkedin"]
                blocks.append(f"SOURCE: {url}\n{data['text'][:PAGE_CHARS]}")
                if first:
                    queue = rank_links(data["links"], domain) or [
                        f"https://{domain}/{word}" for word in KEYWORDS
                    ]
            except Exception as error:
                result["errors"].append(f"{url}: {str(error).splitlines()[0]}")
                if first:
                    queue = [f"https://{domain}/{word}" for word in KEYWORDS]
            first = False
            await asyncio.sleep(1)
        result["text"] = "\n\n".join(blocks)[:TOTAL_CHARS]
    finally:
        await context.close()
    return result
