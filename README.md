# ReliefDesk

**Know what matters nearby.** ReliefDesk turns disaster-related community messages into structured incident reports and makes the available information easier to browse, share, and ask about.

<!-- VIDEO TODO: Replace REPLACE_VIDEO_ID with the real uploaded explainer video ID before the final submission. -->
[![Watch the ReliefDesk explainer video — replace video ID before submitting](https://img.youtube.com/vi/REPLACE_VIDEO_ID/hqdefault.jpg)](https://youtu.be/REPLACE_VIDEO_ID)

**[Watch the explainer video](https://youtu.be/REPLACE_VIDEO_ID)** · [Browser-only prototype](https://reliefdeskvercelready.vercel.app/)

> **Demo note:** The video link above is a placeholder until our final video is uploaded. The browser-only preview uses simulated interactions; the actual Ollama chatbot requires the local Python server. Verify the preview URL before sharing this README.

## What is ReliefDesk?

After a disaster, communities may share many short, sometimes multilingual messages about needs and damage. Several messages may describe the same event, while other messages may be incomplete, irrelevant, or contain private information. ReliefDesk helps relief coordinators organize these reports and gives residents and responders a simple way to understand the incident information that is available.

ReliefDesk has two connected experiences:

- **Incident processing (Python + local Ollama):** Translates and organizes submitted message records, redacts personal details from the text used for later processing, identifies needs, damage, offers, places, quantities, and possible duplicates, and drafts a situation report for human review.
- **Mobile-style web interface (`index.html`):** Shows alerts, incident details, priority filters, approximate **demo** distances, a report form, simulated pop-up notifications, and an incident-specific AI assistant.

All included test incidents and locations are **synthetic**. ReliefDesk is a course prototype, not an official emergency information or dispatch service.

## Features and user flow

1. **Browse alerts.** Review processed incident summaries, reported needs, damage, priority, timestamps, and counts of associated messages. The alerts are not independently verified.
2. **Open an incident.** Read the available details and any clearly labeled demo distance. A reporting device's estimated location is not a verified incident location.
3. **Report an incident.** Residents or responders can enter a description, area, approximate number of affected people, and optional contact information. In the browser demo, submitted reports are saved within the demo and are **not** automatically processed by `main.py`.
4. **See a pop-up.** When a report is submitted, another ReliefDesk tab open in the **same browser** can receive a simulated notification. This is not a real phone push notification, and reports are not broadcast to other users on the internet.
5. **Ask ReliefDesk.** Ask questions such as “What supplies are needed here?” or “How many people were injured?” about the selected incident. The assistant uses `ollama.chat()` to classify the question, then constructs its answer from the available incident record. It does not generate new incident facts. If no injury count was reported, it does not substitute a count of affected residents or families.

## Quick start: interactive web app with Ollama

**Requirements:** Python 3.10 or later, [Ollama](https://ollama.com/) installed and running, and the `llama3.2` model. Run commands from the repository root:

```bash
python3 -m pip install -r requirements.txt
ollama pull llama3.2
python3 chat_server.py
```

Visit **http://127.0.0.1:8000** in a browser. Keep the terminal and Ollama running while testing the chatbot. The app uses `data/posts.json` when it contains suitable processed incident records; otherwise, it uses the included synthetic demonstration snapshot/data.

**To test a live local Ollama call:** Open an incident, select **Ask about this incident**, and ask a question. The local server receives a `POST /api/chat` request; `ollama.chat(model="llama3.2")` classifies its intent. Python produces an evidence-limited response from the incident record. Without the Python server, opening `index.html` by itself shows an **offline browser simulation**, not an Ollama-powered response.

## Process a batch of disaster messages

Input must be a JSON list. Each message has `time`, `sender`, `location` (or `null`), and `message`:

```json
[
  {
    "time": "2027-01-12 08:40",
    "sender": "555-0142",
    "location": {
      "latitude": 47.6097,
      "longitude": -122.3331,
      "accuracy_m": 800
    },
    "message": "We are 40 people at Walmart with no clean water after the storm."
  }
]
```

`location` describes an approximate **reporting-device** position, not the confirmed disaster site. The example above is fictional.

Process the included synthetic fixture:

```bash
python3 main.py --input data/phase2_test.json --reset
```

`--reset` backs up and clears any existing processed posts before starting. Omit `--reset` to append new messages. This processing step uses local Ollama and may require several model calls. Alternatively, run `python3 main.py` to enter messages interactively, type `report` to save the report, or `quit` to exit.

### Generated files

| Path | Purpose |
|---|---|
| `data/posts.json` | **Internal only.** Processed records and source metadata, including sender information for coordinator follow-up. Do not publish this file. |
| `data/report.txt` | Draft situation report for coordinators, with grouped needs, damage, offers, supporting counts and message references. |
| `data/side_note.txt` | Unusual, extraordinary/unbelievable, or failed-to-process messages kept separately for human review. |

The report is a **draft**, not an official or automatically dispatched alert. Repeated messages about one event should be grouped without adding the same affected population repeatedly; a single-message event must still be retained.

### Refresh the browser-only incident snapshot (optional)

For a static/offline copy of `index.html`, first generate `posts.json` and `report.txt` from the **same** processing run, then execute:

```bash
python3 scripts/update_frontend_cases.py --include-demo-locations
```

The script refreshes the incident snapshot embedded in `index.html`. **Only use `--include-demo-locations` with synthetic examples.** It creates labeled demo distance information, not verified incident-site coordinates. The local Python chatbot server can read processed incident records directly; this static export step is not required for its API mode.

## How the AI assistant stays grounded

The browser sends a selected incident ID and a user's question to the local `/api/chat` endpoint. The server calls `ollama.chat()` to identify the question type (such as needs, damage, area, affected people, injuries, reports, or safety). The model does **not** receive private raw reports and does **not** author incident facts. A Python response function selects only the fields supported by the chosen incident record.

- Affected household counts are **not** injury or death counts.
- No reported damage does **not** mean an area is safe.
- Reported details and message counts do **not** amount to independent verification.
- Safety, evacuation, and other unsupported claims are not inferred from incomplete records.

In local server mode, the public API exposes a screened incident summary and does not serve the private `data/posts.json` file as a webpage. The client-side prototype and internal processing data serve different audiences.

## Test the project

```bash
# Automated logic/regression tests (model calls are mocked where appropriate)
python3 -m unittest discover -s tests -v

# Check the processing result against the supplied synthetic fixture expectations
python3 scripts/check_phase2.py
```

Automated tests alone do not establish model reliability or real-world accuracy. For a full demo check, run the local Ollama server and verify: alert → details → chatbot question; report → pop-up in another same-browser tab; and a question about an **unreported injury count**, which must not produce an invented number.

## Limitations and privacy

- The included reports are synthetic; community reports would remain **unverified** until reviewed by coordinators or emergency authorities. Translation, extraction, triage, and duplicate detection can be imperfect.
- The browser **Report** form does not yet automatically ingest submissions into the full Phase 2 processing pipeline. The cross-tab notification is a same-browser simulation, not a networked alert or OS-level push.
- Approximate distance in the web demo uses simulated locations or reporting-device estimates. It is not a verified disaster-site distance or a route/ETA.
- The public-facing assistant should not expose sender names, contact details, raw messages, or private device coordinates. Processed internal records require appropriate access controls and human review.
- The static browser demo cannot run local `ollama.chat()` on its own. The Python server listens on `127.0.0.1` and is not a publicly hosted API.
- ReliefDesk cannot verify safety, dispatch rescue, or replace official emergency instructions. In an emergency, contact local emergency services.

## Data credit

The repository's `data/cases.json` is based on the [Disaster Response Messages dataset](https://github.com/rmunro/disaster_response_messages). The course demonstration inputs are synthetic.
