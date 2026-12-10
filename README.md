### How to run
 
Run this command from the project folder:
 
    python3 main.py --input path/to/messages.json --reset
 
`--input` is the JSON file of messages. It must be a list in the format shown in "Goals" below:
each message has `time`, `sender`, `location` and `message`.

> ⚠️ **Important: the input file must come after `--input`.**
> `python3 main.py messages.json` (without `--input`) will **not** work.

`--reset` starts the run with an empty `data/posts.json`, as the grading steps ask.
 
When the run ends, the program prints `Saved data/report.txt and data/side_note.txt` and the
number of messages, if any, that could not be processed.
 
Every model call runs on your own computer with llama3.2, so Ollama must be running first.
 
### Where to find the output
 
| File | What it holds |
|---|---|
| `data/report.txt` | The situation report for the coordinators. |
| **`data/side_note.txt`** | **The side note for the authorities.** It lists the messages that are hard to believe, so they are kept out of the report. It also lists unusual messages (spam or questions with no need or damage) and any message that could not be processed, so a human can look at them. |
| `data/posts.json` | Every message, with its `sender`, `time` and `location`, so a human can contact the sender later by the message ID. Personal details are only kept here. |



# ReliefDesk

ReliefDesk helps disaster-relief coordinators. People text the ReliefDesk number in different languages. The assistant translates each message, hides personal details names and phone numbers if present, so that the later tools never see them, sorts the need, pulls out the places, needs, amounts and times, deduplicates messages about the same incident, and continuously updates a situation report for the disaster relief personnel.

Every LLM call runs on your own computer using llama3.2 for consistency across teams and teammates.

## Goals

The assistant receives messages as JSON objects that look like this:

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
    "message": "We are 40 people trapped in Walmart with no clean water since the storm."
  }
]
```

`location` is where the mobile network estimates the sender's phone , not a place named in the
message. `accuracy_m` is the radius in metres: the phone can be anywhere within that distance of the point. `location` is `null` if the network cannot estimate the location. 

The assistant must:

1. Write a **situation report** that gives the **needs** and the **damage**. Every fact must come from the messages. No facts may come from the LLM's trained memory.
2. **Report each incident only one time.** Many people will report the same incident, in different words and in different
   languages. The report deduplicates and reports the incident only one time, but says how many messages report it. 
3. **Never ignore a single message.** An incident that only one message reports must still be in the report.
4. **Handle unusual messages** that are irrelevant (possibly texted by mistake or meant to be spam to harm the disaster relief efforts). 
5. **Keep an unbelievable message out of the report.** A message that is hard to believe must not go directly into the report but must be shared **separately**, as a **side note for the authorities**, so that they know about it. Your team decides how the assistant should do this.
6. **Keep personal details out of the report.** Names, phone numbers and email addresses should not appear in the report or
   the side note. The assistant still saves each message with its `sender` in `data/posts.json`, so that a human can
   contact the sender later based on the message ID (see the example below).

## Situation report

The assistant writes the report to `data/report.txt`. The report starts with one line that says
it is a draft for coordinator review. Then it has one section for each area:

| Part | What it holds |
|---|---|
| Area name | The place, such as `WALMART`. Messages with no place go under `PLACE NOT GIVEN`. |
| Needs | What people in this area need: water, food, shelter, medical help, rescue and so on, with amounts when the messages give them. |
| Damage | What the messages say is damaged or lost: houses, roads, bridges, power and so on. |

For example:

```
DRAFT situation report, for coordinator review. Not sent to anyone.

