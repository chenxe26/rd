"""Phase 2 team tool: writes one area's section of the situation report.

Function: write_section(area_name, post_texts)

Input:
    area_name (str): the area.
    post_texts (list of str): that area's posts, with personal details hidden.
    Sample: "Delmas 60", ["We are 200 families in Delmas 60 with no water."]

Output (str): the draft section, as short sentences.
    Sample: "Needs: 200 families in Delmas 60 have no water."
    An empty string is valid when the posts state no need and no damage.

Fact Checking checks every sentence of the section against the posts before a coordinator sees it.
Raises ValueError if the LLM's answer can't be used.
"""
import ollama

# This lets the file work both as "python3 llm/report_writer.py" and as "from llm.report_writer import ...".
if __package__:
    from .utils import read_json
else:
    from utils import read_json

#instruction = """TODO: say who the LLM is and what it must do."""
instruction = """You are an AI assistant helping disaster-relief coordinators write situation reports.

Your task is to summarize the needs and damage reported in messages from a specific area.

Use only facts explicitly stated in the provided messages. Do not add assumptions, estimates, or information from your own knowledge.

Write clearly and concisely so coordinators can quickly understand the situation."""

#context = """TODO: the labels, rules and facts the LLM needs."""
context = """Follow these rules:

1. Organize the information into two categories:
   - Needs: requests for water, food, shelter, medical help, rescue, or other assistance.
   - Damage: reported damage to roads, bridges, buildings, homes, power systems, or other infrastructure.

2. Use only the provided messages as evidence. Do not invent facts or explain causes that are not stated.

3. Keep exact numbers, quantities, and location names when they are mentioned. Do not guess missing information.

4. Do not repeat the same incident multiple times. Keep distinct incidents separate, even when they happen in the same area.

5. Do not include personal names, phone numbers, or email addresses in the report.

6. Write short factual sentences. Avoid unnecessary explanations or emotional language.

7. Include a Needs or Damage category only when the messages provide relevant information. Do not invent a statement for a category with no evidence.

8. Do not invent message counts or message IDs. These will be handled by the main program.

9. If none of the messages contains a need or damage, return an empty section string.

10. The examples are only used to demonstrate the output format. Never copy facts, locations, numbers, or damage descriptions from the examples into the actual report. Every reported fact must come from the current query posts.

11. If the current posts do not mention any damage, do not generate a Damage statement, even if the examples contain damage information."""


#examples = """TODO: a few examples of input and the exact output you want."""
examples = """

Example 1:
Area: Harbor Point
Posts:
We are 40 people in Harbor Point without clean water.
Output:
{"section": "Needs: 40 people in Harbor Point need clean water."}

Example 2:
Area: Jacmel
Posts:
The bridge in Jacmel is damaged.
Output:
{"section": "Damage: The bridge in Jacmel is damaged."}

Example 3:
Area: Carrefour
Posts:
A shelter in Carrefour needs blankets.
Output:
{"section": "Needs: A shelter in Carrefour needs blankets."}

Example 4:
Area: Jacmel
Posts:
Is the airport open for tourists this weekend?
Output:
{"section": ""}"""

#output_format = """TODO: the exact JSON the LLM must return."""
output_format = """Return only a valid JSON object with exactly one key:

{"section": "A short report containing only supported Needs and/or Damage statements."}

The value of "section" must be a string.

Use short factual sentences. Include only categories supported by the messages.

If only Needs or only Damage is reported, include only that category.

Never output an empty category heading.
If there is no damage, omit the "Damage:" heading entirely.
If there is no need, omit the "Needs:" heading entirely.
For example, if the posts only mention a need for water, return:
{"section": "Needs: The residents need clean water."}
Do not return an empty string when the posts contain a relevant need or damage.


If there are no relevant needs or damage, use an empty string.

Do not include markdown, explanations, or additional JSON keys."""


def build_prompt(area_name, post_texts):
    posts = ""
    for text in post_texts:
        posts = posts + text + "\n"
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Area: {area_name}
Posts:
{posts}Output:</query>"""
    return prompt


def write_section(area_name, post_texts):
    """Return this area's report section as a string.

    The model must return JSON with one string key, section. An empty string is a
    normal result: the posts stated no need and no damage, so it is not retried.
    A missing section, or a section that is not a string, is asked again, up to 3 times.
    """
    prompt = build_prompt(area_name, post_texts)
    for _ in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500, "temperature": 0},
        )
        try:
            raw = output["response"]
        except (KeyError, TypeError):
            continue
        if not isinstance(raw, str):
            continue
        section = read_json(raw).get("section")
        if isinstance(section, str):
            return section.strip()
    raise ValueError("The LLM did not return a usable section after 3 tries.")


if __name__ == "__main__":
    print(write_section("Delmas 60", ["We are 200 families in Delmas 60 with no water."]))
