# Demo Video Script (Under Three Minutes)

**0:00–0:20 — Problem and scope**  
“This project explores webhook-triggered automation for incoming text. The current demonstrable action is AI summarization.”

**0:20–0:50 — Create workflow**  
Show the running dashboard, sign in with a locally created account, and create a webhook workflow. Point out that the workflow has a secret webhook key; do not show the full key in a public recording.

**0:50–1:35 — Trigger real execution**  
Send a request to the displayed workflow webhook from a terminal with sample text. If OpenAI is configured, identify that; otherwise explain that the built-in fallback is running.

**1:35–2:15 — Inspect result**  
Open execution history and show the pending/processing transition and final status/output. If the run fails, show the real error rather than presenting it as success.

**2:15–2:45 — Architecture and next steps**  
Briefly show the FastAPI-to-Celery/Redis worker flow and mention safe connector execution and deployment path alignment as remaining work.

Record only after verifying the app and service URLs locally. No live deployment is currently claimed.
