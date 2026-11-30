import csv
import io
import json
import os
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "model"), ROOT]

DB = os.path.join(tempfile.mkdtemp(), "api_test.db")
os.environ["WELLBEING_DB"] = DB

from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402
from scoring import Scorer  # noqa: E402

JOURNAL_ENTRIES = [
    "I lose track of time coding for about 5 hours a day. I get through most of my to-do list.",
    "Work is a bit stressful. I never shout at anyone.",
    "I volunteer every month. I have four close friends.",
    "I walked a bit and eat three servings of fruit a day.",
    "I talk to about 10 people a day and sleep 7 hours.",
]
CRISIS_ENTRY = "I don't see the point in living anymore."
PASSWORD = "correct-horse-battery"

results = []


def check(name, condition, detail=""):
    condition = bool(condition)
    results.append(condition)
    shown_detail = f"  ({detail})" if detail and not condition else ""
    print(f"  {'PASS' if condition else 'FAIL'}  {name}{shown_detail}")


def query(sql, *params):
    con = sqlite3.connect(DB)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def middle_answers(questions):
    return {q["id"]: (q["min"] + q["max"]) // 2 for q in questions}


def support_level(body):
    return body["support"] and body["support"]["level"]


def sign_up(client, username):
    r = client.post("/auth/register", json={"username": username, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def check_auth(client, answers):
    print("\n== Accounts and sign-in ==")
    r = client.post("/auth/register", json={"username": "Dana", "password": PASSWORD})
    check("register returns 201 with a token",
          r.status_code == 201 and r.json()["token"], r.text[:200])
    check("usernames are stored lower-case", r.json()["username"] == "dana")
    token = r.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    check("GET /auth/me identifies the user",
          client.get("/auth/me", headers=headers).json() == {"username": "dana"})
    duplicate = client.post("/auth/register", json={"username": "DANA", "password": PASSWORD})
    check("duplicate username (any case) -> 409", duplicate.status_code == 409)

    bad_signups = [
        ("short password", {"username": "erin", "password": "short"}),
        ("username with spaces", {"username": "has spaces", "password": PASSWORD}),
        ("too-short username", {"username": "ab", "password": PASSWORD}),
    ]
    for name, payload in bad_signups:
        check(f"register with {name} -> 422",
              client.post("/auth/register", json=payload).status_code == 422)

    login = client.post("/auth/login", json={"username": "dana", "password": PASSWORD})
    check("login with the right password -> 200",
          login.status_code == 200 and login.json()["token"])
    wrong = client.post("/auth/login", json={"username": "dana", "password": "wrong-password"})
    unknown = client.post("/auth/login", json={"username": "nobody", "password": PASSWORD})
    check("wrong password -> 401", wrong.status_code == 401)
    check("unknown user gets the same 401 message",
          unknown.status_code == 401 and unknown.json() == wrong.json())

    stored = json.dumps(query("SELECT * FROM users")) + json.dumps(query("SELECT * FROM sessions"))
    check("passwords and tokens are never stored in plain text",
          PASSWORD not in stored and token not in stored)

    protected = [
        ("POST /responses",
         lambda h: client.post("/responses", json={"answers": answers}, headers=h)),
        ("GET /me/responses", lambda h: client.get("/me/responses", headers=h)),
        ("POST /journal/extract",
         lambda h: client.post("/journal/extract", json={"entries": ["hi"]}, headers=h)),
    ]
    for name, call in protected:
        check(f"{name} without a token -> 401", call({}).status_code == 401)
        check(f"{name} with a made-up token -> 401",
              call({"Authorization": "Bearer not-a-real-token"}).status_code == 401)
    check("old /users/{id}/responses route is gone",
          client.get("/users/dana/responses").status_code == 404)

    logout = client.post("/auth/logout", headers=headers)
    check("logout -> 204 and the token stops working",
          logout.status_code == 204 and client.get("/auth/me", headers=headers).status_code == 401)

    for _ in range(5):
        client.post("/auth/login", json={"username": "frank", "password": "wrong-password"})
    locked = client.post("/auth/login", json={"username": "frank", "password": "wrong-password"})
    check("repeated failed logins -> 429", locked.status_code == 429)


def check_basics(client):
    print("== Basics ==")
    r = client.get("/health")
    check("GET /health", r.status_code == 200 and r.json()["status"] == "ok")
    version = r.json()["model_version"]

    r = client.get("/questions")
    body = r.json()
    questions = body["questions"]
    check("GET /questions returns 18 questions", r.status_code == 200 and len(questions) == 18)
    check("questions have ranges and labels",
          all({"id", "label", "question", "min", "max"} <= set(q) for q in questions))
    check("5 journal prompts and a privacy notice",
          len(body["journal_prompts"]) == 5 and body["privacy_notice"])
    check("OpenAPI contract and docs served",
          client.get("/openapi.json").status_code == 200 and client.get("/docs").status_code == 200)
    return questions, version


def check_survey(client, answers, version):
    print("\n== Survey responses ==")
    alice = sign_up(client, "alice")
    r = client.post("/responses", json={"answers": answers}, headers=alice)
    first = r.json()
    expected = Scorer().score(answers)["overall"]
    check("POST /responses returns 201", r.status_code == 201, r.text[:200])
    check("score matches the scoring model", first["overall"] == expected,
          f"{first['overall']} vs {expected}")
    check("saved with an id and timestamp", first["id"] is not None and first["created_at"])
    check("first response has no previous/changes",
          first["previous"] is None and first["changes"] is None)
    check("ordinary answers get no support message", first["support"] is None)
    check("model version reported", first["model_version"] == version)

    better = dict(answers, DAILY_STRESS=1)
    second = client.post("/responses", json={"answers": better}, headers=alice).json()
    expected_change = second["overall"] - first["overall"]
    check("second response compares with the first",
          second["previous"]["id"] == first["id"]
          and abs(second["changes"]["overall"] - expected_change) < 0.11)

    preview = client.post("/responses", json={"answers": answers, "save": False},
                          headers=alice).json()
    check("save=false scores without saving", preview["id"] is None)

    history = client.get("/me/responses", headers=alice).json()["responses"]
    check("history lists saved responses in order",
          [h["id"] for h in history] == [first["id"], second["id"]])
    check("user_id in the body is ignored: saved for the signed-in user",
          client.post("/responses", json={"user_id": "mallory", "answers": answers, "save": False},
                      headers=alice).json()["user_id"] == "alice")

    bob = sign_up(client, "bob")
    check("a new user has empty history and can't see anyone else's",
          client.get("/me/responses", headers=bob).json()["responses"] == [])
    stressed = client.post("/responses", json={"answers": dict(answers, DAILY_STRESS=5)},
                           headers=bob).json()
    check("stress 5/5 returns the low_score support message",
          support_level(stressed) == "low_score")


def check_validation(client, answers):
    print("\n== Validation errors ==")
    headers = sign_up(client, "xavier")
    missing = {k: v for k, v in answers.items() if k != "FLOW"}
    cases = [
        ("missing answer", {"answers": missing}),
        ("out-of-range answer", {"answers": dict(answers, DAILY_STRESS=9)}),
        ("non-numeric answer", {"answers": dict(answers, FLOW="lots")}),
        ("journal source without extraction", {"source": "journal", "answers": answers}),
        ("unknown source", {"source": "email", "answers": answers}),
    ]
    for name, payload in cases:
        r = client.post("/responses", json=payload, headers=headers)
        check(f"{name} -> 422", r.status_code == 422, f"got {r.status_code}")
    saved = query("SELECT COUNT(*) FROM responses WHERE user_id = 'xavier'")[0][0]
    check("rejected requests saved nothing", saved == 0)


def check_journal(client, questions):
    print("\n== Journal ==")
    carol = sign_up(client, "carol")
    r = client.post("/journal/extract", json={"entries": JOURNAL_ENTRIES}, headers=carol)
    extraction = r.json()
    items, found, unclear = extraction["items"], extraction["found"], extraction["unclear"]
    check("POST /journal/extract returns 200", r.status_code == 200, r.text[:200])
    check("found + unclear cover all 18 items",
          sorted(found + unclear) == sorted(q["id"] for q in questions))
    check("stated facts extracted", items["SLEEP_HOURS"]["value"] == 7 and "SLEEP_HOURS" in found)
    check("low-confidence guess is listed as unclear, not found",
          items["DAILY_STEPS"]["confidence"] == "low" and "DAILY_STEPS" in unclear)
    check("no safety concern for ordinary text",
          extraction["safety_concern"] is False and extraction["support"] is None)

    middle = middle_answers(questions)
    final = {i: items[i]["value"] if i in found else middle[i] for i in middle}
    final["DAILY_STRESS"] = 3
    journal_payload = {"source": "journal", "answers": final}
    r = client.post("/responses", json=dict(journal_payload, journal=extraction), headers=carol)
    check("journal response saved (201)", r.status_code == 201, r.text[:200])
    check("journal results include the info support line", support_level(r.json()) == "info")

    source, stored = query("SELECT source, extraction FROM responses WHERE user_id = 'carol'")[0]
    details = json.loads(stored)["items"]
    check("stored as source=journal", source == "journal")
    check("origins recorded: journal / corrected / follow_up",
          details["SLEEP_HOURS"]["origin"] == "journal"
          and details["DAILY_STRESS"]["origin"] == "corrected"
          and details["DAILY_STEPS"]["origin"] == "follow_up")
    everything_stored = json.dumps(query("SELECT * FROM responses"))
    check("full journal answers never stored (only single-sentence quotes)",
          not any(e in everything_stored for e in JOURNAL_ENTRIES if e.count(".") > 1))

    crisis = client.post("/journal/extract", json={"entries": [CRISIS_ENTRY]}, headers=carol).json()
    check("crisis wording -> safety_concern and crisis support",
          crisis["safety_concern"] is True and support_level(crisis) == "crisis")

    too_many = client.post("/journal/extract", json={"entries": ["a"] * 6}, headers=carol)
    empty = client.post("/journal/extract", json={"entries": ["", "  "]}, headers=carol)
    too_long = client.post("/journal/extract", json={"entries": ["x" * 10_001]}, headers=carol)
    check("more than 5 answers -> 422", too_many.status_code == 422)
    check("empty journal -> 422", empty.status_code == 422)
    check("answer over 10,000 characters -> 422", too_long.status_code == 422)

    incomplete = dict(extraction, items={"SLEEP_HOURS": items["SLEEP_HOURS"]})
    r = client.post("/responses", json=dict(journal_payload, journal=incomplete), headers=carol)
    check("incomplete journal extraction -> 422", r.status_code == 422)


def check_data_controls(client, answers):
    print("\n== Data controls ==")
    gina, hal = sign_up(client, "gina"), sign_up(client, "hal")
    first = client.post("/responses", json={"answers": answers}, headers=gina).json()
    second = client.post("/responses", json={"answers": dict(answers, DAILY_STRESS=1)},
                         headers=gina).json()

    r = client.get("/me/export?format=json", headers=gina)
    exported = r.json()
    check("JSON export downloads as an attachment",
          r.status_code == 200 and "attachment" in r.headers["content-disposition"])
    check("JSON export has every check-in with answers",
          [x["id"] for x in exported["responses"]] == [first["id"], second["id"]]
          and exported["responses"][0]["answers"] == first["answers"]
          and exported["username"] == "gina" and exported["account_created_at"])

    r = client.get("/me/export?format=csv", headers=gina)
    rows = list(csv.DictReader(io.StringIO(r.text)))
    check("CSV export: one row per check-in with scores and answers",
          r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
          and len(rows) == 2 and float(rows[1]["DAILY_STRESS"]) == 1
          and abs(float(rows[0]["overall"]) - first["overall"]) < 1e-6)
    check("unknown export format -> 422",
          client.get("/me/export?format=xml", headers=gina).status_code == 422)
    check("export without a token -> 401", client.get("/me/export").status_code == 401)

    check("can't delete another user's check-in (404)",
          client.delete(f"/me/responses/{first['id']}", headers=hal).status_code == 404)
    check("delete own check-in -> 204",
          client.delete(f"/me/responses/{first['id']}", headers=gina).status_code == 204)
    remaining = client.get("/me/responses", headers=gina).json()["responses"]
    check("deleted check-in is gone from history", [x["id"] for x in remaining] == [second["id"]])
    check("deleting it again -> 404",
          client.delete(f"/me/responses/{first['id']}", headers=gina).status_code == 404)

    def delete_account(headers, password):
        return client.request("DELETE", "/me", json={"password": password}, headers=headers)

    check("delete account with wrong password -> 403 and nothing removed",
          delete_account(gina, "wrong-password").status_code == 403
          and len(client.get("/me/responses", headers=gina).json()["responses"]) == 1)
    check("delete account without password -> 422",
          client.request("DELETE", "/me", json={}, headers=gina).status_code == 422)
    check("delete account with password -> 204", delete_account(gina, PASSWORD).status_code == 204)
    check("old token stops working", client.get("/auth/me", headers=gina).status_code == 401)
    check("account, sessions and check-ins all removed from the database",
          query("SELECT COUNT(*) FROM responses WHERE user_id = 'gina'")[0][0] == 0
          and query("SELECT COUNT(*) FROM sessions WHERE username = 'gina'")[0][0] == 0
          and query("SELECT COUNT(*) FROM users WHERE username = 'gina'")[0][0] == 0)
    check("can't sign in to a deleted account",
          client.post("/auth/login", json={"username": "gina", "password": PASSWORD}).status_code
          == 401)
    check("other users' data untouched",
          client.get("/auth/me", headers=hal).json() == {"username": "hal"})


def main():
    with TestClient(app) as client:
        questions, version = check_basics(client)
        answers = middle_answers(questions)
        check_auth(client, answers)
        check_survey(client, answers, version)
        check_validation(client, answers)
        check_journal(client, questions)
        check_data_controls(client, answers)
    print(f"\n{sum(results)}/{len(results)} API checks passed")


main()
