
import os
import re
import json
import base64
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from zoneinfo import ZoneInfo

WEBHOOK = os.environ["DISCORD_WEBHOOK"]
TOKEN = os.environ["GITHUB_TOKEN"]
REPO = os.environ["GITHUB_REPOSITORY"]
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")

BASE = f"https://api.github.com/repos/{REPO}/contents/state.json"

RATES = {
    "Taming": "Taming Speed",
    "Harvesting": "Harvest Amount",
    "XP": "XP Gain",
    "Mating Interval": "Mating Interval",
    "Maturation": "Baby Mature Speed",
    "Hatching": "Egg Hatch Speed",
    "Cuddle Interval": "Baby Cuddle Interval",
    "Imprinting": "Baby Imprint Amount",
}

def get_rates(url):
    response = requests.get(url, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))

    result = {}

    for name, label in RATES.items():
        pattern = re.escape(label) + r".{0,400}?(\d+(?:\.\d+)?)\s*x"
        match = re.search(pattern, text, re.IGNORECASE)

        if not match:
            raise ValueError(f"Rate nicht gefunden: {label}")

        result[name] = float(match.group(1))

    return result


def display(value):
    return f"{value:g}×"


def make_embed(title, rates, color):
    now = datetime.now(ZoneInfo("Europe/Berlin"))

    fields = [
        {"name": name, "value": display(value), "inline": True}
        for name, value in rates.items()
    ]

    return {
        "title": title,
        "description": (
            f"Server rates updated at **{now.strftime('%H:%M')}**"
        ),
        "color": color,
        "fields": fields,
        "footer": {"text": "ARK Survival Ascended • Live Rates"},
        "timestamp": now.isoformat()
    }


def github_headers():
    return {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }


def load_state():
    response = requests.get(
        BASE,
        headers=github_headers(),
        params={"ref": BRANCH},
        timeout=30
    )

    if response.status_code == 404:
        return {}, None

    response.raise_for_status()
    data = response.json()

    content = base64.b64decode(data["content"]).decode("utf-8")
    return json.loads(content), data["sha"]


def save_state(state):
    response = requests.get(
        BASE,
        headers=github_headers(),
        params={"ref": BRANCH},
        timeout=30
    )

    sha = response.json()["sha"] if response.status_code == 200 else None

    content = base64.b64encode(
        json.dumps(state, indent=2).encode("utf-8")
    ).decode("utf-8")

    payload = {
        "message": "Update ARK rates state",
        "content": content,
        "branch": BRANCH
    }

    if sha:
        payload["sha"] = sha

    result = requests.put(
        BASE,
        headers=github_headers(),
        json=payload,
        timeout=30
    )
    result.raise_for_status()


def send_or_edit(title, rates, color, message_id):
    payload = {
        "embeds": [make_embed(title, rates, color)]
    }

    if message_id:
        url = f"{WEBHOOK}/messages/{message_id}"
        response = requests.patch(
            url, json=payload, timeout=30
        )

        if response.status_code != 404:
            response.raise_for_status()
            return message_id

    response = requests.post(
        WEBHOOK + "?wait=true",
        json=payload,
        timeout=30
    )
    response.raise_for_status()

    return response.json()["id"]


def main():
    print("Lade ARK ASA Server-Rates...")

    official = get_rates(
        "https://arkstatus.com/rates/"
    )

    small = get_rates(
        "https://arkstatus.com/rates/smalltribes/?lang=en"
    )

    state, _ = load_state()

    new_data = {
        "official": official,
        "small": small
    }

    if state.get("rates") == new_data:
        print("Keine Änderungen bei den Rates.")
        return

    print("Neue Rates gefunden!")

    official_id = send_or_edit(
        "🦖 ARK Official Server Rates",
        official,
        0x3498DB,
        state.get("official_message_id")
    )

    small_id = send_or_edit(
        "🦖 ARK Small Tribes Rates",
        small,
        0xF1C40F,
        state.get("small_message_id")
    )

    save_state({
        "rates": new_data,
        "official_message_id": official_id,
        "small_message_id": small_id
    })

    print("Discord-Nachrichten aktualisiert!")


if __name__ == "__main__":
    main()
