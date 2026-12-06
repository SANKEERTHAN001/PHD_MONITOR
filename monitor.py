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


NAME_RE = re.compile(
    r"(?:Prof\.?\s?(?:dr\.?)?\s?(?:ir\.?)?|Dr\.?\s?(?:ir\.?)?|Professor)\s+"
    r"([A-Z][\w\-'’\.]+(?:\s+(?:van|de|der|den|von|di)\s+(?:de|der|den)?\s*)?(?:\s*[A-Z][\w\-'’]+){0,2})")


def clean(t):
    return re.sub(r"\s+", " ", t).strip()


def extract_details(text, soup):
    # professors named in the ad
    names = []
    for m in NAME_RE.finditer(text):
        n = clean(m.group(1)).rstrip(".")
        if len(n) > 3 and n not in names:
            names.append(n)
    # description: text after "Job description", else meta description
    summary = ""
    i = text.find("Job description")
    if i != -1:
        summary = text[i + len("Job description"): i + 900]
    else:
        meta = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
        summary = meta["content"] if meta and meta.get("content") else text[:600]
    summary = clean(summary)
    cut = re.search(r"(Job requirements|Requirements|Are you interested)", summary)
    if cut:
        summary = summary[:cut.start()]
    summary = summary[:450].rsplit(" ", 1)[0]
    # requirements: sentences that mention a degree / experience
    sentences = re.split(r"(?<=[.;])\s+|\s+[•\u2022]\s+", text)
    reqs = []
    for sent in sentences:
        sl = sent.lower()
        if ("msc" in sl or "master" in sl or "experience" in sl or "ielts" in sl or "required" in sl) and 20 < len(sent) < 260:
            c = clean(sent)
            if c not in reqs:
                reqs.append(c)
        if len(reqs) >= 4:
            break
    emails = sorted(set(re.findall(r"[\w.\-]+@[\w.\-]+\.\w+", text)))[:2]
    sal = re.search(r"€\s?[\d.,]+\s?[—–\-]\s?€?\s?[\d.,]+", text)
    return {"pis_full": names[:4], "summary": summary, "requirements": reqs,
            "contact": emails, "salary": sal.group(0) if sal else ""}


def analyse(url, page_html):
    soup = BeautifulSoup(page_html, "html.parser")
    title = (soup.find("h1") or soup.find("title"))
    title = title.get_text(" ", strip=True) if title else url
    text = soup.get_text(" ", strip=True)
    low = text.lower()
    if "phd" not in title.lower() and "phd" not in low[:3000]:
        return None
    pis = [p for p in PIS if p.lower() in low]
    in_dept = any(w in low for w in DEPT_WORDS)
    if not pis and not ("chemical engineering" in low):
        return None
    if not in_dept and not pis:
        return None
    dl = parse_deadline(text)
    rec = {
        "url": url,
        "title": title[:160],
        "pis": pis[:5],
        "deadline": dl.isoformat() if dl else "",
        "match": [w for w in INTERESTS if w in low][:6],
        "first_seen": dt.date.today().isoformat(),
    }
    rec.update(extract_details(text, soup))
    return rec


def fmt_message(r):
    prof = ", ".join(r.get("pis_full") or []) or ", ".join(r.get("pis") or []) or "not named in ad"
    lines = [
        "🎓 TU Delft PhD ad",
        f"TOPIC: {r['title']}",
        f"PROFESSOR(S): {prof}",
        f"DEADLINE: {r['deadline'] or 'see ad'}",
    ]
    if r.get("salary"):
        lines.append(f"SALARY: {r['salary']} per month (if stated in ad)")
    if r.get("summary"):
        lines.append(f"ABOUT: {r['summary']}")
    if r.get("requirements"):
        lines.append("REQUIREMENTS:\n- " + "\n- ".join(x[:220] for x in r["requirements"]))
    if r.get("contact"):
        lines.append("CONTACT: " + ", ".join(r["contact"]))
    if r.get("match"):
        lines.append("⭐ Matches your interests: " + ", ".join(r["match"]))
    lines.append(f"APPLY: {r['url']}")
    return "\n".join(lines)[:3800]


def is_open(rec):
    if not rec["deadline"]:
        return True  # unknown deadline: keep, verify manually
    return dt.date.fromisoformat(rec["deadline"]) >= dt.date.today()


