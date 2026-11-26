"""Individual Gmail outreach automation.

Reads recipients from CSV, Google Sheets, or Google Docs; personalizes {name};
previews with --dry-run; and records outcomes in sent_log.csv.
"""
import argparse
import base64
import csv
import re
import sys
import time
from email.message import EmailMessage
from pathlib import Path

import yaml
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/documents.readonly",
]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
BASE = Path(__file__).resolve().parent
LOG_FILE = BASE / "sent_log.csv"



def get_credentials():
    token_path = BASE / "token.json"
    creds = None
    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        except Exception:
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            cred_path = BASE / "credentials.json"
            if not cred_path.exists():
                sys.exit("credentials.json not found. Add your Google OAuth credentials first.")
            flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), SCOPES)
            # Browser is not auto-opened; OAuth URL is printed for manual browser use.
            creds = flow.run_local_server(port=0, open_browser=False)
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def extract_id(url_or_id):
    match = re.search(r"/d/([A-Za-z0-9_-]+)", url_or_id)
    return match.group(1) if match else url_or_id.strip()



def recipients_from_sheet(creds, source):
    service = build("sheets", "v4", credentials=creds)
    result = service.spreadsheets().values().get(
        spreadsheetId=extract_id(source["url"]),
        range=source.get("range", "Sheet1!A:B"),
    ).execute()
    rows = result.get("values", [])
    if not rows:
        return []
    header = [str(h).strip().lower() for h in rows[0]]
    if "email" in header:
        email_index = header.index("email")
        name_index = header.index("name") if "name" in header else None
        data_rows = rows[1:]
    else:
        email_index, name_index, data_rows = 0, 1, rows
    pairs = []
    for row in data_rows:
        email = str(row[email_index]).strip() if len(row) > email_index else ""
        name = str(row[name_index]).strip() if name_index is not None and len(row) > name_index else ""
        pairs.append((email, name))
    return pairs



def recipients_from_doc(creds, source):
    service = build("docs", "v1", credentials=creds)
    document = service.documents().get(documentId=extract_id(source["url"])).execute()
    text_parts = []
    for element in document.get("body", {}).get("content", []):
        paragraph = element.get("paragraph", {})
        for item in paragraph.get("elements", []):
            text_parts.append(item.get("textRun", {}).get("content", ""))
    text = "".join(text_parts)
    return [(email, "") for email in EMAIL_RE.findall(text)]



def recipients_from_csv(source):
    csv_path = BASE / source["path"]
    pairs = []
    with csv_path.open("r", newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            normalized = {str(key).strip().lower(): (value or "").strip() for key, value in row.items() if key}
            pairs.append((normalized.get("email", ""), normalized.get("name", "")))
    return pairs



def clean_recipients(pairs):
    seen = set()
    cleaned = []
    for email, name in pairs:
        email = (email or "").strip().lower()
        name = (name or "").strip()
        if not EMAIL_RE.fullmatch(email):
            if email:
                print(f"Skipping invalid email: {email}")
            continue
        if email in seen:
            continue
        seen.add(email)
        cleaned.append((email, name))
    return cleaned



def load_message(filename):
    message_path = BASE / filename
    if not message_path.exists():
        sys.exit(f"Message file not found: {message_path}")
    text = message_path.read_text(encoding="utf-8")
    match = re.match(r"\s*Subject:\s*(.+?)\r?\n\r?\n(.*)", text, re.S | re.I)
    if not match:
        sys.exit("message.txt must start with 'Subject: ...', then a blank line, then the email body.")
    return match.group(1).strip(), match.group(2).strip()



def already_sent():
    if not LOG_FILE.exists():
        return set()
    with LOG_FILE.open("r", newline="", encoding="utf-8") as file:
        return {
            row.get("email", "").strip().lower()
            for row in csv.DictReader(file)
            if row.get("status", "").strip().lower() == "sent"
        }



def log_result(email, status, info=""):
    new_file = not LOG_FILE.exists() or LOG_FILE.stat().st_size == 0
    with LOG_FILE.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if new_file:
            writer.writerow(["time", "email", "status", "info"])
        writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), email, status, info])



def make_payload(sender_email, sender_name, recipient, subject, body, name):
    message = EmailMessage()
    message["To"] = recipient
    message["From"] = f"{sender_name} <{sender_email}>" if sender_name else sender_email
    message["Subject"] = subject
    message.set_content(body.replace("{name}", name or "there"))
    encoded = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    return {"raw": encoded}



def main():
    parser = argparse.ArgumentParser(description="Send personalized emails individually using Gmail API.")
    parser.add_argument("--dry-run", action="store_true", help="Preview only; do not send emails.")
    parser.add_argument("--yes", action="store_true", help="Skip the send confirmation prompt.")
    parser.add_argument("--config", default="config.yaml", help="Config YAML filename.")
    args = parser.parse_args()


    config_path = BASE / args.config
    if not config_path.exists():
        sys.exit(f"Config file not found: {config_path}")
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    source = config.get("source", {})
    source_type = source.get("type", "csv")



    # CSV previews need no Google login. Sheet/Doc sources require OAuth even in preview.
    creds = None
    if source_type in ("sheet", "doc") or not args.dry_run:
        creds = get_credentials()


    if source_type == "sheet":
        pairs = recipients_from_sheet(creds, source)
    elif source_type == "doc":
        pairs = recipients_from_doc(creds, source)
    elif source_type == "csv":
        pairs = recipients_from_csv(source)
    else:
        sys.exit("source.type must be csv, sheet, or doc")


    recipients = clean_recipients(pairs)
    sent = already_sent()
    todo = [(email, name) for email, name in recipients if email not in sent]
    subject, body = load_message(config.get("message_file", "message.txt"))


    print(f"Recipients: {len(recipients)} | Previously sent: {len(recipients) - len(todo)} | Remaining: {len(todo)}")
    if not todo:
        print("No emails to process.")
        return

    if args.dry_run:
        for email, name in todo:
            print(f"[DRY RUN] -> {email} ({name or 'no name'})")
        print(f"\nSubject: {subject}\n\n{body.replace('{name}', todo[0][1] or 'there')}")
        print("Preview complete. No emails were sent.")
        return


    if not args.yes and input("Send these emails individually? Type yes to continue: ").strip().lower() != "yes":
        print("Cancelled. No emails sent.")
        return


    gmail = build("gmail", "v1", credentials=creds)
    sender_email = gmail.users().getProfile(userId="me").execute()["emailAddress"]
    delay = max(0, float(config.get("delay_seconds", 5)))
    sender_name = config.get("sender_name", "")

    for index, (email, name) in enumerate(todo, 1):
        try:
            payload = make_payload(sender_email, sender_name, email, subject, body, name)
            gmail.users().messages().send(userId="me", body=payload).execute()
            log_result(email, "sent")
            print(f"[{index}/{len(todo)}] Sent: {email}")
        except Exception as error:
            log_result(email, "failed", str(error)[:200])
            print(f"[{index}/{len(todo)}] FAILED: {email} — {error}")
        if index < len(todo):
            time.sleep(delay)
    print("Finished. Results are in sent_log.csv")


if __name__ == "__main__":
    main()
