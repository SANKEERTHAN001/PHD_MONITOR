"""
TU Delft Chemical Engineering PhD vacancy monitor.

- Scans TU Delft careers + AcademicTransfer search pages
- Keeps only PhD ads that look Chemical Engineering / listed-PI related
- Flags ads matching your interests (polymer, hydrogel, membrane ...)
- Sends a WhatsApp message for every NEW ad
- Regenerates docs/index.html (host free on GitHub Pages)

Environment variables (set as GitHub Secrets):
  Option 0 - Telegram (recommended, free, no limits):
      TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
  Option A - CallMeBot (free, personal number):
      CALLMEBOT_PHONE   e.g. 919876543210  (country code, no +)
      CALLMEBOT_KEY     key the bot sends you after activation
  Option B - Twilio WhatsApp:
      TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM (e.g. whatsapp:+14155238886),
      WHATSAPP_TO (e.g. whatsapp:+919876543210)
  DRY_RUN=1  -> print messages instead of sending
"""
import datetime as dt
import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent
SEEN_FILE = ROOT / "seen.json"
DASHBOARD = ROOT / "docs" / "index.html"
HEADERS = {"User-Agent": "Mozilla/5.0 (personal PhD vacancy monitor)"}

# Listing pages to scan. If one returns nothing, open it in a browser: pages
# built entirely by JavaScript cannot be read by this script.
SEARCH_URLS = [
    "https://careers.tudelft.nl/search/?q=PhD+chemical+engineering",
    "https://careers.tudelft.nl/search/?q=PhD+polymer",
    "https://www.academictransfer.com/en/jobs/?q=TU+Delft+PhD+chemical+engineering",
]
JOB_LINK = re.compile(
    r"(careers\.tudelft\.nl/job/|academictransfer\.com/(?:en/|nl/)?(?:jobs/)?\d{4,})"
)

# Principal investigators from the Chemical Engineering department page.
PIS = [
    "Bannenberg", "Bansode", "Bazyar", "Bera", "Boukany", "Bouwens", "Burdyny",
    "Eelkema", "van Esch", "Filonenko", "Garbin", "Grozema", "de Haan",
    "Houtepen", "Jager", "Kenjereš", "Kiss", "Kleijn", "Mendes", "Mousazadeh",
    "Mulder", "van Ommen", "Picken", "Pidko", "Portela", "Ramirez", "Rwei",
    "Safavi", "Savenije", "Schweidtmann", "Siebbeles", "Somoza", "van Steijn",
    "Swinkels", "Urakawa", "van der Veen", "Vermaas",
]
DEPT_WORDS = ["chemical engineering", "applied sciences", "tnw"]
# Your research interests -> ads containing these get a star.
INTERESTS = [
    "polymer", "hydrogel", "biopolymer", "bio-polymer", "membrane", "film",
    "packaging", "sensor", "nanocomposite", "colorimetric", "water treatment",
    "gel", "soft matter", "responsive",
]
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], 1)}
MONTHS.update({"augustus": 8})  # seen in one TU Delft ad


def get(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        return r.text
    except Exception as e:
        print(f"[warn] {url}: {e}", file=sys.stderr)
        return ""


def find_job_links(listing_html, base):
    soup = BeautifulSoup(listing_html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        full = urljoin(base, a["href"])
        if JOB_LINK.search(full):
            links.add(full.split("#")[0])
    return links


def parse_deadline(text):
    m = re.search(r"no later than\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text, re.I)
    if not m:
        return None
    mon = MONTHS.get(m.group(2).lower())
    if not mon:
        return None
    try:
        return dt.date(int(m.group(3)), mon, int(m.group(1)))
    except ValueError:
        return None


NAME_RE =
