import asyncio
import json
import random
import time
import sys
from dataclasses import dataclass
from typing import Optional, Dict, Any, Tuple
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests  # alt
from camoufox.async_api import AsyncCamoufox

@dataclass
class FetchResult:
    url: str
    status: int
    final_url: str
    html: str
    headers: Dict[str, str]
    via: str 

# expansion for rotating proxies 
@dataclass
class Proxy:
    user: str
    password:str
    host: str
    port: str

class Scraper:

    def __init__(
        self,
        impersonate: str = "chrome",        
        timeout_s: int = 30,
        max_retries: int = 2,
        min_delay_s: float = 0.6,
        max_delay_s: float = 1.6,
        proxy: Optional[str] = None,        # http://user:pass@host:port
    ):
        self.impersonate = impersonate
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.min_delay_s = min_delay_s
        self.max_delay_s = max_delay_s
        self.proxy = proxy

        self._session = requests.Session()
        self._cookie_jar_by_domain: Dict[str, Dict[str, str]] = {}
    
    #realistic delay
    def _sleep_jitter(self):
        time.sleep(random.uniform(self.min_delay_s, self.max_delay_s))
    
    def _domain(self, url: str) -> str:
        return urlparse(url).netloc.lower()

    async def _camoufox_fetch(self, url: str) -> FetchResult:
        # Camoufox is Playwright compatible; you only change browser init. :contentReference[oaicite:3]{index=3}
        async with AsyncCamoufox() as browser:
            page = await browser.new_page()

            #  set extra headers 
            await page.set_extra_http_headers({"Accept-Language": "en-US,en;q=0.9"})

            await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
            # Let JS load
            await page.wait_for_load_state("networkidle")

            html = await page.content()
            final_url = page.url

            cookies = await page.context.cookies()
            domain = self._domain(final_url)
            jar = {}
            for c in cookies:
                # only keep cookies relevant to the current domain-ish scope
                if domain.endswith(c.get("domain", "").lstrip(".")) or c.get("domain", "").lstrip(".") in domain:
                    jar[c["name"]] = c["value"]
            if jar:
                self._cookie_jar_by_domain[domain] = jar

          
            return FetchResult(
                url=url,
                status=200,
                final_url=final_url,
                html=html,
                headers={},
                via="camoufox",
            )
        
    #Change code here to parse the data or pass to LLM
    def parse_title_and_links(self, html: str) -> Dict[str, Any]:
        soup = BeautifulSoup(html, "lxml")
        title = soup.title.get_text(strip=True) if soup.title else None
        links = []
        for a in soup.select("a[href]"):
            links.append(a["href"])
        return {"title": title, "links": links}  


async def driver(url):

    scraper = Scraper(
        impersonate="chrome", 
        proxy=None,
    )

    res = await scraper._camoufox_fetch(url)

    print(json.dumps({
        "url": res.url,
        "final_url": res.final_url,
        "status": res.status,
        "via": res.via,
        "title_and_links": scraper.parse_title_and_links(res.html),
    }, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("[Number of arguments passed is irregular] - usage is python ./main.py url")
    else:
        asyncio.run(driver(sys.argv[1]))