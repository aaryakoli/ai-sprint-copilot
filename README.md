# AI Sprint Copilot

## Problem
Project managers lose time tracking meeting actions and reporting sprint status.

## Features
- Turns meeting notes into tasks, with human approval
- Sprint board with status and owner updates
- Green, Amber or Red sprint health
- PDF status report
- Jira-ready CSV download

## Try it
1. In Meeting to tasks, tap Find tasks and approve the results.
2. Add them to the sprint board.
3. Change statuses and watch the report update.

## Limits
- The free demo mode is rule-based and reads lines like "Name will ... by 20 January 2027."
- AI mode is optional and needs a Claude API key.
- The board resets on reload, so save it as CSV.
- Jira is connected by file import. All data is made up.

Built with Python, Streamlit, pandas and ReportLab.

## Screenshots

![Approve tasks, sprint board and sprint report](screenshots.jpg)
