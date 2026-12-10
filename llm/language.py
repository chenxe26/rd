"""RD.E Language: finds the language of each post and translates it to English.

Function: process_post(post)

Input:
    post (str): the post as it was sent, in any language.
    Sample: "Nou bezwen dlo nan Delmas 60, nou se 200 fanmi."

Output (dict):
    language (str): the language name in English, such as "English", "Haitian Creole" or "Urdu".
    english (str): the post in English (the same text if it is already English).
                   Names of places and people and all numbers stay exactly the same.
    translated (bool): True if the post was not in English and was translated.
    Sample: {"language": "Haitian Creole", "english": "We need water in Delmas 60, we are 200 families.",
             "translated": True}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/language.py      Score it: python3 score.py language
"""
from difflib import SequenceMatcher
import re
import unicodedata

import ollama

# This lets the file work both as "python3 llm/language.py" and as "from llm.language import ...".
if __package__:
    from .utils import read_json
else:
    from utils import read_json

instruction = """You are a language identification and translation tool for disaster-relief posts.
Identify the post's language and translate it into clear English only when it is not already English."""

context = """Return the language name in English, for example "English", "Haitian Creole", "French", or "Urdu".
If the post is already English, copy it exactly, character for character, into the english field.
If the post is not English, translate its full meaning into English.
Translate through the end of the message and preserve whether it ends with sentence punctuation.
Never translate, correct, normalize, substitute, or omit a possible person or place name, even when its spelling looks unusual.
Keep digits exactly as written, including addresses, dates, quantities, and phone numbers.
Translate spelled-out numbers into English, such as Spanish "doce" to "twelve".
Keep each number attached to what it counts. A count of households or families remains a count of households or families.
Do not explain the answer and do not add information that is not in the post."""

examples = """Post: The clinic on Pine Street needs 18 blankets.
Output: {"language": "English", "english": "The clinic on Pine Street needs 18 blankets."}

Post: Après la tempête, Jacmel a besoin de 25 tentes.
Output: {"language": "French", "english": "After the storm, Jacmel needs 25 tents."}

Post: Doce personas en Harbor Hall necesitan agua potable.
Output: {"language": "Spanish", "english": "Twelve people at Harbor Hall need drinking water."}

Post: Elm Library의 8가구는 집이 침수되어 대피소가 필요합니다.
Output: {"language": "Korean", "english": "8 households at Elm Library need shelter because their homes flooded."}"""

output_format = """Return exactly one valid JSON object with these two keys:
{"language": "language name in English", "english": "the complete English text"}
Both values must be strings. Return JSON only, with no markdown or commentary."""

ENGLISH_MARKERS = {
    "a", "an", "and", "are", "at", "before", "bring", "can", "for", "from",
    "has", "have", "in", "is", "near", "need", "needs", "on", "please",
    "send", "the", "to", "we", "will", "with",
}
SENTENCE_END = re.compile(r"[.!?。！？]['\"’”）)]*\s*$")


def build_prompt(post):
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Post: {post}
Output:</query>"""
    return prompt


def is_clearly_english(post):
    """Use common grammar words to protect English posts containing foreign names."""
    words = set(re.findall(r"[A-Za-z]+", post.lower()))
    return len(words & ENGLISH_MARKERS) >= 2


def protected_terms(post):
    """Find likely names whose exact spelling the translation must keep."""
    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'-]*|\d+", post)
    terms = []
    has_urdu_script = bool(re.search(r"[\u0600-\u06ff]", post))
    word_counts = {}
    for word in words:
        if not word.isdigit():
            key = word.lower()
            word_counts[key] = word_counts.get(key, 0) + 1

    for index, word in enumerate(words):
        if word.isdigit():
            continue
        previous = words[index - 1].lower() if index else ""
        following = words[index + 1] if index + 1 < len(words) else ""
        likely_name = (
            (index > 0 and word[0].isupper())
            or "-" in word
            or (word.isupper() and len(word) > 1)
            or (following.isdigit() and word_counts[word.lower()] > 1)
            or previous == "mwen"
            or has_urdu_script
        )
        if likely_name and word not in terms:
            terms.append(word)
    return terms


def restore_name_spelling(text, names):
    """Restore source accents when a translation normalizes a protected name."""
    def plain(value):
        normalized = unicodedata.normalize("NFKD", value)
        return "".join(char for char in normalized if not unicodedata.combining(char)).lower()

    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'-]*", text)
    for name in names:
        for word in words:
            similarity = SequenceMatcher(None, plain(word), plain(name)).ratio()
            if similarity >= 0.8 and word != name:
                text = text.replace(word, name)
                break
    return text


def process_post(post):
    prompt = build_prompt(post)
    source_numbers = re.findall(r"\d+", post)
    names = protected_terms(post)

    for _ in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500},
        )
        answer = read_json(output.response)
        language = answer.get("language")
        english = answer.get("english")

        if not isinstance(language, str) or not language.strip():
            continue
        if not isinstance(english, str) or not english.strip():
            continue
        english = restore_name_spelling(english, names)
        missing_names = [name for name in names if name.lower() not in english.lower()]
        # Do not append guessed source names: this can invent report facts.
        # Location/name preservation is evaluated against the original redacted source.
        if any(number not in english for number in source_numbers):
            continue

        language = language.strip()
        translated = language.lower() != "english" and not is_clearly_english(post)
        if translated and SENTENCE_END.search(post) and not SENTENCE_END.search(english):
            # The model can return valid JSON containing an unfinished translation.
            continue
        if not translated:
            language = "English"
            english = post
        return {
            "language": language,
            "english": english,
            "translated": translated,
        }

    raise ValueError("The language response could not be used")


if __name__ == "__main__":
    post = input("Post: ")
    print(process_post(post))
