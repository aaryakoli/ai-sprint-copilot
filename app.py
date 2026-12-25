from datetime import date
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core import TYPES, extract_items

HERE = Path(__file__).parent
NEEDED = ["Summary", "Assignee", "Status", "Due date"]


def read_tasks(source):
    """Return the task table, or None if it is not a usable tasks file."""
    try:
        table = pd.read_csv(source, encoding="utf-8-sig")
    except Exception:
        return None
    table.columns = table.columns.str.strip()
    return table if set(NEEDED) <= set(table.columns) else None


def build_report(df, today, end):
    """Sort the sprint into the parts a project manager reports on."""
    df = df.copy()
    df["Assignee"] = df["Assignee"].fillna("Not assigned")
    due = pd.to_datetime(df["Due date"], errors="coerce")
    df["Due"] = due.dt.strftime("%d %b").fillna("No date")
    done = df["Status"] == "Done"
    blocked = df["Status"] == "Blocked"
    overdue = ~done & (due < pd.Timestamp(today))
    no_owner = ~done & (df["Assignee"] == "Not assigned")
    problem = blocked | overdue | no_owner

    actions = []
    for i in sorted(df[problem].index, key=lambda i: (not blocked[i], not overdue[i])):
        issues, steps = [], []
        for flag, issue, step in [(blocked, "Blocked", "Remove the blocker"),
                                  (overdue, "Overdue", "Agree a new date"),
                                  (no_owner, "No owner", "Assign an owner")]:
            if flag[i]:
                issues.append(issue)
                steps.append(step)
        actions.append([df.at[i, "Summary"], df.at[i, "Assignee"], df.at[i, "Due"],
                        ", ".join(issues), "; ".join(steps)])

    counts = f"{overdue.sum()} overdue, {blocked.sum()} blocked, {no_owner.sum()} without owner."
    if not actions:
        health, reason = "On track", "Nothing needs attention."
    elif len(actions) <= len(df) / 4:
        health, reason = "Watch", counts
    else:
        health, reason = "At risk", counts

    # Also warn when time is running out, even if no single task has a problem.
    days_left = (end - today).days
    unfinished = len(df) - int(done.sum())
    if unfinished and days_left < 0:
        health, reason = "At risk", f"Sprint has ended with {unfinished} tasks unfinished."
    elif days_left <= 4 and done.sum() < len(df) / 2:
        note = f"{days_left} days left and less than half the tasks are done."
        reason = note if health == "On track" else f"{reason} {note}"
        health = "Watch" if health == "On track" else health

    columns = ["Summary", "Assignee", "Due"]
    return {"health": health, "reason": reason,
            "done": int(done.sum()), "total": len(df),
            "actions": actions,
            "upcoming": df[~done & ~problem][columns].values.tolist(),
            "completed": df[done][columns].values.tolist()}


def make_pdf(report, today, raid):
    styles = getSampleStyleSheet()
    colour = {"On track": "#1b7f3b", "Watch": "#a86b00", "At risk": "#b3261e"}[report["health"]]
    story = [Paragraph("Sprint Status Report", styles["Title"]),
             Paragraph(f"Date: {today:%d %B %Y}", styles["Normal"]), Spacer(1, 10),
             Paragraph(f'<font color="{colour}">Overall status: {report["health"].upper()}</font>',
                       styles["Heading2"]),
             Paragraph(f"{report['done']} of {report['total']} tasks done. {report['reason']}",
                       styles["Normal"])]

    def section(title, header, rows, widths):
        story.append(Spacer(1, 8))
        story.append(Paragraph(title, styles["Heading2"]))
        if not rows:
            story.append(Paragraph("None.", styles["Normal"]))
            return
        cells = [[Paragraph(f"<b>{h}</b>", styles["BodyText"]) for h in header]]
        cells += [[Paragraph(escape(str(v)), styles["BodyText"]) for v in row] for row in rows]
        table = Table(cells, colWidths=widths, repeatRows=1)
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(table)

    section("1. Action needed", ["Task", "Owner", "Due", "Problem", "Next step"],
            report["actions"], [150, 75, 50, 80, 110])
    section("2. Coming up", ["Task", "Owner", "Due"], report["upcoming"], [285, 110, 70])
    section("3. Completed", ["Task", "Owner", "Due"], report["completed"], [285, 110, 70])

    order = {"High": 0, "Medium": 1, "Low": 2}
    rows = raid[raid["Status"] == "Open"].sort_values("Impact", key=lambda c: c.map(order))
    section("4. Open risks, issues and changes", ["Type", "Description", "Owner", "Impact"],
            rows[["Type", "Description", "Owner", "Impact"]].values.tolist(), [60, 260, 85, 60])

    buffer = BytesIO()
    SimpleDocTemplate(buffer, leftMargin=65, rightMargin=65).build(story)
    return buffer.getvalue()


