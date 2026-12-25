from datetime import date
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core import extract_tasks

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


def make_pdf(report, today):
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


def apply_edits(key):
    """Save changes made in the board table."""
    board = st.session_state.board
    for row, values in st.session_state[key]["edited_rows"].items():
        for column, value in values.items():
            board.loc[board.index[int(row)], column] = value or None
    st.session_state.version += 1


st.title("AI Sprint Copilot")
st.caption("Turns meeting notes into tasks and tracks sprint risks. Uses made-up sample data.")
key = st.sidebar.text_input("API key (leave empty for free demo mode)", type="password")
if "board" not in st.session_state:
    st.session_state.board = read_tasks(HERE / "sample_tasks.csv")[NEEDED].astype(object)
    st.session_state.version = 0
tab1, tab2 = st.tabs(["Meeting to tasks", "Sprint board"])

with tab1:
    notes = st.text_area("Paste meeting notes", (HERE / "sample_notes.txt").read_text(), height=250)
    if st.button("Find tasks"):
        try:
            st.session_state.tasks = extract_tasks(notes, key)
        except Exception as e:
            st.error(f"Could not read tasks: {e}")
    if st.session_state.get("tasks") == []:
        st.warning("No tasks found.")
    elif st.session_state.get("tasks"):
        table = pd.DataFrame(st.session_state.tasks)
        table.insert(0, "approve", False)
        st.write("Check and correct each task, then tick approve.")
        edited = st.data_editor(table, hide_index=True)
        ok = edited[edited["approve"]]
        if len(ok):
            if st.button("➕ Add to sprint board"):
                st.session_state.board, added = add_to_board(st.session_state.board, ok)
                st.session_state.version += 1
                st.success(f"{added} task(s) added. Open the Sprint board tab.")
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
            st.session_state.version += 1
    today = st.date_input("Report date", date(2027, 1, 11))
    end = st.date_input("Sprint end date", date(2027, 1, 15))
    df = st.session_state.board
    if df.empty:
        st.info("The board is empty. Add tasks from Meeting to tasks, or upload a file.")
    else:
        st.subheader("Sprint board")
        st.caption("Tap a Status to change it. Reloading the page resets the board, so save it first.")
        board_key = f"board_{st.session_state.version}"
        st.data_editor(df, key=board_key, hide_index=True, on_change=apply_edits, args=(board_key,),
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

        st.download_button("⬇️ Download report (PDF)", make_pdf(report, today),
                           f"sprint_report_{today}.pdf", "application/pdf")
