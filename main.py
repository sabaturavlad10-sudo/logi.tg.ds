import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip().strip('"').strip("'")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_THREAD_ID = os.environ.get("TELEGRAM_THREAD_ID", "").strip()


def format_discord_payload(data: dict) -> str:
    if not isinstance(data, dict):
        return str(data)

    parts = []
    content = (data.get("content") or "").strip()
    if content:
        parts.append(content)

    embeds = data.get("embeds") or []
    if isinstance(embeds, list):
        for emb in embeds:
            if not isinstance(emb, dict):
                continue
            title = (emb.get("title") or "").strip()
            desc = (emb.get("description") or "").strip()
            if title:
                parts.append(f"<b>{title}</b>")
            if desc:
                parts.append(desc)
            fields = emb.get("fields") or []
            if isinstance(fields, list):
                for f in fields:
                    if isinstance(f, dict):
                        name = (f.get("name") or "").strip()
                        val = (f.get("value") or "").strip()
                        if name or val:
                            parts.append(f"<b>{name}:</b> {val}".strip())

    if parts:
        return "\n".join(parts)
    return str(data)


def send_to_telegram(text: str) -> tuple[bool, str]:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False, "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID"

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    if TELEGRAM_THREAD_ID:
        try:
            payload["message_thread_id"] = int(TELEGRAM_THREAD_ID)
        except ValueError:
            return False, f"Invalid TELEGRAM_THREAD_ID: {TELEGRAM_THREAD_ID}"

    try:
        resp = requests.post(url, json=payload, timeout=15)
        if resp.status_code == 200 and resp.json().get("ok"):
            return True, "Sent to Telegram"
        return False, f"Telegram API error ({resp.status_code}): {resp.text}"
    except Exception as exc:
        return False, f"Telegram request exception: {exc}"


@app.get("/")
def index():
    return "Webhook Bridge active!", 200


@app.post("/webhook")
def webhook():
    data = request.get_json(silent=True)
    if data is None:
        raw = request.get_data(as_text=True).strip()
        data = {"content": raw} if raw else {}

    formatted = format_discord_payload(data)
    ok, info = send_to_telegram(formatted)
    print(f"[WEBHOOK] tg_ok={ok} info={info}", flush=True)

    if ok:
        return jsonify({"status": "ok", "telegram": info}), 200
    return jsonify({"status": "error", "telegram": info}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
