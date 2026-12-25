# AI Sprint Copilot
Live app: https://ai-sprint-copilot-zfnc6yt77qbzwhvoy5gfug.streamlit.app/

## Problem
Project managers lose time tracking meeting actions and reporting sprint status.

## Features
- Turns meeting notes into tasks, risks, issues and scope changes, with human approval
- RAID log with CSV download
- Sprint board with status and owner updates
- Green, Amber or Red sprint health
- PDF status report
- Jira-ready CSV download

## Try it
1. In Meeting to tasks, tap Find items and approve the results.
2. Save the approved items.
3. Change statuses and watch the report update.

## Limits
- The free demo mode is rule-based and reads lines like "Name will ... by 20 January 2027." and lines starting Risk:, Issue: or Change:
- AI mode is optional and needs a Gemini API key.
- The board resets on reload, so save it as CSV.
- Jira is connected by file import. All data is made up.

Built with Python, Streamlit, pandas and ReportLab.
