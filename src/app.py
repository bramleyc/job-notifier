import os
import json
import hashlib
from urllib.parse import urljoin

import boto3
import requests
from bs4 import BeautifulSoup

TABLE_NAME = os.environ["TABLE_NAME"]
TARGET_URL = os.environ["TARGET_URL"]
SITE_KEY = os.environ.get("SITE_KEY", "grappenhallheys")
SCHOOL_NAME = os.environ.get("SCHOOL_NAME", "Grappenhall Heys")

FROM_EMAIL = os.environ["FROM_EMAIL"]
TO_EMAIL = os.environ["TO_EMAIL"]
REPLY_TO_EMAIL = os.environ.get("REPLY_TO_EMAIL")
SENDER_NAME = os.environ.get("SENDER_NAME", "Grappenhall Heys Jobs")

EMAIL_ON_FIRST_RUN = os.environ.get("EMAIL_ON_FIRST_RUN", "false").lower() == "true"
SEND_DAILY_STATUS_EMAIL = os.environ.get("SEND_DAILY_STATUS_EMAIL", "false").lower() == "true"

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)
ses = boto3.client("ses")

UA = "job-monitor/1.0 (daily vacancies check)"

def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def fetch_vacancy_links(url: str) -> list[dict]:
    """
    Parse the vacancies landing page and extract the vacancy links.
    This implementation tracks only URLs under /vacancies/currentjob_vacancies_*
    """
    r = requests.get(url, timeout=25, headers={"User-Agent": UA})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    links: list[dict] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "/vacancies/currentjob_vacancies_" not in href:
            continue

        abs_url = urljoin(url, href)
        text = " ".join(a.get_text(" ", strip=True).split())
        links.append({"url": abs_url, "text": text})

    # Deduplicate by URL, keep first observed text
    dedup: dict[str, str] = {}
    for l in links:
        dedup.setdefault(l["url"], l["text"])

    # Stable ordering for deterministic hashing
    return [{"url": u, "text": dedup[u]} for u in sorted(dedup.keys())]

def render_current_list(current_links: list[dict]) -> str:
    if not current_links:
        return "Current roles: (none listed)\n"
    lines = ["Current roles:"]
    for i in current_links:
        lines.append(f"- {i['text']} ({i['url']})")
    return "\n".join(lines) + "\n"

def load_prev(pk: str) -> dict | None:
    resp = table.get_item(Key={"pk": pk})
    return resp.get("Item")

def save_snapshot(pk: str, snapshot_hash: str, snapshot_json: str):
    table.put_item(Item={
        "pk": pk,
        "snapshotHash": snapshot_hash,
        "snapshotJson": snapshot_json,
    })

def send_email(subject: str, body: str):
    kwargs = {
        "Source": f"{SENDER_NAME} <{FROM_EMAIL}>",
        "Destination": {"ToAddresses": [TO_EMAIL]},
        "Message": {
            "Subject": {"Data": subject},
            "Body": {"Text": {"Data": body}},
        },
    }

    # Use Reply-To if provided (optional env var)
    if REPLY_TO_EMAIL:
        kwargs["ReplyToAddresses"] = [REPLY_TO_EMAIL]

    ses.send_email(**kwargs)

def lambda_handler(event, context):
    # Allow manual invocations (e.g. Lambda console test) to send a test email without
    # touching stored state. Pass {"action": "test_email"} (case-insensitive).
    action = str((event or {}).get("action", "")).lower()
    if action in {"test", "test_email", "send_test_email"}:
        current_links = fetch_vacancy_links(TARGET_URL)
        body = (
            "Test email triggered manually. No state was modified.\n\n"
            + render_current_list(current_links)
        )
        send_email(subject=f"TEST: {SCHOOL_NAME} vacancy monitor", body=body)
        return {"status": "test_email_sent", "count": len(current_links)}

    pk = f"site#{SITE_KEY}"

    current_links = fetch_vacancy_links(TARGET_URL)
    current_json = json.dumps(current_links, ensure_ascii=False, sort_keys=True)
    current_hash = sha256(current_json)

    prev = load_prev(pk)

    # First run: save baseline and optionally email.
    # With SEND_DAILY_STATUS_EMAIL=true you'll get a baseline email anyway.
    if not prev:
        save_snapshot(pk, current_hash, current_json)

        if EMAIL_ON_FIRST_RUN or SEND_DAILY_STATUS_EMAIL:
            subject = f"No new jobs at {SCHOOL_NAME} (baseline saved)"
            body = (
                f"This is the first run. Baseline saved from {TARGET_URL}.\n\n"
                + render_current_list(current_links)
            )
            send_email(subject, body)

        return {"status": "baseline_saved", "count": len(current_links)}

    prev_hash = prev.get("snapshotHash")

    # No change -> daily status email
    if prev_hash == current_hash:
        if SEND_DAILY_STATUS_EMAIL:
            subject = f"No new jobs at {SCHOOL_NAME}"
            body = (
                f"No changes detected on {TARGET_URL}.\n\n"
                + render_current_list(current_links)
            )
            send_email(subject, body)

        return {"status": "no_change", "count": len(current_links)}

    # Changed -> diff email + include current list
    prev_links = json.loads(prev.get("snapshotJson", "[]"))
    prev_map = {i["url"]: i["text"] for i in prev_links}
    curr_map = {i["url"]: i["text"] for i in current_links}

    new_urls = sorted(set(curr_map) - set(prev_map))
    removed_urls = sorted(set(prev_map) - set(curr_map))
    common_urls = sorted(set(curr_map) & set(prev_map))
    changed_text_urls = [u for u in common_urls if prev_map[u] != curr_map[u]]

    lines = [f"Changes detected on {TARGET_URL}:"]
    if new_urls:
        lines.append("\nNew vacancy links:\n" + "\n".join(f"- {curr_map[u]} ({u})" for u in new_urls))
    if removed_urls:
        lines.append("\nRemoved vacancy links:\n" + "\n".join(f"- {prev_map[u]} ({u})" for u in removed_urls))
    if changed_text_urls:
        lines.append("\nChanged link text:\n" + "\n".join(
            f"- {u}\n  Before: {prev_map[u]}\n  After:  {curr_map[u]}" for u in changed_text_urls
        ))

    lines.append("\n" + render_current_list(current_links))

    send_email(
        subject=f"{SCHOOL_NAME} vacancies updated",
        body="\n".join(lines).strip() + "\n"
    )

    save_snapshot(pk, current_hash, current_json)

    return {
        "status": "changed",
        "found": len(current_links),
        "new": len(new_urls),
        "removed": len(removed_urls),
        "text_changed": len(changed_text_urls),
    }