STATUSES = ["To Do", "In Progress", "Blocked", "Done"]


def add_to_board(board, approved):
    """Add approved tasks as To Do, skipping ones already on the board."""
    new = pd.DataFrame({
        "Summary": approved["task"],
        "Assignee": approved["owner"].replace("", None),
        "Status": "To Do",
        "Due date": approved["due_date"]})
    new = new[~new["Summary"].isin(board["Summary"])]
    return pd.concat([board, new], ignore_index=True), len(new)


RAID = ["Type", "Description", "Owner", "Impact", "Status"]


def add_to_raid(log, approved):
    """Add approved risks, issues and changes, skipping repeats."""
    new = pd.DataFrame({"Type": approved["type"], "Description": approved["task"],
                        "Owner": approved["owner"], "Impact": "Medium", "Status": "Open"})
    new = new[~new["Description"].isin(log["Description"])]
    return pd.concat([log, new], ignore_index=True), len(new)


def search(df, text):
    """Keep rows that contain the text in any column."""
    if not text:
        return df
    found = df.astype(str).apply(lambda c: c.str.contains(text, case=False, regex=False))
    return df[found.any(axis=1)]


def save_review(key, rows):
    """Keep ticks and corrections, even while searching."""
    for row, values in st.session_state[key]["edited_rows"].items():
        for column, value in values.items():
            st.session_state.review.loc[rows[int(row)], column] = value
    st.session_state.version += 1


def set_approval(rows, value):
    st.session_state.review.loc[rows, "approve"] = value
    st.session_state.version += 1


def apply_edits(key, rows):
    """Save changes made in the board table."""
    board = st.session_state.board
    for row, values in st.session_state[key]["edited_rows"].items():
        for column, value in values.items():
            board.loc[rows[int(row)], column] = value or None
    st.session_state.version += 1


st.title("AI Sprint Copilot")
st.caption("Turns meeting notes into tasks and tracks sprint risks. Uses made-up sample data.")
key = st.sidebar.text_input("Gemini API key (leave empty for demo mode)", type="password")
if "board" not in st.session_state:
    st.session_state.board = read_tasks(HERE / "sample_tasks.csv")[NEEDED].astype(object)
    st.session_state.version = 0
if "raid" not in st.session_state:
    st.session_state.raid = pd.DataFrame(columns=RAID)
tab1, tab2, tab3 = st.tabs(["Meeting to tasks", "Sprint board", "RAID log"])

with tab1:
    upload = st.file_uploader("Upload a transcript (optional)", type="txt")
    if key:
        st.caption("Free Gemini keys: use made-up notes only.")
    notes = st.text_area("Paste meeting notes", upload.getvalue().decode("utf-8", "replace") if upload
                         else (HERE / "sample_notes.txt").read_text(), height=250)
    if st.button("Find items"):
        try:
            st.session_state.tasks = extract_items(notes, key)
            review = pd.DataFrame(st.session_state.tasks)
            review.insert(0, "approve", False)
            st.session_state.review = review
            st.session_state.version += 1
        except Exception as e:
            st.error(f"Could not read tasks: {e}")
    if st.session_state.get("tasks") == []:
        st.warning("Nothing found.")
    elif st.session_state.get("tasks"):
        st.write("Check and correct each item, then tick approve.")
        query = st.text_input("🔍 Search items")
        review = st.session_state.review
        shown = search(review.drop(columns="approve"), query).index
        left, right = st.columns(2)
        left.button("Select all", on_click=set_approval, args=(shown, True))
        right.button("Clear all", on_click=set_approval, args=(shown, False))
        review_key = f"review_{st.session_state.version}_{query}"
        st.data_editor(review.loc[shown], key=review_key, hide_index=True,
                       on_change=save_review, args=(review_key, shown),
                       column_config={"type": st.column_config.SelectboxColumn(
                           options=TYPES, required=True)})
        edited = st.session_state.review
        st.caption(f"{int(edited['approve'].sum())} of {len(edited)} selected")
        ok = edited[edited["approve"]]
        if len(ok):
            tasks = ok[ok["type"] == "Task"]
            if st.button("➕ Save approved items"):
                st.session_state.board, t = add_to_board(st.session_state.board, tasks)
                st.session_state.raid, r = add_to_raid(st.session_state.raid,
                                                       ok[ok["type"] != "Task"])
                st.session_state.version += 1
                st.success(f"Added {t} task(s) and {r} RAID item(s).")
            ok = tasks
            jira = pd.DataFrame({
                "Summary": ok["task"],
                "Assignee": ok["owner"],
                "Status": "To Do",
                "Issue Type": "Task",
                "Due date": ok["due_date"],
                "Description": "Owner: " + ok["owner"].replace("", "Not assigned")})
            st.download_button("Download for Jira", jira.to_csv(index=False), "jira_import.csv")

