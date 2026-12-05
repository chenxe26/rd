"""Phase 2 team tool: checks whether a new post repeats an earlier post.

Function: find_duplicate(text, need_type, kind, places, posts)

Input:
    text (str): the new post, with personal details hidden.
    need_type (str): the new post's need type, from the Sorter.
    kind (str): the new post's kind, from Details.
    places (list of str): the new post's places, from Details.
    posts (list of dict): saved posts, each with id, duplicate_of, need_type, kind, places and text.
    Sample: "Family stuck under a house on Rue 4", "rescue", "request", ["Rue 4"],
            [{"id": 1, "duplicate_of": None, "need_type": "rescue", "kind": "request",
              "places": ["Rue 4"], "text": "Family trapped under a house, Rue 4"}]

Output (dict):
    duplicate_of (int or None): the matching post's id, or None if there is no match.
    Sample: {"duplicate_of": 1}

The code keeps only earlier posts with the same need type at the same place
(same_place in utils.py, or one place name inside the other). The LLM then chooses which of those posts, if any, is the same situation.
Raises ValueError if the LLM's answer can't be used.
"""
import ollama

if __package__:
    from .utils import same_place, read_json
else:
    from utils import same_place, read_json

instruction = """You help disaster-relief coordinators. You read a new text message and a numbered list of
earlier messages. You decide if the new message reports the SAME situation as one of the earlier messages:
the same people or the same building/object, with the same problem, at the same place."""

context = """Many different people send messages about the same situation, so repeats are common.
A message is still the SAME situation when it:
- uses different words, or was translated from another language;
- gives more or fewer details, or a different number ("40 people", "about forty of us", "a big group");
- is an update, for example "still no water" or "please hurry".
Messages are NOT the same situation when:
- they talk about different people, groups or buildings, even on the same street;
- they talk about different problems, for example no food versus no water;
- the only thing they share is the street name or the area.
Read every listed post before you answer. The matching post can be any number, not only 1.
If no listed post is the same situation, answer 0."""

examples = """Posts:
1. 40 people trapped in Walmart with no clean water.
New post: We are about forty people stuck inside the Walmart, no water to drink since the storm.
Output: {"reason": "Same group in the Walmart with the same water problem.", "post": 1}

Posts:
1. The bridge on Route 2 is down.
2. The school roof on Route 2 fell in.
New post: Route 2 school building damaged, the roof collapsed.
Output: {"reason": "Same school roof on Route 2 as post 2.", "post": 2}

Posts:
1. Family trapped under a house on Rue 4.
2. Old man stuck in his car on Rue 4.
New post: Two children trapped inside a collapsed shop on Rue 4.
Output: {"reason": "Different people in a different building; only the street is the same.", "post": 0}

Posts:
1. Hospital on Main Street has no electricity.
New post: Still no power at the Main Street hospital, patients on machines need help!
Output: {"reason": "Same hospital with the same power problem, now with more detail.", "post": 1}"""

output_format = """Return only JSON with two keys, in this order:
reason: one short sentence that compares the new post with the listed posts;
post: a whole number, 0 if the new post is not the same situation as any listed post,
or the number of the listed post that is the same situation.
Example: {"reason": "Same people at the same place with the same problem.", "post": 2}"""


def build_prompt(text, candidates):
    numbered = ""
    number = 1
    for post in candidates:
        numbered = numbered + str(number) + ". " + post["text"] + "\n"
        number += 1
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Posts:
{numbered}New post: {text}
Output:</query>"""
    return prompt


def find_duplicate(text, need_type, kind, places, posts):
    # 1. Keep only the earlier posts that could be the same situation.
    candidates = []
    for post in posts:
        if post["duplicate_of"] is not None:
            continue  # this post is itself a repeat, so compare with its first post instead
        # kind is not checked: the same situation can come as a "request" or a "report"
        # "other" means the Sorter was not sure, so it may still match any need type
        if post["need_type"] != need_type and need_type != "other" and post["need_type"] != "other":
            continue
        at_same_place = False
        for new_place in places:
            for old_place in post["places"]:
                new_lower = new_place.lower()
                old_lower = old_place.lower()
                # also count "Route 2 of Riverside" and "Riverside" as the same place
                if same_place(new_place, old_place) or new_lower in old_lower or old_lower in new_lower:
                    at_same_place = True
        # Details sometimes misses the place; then look for the old post's place name in the text
        for old_place in post["places"]:
            if len(old_place) >= 4 and old_place.lower() in text.lower():
                at_same_place = True
        if at_same_place:
            candidates.append(post)

    if not candidates:
        return {"duplicate_of": None}

    # 2. Ask the LLM which candidate, if any, is the same situation.
    prompt = build_prompt(text, candidates)
    tries = 0
    while tries < 3:
        tries += 1
        # temperature 0 makes the answer the same each time for the same input
        response = ollama.generate(model="llama3.2", prompt=prompt, format="json",
                                   options={"num_predict": 500, "temperature": 0})
        answer = read_json(response["response"])
        number = answer.get("post")
        if isinstance(number, int) and 0 <= number <= len(candidates):
            # 3. Turn the list number into the post's id.
            if number == 0:
                return {"duplicate_of": None}
            return {"duplicate_of": candidates[number - 1]["id"]}

    raise ValueError("The LLM did not give a usable answer for find_duplicate")


if __name__ == "__main__":
    posts = [{"id": 1, "duplicate_of": None, "need_type": "rescue", "kind": "request",
              "places": ["Rue 4"], "text": "Family trapped under a house, Rue 4"}]
    print(find_duplicate("Please help, family stuck under a house on Rue 4", "rescue", "request", ["Rue 4"], posts))