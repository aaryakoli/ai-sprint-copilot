"""The logic of Sprint Copilot (no screen code here)."""
import json
import re
from datetime import datetime

MODEL = "gemini-3.8-flash"
TYPES = ["Task", "Risk", "Issue", "Change"]


def ask_ai(prompt, api_key):
    from google import genai
    client = genai.Client(api_key=api_key)
    return client.models.generate_content(model=MODEL, contents=prompt).text


def item(kind, text, owner="", due=""):
    text = str(text or "").strip()
    return {"type": kind if kind in TYPES else "Task",
            "task": text[:1].upper() + text[1:],
            "owner": str(owner or ""), "due_date": str(due or "")}


def split_date(text):
    """Take 'by 8 January 2027' off the end of a sentence."""
    text = text.strip().rstrip(".?")
    m = re.match(r"^(.*) by (\d{1,2} \w+ \d{4})$", text)
    if m:
        try:
            day = datetime.strptime(m[2], "%d %B %Y")
            return m[1], day.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return text, ""


def demo_extract(notes):
    """Free mode with fixed patterns. Other wording is not picked up."""
    items = []
    for line in notes.splitlines():
        line = line.strip()
        label = re.match(r"^(Risk|Issue|Change):\s*(.+)$", line, re.I)
        if label:
            items.append(item(label[1].title(), label[2].rstrip(".")))
            continue
        m = (re.match(r"^(\w+) will (.+)$", line)
             or re.match(r"^(Someone) needs to (.+)$", line)
             or re.match(r"^(\w+), can you (.+)$", line))
        if m:
            text, due = split_date(m[2])
            owner = "" if m[1] == "Someone" else m[1]
            items.append(item("Task", text, owner, due))
    return items


def extract_items(notes, api_key=""):
    if not api_key:
        return demo_extract(notes)
    prompt = (
        "From these meeting notes, list action items, risks (may happen), issues "
        "(happening now) and scope changes. Reply with only a JSON list. Each item: "
        '{"type": "Task|Risk|Issue|Change", "task": "", "owner": "", '
        '"due_date": "YYYY-MM-DD"}. Use an empty string if the owner or date is '
        "not stated. Never invent one.\n\n" + notes)
    text = ask_ai(prompt, api_key)
    found = json.loads(text[text.find("["): text.rfind("]") + 1])
    return [item(x.get("type"), x.get("task"), x.get("owner"), x.get("due_date"))
            for x in found]
