"""RD.B Privacy: hides names, phone numbers and email addresses before the post is saved.

Function: redact(text)

Input:
    text (str): a post in English.
    Sample: "We need water in Delmas 60. Call me, Marie Joseph, at 509-555-0199."

Output (dict):
    redacted_text (str): the text with each item replaced by [NAME], [PHONE] or [EMAIL].
                         Places stay, because responders need them.
    items_hidden (int): how many items were hidden.
    Sample: {"redacted_text": "We need water in Delmas 60. Call me, [NAME], at [PHONE].", "items_hidden": 2}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/privacy.py      Score it: python3 score.py privacy
"""
import re
import ollama

# This lets the file work both as "python3 llm/privacy.py" and as "from llm.privacy import ...".
if __package__:
    from .utils import read_json
else:
    from utils import read_json

PLACEHOLDERS = {"names": "[NAME]", "phones": "[PHONE]", "emails": "[EMAIL]"}
FACILITY_SUFFIX = r"(?!\s+(?:bridge|clinic|hall|hospital|library|park|road|school|shelter|street)\b)"
# The LLM sometimes lists these words as names. They are never names, so never hide them.
NOT_NAMES = ["someone", "somebody", "anyone", "everyone", "nobody", "neighbor", "neighbors",
             "owner", "resident", "residents", "we", "they", "i", "me", "my"]

instruction = """You are a privacy assistant for disaster-relief messages.
Find personal names, phone numbers, email addresses, and places.
Only identify exact phrases from the post. Do not rewrite the post.
Return a JSON object and nothing else."""

context = """A personal name identifies an individual person, not a town, street,
organization, building, hospital, school, or job title.
Places include cities, neighborhoods, streets, parks, bridges, and buildings.
Keep all places: responders need to know where help is needed.
Copy each detected item exactly as written, including capitalization.
Do not guess information that is not present. Use [] if a category is empty.
Do not treat words such as 'someone', 'neighbor', or 'we' as names."""

examples = """Post: Water is needed in Jacmel. Contact Maya Chen at 202-555-0144.
Output: {"names": ["Maya Chen"], "phones": ["202-555-0144"], "emails": [], "places": ["Jacmel"]}

Post: The clinic on Palm Street needs blankets. Email helpdesk@example.com.
Output: {"names": [], "phones": [], "emails": ["helpdesk@example.com"], "places": ["Palm Street"]}

Post: Someone near North Bridge needs a ride.
Output: {"names": [], "phones": [], "emails": [], "places": ["North Bridge"]}"""

output_format = """Return valid JSON with exactly these four keys:
{"names": ["person name"], "phones": ["phone number"],
 "emails": ["email address"], "places": ["place name"]}
All four values must be lists of strings. Use [] when there are no matches.
Do not include markdown, explanations, or extra keys."""


def build_prompt(text):
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Post: {text}
Output:</query>"""
    return prompt


def should_hide(item, key, text, places):
    """Return True only when an item is suitable for redaction."""
    item = item.strip()
    if not item or item.lower() not in text.lower():
        return False

    if key == "emails" and "@" not in item:
        return False
    if key == "phones" and sum(character.isdigit() for character in item) < 7:
        return False

    if key == "names":
        if item not in text or "[" in item or "]" in item or item.upper() in {"NAME", "PHONE", "EMAIL"}:
            return False
        if re.search(r"\b(?:people|families|adults?|children|one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|thirty|forty|fifty|hundred)\b", item, re.I):
            return False
        if len(item) < 2 or item[0].islower() or item.lower() in NOT_NAMES:
            return False
        if "@" in item or any(character.isdigit() for character in item):
            return False
        if "association" in item.lower():
            return False
        # A location written as a heading (e.g., "Town: Region:") stays visible.
        label_pattern = r"(?:^|:)\s*" + re.escape(item) + r"[^.!?]{0,25}:"
        if re.search(label_pattern, text, re.I):
            return False
        # A location must not be mistaken for someone's name.
        for place in places:
            place = place.strip().lower()
            if place and (item.lower() in place or place in item.lower()):
                return False
        if re.search(r"\b(?:street|road|route|bridge|hospital|school|park|church|camp|river|house)\b", item, re.I):
            return False
        # 'in Delmas' and 'near Jacmel' usually describe locations, not people.
        location_pattern = r"\b(?:in|at|near|on|around|from)\s+(?:the\s+)?" + re.escape(item) + r"\b"
        if re.search(location_pattern, text, re.I):
            return False

    return True


def find_obvious_contacts(text):
    """Use simple patterns as a backup when the LLM misses an obvious contact."""
    emails = re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
    phones = re.findall(r"(?<!\w)(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}(?!\w)", text)
    name_pattern = (r"\b(?i:my name is|my sister is|my brother is|named|contact(?: person)?\s*:?|thanks,|call me,|reach|ask for)\s*"
                    r"([A-Z][a-z]+(?:[-'][A-Z][a-z]+)?(?:\s+[A-Z][a-z]+(?:[-'][A-Z][a-z]+)?){0,2})")
    names = re.findall(name_pattern, text)
    return {"names": names, "phones": phones, "emails": emails}


def redact(text):
    prompt = build_prompt(text)
    keys = ["names", "phones", "emails", "places"]

    # Try at most three times to get a complete, valid JSON answer.
    for attempt in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500}
        )
        answer = read_json(output.response)
        valid = all(isinstance(answer.get(key), list) and
                    all(isinstance(item, str) for item in answer[key])
                    for key in keys)
        if valid:
            break
    else:
        raise ValueError("LLM did not return four valid lists after 3 tries")

    backup = find_obvious_contacts(text)
    redacted_text = text
    items_hidden = 0

    # Email and phone are replaced before names, to avoid partial replacements.
    for key in ("emails", "phones", "names"):
        items = answer[key] + backup[key]
        seen = set()
        for item in sorted(items, key=len, reverse=True):
            item = item.strip()
            if item.lower() in seen:
                continue
            seen.add(item.lower())
            if not should_hide(item, key, text, answer["places"]):
                continue
            pattern = r"(?<!\w)" + re.escape(item) + r"(?!\w)"
            if key == "names":
                pattern += FACILITY_SUFFIX
            redacted_text, count = re.subn(
                pattern, PLACEHOLDERS[key], redacted_text, flags=re.IGNORECASE
            )
            items_hidden += count

    return {"redacted_text": redacted_text, "items_hidden": items_hidden}


if __name__ == "__main__":
    text = input("Text: ")
    result = redact(text)
    print(result)
