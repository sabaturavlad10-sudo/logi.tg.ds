import html
import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
TELEGRAM_THREAD_ID = os.environ.get("TELEGRAM_THREAD_ID")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")


def esc(value):
    """Экранирует спецсимволы для безопасного HTML в Telegram."""
    if value is None:
        return ""
    return html.escape(str(value).strip())


def send_to_telegram(text):
    if not text or not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if TELEGRAM_THREAD_ID:
        payload["message_thread_id"] = int(TELEGRAM_THREAD_ID)

    response = requests.post(url, json=payload, timeout=10)
    return response.ok


def send_to_discord(raw_data):
    if not DISCORD_WEBHOOK_URL:
        return True

    payload = {
        "content": raw_data.get("content"),
        "embeds": raw_data.get("embeds"),
        "username": raw_data.get("username"),
        "avatar_url": raw_data.get("avatar_url"),
    }
    clean_payload = {k: v for k, v in payload.items() if v is not None}

    response = requests.post(DISCORD_WEBHOOK_URL, json=clean_payload, timeout=10)
    return response.ok


def extract_fields_and_text(data):
    embeds = data.get("embeds") or []
    parts = []
    fields = []

    if data.get("content"):
        parts.append(str(data["content"]))

    for embed in embeds:
        if embed.get("title"):
            parts.append(str(embed["title"]))
        if embed.get("description"):
            parts.append(str(embed["description"]))
        for field in embed.get("fields") or []:
            name = str(field.get("name") or "").strip()
            value = str(field.get("value") or "").strip()
            if name or value:
                fields.append((name, value))

    return "\n".join(parts), fields


def clean_optional(value):
    if not value:
        return None
    val = str(value).strip()
    if not val or val.lower() in {"none", "null", "n/a", "не указана", "не указано", "нет", "-"}:
        return None
    return val


def parse_eh_log(data):
    combined_text, fields = extract_fields_and_text(data)
    text_lower = combined_text.lower()

    is_ban = any(k in text_lower for k in ["ban", "banned", "забан", "бан"])
    is_kick = any(k in text_lower for k in ["kick", "kicked", "кик", "кикнут"])

    if not is_ban and not is_kick:
        return format_default_payload(data)

    moderator = None
    target = None
    duration = None
    reason = None

    for name, value in fields:
        n = name.lower()
        if any(k in n for k in ["admin", "moderator", "mod", "staff", "executor", "by", "админ", "модератор", "выдал", "кто"]):
            moderator = moderator or clean_optional(value)
        elif any(k in n for k in ["player", "target", "user", "victim", "игрок", "нарушитель", "кого"]):
            target = target or clean_optional(value)
        elif any(k in n for k in ["duration", "time", "length", "days", "срок", "время", "дней"]):
            duration = duration or clean_optional(value)
        elif any(k in n for k in ["reason", "причина"]):
            reason = reason or clean_optional(value)

    # Фолбэк по строкам текста, если поля не были разбиты на fields
    if not target or not moderator or not reason or (is_ban and not duration):
        for line in combined_text.splitlines():
            line_clean = line.strip()
            low = line_clean.lower()
            if ":" in line_clean:
                left, right = line_clean.split(":", 1)
                l_low = left.lower()
                if not moderator and any(k in l_low for k in ["moderator", "admin", "админ", "модератор", "выдал"]):
                    moderator = clean_optional(right)
                elif not target and any(k in l_low for k in ["player", "target", "user", "игрок"]):
                    target = clean_optional(right)
                elif is_ban and not duration and any(k in l_low for k in ["duration", "time", "срок", "время"]):
                    duration = clean_optional(right)
                elif not reason and any(k in l_low for k in ["reason", "причина"]):
                    reason = clean_optional(right)
            else:
                if is_ban and not duration and ("day" in low or "дн" in low or "час" in low or "hour" in low or "perm" in low or "навсегда" in low):
                    duration = clean_optional(line_clean)

    mod_text = esc(moderator or "Неизвестно")
    target_text = esc(target or "Неизвестно")
    duration_text = esc(duration or "Не указан")
    reason_text = esc(reason) if reason else None

    if is_ban:
        lines = [
            "━━━━━━━━━━━━━━━━━━━━",
            "⛔️ <b>БАН В EMERGENCY HAMBURG</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"👮‍♂️ <b>Выдал:</b> <code>{mod_text}</code>",
            f"👤 <b>Игрок:</b> <code>{target_text}</code>",
            f"⏳ <b>Срок:</b> <b>{duration_text}</b>",
        ]
        if reason_text:
            lines.append(f"📌 <b>Причина:</b> {reason_text}")
        lines.append("━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)

    lines = [
        "━━━━━━━━━━━━━━━━━━━━",
        "⚠️ <b>КИК В EMERGENCY HAMBURG</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"👮‍♂️ <b>Выдал:</b> <code>{mod_text}</code>",
        f"👤 <b>Игрок:</b> <code>{target_text}</code>",
    ]
    if reason_text:
        lines.append(f"📌 <b>Причина:</b> {reason_text}")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    return "\n".join(lines)


def format_default_payload(data):
    messages = []
    if data.get("content"):
        messages.append(esc(data["content"]))

    for embed in data.get("embeds") or []:
        parts = []
        if embed.get("title"):
            parts.append(f"<b>{esc(embed['title'])}</b>")
        if embed.get("description"):
            parts.append(esc(embed["description"]))
        for field in embed.get("fields") or []:
            name = esc(field.get("name", ""))
            value = esc(field.get("value", ""))
            parts.append(f"<b>{name}:</b> {value}")
        if embed.get("footer", {}).get("text"):
            parts.append(f"<i>{esc(embed['footer']['text'])}</i>")
        if parts:
            messages.append("\n".join(parts))

    return "\n\n---\n\n".join(messages)


@app.route("/", methods=["GET"])
def health_check():
    return "Webhook Bridge active!", 200


@app.route("/webhook", methods=["POST"])
def incoming_webhook():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "No JSON payload"}), 400

    tg_text = parse_eh_log(data)
    tg_ok = send_to_telegram(tg_text)
    ds_ok = send_to_discord(data)

    if not tg_ok or not ds_ok:
        return jsonify({
            "error": "Delivery failure",
            "telegram_ok": tg_ok,
            "discord_ok": ds_ok,
        }), 500

    return "", 204


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
