# ReliefDesk

**Turn a flood of disaster text messages into one clear, private situation report, and let people nearby see what matters.**

[![Watch the ReliefDesk demo](https://img.youtube.com/vi/VIDEO_ID/maxresdefault.jpg)](https://youtu.be/VIDEO_ID)

▶ Click the image to watch a demo of ReliefDesk (under 5 minutes).

Try the web app: **https://reliefdeskvercelready.vercel.app/**

---

## What ReliefDesk does

After a disaster, people send hundreds of short messages in many languages: "we need water", "the bridge collapsed", "I can bring 20 cots". Many messages describe the same incident, some include private phone numbers, and a few are spam or impossible to believe. Relief coordinators don't have time to read them all.

ReliefDesk has two parts:

1. **A processing assistant (Python)** reads every message, translates it, hides personal details, groups repeats of the same incident, and writes a draft situation report for coordinators. Every model call runs locally with **llama3.2 through Ollama**.
2. **A mobile-style web app (`index.html`)** shows the processed incidents to people in the area: an alert pops up, users browse nearby incidents, report what they see, get live alerts when someone else reports, and ask questions about a single incident.

All names, contact details and incidents in this repository are synthetic.

---

## How a message flows through ReliefDesk

```
Message in any language
  → Hide personal details (names, phones, emails)
  → Detect language and translate to English
  → Triage: real need/damage, unusual (spam, no need), or unbelievable
  → Sort the need type and urgency
  → Extract places, needs, amounts and times
  → Find duplicates: is this the same incident as an earlier message?
  → Write the situation report, then fact-check every sentence against the messages
  → Export incidents to the web app
```

| Step | File | What it does |
|---|---|---|
| Privacy | `llm/privacy.py` | Replaces names, phone numbers and emails with `[NAME]`, `[PHONE]`, `[EMAIL]` before any other tool sees the text. |
| Language | `llm/language.py` | Detects the language and translates the message to English. |
| Triage | `llm/triage.py` | Routes each message: regular disaster report, unusual (spam, greetings, questions with no need), or unbelievable (for example, an alien sighting). |
| Sorter | `llm/sorter.py` | Labels the need type (water, food, medical, shelter, rescue, …) and urgency. |
| Details | `llm/details.py` | Pulls out the kind of message (request, damage, offer), places, needs, amounts and times. |
| Duplicates | `llm/duplicates.py` | Compares a new message only with earlier messages about the same named place, then asks the model whether it describes the same problem. |
| Report writer | `llm/report_writer.py` | Writes each area's Needs, Damage and Offers sentences with `ollama.chat()`. |
| Fact check | `llm/fact_check.py` | Checks that every report sentence is supported by the source messages. |

---

## Features

### For relief coordinators

- **One report instead of hundreds of messages.** `data/report.txt` lists each incident once, grouped by area, with Needs, Damage and Offers, how many messages support it, and their message IDs.
- **Repeats are counted, not added up.** Twenty messages about "40 people need water at Walmart" become one incident with 20 supporting messages, not 800 people.
- **Separate problems stay separate.** An insulin request at Walmart is not merged with the water shortage at the same place.
- **Privacy by default.** Personal details are hidden before translation and never appear in the report or side note. The original sender, time and phone location are kept only in internal storage (`data/posts.json`) so a coordinator can follow up by message ID.
- **A side note for doubtful messages.** `data/side_note.txt` keeps unbelievable claims, unusual messages and processing failures out of the report so a person can review them.
- **Nothing is lost.** If a model call fails, the message is still saved and marked for review.

### For people in the area (web app)

- **Pop-up alerts.** An iOS-style notification shows the most important incident, even while the user is in another app. Tap it to open the details.
- **Live alerts from other users.** When someone submits a report, every other open ReliefDesk page in the same browser shows a pop-up right away. The new report appears at the top of the Alerts list. Its priority comes from the report: immediate danger is high, a request for help or a damage report is medium, and anything else is low. The private contact field is never shared.
- **Nearby alerts.** A list of incidents from the processed report, sorted by approximate distance and filterable by high, medium or low priority.
- **Incident details.** Summary, reported needs, damage and offers, approximate straight-line distance, number of supporting messages, and the time of the first and latest report. Every incident is labeled as unverified.
- **Report what you see.** A step-by-step form: choose a category (need help, damage or hazard, offer help, other), add a place, describe the situation, and optionally add the number of people, the kind of help needed, whether there is immediate danger, a simulated phone location, and a private follow-up contact. "My reports" lists your submissions.
- **Ask ReliefDesk.** Ask questions about one incident, such as "What help is needed?", "Where is it?", "How far away is it?" or "Is it safe?". Answers come only from that incident's records and cite the supporting message IDs. If the records don't answer the question, ReliefDesk says so instead of guessing.

---

## Getting started

### Requirements

- Python 3.10 or newer
- [Ollama](https://ollama.com) running locally with the `llama3.2` model
- A modern web browser (Chrome, Edge, Firefox or Safari)

```bash
ollama pull llama3.2
pip install -r requirements.txt
```

### 1. Process a batch of messages

From the project folder:

```bash
python3 main.py --input data/phase2_test.json --reset
```

- `--input` must come before the file name. `python3 main.py messages.json` will not work.
- The input file is a JSON list. Each message has `time`, `sender`, `location` and `message`:

  ```json
  [{"time": "2027-01-12 08:00", "sender": "+1 555 0100",
    "location": {"latitude": 47.61, "longitude": -122.33, "accuracy_m": 800},
    "message": "At Walmart, 40 people have no clean drinking water after the storm."}]
  ```

  `location` can be `null`.
- `--reset` starts with an empty `data/posts.json` and backs up any earlier data. Without it, new messages are added to the existing ones.

When the run ends, the program prints `Saved data/report.txt and data/side_note.txt` and how many messages, if any, need review.

| Output | What it holds |
|---|---|
| `data/report.txt` | The draft situation report for coordinators. |
| `data/side_note.txt` | Unbelievable claims, unusual messages and processing failures, for human review. |
| `data/posts.json` | Every processed message with its sender, time and location. Internal only; do not share it. |

### 2. Enter messages one by one

```bash
python3 main.py
```

Type a message and press Enter to process it. Type `demo` to run the sample cases, `report` to save the report and side note, and `quit` to exit.

### 3. Show the results in the web app

```bash
python3 scripts/update_frontend_cases.py --include-demo-locations
```

This reads `data/posts.json` and `data/report.txt` from your last run and writes the incidents into `index.html`. Use `--include-demo-locations` only with the synthetic test data. Use `--posts` and `--report` to point to output files saved elsewhere.

### 4. Open the web app

Open `index.html` in your browser (double-click it), or use the online version: https://reliefdeskvercelready.vercel.app/

**A quick tour:**

1. Wait for the pop-up on the phone's home screen, or click **Trigger alert**. Tap the pop-up to open the incident.
2. Tap **Ask about this incident** and try a suggested question.
3. Open **Alerts** and switch between priority filters.
4. Open **Report**, click **Try an example**, then **Submit report**. Check **My reports**.
5. **Live alerts:** open the page in a second tab of the same browser. Submit a report in one tab, and a pop-up appears in the other.
6. Click **Reset** to start over.

---

## Testing

```bash
python3 scripts/check_phase2.py
python3 -m unittest discover -s tests -v
```

- `check_phase2.py` compares your last run with `data/phase2_expected.json`: grouping, routing, message counts and obvious privacy leaks. Run the batch command in step 1 first.
- The unit tests replace model calls with fixed answers, so they check the program's logic without Ollama. They do not measure how accurate the model is.
- For a shorter check, run `python3 main.py --input data/ta_feedback_test.json --reset`. Expect one four-message Pine School incident (water, food and blankets), separate Willow Lake and Juniper Lake medical requests, a Birch Library offer of 20 folding cots, and the last two messages in the side note.
- To score a single tool on its test cases: `python3 score.py sorter` (also `privacy`, `fact_check`, `details`, `language`).

Do not use `phase2_expected.json` as input. It is the answer key.

---

## Project structure

```
main.py                          Command-line assistant: batch and interactive modes
index.html                       Web app (single file, no build step)
llm/                             One file per processing step (see the table above)
scripts/update_frontend_cases.py Exports processed incidents into index.html
scripts/check_phase2.py          Checks a run against the answer key
tests/test_pipeline.py           Unit tests with mocked model calls
score.py                         Scores one tool on its test cases
data/                            Test messages, answer key, tool cases and run outputs
```

---

## Limitations

- ReliefDesk does not dispatch help. Anyone in immediate danger should contact local emergency services.
- All reports are unverified community messages. A coordinator must review the draft report before it is used.
- Triage flags doubtful claims but is not a truth detector, and the fact check confirms that a sentence matches the messages, not that it is true.
- Model answers can vary between runs, especially when grouping messages written in different languages.
- In the web app, live alerts reach other tabs in the same browser only; reaching other devices would need a shared server. Distances are straight-line estimates from simulated positions, and new reports submitted in the app are not run through the processing assistant.
