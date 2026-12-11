"""Update the standalone prototype from a matching ReliefDesk posts and report export."""

import argparse
import json
from pathlib import Path
import re
import sys

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from main import incident_groups

START = "// BEGIN PHASE 2 INCIDENT DATA"
END = "// END PHASE 2 INCIDENT DATA"
REPORT_LINE = re.compile(
    r"^(Needs|Damage|Offers|Report):\s+(.+?)\s+\((\d+) messages?: (#[0-9]+(?:, #[0-9]+)*)\)$"
)
TITLES = {
    "rescue": "Rescue reported",
    "medical": "Medical assistance reported",
    "food_water": "Food or water reported",
    "shelter": "Shelter reported",
    "infrastructure": "Infrastructure reported",
}
PRIORITIES = {"emergency": "high", "high": "high", "normal": "medium", "low": "low"}


def report_incidents(report):
    """Read public report content, keyed by its supporting post IDs."""
    area = None
    incidents = {}
    for raw_line in report.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("DRAFT situation report"):
            continue
        match = REPORT_LINE.fullmatch(line)
        if not match:
            if re.match(r"^(Needs|Damage|Offers|Report):", line) or not line.isupper():
                raise ValueError(f"Unexpected situation report line: {line[:60]!r}")
            area = line
            continue
        category, claim, count, sources = match.groups()
        ids = frozenset(int(number[1:]) for number in sources.split(", "))
        if area is None or int(count) != len(ids):
            raise ValueError("The situation report has inconsistent area or source IDs.")
        entry = incidents.setdefault(ids, {"area": area, "claims": {}})
        if entry["area"] != area:
            raise ValueError("The same incident appears under two areas in the situation report.")
        entry["claims"].setdefault(category, []).append(claim)
    return incidents


def frontend_incidents(posts, report, include_demo_locations=False):
    if not posts:
        raise ValueError("posts.json is empty. Generate the ReliefDesk outputs first.")
    groups = incident_groups(posts)
    published = report_incidents(report)
    grouped_ids = {frozenset(post["id"] for post in group) for group in groups}
    if published.keys() != grouped_ids:
        raise ValueError("The situation report and posts must come from the same ReliefDesk run.")
    if not groups:
        raise ValueError("This run has no regular incidents to display.")

    incidents = []
    for group in groups:
        message_numbers = sorted(post["id"] for post in group)
        entry = published[frozenset(message_numbers)]
        claims = entry["claims"]
        timestamps = sorted(post["time"] for post in group if post.get("time"))
        priorities = {PRIORITIES.get(post.get("urgency"), "low") for post in group}
        priority = next(level for level in ("high", "medium", "low") if level in priorities)
        type_label = next(
            (TITLES[post["need_type"]] for post in group if post.get("need_type") in TITLES),
            "Community report",
        )
        if claims.get("Offers") and not claims.get("Needs") and not claims.get("Damage"):
            type_label = "Assistance offered"
        elif claims.get("Damage") and not claims.get("Needs"):
            type_label = "Damage reported"
        summary = next(claims[category][0] for category in ("Needs", "Damage", "Offers", "Report") if category in claims)
        location = None
        if include_demo_locations:
            located_post = next((post for post in group if post.get("location")), None)
            if located_post:
                point = located_post["location"]
                location = {
                    "lat": point["latitude"],
                    "lng": point["longitude"],
                    "accuracy": point["accuracy_m"],
                    "messageNumber": located_post["id"],
                }
        incidents.append({
            "id": f"post-{message_numbers[0]}",
            "type": type_label,
            "name": "Place not given" if entry["area"] == "PLACE NOT GIVEN" else entry["area"],
            "priority": priority,
            "summary": summary,
            "needs": claims.get("Needs", []),
            "damage": claims.get("Damage", []),
            "offers": claims.get("Offers", []),
            "messageNumbers": message_numbers,
            "firstReported": timestamps[0] if timestamps else "",
            "latestReport": timestamps[-1] if timestamps else "",
            "location": location,
        })
    return incidents


def update_page(page, incidents, include_demo_locations=False):
    original = page.read_text(encoding="utf-8")
    if original.count(START) != 1 or original.count(END) != 1:
        raise ValueError("The frontend incident data markers are missing or duplicated.")
    before, _, data_and_after = original.partition(START)
    _, _, after = data_and_after.partition(END)
    if END in before:
        raise ValueError("The frontend incident data markers are out of order.")
    # Keep report text inside the script element even if it contains HTML.
    payload = json.dumps(incidents, ensure_ascii=True, indent=2).replace("<", "\\u003c")
    demo_distances = json.dumps(include_demo_locations)
    block = (
        '\nconst incidentSource = "processed";\n'
        f'const useDemoDistanceFallback = {demo_distances};\n'
        f'const incidents = {payload};\n'
    )
    page.write_text(before + START + block + END + after, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--posts", type=Path, default=PROJECT / "data" / "posts.json")
    parser.add_argument("--report", type=Path, default=PROJECT / "data" / "report.txt")
    parser.add_argument("--page", type=Path, default=PROJECT / "index.html")
    parser.add_argument(
        "--include-demo-locations",
        action="store_true",
        help="Include synthetic reporting-device coordinates from a test run.",
    )
    args = parser.parse_args()
    try:
        posts = json.loads(args.posts.read_text(encoding="utf-8"))
        if not posts:
            raise ValueError("posts.json is empty. Generate the ReliefDesk outputs first.")
        incidents = frontend_incidents(
            posts,
            args.report.read_text(encoding="utf-8"),
            include_demo_locations=args.include_demo_locations,
        )
        update_page(args.page, incidents, include_demo_locations=args.include_demo_locations)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"Could not update the frontend: {error}\n")
    print(f"Updated {args.page.name} with {len(incidents)} incidents.")


if __name__ == "__main__":
    main()
