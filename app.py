from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from core import extract_tasks, find_risks, write_report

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


st.title("AI Sprint Copilot")
st.caption("Turns meeting notes into tasks and tracks sprint risks. Uses made-up sample data.")
key = st.sidebar.text_input("API key (leave empty for free demo mode)", type="password")
tab1, tab2 = st.tabs(["Meeting to tasks", "Sprint status"])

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
            jira = pd.DataFrame({
                "Summary": ok["task"],
                "Assignee": ok["owner"],
                "Status": "To Do",
                "Issue Type": "Task",
                "Due date": ok["due_date"],
                "Description": "Owner: " + ok["owner"].replace("", "Not assigned")})
            st.download_button("Download for Jira", jira.to_csv(index=False), "jira_import.csv")

with tab2:
    file = st.file_uploader("Upload tasks CSV (or use the sample)", type="csv")
    today = st.date_input("Report date", date(2027, 1, 11))
    df = read_tasks(file) if file else None
    if file and df is None:
        st.warning("This file can't be used. It needs these columns: "
                   + ", ".join(NEEDED) + ". Showing the sample instead.")
    if df is None:
        df = read_tasks(HERE / "sample_tasks.csv")
    if df is None:
        st.error("sample_tasks.csv on GitHub is wrong. It needs these columns: " + ", ".join(NEEDED))
    else:
        st.metric("Tasks done", f"{(df['Status'] == 'Done').sum()} / {len(df)}")
        st.bar_chart(df["Status"].value_counts())
        st.subheader("Risks")
        st.dataframe(find_risks(df, today), hide_index=True)
        if st.button("Write report"):
            try:
                st.text_area("Draft (check before sending)", write_report(df, today, key), height=350)
            except Exception as e:
                st.error(f"Could not write report: {e}")
