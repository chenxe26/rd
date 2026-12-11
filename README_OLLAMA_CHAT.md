# ReliefDesk Phase 3 — Ollama Chat Integration

This bundle starts from the **exact `index.html` in PR #11**, adding a Python
local backend to its existing **Ask ReliefDesk** interaction. The rest of
Alerts, Incident Details, Report, notification simulation, and styling remain.

## What the Ollama interaction does

Every free-text question AND every suggested-question tap calls `POST /api/chat`.
The Python backend always invokes **`ollama.chat(model='llama3.2')`** to interpret
which part of a selected incident the user wants: area, distance, needs,
damage, report count, updates, or summary. It then builds a factual answer
from a server-owned incident record rather than relying on LLM-generated
numbers, locations, or disaster claims. Safety and unsupported questions get
bounded answers. This is a deliberate, narrow conversational interface.

**Important:** The supplied incident records are synthetic demo data, exactly
matching the three example incidents in the original `index.html`. This
bundle is **not yet integrated with the real Phase 2 `data/posts.json`**.
Replacing synthetic data with privacy-screened, verified Phase 2 incident
records is a separate work item. The app is not a live emergency service.

## Add these files to your team's repo branch

- `index.html` — replace PR #11's current HTML with the updated version
- `chat_server.py` — new file at repository root
- `data/demo_incidents.json` — synthetic server-owned evidence for demo
- `tests/test_chat_server.py` — basic mocked unit tests

All code is stdlib Python except `ollama`, which is **already** in your team's
`requirements.txt`. The original `main.py` and other Phase 2 tools are not changed.

## Run on Mac (VS Code Terminal)

1. Ensure Ollama is installed and running.
2. Open the root folder of your team repository in VS Code.
3. Run:

```bash
python3 -m pip install -r requirements.txt
ollama pull llama3.2
python3 chat_server.py
```

4. Open **http://127.0.0.1:8000** in your browser.
5. Navigate: notification -> incident details -> **Ask about this incident**.
6. Ask: `What do these reports say about clean water?`,
   `How far away is the reporting location?`,
   `Can I safely travel there?`.

When opened as an HTML file or from a static Vercel deployment, the app still
works in **Offline demo** mode, but **does not use `ollama.chat()`**. To satisfy
the rubric, demonstrate the *local server version*, where the context badge
says `Local Ollama chat · synthetic incident evidence`.

## Test

```bash
python3 -m unittest discover -s tests -p 'test_chat_server.py' -v
```

These tests mock `ollama.chat()` and verify the pipeline's routing and
evidence-based rendering; they do not prove a real model works. For end-to-end
verification, run Ollama and the server and ask questions in the browser.

## Constraints and privacy

- The browser sends only `incident_id`, `question`, and the demo distance
  toggle, **not** names, phone numbers, or raw Phase 2 messages.
- The server looks up evidence by incident ID; clients cannot submit their
  own "evidence" for the LLM to treat as true.
- Calculations happen in Python, not the LLM; the reported device position is
  **not** necessarily the exact disaster location.
- Unsupported facts do not appear in the assistant's answer.
- This is local-only (`127.0.0.1`); it will not run as a public Vercel static
  HTML site or push real iOS notifications.
- False confidence is still possible due to *intent misclassification*;
  verify against your team's Phase 3 reliability rubric.