def send_whatsapp(msg):
    """Sends the alert to every configured channel (Telegram, CallMeBot, Twilio)."""
    if os.getenv("DRY_RUN"):
        print("[dry-run] Alert:\n" + msg + "\n")
        return
    sent = False
    if os.getenv("TELEGRAM_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"):
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage",
                data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": msg},
                timeout=30)
            print("Telegram status:", r.status_code)
            sent = True
        except Exception as e:
            print(f"[warn] Telegram failed: {e}", file=sys.stderr)
    if os.getenv("CALLMEBOT_KEY"):
        try:
            r = requests.get(
                "https://api.callmebot.com/whatsapp.php",
                params={"phone": os.environ["CALLMEBOT_PHONE"], "text": msg,
                        "apikey": os.environ["CALLMEBOT_KEY"]},
                timeout=30)
            print("CallMeBot status:", r.status_code)
            sent = True
        except Exception as e:
            print(f"[warn] CallMeBot failed: {e}", file=sys.stderr)
    if os.getenv("TWILIO_SID"):
        try:
            r = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{os.environ['TWILIO_SID']}/Messages.json",
                auth=(os.environ["TWILIO_SID"], os.environ["TWILIO_TOKEN"]),
                data={"From": os.environ["TWILIO_FROM"], "To": os.environ["WHATSAPP_TO"], "Body": msg},
                timeout=30)
            print("Twilio status:", r.status_code)
            sent = True
        except Exception as e:
            print(f"[warn] Twilio failed: {e}", file=sys.stderr)
    if not sent:
        print("[warn] No notification credentials set; message not sent.", file=sys.stderr)


def write_dashboard(records):
    rows = sorted(records.values(), key=lambda r: (not is_open(r), r["deadline"] or "9999"))
    out = []
    for r in rows:
        status = "Open" if is_open(r) else "Closed"
        star = "⭐ " if r["match"] else ""
        prof = ", ".join(r.get("pis_full") or []) or ", ".join(r.get("pis") or []) or "-"
        reqs = "".join(f"<li>{html.escape(x)}</li>" for x in r.get("requirements", []))
        more = (f"<details><summary>Details</summary><p>{html.escape(r.get('summary',''))}</p>"
                f"<ul>{reqs}</ul>"
                f"<p><small>Salary: {html.escape(r.get('salary') or 'see ad')} &middot; "
                f"Contact: {html.escape(', '.join(r.get('contact', [])) or 'see ad')}</small></p></details>")
        out.append(
            f"<tr class='{status.lower()}'><td>{star}<a href='{html.escape(r['url'])}'>{html.escape(r['title'])}</a>"
            f"<br><small>{html.escape(', '.join(r['match']))}</small>{more}</td>"
            f"<td>{html.escape(prof)}</td>"
            f"<td>{html.escape(r['deadline'] or 'check ad')}</td>"
            f"<td>{status}</td><td>{r['first_seen']}</td></tr>")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TU Delft ChemE PhD vacancy tracker</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;line-height:1.5}}
table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #8884;padding:.5rem;text-align:left;vertical-align:top}}
tr.closed{{opacity:.5}}small{{color:#888}}.wrap{{overflow-x:auto}}summary{{cursor:pointer;color:#06c}}
</style></head><body>
<h1>TU Delft Chemical Engineering – PhD vacancies</h1>
<p>Last checked: {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC. ⭐ = matches your research keywords.
Details are extracted automatically, so always confirm on the official ad.
Source: <a href="https://www.tudelft.nl/en/faculty-of-applied-sciences/about-faculty/departments/chemical-engineering/principal-investigators">ChemE principal investigators</a>.</p>
<div class="wrap"><table><tr><th>Vacancy</th><th>Professor(s)</th><th>Deadline</th><th>Status</th><th>First seen</th></tr>
{''.join(out) or '<tr><td colspan=5>No vacancies tracked yet.</td></tr>'}</table></div></body></html>"""
    DASHBOARD.parent.mkdir(exist_ok=True)
    DASHBOARD.write_text(page, encoding="utf-8")


def main():
    first_run = not SEEN_FILE.exists()
    records = json.loads(SEEN_FILE.read_text()) if not first_run else {}

    links = set()
    for u in SEARCH_URLS:
        found = find_job_links(get(u), u)
        print(f"{u}: {len(found)} job links")
        links |= found
    if not links:
        print("[warn] No job links found on any listing page - check SEARCH_URLS.", file=sys.stderr)

    new = []
    for url in sorted(links - set(records)):
        rec = analyse(url, get(url))
        if rec:
            records[url] = rec
            if is_open(rec):
                new.append(rec)

    SEEN_FILE.write_text(json.dumps(records, indent=1, ensure_ascii=False))
    write_dashboard(records)

    if first_run:
        open_ads = [r for r in records.values() if is_open(r)]
        send_whatsapp(f"✅ PhD monitor is active. {len(open_ads)} ads look open right now. "
                      f"Sending the details of each one (max 15).")
        for r in open_ads[:15]:
            send_whatsapp(fmt_message(r))
        return
    open_count = sum(is_open(r) for r in records.values())
    if new:
        for r in new:
            send_whatsapp(fmt_message(r))
        send_whatsapp(f"📊 {len(new)} new ad(s) found. {open_count} vacancies open in total.")
    else:
        send_whatsapp(f"✅ No new updates. The same {open_count} vacancies are still open.")
    print(f"{len(new)} new ads, {open_count} open.")


if __name__ == "__main__":
    main()
