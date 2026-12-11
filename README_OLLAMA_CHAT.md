# ReliefDesk Phase 3 — Phase 2 incident data + Ollama chat

This update extends your already working PR #11 without editing your team's `main.py`.

## What is connected

- The mobile app retains its alert, incident details, reporting, and chatbot UI.
- `chat_server.py` automatically reads **`data/posts.json`** when it contains *processed* Phase 2 records (the output of `main.py`).
- It groups repeat messages using the stored `duplicate_of` links, excludes `unbelievable`, `unusual`, and `review` records, and exposes a small public **incident summary** through `GET /api/incidents`.
- Each Chatbot question calls **`ollama.chat(model="llama3.2")`** as a strict intent classifier. Python constructs answers from the selected incident's extracted fields.
- If `data/posts.json` is missing or has no regular processed messages, the app automatically returns to the existing **synthetic demonstration incidents**, clearly labeled.
- The existing Report form is still a **frontend-only prototype**. Submitting in the browser does not append to `posts.json` or send real alerts. The Python back end must process messages before they appear as Phase 2 incidents.

## Privacy and important limitations

This version never sends original post bodies, sender IDs, phone numbers, emails, or raw reporting-device GPS coordinates to the browser or Ollama Chat. It uses only a conservative selection of already-redacted, source-matching extraction fields. The HTTP server now **only** serves `index.html` and its explicit `/api/*` endpoints; trying to open `/data/posts.json` gives HTTP 404.

Nevertheless, Phase 2 data contains **unverified** crowdsourced claims. Checking whether an extracted phrase appears in a processed post does not independently verify truth, and the Phase 2 redaction/extraction models can make errors. Use **synthetic test input only** for course demonstrations; do not enter real personal data or deploy this backend to the public internet. Coordinates stored with Phase 2 posts describe *reporters' estimated device positions*, not verified incident sites. **Distance is therefore unavailable in Phase 2 mode** unless a separate verified geolocation workflow is implemented. The original synthetic demo continues to demonstrate approximate distance using fictional positions.

## Update the branch safely

From the root of your existing `rd-phase3-chat` VS Code project, replace:

- `index.html`
- `chat_server.py`
- `README_OLLAMA_CHAT.md`

Add:

- `tests/test_phase2_integration.py`

Do **not** replace your team's `main.py`, `llm/`, `data/posts.json`, or `requirements.txt`.

## Run

Make sure Ollama is running and `llama3.2` is installed. Activate your existing virtual environment, then run:

```bash
python3 chat_server.py
```

Open **http://127.0.0.1:8000**. Initially (if `posts.json` is empty), you should see **Local Ollama chat · synthetic incident evidence**.

To produce processed records from the team's **already provided synthetic test file**, stop `chat_server.py` with Control+C and run:

```bash
python3 main.py --input data/phase2_test.json --reset
```

This uses the entire Phase 2 pipeline and **can take a while on a local LLM**. `--reset` **backs up and resets** existing local posts before processing, so only do this when you're okay replacing the working dataset. The test file is synthetic and includes fictional sender metadata. It has no connection to any live emergency.

If you want a quicker smoke test, create a separate JSON input with only two sample records from the existing fixture (still resets your working posts):

```bash
python3 -c 'import json; p="data/phase2_test.json"; a=json.load(open(p)); json.dump(a[:2],open("data/chat_smoke_input.json","w"),indent=2)'
python3 main.py --input data/chat_smoke_input.json --reset
```

Then start the server again:

```bash
python3 chat_server.py
```

Refresh the browser. `Alerts` will now show event groups from Phase 2, and the chat context will read **Local Ollama chat · Phase 2 processed records**. Ask a question like "What needs have been reported?" or "How many messages describe this incident?". If a record lacks a confirmed detail, the assistant will not fabricate it.

**Note:** The `Report` UI still creates only local demo submissions. It is not yet connected to `main.py` for ingestion. The app does not send iOS system pushes.

## Verify before pushing

```bash
python3 -m unittest discover -s tests -p 'test_chat_server.py' -v
python3 -m unittest discover -s tests -p 'test_phase2_integration.py' -v
```

These are mocked/unit tests. To verify the rubric-required real call, run Ollama + this server and submit a question through the browser; your Terminal should show `POST /api/chat HTTP/1.1" 200`.

To confirm the server does NOT disclose private files, locally browse to `http://127.0.0.1:8000/data/posts.json`; it must return 404.

Only after reviewing and testing, push these changes to your own branch. Your existing PR #11 updates automatically.
