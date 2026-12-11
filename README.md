# ReliefDesk

**Turns a flood of disaster text messages into one clear, private situation report, and shows people nearby what matters.**

[![Watch the ReliefDesk demo](https://img.youtube.com/vi/VIDEO_ID/maxresdefault.jpg)](https://youtu.be/VIDEO_ID)

▶ Click to watch the demo · Try the web app: **https://reliefdeskvercelready.vercel.app/**

> **🔔 Try live alerts:** open the web app in **two tabs**. In one tab, go to **Report → Try an example → Submit report**. The other tab shows a pop-up.

## What it does

After a disaster, people send many short messages in different languages. Many repeat the same incident, some contain private phone numbers, and some are spam or hard to believe. ReliefDesk has two parts:

**1. Processing assistant (Python, llama3.2 via Ollama)** — for relief coordinators
- Hides names, phones and emails, then translates each message to English
- Separates real needs and damage from spam and unbelievable claims
- Extracts places, needs, amounts and times, and groups messages about the same incident
- Writes a draft report (`data/report.txt`) that lists each incident once with its supporting message count, then fact-checks every sentence
- Keeps doubtful messages in `data/side_note.txt` for human review

**2. Web app (`index.html`)** — for people in the area
- **Pop-up alerts** for important incidents, even while using another app
- **Live alerts:** when someone submits a report, other open ReliefDesk tabs in the same browser show a pop-up right away
- **Nearby alerts** sorted by distance and filtered by priority
- **Incident details:** needs, damage, distance and supporting messages, labeled as unverified
- **Report form** for sharing what you see; your private contact is never shared
- **Ask ReliefDesk:** ask about one incident; answers use only its records and cite message IDs

All data in this repository is synthetic.

## How to run

Requires Python 3.10+, and [Ollama](https://ollama.com) running with `llama3.2`.

```bash
ollama pull llama3.2
pip install -r requirements.txt

# Process a batch of messages
python3 main.py --input data/phase2_test.json --reset

# Send processed incidents to the web app
python3 scripts/update_frontend_cases.py --include-demo-locations
```

Then open `index.html` in a browser.

- Each input message has `time`, `sender`, `location` (or `null`) and `message`. Put `--input` before the file name.
- `--reset` starts from empty data. Without it, new messages are added to earlier ones.
- Run `python3 main.py` with no arguments to type messages one by one. Type `report` to save the report and `quit` to exit.

| Output | Contents |
|---|---|
| `data/report.txt` | Draft situation report for coordinators |
| `data/side_note.txt` | Doubtful, unusual or failed messages for review |
| `data/posts.json` | All messages with sender details (internal only) |

## Testing

```bash
python3 scripts/check_phase2.py          # compare the last run with data/phase2_expected.json
python3 -m unittest discover -s tests    # logic tests, no Ollama needed
```

## Limitations

- ReliefDesk does not dispatch help. In an emergency, contact local emergency services.
- Reports are unverified and need coordinator review. Model results can vary between runs.
- After translation, the same place can be named differently (for example, "Route 2 at Riverside" and "the bridge on Route 2 in Riverside"), so some non-English messages about the same incident may appear as separate incidents.
- Live alerts reach other tabs in the same browser only. Distances use simulated positions.
