# CPS 5995 Group 1 — Artifact Traceability System

Wenzhou-Kean University · CPS 5995 Capstone  
Supervisor: Dr. Nasser Mustafa

| Group 1 member | Student ID |
| --- | --- |
| Zijun Xia | 1356509 |
| Mingshi Cai | 1365432 |

Group 1 compared seven requirements submissions for a common traceability case.
The group consolidated 14 functional requirements and five quality and integrity
requirements for the modelling handoff.

## Run the console

Use Python 3.11 and run from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install streamlit
.\.venv\Scripts\python.exe -m streamlit run group1/demo_console/app.py
```

In **Agent Run**, select **Run Agent**, then **Publish to Channel**. Open
**Group Consolidation** to review the comments and build the baseline.
The default Demo Mode uses bundled anonymised fixtures and requires no API credentials.

## Source layout

| Path | Contents |
| --- | --- |
| `group1/demo_console/` | Streamlit demo, baseline fixture and anonymised review examples |
| `assignment3/` | Requirements and modelling agent source |
| `assignment4/` | Design agent source |
| `assignment5/` | Coding and SQL Server agent source, generated Python and T-SQL |

The stand-alone console is the runnable entry point in this repository. Re-running
the course pipelines requires the original course SRS input and modelling tools.
