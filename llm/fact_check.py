"""RD.C Fact Checking: checks each sentence of a situation report against the posts.

Function: check_report(report, posts)

Input:
    report (str): the draft report in English.
    posts (list of dict): the posts the report is based on, each with id (int) and text (str).
    Sample: "Families in Delmas 60 need water. A clinic opened in Delmas.",
            [{"id": 4, "text": "We are 200 families in Delmas 60 with no water."}]

Output (dict):
    claims (list of dict): one for each sentence, with:
        claim (str): the sentence.
        status (str): supported if a post states the same fact, otherwise not_found.
        post_ids (list of int): the ids of the posts that state the fact ([] if not_found).
    Sample: {"claims": [{"claim": "Families in Delmas 60 need water.", "status": "supported", "post_ids": [4]},
                        {"claim": "A clinic opened in Delmas.", "status": "not_found", "post_ids": []}]}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/fact_check.py      Score it: python3 score.py fact_check
"""
import ollama

# This lets the file work both as "python3 llm/fact_check.py" and as "from llm.fact_check import ...".
if __package__:
    from .utils import split_sentences, read_json
else:
    from utils import split_sentences, read_json

instruction = (
    "You are a fact checker for disaster-relief reports. Check each report sentence against "
    "the posts and return the IDs of all posts that independently support its meaning."
)

context = (
    "Check each post separately. If the post's meaning implies the report sentence, include "
    "its ID, even with different wording, numeric format, or extra facts in the post. "
    "Permission for an activity supports that people are allowed to perform it. A question "
    "supports the fact that the question was asked.\n\n"
    "Match the actor, action, affected object, place, time, quantity, cause, and restriction "
    "whenever stated. Every detail must refer to the same event in that one post. "
    "A similar topic, place, or need does not by itself establish a different action. "
    "If any stated detail conflicts or is missing, omit that ID. "
    "A report may omit extra source details, provided every fact it states still follows "
    "from that post. "
    "Verify the claim's named subject and location for each ID before including it."
)

examples = """Posts:
#35: Members only may reserve the art studio.
#69: Visitors may reserve the reading room.
Sentence: A member can reserve the art studio.
Evidence: #35 gives members permission. #69 names a different group and room.
Output: {"post_ids": [35]}

Posts:
#35: Members only may reserve the art studio.
#69: Visitors may reserve the reading room.
Sentence: Every visitor may reserve the art studio.
Evidence: #35 limits studio reservations to members. #69 permits reservations in a different room.
Output: {"post_ids": []}

Posts:
#17: The ceramics club lent twelve tools to the dance group.
#49: The dance group borrowed 12 tools from the ceramics club.
#76: The ceramics club counted twenty tools.
Sentence: The dance group borrowed twelve tools from the ceramics club.
Evidence: #17 and #49 describe that loan. #76 counts inventory.
Output: {"post_ids": [17, 49]}"""

output_format = (
    "Return only {\"post_ids\":[...]}. Use integer IDs, and return {\"post_ids\":[]} when no "
    "post qualifies."
)


def build_prompt(sentence, posts):
    numbered = ""
    for post in posts:
        numbered = numbered + "#" + str(post["id"]) + ": " + post["text"] + "\n"
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Posts:
{numbered}Sentence: {sentence}
Output:</query>"""
    return prompt


def check_report(report, posts):
    sentences = split_sentences(report)
    claims = []
    for sentence in sentences:
        post_ids = []
        for post in posts:
            if sentence.rstrip(".!?") in post["text"]:
                post_ids.append(post["id"])
        remaining = [post for post in posts if post["id"] not in post_ids]
        if remaining:
            prompt = build_prompt(sentence, remaining)
            valid_ids = [post["id"] for post in remaining]
            attempts = 0
            while attempts < 3:
                attempts += 1
                output = ollama.generate(
                    model="llama3.2",
                    prompt=prompt,
                    format="json",
                    options={"num_predict": 500}
                )
                answer = read_json(output.response)
                candidate_ids = answer.get("post_ids")

                if isinstance(candidate_ids, list):
                    valid = True
                    for post_id in candidate_ids:
                        if type(post_id) is not int or post_id not in valid_ids:
                            valid = False
                            break
                    if valid:
                        post_ids = sorted(set(post_ids + candidate_ids))
                        break
            else:
                raise ValueError("The LLM did not return valid post_ids after 3 tries.")
        if post_ids:
            status = "supported"
        else:
            status = "not_found"

        claims.append({
            "claim": sentence,
            "status": status,
            "post_ids": post_ids
        })

    return {"claims": claims}

if __name__ == "__main__":
    report = input("Report: ")
    posts = [{"id": 4, "text": "We are 200 families in Delmas 60 with no water."},
             {"id": 7, "text": "The road to Jacmel is open again."}]
    print(check_report(report, posts))