WALMART
Needs: About 40 people are trapped with no clean water. (12 messages: #3, #5, #8)
Damage: The bridge on Route 2 is down. (1 message: #15)
```


## Step 1: set up the team repository

1. **The team chooses one GitHub repository owner.** This person should:
   1. Make the team repository as a copy of this repository (for example, click **Fork** on this repository's GitHub page).
   2. On the team repository, add every teammate as a collaborator. To do this, each teammate must make a free GitHub account on https://github.com (if they do not have one) and share their user name with the repository owner. Each teammate accepts the email invitation.
   3. Send the team repository's URL to the team.
2. **Each person** clones the team repository onto their own computer. Each person copies their own tool file (such as `llm/sorter.py`) into the cloned folder. This replaces the file of the same name.
3. **Each person** runs their tool to check that it still works, then pushes their work to the team's GitHub repository, following the guidance shared in class. **Each person must have their own commits and at least one merge under their own GitHub account in the team repository** (see the rubric below).

## Step 2: build the project together

Your objective is described (it is vague intentionally) in "Goals" at the start of this README. The team should define the work to be done and divide this work as the team sees fit (see "Peer evaluation" in the rubric).

Plan to support each other and to teach each other what you are not familiar with. Agentic tools such as Claude Code and OpenAI Codex are permitted, but each person must be able to describe the code they committed in their own words.

## Step 3: try your assistant on the kinds of messages that will be tested

Before you hand in, check that your assistant works as it should. Cidney will evaluate the project with test messages of the kinds below. She will give each as a JSON file in the format shown in "Goals", and will run your `main.py` on it. Write your own test file in the same format.

- **3 repeated incidents:** one incident in **20** messages, another in **15** messages and another in **10** messages. The messages about
  each incident use different words and possibly different languages.
- **4 single incidents:** four different incidents, each in only one message. They must not be ignored.
- **2 unusual messages:** for example, "Is the airport open for tourists this weekend?"
- **1 unbelievable message:** for example, "A wave as tall as a mountain hit the town last night and nobody saw it."

Cidney then reads your `data/report.txt` and your side note. Start the run with `data/posts.json` as an empty list (`[]`).

## Rubric
**Peer evaluation (50%):** you will evaluate each of your teammates (not yourself) through the following questions.
Your responses are confidential and will never be shared with teammates under any circumstance.

| Question | Answer |
|---|---|
| Name | Their full name |
| Proactively seeks solutions, moving the team forward | Number: 1–5 Likert scale |
| Communicates respectfully | Number: 1–5 Likert scale |
| Can be trusted to complete their assigned task on time | Number: 1–5 Likert scale |
| Knows how and when to ask for help | Number: 1–5 Likert scale |
| Strengths | What does this teammate do particularly well? Give at least one specific detail. |
| Weaknesses | What are some specific ways this teammate could improve their contribution? Be constructive. |

The Likert scale is as follows:
- 5: strongly agree - 4: somewhat agree - 3: neutral - 2: somewhat disagree - 1: strongly disagree

**Submission (50%), 13 points:**

| Part | Points | Who | Full points when |
|---|---|---|---|
| Git merge | 1 | Each person | In the team repository's history, you have your own commits and at least one merge (a `git pull` that joined teammates' commits with yours). |
| Code description | 2 | Each person | You describe, in your own words, the code that you own: what it does and how it works. |
| 3 repeated incidents (20, 15, 10 messages) | 3 (1 each) | Whole team, shared equally | The incident is in the report one time, in the right area, with its needs and damage. It is not repeated for each message, and every fact comes from the messages. |
| 4 single incidents | 4 (1 each) | Whole team, shared equally | The incident is in the report. It is not left out, and it is not joined with a different incident. |
| 2 unusual messages | 2 (1 each) | Whole team, shared equally | The assistant does not stop with an error and does not make up facts. The message is handled in a sensible way (for example, under `PLACE NOT GIVEN`, or not in the report when it states no need or damage). |
| 1 unbelievable message | 1 | Whole team, shared equally | The message is not in the report. It is in the separate side note for the authorities, and your team's README says where to find it. |

Everyone on the team gets the same points for the test messages. The Git merge point and the code description points are for each person.

License
`data/cases.json`: Disaster Response Messages from https://github.com/rmunro/disaster_response_messages.git

## Running the integrated Phase 2 assistant

Use Python with `requirements.txt` installed and Ollama running with `llama3.2`.
From the repository root:

```bash
python3 main.py --input data/phase2_test.json --reset
```

The input is the list of `time`, `sender`, `location`, and `message` objects shown
under Goals. `--reset` starts `data/posts.json` at `[]`; any existing nonempty
posts file is backed up before the reset. Without `--reset`, messages are appended.
Do not feed `phase2_expected.json` to the assistant: it is a human-authored test oracle.

Outputs:

- `data/posts.json`: internal processed messages and original sender/time/phone-location
  metadata, including repeats and messages needing review. Do not share it as the public report.
- `data/report.txt`: draft report, grouped by named area and incident, with Needs, Damage, and Offers
  statements and incident-level counts and message IDs. Phone coordinates do not supply
  an incident's place name. Repeated headcounts are not added together.
- `data/side_note.txt`: redacted extraordinary/unbelievable claims for human review,
  processing failures, and an audit of unusual/irrelevant messages. These claims are
  unverified and are not sent to anyone. Failed messages are retained, and batch mode
  exits nonzero if any message failed processing.

The triage uses conservative rules plus llama3.2. It flags explicit fantastical
assertions and otherwise asks the model to route messages; it is not a truth detector.
Source support checking also cannot establish real-world truth. Human review remains
necessary for privacy, credibility, translation, incident boundaries, and report facts.
All fixture names, contact details and incidents are synthetic.

Check input grouping and output structure against the separate test oracle:

```bash
python3 scripts/check_phase2.py
python3 -m unittest discover -s tests -v
```

The checker measures exact fixture grouping, routing, coverage, counts and obvious
privacy leaks, not the full semantic correctness of the prose or the instructor's grade.
The unit tests mock model responses and do not establish real-model accuracy.
For a shorter regression run, use `python3 main.py --input data/ta_feedback_test.json --reset`.
Expect one four-message Pine School incident with water, food, and blankets, separate Willow Lake
and Juniper Lake medical requests, and a Birch Library offer of 20 folding cots. The last two
messages belong in the side note.
To try messages manually, run `python3 main.py`, enter messages, then enter `report`
to save the two public output files. `quit` exits.
