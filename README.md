# AI Sprint Copilot

**Problem:** Project managers lose time turning meeting notes into tasks and writing status updates.

**What it does**
- Finds tasks, owners and due dates in meeting notes
- Lets a person approve them, then downloads a file for Jira
- Flags blocked, overdue and unassigned work
- Drafts a status report

**Modes:** Free demo mode is rule-based and only reads simple sentences. AI mode needs your own Claude API key (paid).

**Limits:** Jira is connected by file import. All data is made up.

**Built with:** Python, Streamlit, pandas, Claude API
