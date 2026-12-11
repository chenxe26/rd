"""Refresh the alerts demo using the output of a ReliefDesk run.

The alert list, demo notification, and incident detail pages in index.html
share the incident records generated here. This script uses the backend's
incident_groups() function so each group of related posts becomes one card.
The situation report supplies the display text. The post records supply
urgency, timestamps, and the supporting post count.

To rebuild the demo from the repository root using the synthetic test data:

    python3 main.py --input data/phase2_test.json --reset
    python3 scripts/update_frontend_cases.py --include-demo-locations

Then open index.html in a browser. Use posts.json and report.txt from the
same run. The --posts and --report options can point to outputs saved
elsewhere. The script replaces only the incident data block in index.html.

Use --include-demo-locations only with synthetic test data. It includes
test reporting-device coordinates and enables a labeled demo distance for
cases without coordinates. This is an export step to run after processing.
It does not process incoming reports or send live notifications.
"""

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
    """Build one frontend record per group produced by the backend."""
    if not posts:
        raise ValueError("posts.json is empty. Generate the ReliefDesk outputs first.")
    groups = incident_groups(posts)
    published = report_incidents(report)
    # Match by post IDs because one area can have several distinct incidents.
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
    """Replace the generated records while preserving the page and its UI."""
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
