"""Fill the demo with about a month of made-up training, through the app's own API.

The demo's plan starts three full weeks before this one, so today is in week 4 and next week is
not a deload. It only talks to
the demo's address, and does nothing if the demo already has workouts.
"""

import json
import random
import urllib.error
import urllib.request
import uuid
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

API = "http://localhost:8010"
ROOT = Path(__file__).resolve().parents[1]
rng = random.Random(7)
token = ""

# First working weights in kg. Bodyweight exercises have none.
START = {
    "chest_supported_row": 40,
    "landmine_press_half_kneeling": 15,
    "lat_pulldown_neutral": 45,
    "romanian_deadlift": 60,
    "face_pull": 15,
    "cable_external_rotation": 5,
    "pallof_press": 10,
    "goblet_squat": 24,
    "trap_bar_deadlift": 80,
    "bulgarian_split_squat": 12,
    "one_arm_db_row": 24,
    "standing_calf_raise": 60,
    "seated_calf_raise": 35,
    "lateral_raise": 6,
    "incline_db_press": 16,
    "seated_cable_row": 45,
    "cable_fly_low_to_high": 7.5,
    "biceps_curl": 10,
    "rope_pushdown": 17.5,
}

# (week, workout, weekday number, pain during, effort, energy, sleep, soreness, note)
LOG = [
    (1, "gym_a", 0, 2, 3, 4, 4, {}, "First session. Kept everything light."),
    (1, "gym_b", 3, 1, 3, 4, 3, {"back": "mild"}, None),
    (2, "gym_a", 0, 4, 4, 2, 2, {"legs": "strong"}, "The last push-up set was a grind."),
    (2, "gym_b", 3, 1, 3, 3, 4, {}, None),
    (2, "gym_c", 6, 1, 2, 4, 5, {"legs": "mild"}, "Quick one before lunch."),
    (3, "gym_a", 0, 2, 3, 3, 4, {}, None),
    (3, "gym_b", 3, 0, 4, 3, 3, {"back": "mild"}, "Trap bar felt great."),
    (3, "gym_c", 6, 0, 3, 5, 4, {"legs": "strong"}, None),
    (4, "gym_a", 0, 1, 3, 4, 5, {}, "Rows are getting easy."),
]


def call(method, path, body=None, auth=None):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if auth or token:
        headers["Authorization"] = f"Bearer {auth or token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(API + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {path}: {exc.code} {exc.read().decode()[:500]}") from exc
    return json.loads(raw) if raw else None


def log_workout(template_id, start, last):
    plan = call("GET", f"/workouts/{template_id}/plan")
    session, at = uuid.UUID(int=rng.getrandbits(128), version=4), start + timedelta(minutes=9)
    body = {"template_id": template_id, "started_at": start.isoformat()}
    call("PUT", f"/sessions/{session}", body)
    for item in plan["items"]:
        exercise, target = item["exercise"], item["target"]
        weight = target["weight"] if target else START.get(exercise["key"])
        goal = (target and target["reps"]) or (
            item["rep_max"] and max(item["rep_min"], item["rep_max"] - 1)
        )
        for number in range(1, item["sets"] + 1):
            tired = number == item["sets"] and rng.random() < 0.2
            done = {"seconds": item["seconds"]} if item["seconds"] else {"reps": goal - tired}
            call(
                "PUT",
                f"/sessions/{session}/sets/{uuid.UUID(int=rng.getrandbits(128), version=4)}",
                {
                    "exercise_id": exercise["id"],
                    "template_item_id": item["item_id"],
                    "set_number": number,
                    "weight": weight,
                    **done,
                    "rir": 1 if tired else rng.choice([2, 2, 3, 3, None]),
                    "performed_at": at.isoformat(),
                },
            )
            at += timedelta(seconds=rng.randint(100, 150))
    call("PUT", f"/sessions/{session}", {**body, "ended_at": at.isoformat(), "status": "completed"})
    pain, effort, energy, sleep, soreness, note = last
    call(
        "PUT",
        f"/sessions/{session}/report",
        {
            "pain": pain,
            "effort": effort,
            "energy": energy,
            "sleep": sleep,
            "soreness": soreness,
            "note": note,
        },
    )
    return session


def suggest_as_claude():
    """One waiting suggestion, sent the way Claude sends it: through the connector."""
    connector = call("POST", "/tokens", {"name": "Demo", "kind": "connector"})
    targets = [
        {
            "item": "chest_supported_row",
            "weight": 45,
            "sets": 3,
            "reps": 8,
            "reason": "You noted that rows are getting easy, "
            "and reps in reserve stayed at 2 or more.",
        }
    ]
    result = call(
        "POST",
        "/mcp",
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "set_next_targets",
                "arguments": {"workout": "gym_a", "targets": targets},
            },
        },
        auth=connector["token"],
    )
    if "error" in result or result["result"].get("isError"):
        raise SystemExit(f"Suggestion failed: {result}")
    call("DELETE", f"/tokens/{connector['id']}")


def main():
    global token
    token = call("POST", "/auth/login", {"email": "demo@example.com", "password": "demo-barbell"})["token"]
    if call("GET", "/sessions"):
        print("The demo already has workouts; nothing added.")
        return

    now = datetime.now(timezone.utc).astimezone()
    monday = now.date() - timedelta(days=now.weekday() + 21)
    plan = json.loads((ROOT / "training-plan.json").read_text(encoding="utf-8"))
    plan["start_date"] = monday.isoformat()
    call("POST", "/packages/import?mode=update&activate=true", plan)
    templates = {t["key"]: t["id"] for t in call("GET", "/today")["templates"]}

    added = 0
    for week, workout, day, *report in LOG:
        date = monday + timedelta(weeks=week - 1, days=day)
        if date >= now.date():
            continue
        start = datetime.combine(date, time(17, rng.randint(0, 40))).astimezone()
        log_workout(templates[workout], start, report)
        added += 1
    call(
        "PUT",
        f"/pains/{uuid.UUID(int=rng.getrandbits(128), version=4)}",
        {
            "kind": "contusion",
            "body_area": "Left shin",
            "severity": 3,
            "started_on": (now.date() - timedelta(days=5)).isoformat(),
            "note": "Hit it with the bar.",
        },
    )
    suggest_as_claude()

    meals = call("GET", "/meals")["plan"]
    for item in meals["shopping"][::3]:
        fields = ("name", "amount", "unit", "section", "note", "pantry")
        call(
            "PUT",
            f"/meal-plans/{meals['id']}/shopping/{item['id']}",
            {**{k: item[k] for k in fields}, "checked": True},
        )
    print(f"Added {added} workouts. Open http://localhost:8080 and sign in: demo / demo-barbell")


if __name__ == "__main__":
    main()