with tab2:
    with st.expander("Load or clear tasks"):
        file = st.file_uploader("Upload tasks CSV", type="csv")
        if file and file.file_id != st.session_state.get("loaded"):
            table = read_tasks(file)
            if table is None:
                st.warning("This file needs these columns: " + ", ".join(NEEDED))
            else:
                st.session_state.board = table[NEEDED].astype(object)
                st.session_state.loaded = file.file_id
                st.session_state.version += 1
        if st.button("Clear the board"):
            st.session_state.board = st.session_state.board.iloc[0:0]
            st.session_state.raid = st.session_state.raid.iloc[0:0]
            st.session_state.version += 1
    today = st.date_input("Report date", date(2027, 1, 11))
    end = st.date_input("Sprint end date", date(2027, 1, 15))
    df = st.session_state.board
    if df.empty:
        st.info("The board is empty. Add tasks from Meeting to tasks, or upload a file.")
    else:
        st.subheader("Sprint board")
        st.caption("Tap a Status to change it. Reloading the page resets the board, so save it first.")
        query = st.text_input("🔍 Search the board")
        view = search(df, query)
        board_key = f"board_{st.session_state.version}_{query}"
        st.data_editor(view, key=board_key, hide_index=True, on_change=apply_edits, args=(board_key, view.index),
                       disabled=["Summary", "Due date"],
                       column_config={"Status": st.column_config.SelectboxColumn(
                           options=STATUSES, required=True)})
        st.download_button("Save board (CSV)", df.to_csv(index=False), "sprint_board.csv")
        report = build_report(df, today, end)
        st.header("Sprint status report")
        show = {"On track": (st.success, "🟢"), "Watch": (st.warning, "🟡"), "At risk": (st.error, "🔴")}
        box, light = show[report["health"]]
        box(f"{light} **{report['health']}:** {report['reason']}")
        st.metric("Tasks done", f"{report['done']} / {report['total']}")

        st.subheader("Action needed")
        if report["actions"]:
            for task, owner, due, issue, step in report["actions"]:
                st.markdown(f"**{task}** ({owner}, due {due})  \n{issue} → {step}")
        else:
            st.write("None.")

        for title, rows in [("Coming up", report["upcoming"]), ("Completed", report["completed"])]:
            with st.expander(f"{title} ({len(rows)})"):
                for task, owner, due in rows:
                    st.markdown(f"- {task} ({owner}, {due})")
        with st.expander("Chart"):
            st.bar_chart(df["Status"].value_counts())

        st.download_button("⬇️ Download report (PDF)", make_pdf(report, today, st.session_state.raid),
                           f"sprint_report_{today}.pdf", "application/pdf")

with tab3:
    if st.session_state.raid.empty:
        st.info("No approved risks, issues or changes yet.")
    else:
        def choice(*options):
            return st.column_config.SelectboxColumn(options=list(options), required=True)

        def save_raid():
            for row, values in st.session_state.raid_edit["edited_rows"].items():
                for column, value in values.items():
                    st.session_state.raid.loc[int(row), column] = value

        st.data_editor(st.session_state.raid, key="raid_edit", hide_index=True,
                       on_change=save_raid, disabled=["Type", "Description"],
                       column_config={"Impact": choice("High", "Medium", "Low"),
                                      "Status": choice("Open", "Closed")})
        st.download_button("Save RAID log (CSV)",
                           st.session_state.raid.to_csv(index=False), "raid_log.csv")
