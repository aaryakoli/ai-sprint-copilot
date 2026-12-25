"""The logic of Sprint Copilot (no screen code here)."""
import json
import re
from datetime import datetime

import pandas as pd

MODEL = "claude-haiku-5-5"


def ask_ai(prompt, api_key):
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    reply = client.messages.create(
        model=MODEL, max_tokens=2000,
        messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in reply.content if b.type == "text")


def demo_extract(notes):
    """Free mode. Only understands 'Name will ... by 8 January 2027.'"""
    tasks = []
    for line in notes.splitlines():
        m = re.match(r"^(\w+) will (.+?)(?: by (\d{1,2} \w+ \d{4}))?\.$", line.strip())
        if not m:
            continue
        owner, task, due = m.groups()
        if due:
            due = datetime.strptime(due, "%d %B %Y").strftime("%Y-%m-%d")
        owner = "" if owner == "Someone" else owner
        tasks.append({"task": task[0].upper() + task[1:], "owner": owner, "due_date": due or ""})
    return tasks


def extract_tasks(notes, api_key=""):
    if not api_key:
        return demo_extract(notes)
    prompt = (
        "Extract the action items from these meeting notes. Reply with only a JSON list. "
        'Each item: {"task": "", "owner": "", "due_date": "YYYY-MM-DD"}. '
        "Use an empty string if the owner or date is not stated. Never invent one.\n\n" + notes)
    text = ask_ai(prompt, api_key)
    return json.loads(text[text.find("["): text.rfind("]") + 1])


def find_risks(df, today):
    today = pd.Timestamp(today)
    risks = []
    for _, r in df.iterrows():
        if r["Status"] == "Done":
            continue
        why = []
        if r["Status"] == "Blocked":
            why.append("blocked")
        if pd.notna(r["Due date"]) and pd.Timestamp(r["Due date"]) < today:
            why.append("overdue")
        if pd.isna(r["Assignee"]):
            why.append("no owner")
        if why:
            risks.append({"Task": r["Summary"], "Problem": ", ".join(why)})
    return pd.DataFrame(risks, columns=["Task", "Problem"])


def write_report(df, today, api_key=""):
    done = df[df["Status"] == "Done"]
    pending = df[df["Status"] != "Done"]
    risks = find_risks(df, today)
    lines = [f"Sprint status as of {today}",
             f"Completed: {len(done)} of {len(df)} tasks",
             "", "Finished:"] + [f"- {s}" for s in done["Summary"]]
    lines += ["", "Still pending:"] + [f"- {s}" for s in pending["Summary"]]
    lines += ["", "Needs attention:"] + [f"- {r.Task} ({r.Problem})" for r in risks.itertuples()]
    facts = "\n".join(lines)
    if not api_key:
        return facts
    return ask_ai(
        "Rewrite this as a short status update for a non-technical stakeholder. "
        "Use only these facts.\n\n" + facts, api_key)
