# TU Delft ChemE PhD vacancy monitor

Checks TU Delft careers + AcademicTransfer every 6 hours, WhatsApps you about new
Chemical Engineering PhD ads, and keeps a dashboard page updated.

## Setup (about 15 minutes, free)
1. Create a GitHub repo and upload all these files (keep the `.github/workflows/` folder).
2. **WhatsApp** - pick one:
   - CallMeBot (simplest): add +34 644 51 95 23 to your contacts, send it
     `I allow callmebot to send me messages`, and it replies with an API key.
     Check callmebot.com/blog if the number has changed.
     Secrets: `CALLMEBOT_PHONE` (e.g. 919876543210) and `CALLMEBOT_KEY`.
   - Twilio WhatsApp sandbox: secrets `TWILIO_SID`, `TWILIO_TOKEN`,
     `TWILIO_FROM` (whatsapp:+14155238886), `WHATSAPP_TO` (whatsapp:+91...).
3. Repo > Settings > Secrets and variables > Actions: add the secrets.
4. Repo > Settings > Pages: deploy from branch `main`, folder `/docs`.
   Your dashboard will be at https://<username>.github.io/<repo>/
5. Repo > Actions > "Check TU Delft PhD vacancies" > Run workflow. The first run
   sends one "monitor active" message and records the current ads; after that
   you only get messages for new ads.

## Test locally
    pip install -r requirements.txt
    DRY_RUN=1 python monitor.py

## Limits
- Not tested against the live sites. If the log says "0 job links", the listing
  page is JavaScript-rendered; open it in a browser, copy a working search URL
  into SEARCH_URLS, or tell me and I'll adapt it.
- Ads are posted by TU Delft HR, not by professors directly; matching uses
  ChemE keywords and PI surnames.
- Keep use polite (a few checks per day) and respect each site's terms.

## Telegram alerts (recommended while CallMeBot is full)
1. In Telegram search @BotFather, send /newbot, pick a name and username. Copy the token it gives you.
2. Open your new bot and send it any message (e.g. "hi").
3. In a browser open https://api.telegram.org/bot<TOKEN>/getUpdates and find "chat":{"id":123456789 - that number is your chat id.
4. Add GitHub secrets TELEGRAM_TOKEN and TELEGRAM_CHAT_ID.
