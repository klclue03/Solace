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
os.environ["SOLACE_AI"] = "off"

from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402
from scoring import QUESTIONS, Scorer  # noqa: E402
from personalize import OllamaBackend, PersonalizeError, validate  # noqa: E402
from suggestions import LibraryError, check_library, load_library  # noqa: E402

LIBRARY = {entry["id"]: entry for entry in load_library(QUESTIONS)["interventions"]}

JOURNAL_ENTRIES = [
    "I lose track of time coding for about 5 hours a day. I get through most of my to-do list.",
    "Work is a bit stressful. I never shout at anyone.",
    "I volunteer every month. I have four close friends.",
    "I walked a bit and eat three servings of fruit a day.",
    "I talk to about 10 people a day and sleep 7 hours.",
]
CRISIS_ENTRY = "I don't see the point in living anymore."
UNCLEAR_ENTRY = "I keep thinking about dying."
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
    check("survey check-ins have no journal quotes",
          all(h["journal_quotes"] == [] for h in history))
    kinds = [h["kind"] for h in history[0]["highlights"]]
    check("survey highlights list strengths before things to work on",
          kinds == sorted(kinds, key=["strength", "work_on"].index)
          and kinds.count("strength") <= 2 and kinds.count("work_on") <= 1, kinds)
    check("each highlight names a known answer, its area and a sentence",
          all(h["item"] in answers and h["dimension"] and h["text"]
              for h in history[0]["highlights"]))
    stressed = [h for h in history[0]["highlights"] if h["item"] == "DAILY_STRESS"]
    calmer = [h for h in history[1]["highlights"] if h["item"] == "DAILY_STRESS"]
    check("lower stress is never flagged as something to work on",
          all(h["kind"] == "strength" for h in calmer), calmer + stressed)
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
    check("no safety concern or question for ordinary text",
          extraction["safety_concern"] is False and extraction["support"] is None
          and extraction["safety_question"] is None)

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
    entry = client.get("/me/responses", headers=carol).json()["responses"][-1]
    quotes = entry["journal_quotes"]
    check("journal check-ins have no survey highlights", entry["highlights"] == [])
    check("history includes up to 3 distinct journal quotes",
          1 <= len(quotes) <= 3 and len(set(quotes)) == len(quotes)
          and all(any(q in e for e in JOURNAL_ENTRIES) for q in quotes), quotes)
    check("follow-up answers contribute no quotes",
          details["DAILY_STEPS"]["evidence"] not in quotes
          or details["DAILY_STEPS"]["evidence"] == "")
    everything_stored = json.dumps(query("SELECT * FROM responses"))
    check("full journal answers never stored (only single-sentence quotes)",
          not any(e in everything_stored for e in JOURNAL_ENTRIES if e.count(".") > 1))

    crisis = client.post("/journal/extract", json={"entries": [CRISIS_ENTRY]}, headers=carol).json()
    check("crisis wording -> safety_concern and crisis support",
          crisis["safety_concern"] is True and support_level(crisis) == "crisis"
          and crisis["safety_question"] is None)

    unclear = client.post("/journal/extract", json={"entries": [UNCLEAR_ENTRY]},
                          headers=carol).json()
    question = unclear["safety_question"]
    check("unclear wording -> safety question, no crisis support yet",
          unclear["safety_concern"] is False and unclear["support"] is None
          and question and question["question"] and question["support"]["level"] == "crisis",
          unclear)

    def journal_with(answer):
        return dict(journal_payload, journal={
            "items": unclear["items"], "safety_concern": False,
            "safety_question_asked": True, "safety_answer": answer})

    r = client.post("/responses", json=journal_with(None), headers=carol)
    check("safety question asked but not answered -> 422", r.status_code == 422, r.text[:200])
    r = client.post("/responses", json=journal_with("maybe"), headers=carol)
    check("safety answer other than yes/no -> 422", r.status_code == 422)

    said_no = client.post("/responses", json=journal_with("no"), headers=carol)
    check("answered 'no' -> saved with the ordinary info support line",
          said_no.status_code == 201 and support_level(said_no.json()) == "info", said_no.text[:200])
    said_yes = client.post("/responses", json=journal_with("yes"), headers=carol).json()
    check("answered 'yes' -> treated like crisis wording: only gentle suggestions, no AI",
          support_level(said_yes) == "info" and said_yes["ai_personalize"] is False
          and all(LIBRARY[item["id"]]["gentle"] for item in said_yes["suggestions"]))
    stored = {rid: json.loads(e) for rid, e in query(
        "SELECT id, extraction FROM responses WHERE user_id = 'carol'")}
    check("stored safety flag follows the answer",
          stored[said_no.json()["id"]]["safety_concern"] is False
          and stored[said_yes["id"]]["safety_concern"] is True
          and stored[said_yes["id"]]["safety_answer"] == "yes")
    for rid in (said_no.json()["id"], said_yes["id"]):
        client.delete(f"/me/responses/{rid}", headers=carol)

    too_many = client.post("/journal/extract", json={"entries": ["a"] * 6}, headers=carol)
    empty = client.post("/journal/extract", json={"entries": ["", "  "]}, headers=carol)
    too_long = client.post("/journal/extract", json={"entries": ["x" * 10_001]}, headers=carol)
    check("more than 5 answers -> 422", too_many.status_code == 422)
    check("empty journal -> 422", empty.status_code == 422)
    check("answer over 10,000 characters -> 422", too_long.status_code == 422)

    incomplete = dict(extraction, items={"SLEEP_HOURS": items["SLEEP_HOURS"]})
    r = client.post("/responses", json=dict(journal_payload, journal=incomplete), headers=carol)
    check("incomplete journal extraction -> 422", r.status_code == 422)


def jpeg(payload=b"pixels"):
    """A minimal JPEG-shaped file with a JFIF header, an EXIF segment holding a made-up GPS
    note, and some image data."""
    def segment(marker, body):
        return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2, "big") + body
    return (b"\xff\xd8" + segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
            + segment(0xE1, b"Exif\x00\x00GPS 51.5N 0.1W") + segment(0xFE, b"a comment")
            + segment(0xDB, b"\x00" + bytes(64)) + segment(0xDA, b"\x00\x01\x01\x00\x00\x3f\x00")
            + payload + b"\xff\xd9")


def check_pets(client):
    from pets import MAX_PHOTOS, Gallery
    print("\n== Pet photos ==")
    folder = tempfile.mkdtemp()
    good = {"id": "abc", "url": "https://images.unsplash.com/photo-1?w=1080",
            "thumb": "https://images.unsplash.com/photo-1?w=400", "alt": "A dog on a sofa",
            "photographer": "Sam", "photographer_url": "https://unsplash.com/@sam?utm_source=solace",
            "photo_url": "https://unsplash.com/photos/abc?utm_source=solace"}
    with open(os.path.join(folder, "photos.json"), "w") as f:
        json.dump({"photos": [good, dict(good, id="evil", url="https://evil.example/x.jpg"),
                              dict(good, id="nocredit", photographer="")]}, f)
    previous = getattr(client.app.state, "gallery", None)
    client.app.state.gallery = Gallery(folder)
    try:
        listed = client.get("/pets/gallery").json()["photos"]
        check("the gallery lists photos with Unsplash links and a credit, without signing in",
              [p["id"] for p in listed] == ["abc"], listed)
        client.app.state.gallery = Gallery(tempfile.mkdtemp())
        check("no photos.json yet: an empty gallery, not an error",
              client.get("/pets/gallery").json() == {"photos": []})
    finally:
        client.app.state.gallery = previous

    ivy, jo = sign_up(client, "ivy"), sign_up(client, "jodi")
    as_jpeg = {"Content-Type": "image/jpeg"}
    check("uploading needs signing in",
          client.post("/me/pets", content=jpeg(), headers=as_jpeg).status_code == 401)
    r = client.post("/me/pets", content=b"\x89PNG...", headers={**ivy, "Content-Type": "image/png"})
    check("only JPEGs are accepted -> 415", r.status_code == 415, r.status_code)
    r = client.post("/me/pets", content=b"not really a jpeg", headers={**ivy, **as_jpeg})
    check("a file that isn't a JPEG is refused -> 422", r.status_code == 422, r.status_code)
    r = client.post("/me/pets", content=jpeg(bytes(3 * 1024 * 1024)), headers={**ivy, **as_jpeg})
    check("photos over 3 MB are refused -> 413", r.status_code == 413, r.status_code)

    r = client.post("/me/pets", content=jpeg(), headers={**ivy, **as_jpeg})
    check("a JPEG uploads -> 201", r.status_code == 201, r.text[:200])
    photo = r.json()
    mine = client.get("/me/pets", headers=ivy).json()
    check("it's listed with the user's photos",
          [p["id"] for p in mine["photos"]] == [photo["id"]] and mine["max_photos"] == MAX_PHOTOS)
    image = client.get(f"/me/pets/{photo['id']}", headers=ivy)
    check("the saved photo has its EXIF and comments removed, image data kept",
          image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
          and b"GPS" not in image.content and b"a comment" not in image.content
          and b"JFIF" in image.content and image.content.endswith(b"pixels\xff\xd9"))
    check("another user can't see it -> 404",
          client.get(f"/me/pets/{photo['id']}", headers=jo).status_code == 404
          and client.get("/me/pets", headers=jo).json()["photos"] == []
          and client.delete(f"/me/pets/{photo['id']}", headers=jo).status_code == 404)

    exported = client.get("/me/export?format=json", headers=ivy).json()
    check("the JSON export includes the photos",
          [p["id"] for p in exported["pet_photos"]] == [photo["id"]]
          and exported["pet_photos"][0]["image"].startswith("data:image/jpeg;base64,"))

    for _ in range(MAX_PHOTOS - 1):
        client.post("/me/pets", content=jpeg(), headers={**ivy, **as_jpeg})
    r = client.post("/me/pets", content=jpeg(), headers={**ivy, **as_jpeg})
    check(f"at most {MAX_PHOTOS} photos per account -> 422",
          r.status_code == 422 and len(client.get("/me/pets", headers=ivy).json()["photos"])
          == MAX_PHOTOS, r.status_code)

    check("deleting a photo -> 204, then it's gone",
          client.delete(f"/me/pets/{photo['id']}", headers=ivy).status_code == 204
          and client.get(f"/me/pets/{photo['id']}", headers=ivy).status_code == 404)
    client.request("DELETE", "/me", json={"password": PASSWORD}, headers=ivy)
    check("deleting the account deletes its pet photos",
          query("SELECT COUNT(*) FROM pet_photos WHERE username = 'ivy'") == [(0,)])


def check_quotes(client):
    import datetime
    import urllib.error

    import quotes as quotes_module
    from quotes import Quotes
    print("\n== Daily quote ==")
    day = [datetime.date(2026, 1, 1)]
    clock = [datetime.datetime(2026, 1, 1, 9)]
    calls = []
    replies = []

    def fake_fetch(key, category):
        calls.append(category)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    previous = getattr(client.app.state, "quotes", None)
    quotes = Quotes(key="test", fetch=fake_fetch, today=lambda: day[0], now=lambda: clock[0])
    client.app.state.quotes = quotes
    try:
        kim, lee = sign_up(client, "kim"), sign_up(client, "leeq")
        check("the quote needs signing in", client.get("/me/quote").status_code == 401)
        replies.extend([{"quote": "Be kind.", "author": "Ann", "work": None},
                        {"quote": "Keep going.", "author": "Bo", "work": "Notes"}])
        first = client.get("/me/quote", headers=kim).json()
        check("a quote comes with its author and the API Ninjas credit",
              first["quote"]["quote"] == "Be kind." and first["quote"]["author"] == "Ann"
              and first["source"] == "API Ninjas", first)
        check("the same quote all day, without asking the API again",
              client.get("/me/quote", headers=kim).json() == first and len(calls) == 1, calls)
        check("each person gets their own quote",
              client.get("/me/quote", headers=lee).json()["quote"]["quote"] == "Keep going.")
        check("each call asks for one uplifting category",
              all(c in quotes_module.CATEGORIES for c in calls), calls)

        day[0] = datetime.date(2026, 1, 2)
        replies.extend([None, {"quote": "New day.", "author": None, "work": None}])
        second = client.get("/me/quote", headers=kim).json()["quote"]
        check("a new quote the next day, skipping ones that don't suit (too long)",
              second == {"quote": "New day.", "author": None, "work": None}, second)

        replies.append(urllib.error.URLError("offline"))
        check("API Ninjas unreachable: no quote, not an error",
              client.get("/me/quote", headers=lee).json()["quote"] is None)
        before = len(calls)
        client.get("/me/quote", headers=lee)
        check("after a failure it waits before calling again", len(calls) == before)
        clock[0] += quotes_module.RETRY_AFTER
        replies.append({"quote": "Back.", "author": "Cy", "work": None})
        check("and tries again later",
              client.get("/me/quote", headers=lee).json()["quote"]["quote"] == "Back.")

        client.app.state.quotes = Quotes(key="", fetch=fake_fetch)
        before = len(calls)
        check("no API key: no quote, and the API isn't called",
              client.get("/me/quote", headers=kim).json()["quote"] is None and len(calls) == before)

        long_text = {"quote": "x" * (quotes_module.MAX_LENGTH + 1), "author": "A"}

        class Reply:
            def __init__(self, body):
                self.body = json.dumps(body).encode()

            def read(self, *args):
                return self.body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        real_open = quotes_module.urllib.request.urlopen
        try:
            sent = []

            def fake_open(request, **kwargs):
                sent.append(request)
                return Reply(sent_body[0])
            quotes_module.urllib.request.urlopen = fake_open
            sent_body = [[{"quote": " Hi. ", "author": "Di", "work": "", "categories": ["life"]}]]
            got = quotes_module.fetch("secret", "life")
            check("fetch reads the API's reply and sends the key in X-Api-Key",
                  got == {"quote": "Hi.", "author": "Di", "work": None}
                  and sent[0].get_header("X-api-key") == "secret"
                  and "categories=life" in sent[0].full_url
                  and "exclude_categories=death%2Cfear" in sent[0].full_url, (got, sent[0].full_url))
            sent_body[0] = [long_text]
            check("fetch skips quotes too long for the card", quotes_module.fetch("k", "life") is None)
            sent_body[0] = [{"quote": "No one doubted you would die for those you love.",
                             "author": "A"}]
            check("fetch skips quotes about dying, even outside the death category",
                  quotes_module.fetch("k", "life") is None)
            sent_body[0] = [{"quote": "Diet and gravel are fine words.", "author": "A"}]
            check("but not words that only start the same way",
                  quotes_module.fetch("k", "life") is not None)
            sent_body[0] = []
            check("fetch copes with an empty reply", quotes_module.fetch("k", "life") is None)
        finally:
            quotes_module.urllib.request.urlopen = real_open
    finally:
        if previous is None:
            del client.app.state.quotes
        else:
            client.app.state.quotes = previous


def check_app_origins(client):
    print("\n== Phone app (CORS) ==")
    ask = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    allowed = client.options("/me/quote", headers={"Origin": "capacitor://localhost", **ask})
    check("the phone app's origin may call the API with a sign-in token",
          allowed.status_code == 200
          and allowed.headers.get("access-control-allow-origin") == "capacitor://localhost"
          and "access-control-allow-credentials" not in allowed.headers, dict(allowed.headers))
    other = client.options("/me/quote", headers={"Origin": "https://evil.example", **ask})
    check("other websites may not", "access-control-allow-origin" not in other.headers)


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


def check_suggestions(client, answers):
    print("\n== Suggestions ==")
    sam = sign_up(client, "sam")
    tired = dict(answers, SLEEP_HOURS=4, DAILY_STRESS=5)
    result = client.post("/responses", json={"answers": tired}, headers=sam).json()
    items = result["suggestions"]
    ids = [item["id"] for item in items]
    check("result includes 1-3 suggestions", 1 <= len(items) <= 3, ids)
    check("every suggestion comes from the library", all(i in LIBRARY for i in ids), ids)
    check("suggestions cover different dimensions",
          len({item["dimension"] for item in items}) == len(items))
    check("low sleep and high stress pick sleep and breathing",
          {"sleep-routine", "paced-breathing"} <= set(ids), ids)
    check("reasons use the user's own answers",
          any("4 hours" in item["reason"] for item in items))
    check("each suggestion has steps, a first step and a source",
          all(item["steps"] and item["first_step"] and item["source"] for item in items))

    fetched = client.get(f"/me/responses/{result['id']}/suggestions", headers=sam)
    check("GET suggestions for a saved check-in matches the result",
          fetched.status_code == 200 and fetched.json()["items"] == items
          and fetched.json()["source"] == "library")
    other = sign_up(client, "tess")
    check("another user's check-in -> 404",
          client.get(f"/me/responses/{result['id']}/suggestions", headers=other).status_code
          == 404)
    check("suggestions without a token -> 401",
          client.get(f"/me/responses/{result['id']}/suggestions").status_code == 401)

    preview = client.post("/responses", json={"answers": tired, "save": False},
                          headers=sam).json()
    check("unsaved preview still gets suggestions", preview["id"] is None
          and preview["suggestions"])

    crisis = client.post("/journal/extract", json={"entries": [CRISIS_ENTRY]},
                         headers=sam).json()
    journal = {"items": crisis["items"], "safety_concern": crisis["safety_concern"]}
    flagged = client.post("/responses", json={"source": "journal", "answers": answers,
                                              "journal": journal}, headers=sam).json()
    check("safety concern -> only gentle suggestions",
          flagged["suggestions"]
          and all(LIBRARY[item["id"]]["gentle"] for item in flagged["suggestions"]))

    broken = {"interventions": [dict(LIBRARY["paced-breathing"]),
                                dict(LIBRARY["paced-breathing"])]}
    try:
        check_library(broken, QUESTIONS)
        rejected = False
    except LibraryError:
        rejected = True
    check("library check rejects duplicate ids", rejected)


def check_consents(client):
    print("\n== Consent ==")
    uma = sign_up(client, "uma")
    body = client.get("/me/consents", headers=uma).json()
    check("consents default to off with a policy version",
          body["policy_version"] and not body["ai_suggestions"]["granted"]
          and not body["ai_journal_text"]["granted"])
    check("consents without a token -> 401", client.get("/me/consents").status_code == 401)

    def put(scope, granted, headers=uma):
        return client.put(f"/me/consents/{scope}", json={"granted": granted}, headers=headers)

    check("journal text can't be shared before AI suggestions are on (409)",
          put("ai_journal_text", True).status_code == 409)
    check("unknown scope -> 422", put("marketing", True).status_code == 422)

    on = put("ai_suggestions", True).json()
    check("granting AI suggestions is recorded with a timestamp",
          on["ai_suggestions"]["granted"] and on["ai_suggestions"]["updated_at"])
    both = put("ai_journal_text", True).json()
    check("journal text can then be granted", both["ai_journal_text"]["granted"])
    off = put("ai_suggestions", False).json()
    check("revoking AI suggestions also revokes journal text",
          not off["ai_suggestions"]["granted"] and not off["ai_journal_text"]["granted"])

    put("ai_suggestions", True)
    con = sqlite3.connect(DB)
    con.execute("UPDATE consents SET version = '2000-01-01' WHERE username = 'uma'")
    con.commit()
    con.close()
    stale = client.get("/me/consents", headers=uma).json()
    check("consent given under an older policy version no longer counts",
          not stale["ai_suggestions"]["granted"]
          and stale["ai_suggestions"]["version"] == "2000-01-01")

    put("ai_suggestions", True)
    exported = client.get("/me/export?format=json", headers=uma).json()
    check("JSON export includes consents", exported["consents"]["ai_suggestions"]["granted"])
    client.request("DELETE", "/me", json={"password": PASSWORD}, headers=uma)
    check("deleting the account removes its consents",
          query("SELECT COUNT(*) FROM consents WHERE username = 'uma'")[0][0] == 0)


class FakeOllama:
    def __init__(self, models=("qwen3.5:9b",)):
        self.models = None if models is None else list(models)
        self.calls = []
        self.replies = []

    def reply(self, suggestions=None, done_reason="stop", error=None):
        self.replies.append((suggestions, done_reason, error))

    def get(self, url, timeout):
        if self.models is None:
            raise ConnectionRefusedError()
        return {"models": [{"name": name} for name in self.models]}

    def post(self, url, body, timeout):
        self.calls.append(dict(body, url=url))
        suggestions, done_reason, error = self.replies.pop(0)
        if error:
            raise error
        return {"model": body["model"], "done_reason": done_reason,
                "message": {"role": "assistant",
                            "content": json.dumps({"suggestions": suggestions})}}

    def backend(self, think=False):
        return OllamaBackend(get=self.get, post=self.post, think=think)


GOOD_REASON = "You mentioned getting about four hours of sleep, which can drain your energy."
GOOD_STEP = "Tonight, set an alarm 30 minutes before bed as a cue to start winding down."


def proposal(item_id, reason=GOOD_REASON, first_step=GOOD_STEP):
    return {"id": item_id, "reason": reason, "first_step": first_step}


def check_personalization(client, answers):
    print("\n== AI-personalised suggestions ==")
    service = client.app.state.service
    library = service.library
    vic = sign_up(client, "vic")
    tired = dict(answers, SLEEP_HOURS=4, DAILY_STRESS=5)

    def submit(headers=vic, **body):
        return client.post("/responses", json={"answers": tired, **body}, headers=headers).json()

    def personalize(response_id, headers=vic, **body):
        return client.post(f"/me/responses/{response_id}/suggestions/personalize",
                           json=body, headers=headers)

    first = submit()
    check("without consent the result doesn't ask for AI", first["ai_personalize"] is False)
    check("personalising without consent -> 409", personalize(first["id"]).status_code == 409)

    client.put("/me/consents/ai_suggestions", json={"granted": True}, headers=vic)
    check("consents report AI as unavailable when it's off",
          client.get("/me/consents", headers=vic).json()["ai_available"] is False)
    second = submit()
    check("with AI off the result doesn't ask for AI", second["ai_personalize"] is False)
    unavailable = personalize(second["id"]).json()
    check("with AI off personalising returns the library suggestions",
          unavailable["source"] == "library" and unavailable["items"] == second["suggestions"])

    fake = FakeOllama()
    service.personalizer.backend = fake.backend()
    check("consents report AI as available when Ollama is ready",
          client.get("/me/consents", headers=vic).json()["ai_available"] is True)
    result = submit()
    check("with consent and Ollama ready the result asks for AI", result["ai_personalize"] is True)

    fake.reply([proposal("sleep-routine"), proposal("paced-breathing")])
    body = personalize(result["id"]).json()
    check("valid AI output -> source 'ai'", body["source"] == "ai", body)
    check("AI items keep the library's title, steps and source",
          body["items"][0]["title"] == library_title(library, "sleep-routine")
          and body["items"][0]["steps"] and body["items"][0]["source"])
    check("AI reason and first step are used", body["items"][0]["reason"] == GOOD_REASON
          and body["items"][0]["first_step"] == GOOD_STEP)

    sent = fake.calls[-1]
    system, message = (m["content"] for m in sent["messages"])
    check("request goes to the local Ollama chat API",
          sent["url"].endswith("/api/chat") and sent["model"] == "qwen3.5:9b"
          and sent["stream"] is False)
    check("thinking is off by default", sent["think"] is False)
    check("system prompt includes the library", "sleep-routine" in system)
    check("output is constrained to library ids by a JSON schema",
          "sleep-routine" in sent["format"]["properties"]["suggestions"]["items"]
          ["properties"]["id"]["enum"])
    check("the username is not sent", "vic" not in message.lower().split())
    check("no journal text is sent for a survey check-in", "<journal>" not in message)

    calls = len(fake.calls)
    again = personalize(result["id"]).json()
    check("personalising again reuses the stored result without a new call",
          again == body and len(fake.calls) == calls)
    fetched = client.get(f"/me/responses/{result['id']}/suggestions", headers=vic).json()
    check("GET suggestions returns the stored AI result", fetched["source"] == "ai"
          and fetched["items"] == body["items"])

    for label, reply in [
        ("empty reply", dict(suggestions=None)),
        ("connection error", dict(error=ConnectionResetError())),
        ("truncated output", dict(suggestions=[], done_reason="length")),
        ("unsafe text", dict(suggestions=[proposal(
            "paced-breathing", reason="Your doctor said you should see https://example.com")])),
    ]:
        check_in = submit()
        fake.reply(**reply)
        fell_back = personalize(check_in["id"]).json()
        check(f"{label} -> library suggestions", fell_back["source"] == "library"
              and fell_back["items"] == check_in["suggestions"])

    retry = submit()
    fake.reply(error=RuntimeError("overloaded"))
    personalize(retry["id"])
    fake.reply([proposal("sleep-routine")])
    check("a failed attempt can be retried", personalize(retry["id"]).json()["source"] == "ai")
    capped = submit()
    fake.reply(error=RuntimeError("a"))
    fake.reply(error=RuntimeError("b"))
    personalize(capped["id"])
    personalize(capped["id"])
    calls = len(fake.calls)
    personalize(capped["id"])
    check("no more calls after two failed attempts", len(fake.calls) == calls)

    secret = "my-neighbour-zebra-phrase"
    entries = list(JOURNAL_ENTRIES)
    entries[0] += " " + secret
    extracted = client.post("/journal/extract", json={"entries": entries}, headers=vic).json()
    journal = {"items": extracted["items"], "safety_concern": extracted["safety_concern"]}
    journal_answers = {**tired, **{k: v["value"] for k, v in extracted["items"].items()
                                   if v["value"] is not None}}
    written = client.post("/responses", json={"source": "journal", "answers": journal_answers,
                                              "journal": journal}, headers=vic).json()
    check("journal text without full-journal consent -> 409",
          personalize(written["id"], journal_entries=entries).status_code == 409)
    client.put("/me/consents/ai_journal_text", json={"granted": True}, headers=vic)
    check("journal text for a survey check-in -> 422",
          personalize(result["id"], journal_entries=entries).status_code == 422)
    fake.reply([proposal("daily-walk")])
    shared = personalize(written["id"], journal_entries=entries).json()
    message = fake.calls[-1]["messages"][1]["content"]
    check("with consent the journal text is sent", shared["source"] == "ai"
          and "<journal>" in message and secret in message)
    with open(DB, "rb") as f:
        check("the journal text is never stored", secret.encode() not in f.read())

    crisis = client.post("/journal/extract", json={"entries": [CRISIS_ENTRY]},
                         headers=vic).json()
    flagged = client.post("/responses", json={
        "source": "journal", "answers": answers,
        "journal": {"items": crisis["items"], "safety_concern": crisis["safety_concern"]}},
        headers=vic).json()
    calls = len(fake.calls)
    gentle = personalize(flagged["id"]).json()
    check("safety concern -> no AI request, gentle library suggestions",
          flagged["ai_personalize"] is False and gentle["source"] == "library"
          and len(fake.calls) == calls)

    other = sign_up(client, "wren")
    check("another user's check-in -> 404", personalize(result["id"], other).status_code == 404)

    exported = client.get("/me/export?format=json", headers=vic).json()
    by_id = {r["id"]: r for r in exported["responses"]}
    check("JSON export includes AI suggestions",
          by_id[result["id"]]["ai_suggestions"] == body["items"]
          and by_id[first["id"]]["ai_suggestions"] is None)
    client.delete(f"/me/responses/{result['id']}", headers=vic)
    check("deleting a check-in removes its AI suggestions",
          query("SELECT COUNT(*) FROM suggestion_sets WHERE response_id = ?", result["id"])[0][0]
          == 0)
    client.request("DELETE", "/me", json={"password": PASSWORD}, headers=vic)
    check("deleting the account removes all its AI suggestions",
          query("SELECT COUNT(*) FROM suggestion_sets WHERE username = 'vic'")[0][0] == 0)
    service.personalizer.backend = None

    items = validate({"suggestions": [proposal("sleep-routine"), proposal("sleep-routine"),
                                      proposal("made-up"), proposal("daily-walk", reason="ok"),
                                      proposal("paced-breathing",
                                               first_step="Ask about medication for this."),
                                      proposal("three-good-things")]}, library)
    check("validation drops repeats, unknown ids, too-short and unsafe text",
          [i["id"] for i in items] == ["sleep-routine", "three-good-things"],
          [i["id"] for i in items])
    try:
        validate({"suggestions": [proposal("made-up")]}, library)
        raised = False
    except PersonalizeError:
        raised = True
    check("validation with nothing usable raises", raised)


def check_ollama_status(client, service):
    print("\n== Ollama status ==")
    olive = sign_up(client, "olive")

    def status():
        return client.get("/me/consents", headers=olive).json()

    service.personalizer.backend = FakeOllama(models=None).backend()
    check("Ollama not running -> AI unavailable", status()["ai_available"] is False)
    service.personalizer.backend = FakeOllama(models=["llama3.1:8b"]).backend()
    check("model not pulled -> AI unavailable", status()["ai_available"] is False)
    service.personalizer.backend = FakeOllama().backend()
    check("model pulled -> AI available and named",
          status()["ai_available"] is True
          and status()["ai_provider"] == {"name": "qwen3.5:9b via Ollama"})
    notice = client.get("/questions").json()["privacy_notice"]
    check("privacy notice says the model runs on Solace's server",
          "running on Solace's server" in notice)
    default = FakeOllama()
    default.reply([proposal("sleep-routine")])
    default.backend(think=None).complete("system", "user", {})
    check("thinking can be left to the model", "think" not in default.calls[-1])
    service.personalizer.backend = None
    check("with AI off the privacy notice doesn't mention it",
          "AI" not in client.get("/questions").json()["privacy_notice"])


def check_radio(client):
    from radio import Radio
    music = tempfile.mkdtemp()
    stations = [
        {"id": "lofi", "name": "Lo-fi", "folder": "lofi", "artist": "A", "licence": "CC0",
         "licence_url": "https://example.org/cc0", "source_url": "https://example.org/a"},
        {"id": "calm", "name": "Calm", "folder": "calm", "artist": "B", "licence": "CC BY",
         "licence_url": "https://example.org/by", "source_url": "https://example.org/b",
         "credit": "{title} by B\nLicensed CC BY"},
        {"id": "empty", "name": "Empty", "folder": "empty", "artist": "C", "licence": "CC0",
         "licence_url": "https://example.org/cc0", "source_url": "https://example.org/c"},
        {"id": "escape", "name": "Escape", "folder": "..", "artist": "D", "licence": "CC0",
         "licence_url": "https://example.org/cc0", "source_url": "https://example.org/d"},
    ]
    with open(os.path.join(music, "stations.json"), "w") as f:
        json.dump({"stations": stations}, f)
    for folder, name, size in [("lofi", "HoliznaCC0 - Night Sky Lofi - 03 Perseus.mp3", 5000),
                               ("lofi/Album Two", "01. Dawn Light.ogg", 10),
                               ("lofi", "cover.jpg", 10),
                               ("calm", "Meditation Impromptu 02.mp3", 10),
                               ("empty", ".hidden.mp3", 10)]:
        os.makedirs(os.path.join(music, folder), exist_ok=True)
        with open(os.path.join(music, folder, name), "wb") as f:
            f.write(os.urandom(size))
    with open(os.path.join(music, "secret.txt"), "w") as f:
        f.write("not music")
    previous = getattr(client.app.state, "radio", None)
    client.app.state.radio = Radio(music)
    try:
        listed = client.get("/radio/stations").json()["stations"]
        by_id = {st["id"]: st for st in listed}
        check("stations without tracks are left out, in stations.json order",
              list(by_id) == ["lofi", "calm"], list(by_id))
        titles = sorted(t["title"] for t in by_id["lofi"]["tracks"])
        check("titles come from file names, sub-folders included, non-audio skipped",
              titles == ["Dawn Light", "Perseus"], titles)
        calm = by_id["calm"]["tracks"][0]
        check("per-track credit fills in the title",
              calm["credit"] == "Meditation Impromptu 02 by B\nLicensed CC BY", calm["credit"])
        check("CC0 tracks need no per-track credit",
              all(t["credit"] is None for t in by_id["lofi"]["tracks"]))
        perseus = next(t for t in by_id["lofi"]["tracks"] if t["title"] == "Perseus")
        whole = client.get(perseus["url"])
        check("a track streams without signing in",
              whole.status_code == 200 and len(whole.content) == 5000
              and whole.headers["content-type"] == "audio/mpeg")
        part = client.get(perseus["url"], headers={"Range": "bytes=100-199"})
        check("range requests work, so the player can seek",
              part.status_code == 206 and len(part.content) == 100)
        blocked = ["/radio/lofi/../secret.txt", "/radio/lofi/%2E%2E/secret.txt",
                   "/radio/lofi/..%2Fstations.json", "/radio/lofi/cover.jpg",
                   "/radio/escape/secret.txt", "/radio/nope/x.mp3"]
        check("only scanned audio files can be fetched",
              all(client.get(url).status_code == 404 for url in blocked),
              [(url, client.get(url).status_code) for url in blocked])
        added = os.path.join(music, "calm", "New Piece.mp3")
        with open(added, "wb") as f:
            f.write(b"x")
        check("files added after the list was loaded can still be played",
              client.get("/radio/calm/New%20Piece.mp3").status_code == 200)
        client.app.state.radio = Radio(os.path.join(music, "missing"))
        check("no music folder means no stations",
              client.get("/radio/stations").json() == {"stations": []})
    finally:
        if previous is None:
            del client.app.state.radio
        else:
            client.app.state.radio = previous


class FakeReader:
    """Stands in for Ollama when the AI model reads a journal: replies with given facts."""
    def __init__(self):
        self.calls, self.replies = [], []

    def get(self, url, timeout):
        return {"models": [{"name": "qwen3.5:9b"}]}

    def post(self, url, body, timeout):
        self.calls.append(body)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return {"model": body["model"], "done_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps({"facts": reply})}}


def fact(item, quote, amount, unit="count", per="none", out_of=None, whose="self", when="now"):
    return {"item": item, "quote": quote, "amounts": [amount], "unit": unit, "combine": "one",
            "out_of": out_of, "per": per, "whose": whose, "when": when}


def check_journal_ai(client):
    print("\n== AI help reading journals ==")
    service = client.app.state.service
    previous = service.personalizer.backend
    fake = FakeReader()
    service.personalizer.backend = OllamaBackend(get=fake.get, post=fake.post)
    wren = sign_up(client, "juniper")
    journal = ["Most nights I get around 6 hours of shut-eye.",
               "I have three people I could call at 3am. I talk to 5 people a day.",
               "Honestly I eat loads of fruit."]

    def extract(ai_read=True, entries=journal):
        return client.post("/journal/extract", json={"entries": entries, "ai_read": ai_read},
                           headers=wren).json()

    try:
        body = extract()
        check("no AI reading without the journal-text consent",
              not fake.calls and body["ai_read"] is False)
        client.put("/me/consents/ai_suggestions", json={"granted": True}, headers=wren)
        client.put("/me/consents/ai_journal_text", json={"granted": True}, headers=wren)
        check("no AI reading when the entry isn't shared", not extract(False)["ai_read"]
              and not fake.calls)

        fake.replies.append([
            fact("SLEEP_HOURS", "6 hours of shut-eye", 6, "hours", "day"),
            fact("CORE_CIRCLE", "three people I could call at 3am", 3),
            fact("FRUITS_VEGGIES", "I eat loads of fruit", 4, per="day"),
            fact("PLACES_VISITED", "I went to Rome and Paris", 2, per="year"),
            fact("SOCIAL_NETWORK", "I talk to 5 people a day", 9, per="day"),
        ])
        body = extract()
        items = body["items"]
        asked = fake.calls[-1]["format"]["properties"]["facts"]["items"]["properties"]["item"]["enum"]
        check("the model is asked about every question, including ones the rules found",
              "SOCIAL_NETWORK" in asked and "SLEEP_HOURS" in asked, asked)
        check("a verified AI reading is pre-filled, marked as read by the AI",
              body["ai_read"] and "SLEEP_HOURS" in body["found"]
              and items["SLEEP_HOURS"] == {"value": 6, "confidence": "medium",
                                           "evidence": "Most nights I get around 6 hours of shut-eye.",
                                           "reader": "ai"}, items["SLEEP_HOURS"])
        check("an amount traced to a number word in the quote counts as verified",
              items["CORE_CIRCLE"]["value"] == 3 and "CORE_CIRCLE" in body["found"])
        check("an amount the quote doesn't contain is only a hint",
              items["FRUITS_VEGGIES"]["confidence"] == "low"
              and "FRUITS_VEGGIES" in body["unclear"] and items["FRUITS_VEGGIES"]["value"] == 4,
              items["FRUITS_VEGGIES"])
        check("a quote that isn't in the journal is dropped",
              items["PLACES_VISITED"]["value"] is None)
        check("an AI reading that contradicts the rules becomes a suggestion, not a pre-fill",
              items["SOCIAL_NETWORK"]["value"] == 5
              and items["SOCIAL_NETWORK"]["confidence"] == "low"
              and "SOCIAL_NETWORK" in body["unclear"], items["SOCIAL_NETWORK"])

        fake.replies.append([fact("SOCIAL_NETWORK", "I talk to 5 people a day", 5, per="day"),
                             fact("DAILY_STEPS", "My wife does 12,000 steps a day", 12000,
                                  "steps", "day", whose="someone else")])
        body = extract(entries=["I talk to 5 people a day. I sleep 7 hours a night.",
                                "My wife does 12,000 steps a day."])
        items = body["items"]
        check("a rules reading the AI confirms stays pre-filled",
              items["SOCIAL_NETWORK"]["value"] == 5 and "SOCIAL_NETWORK" in body["found"])
        check("a rules reading the AI doesn't mention stays pre-filled",
              items["SLEEP_HOURS"]["value"] == 7 and items["SLEEP_HOURS"]["reader"] == "rules"
              and "SLEEP_HOURS" in body["found"], items["SLEEP_HOURS"])
        check("someone else's number clears the question instead of pre-filling it",
              items["DAILY_STEPS"]["value"] is None, items["DAILY_STEPS"])

        fake.replies.append([fact("FLOW", "lose myself in painting for twenty minutes", 20,
                                  "minutes", "day")])
        flow = extract(entries=["Most nights I lose myself in painting for twenty minutes."]
                       )["items"]["FLOW"]
        check("units are converted by code, not the model",
              flow["reader"] == "ai" and abs(flow["value"] - 1 / 3) < 0.01, flow)

        fake.replies.append([fact("SLEEP_HOURS", "6h30 sleep most nights", 6.5, "hours", "day"),
                             fact("PLACES_VISITED", "went to a new climbing gym last week", 1,
                                  per="week")])
        items = extract(entries=["6h30 sleep most nights, 10 on sunday if nobody wakes me.",
                                 "I went to a new climbing gym last week."])["items"]
        check("hours and minutes like 6h30 count as a number in the quote",
              items["SLEEP_HOURS"]["value"] == 6.5
              and items["SLEEP_HOURS"]["confidence"] == "medium", items["SLEEP_HOURS"])
        check("a one-off ('last week') isn't multiplied up as if it were a rate",
              items["PLACES_VISITED"]["value"] == 1
              and items["PLACES_VISITED"]["confidence"] == "low", items["PLACES_VISITED"])

        fake.replies.append([fact("FLOW", "lose myself in the garden for a good three or four hours",
                                  3, "hours", "day"),
                             fact("PLACES_VISITED", "Lisbon and Porto", 2, per="year")])
        items = extract(entries=["I lose myself in the garden for a good three or four hours.",
                                 "This year I've been to Lisbon and Porto for the first time."]
                        )["items"]
        check("'three or four hours' is read as the midpoint", items["FLOW"]["value"] == 3.5
              and items["FLOW"]["reader"] == "ai", items["FLOW"])
        check("a list of two places counts as 2, verified",
              items["PLACES_VISITED"]["value"] == 2
              and items["PLACES_VISITED"]["confidence"] == "medium", items["PLACES_VISITED"])

        leave = dict(fact("LOST_VACATION", "They gave me 20 days off last year. I took a dozen in "
                          "May and another five around Christmas.", 20, "days"),
                     amounts=[20, 12, 5], combine="subtract")
        jobs = dict(fact("TODO_COMPLETED", "only one of my eight jobs is still on the board", 1,
                         "rating", out_of=8), amounts_are="the rest")
        fake.replies.append([leave, jobs])
        items = extract(entries=["Usually only one of my eight jobs is still on the board.",
                                 "They gave me 20 days off last year. I took a dozen in May and "
                                 "another five around Christmas."])["items"]
        check("leave days taken are subtracted from the allowance by code (20 - 12 - 5)",
              items["LOST_VACATION"]["value"] == 3
              and items["LOST_VACATION"]["confidence"] == "medium", items["LOST_VACATION"])
        check("tasks still left are turned into how much gets done (7 of 8)",
              items["TODO_COMPLETED"]["value"] == 8.75
              and items["TODO_COMPLETED"]["confidence"] == "medium", items["TODO_COMPLETED"])

        fake.replies.append([fact("LOST_VACATION", "no paid holidays in this job", 0, "days")])
        body = extract(entries=["I sell candles from home.", "no paid holidays in this job."])
        check("a question that doesn't apply (no paid holidays) is asked, not answered 0",
              body["items"]["LOST_VACATION"]["value"] is None
              and "LOST_VACATION" not in body["found"], body["items"]["LOST_VACATION"])
        calls = len(fake.calls)
        fake.replies.append([])
        extract(entries=["I lose myself in the garden for a good three or four hours."])
        sent = fake.calls[-1]["messages"][1]["content"]
        check("the model sees each answer with its journal question",
              len(fake.calls) == calls + 1 and sent.startswith("Journal question: ")
              and "Their answer: I lose myself" in sent, sent[:120])

        fake.replies.append(TimeoutError())
        body = extract()
        check("a model failure falls back to the rules", body["ai_read"] is False
              and body["items"]["SLEEP_HOURS"]["value"] is None)
        calls = len(fake.calls)
        body = extract(entries=[UNCLEAR_ENTRY, "I sleep badly."])
        check("no AI reading when the journal raises a safety concern",
              len(fake.calls) == calls and body["ai_read"] is False)
    finally:
        service.personalizer.backend = previous
        client.request("DELETE", "/me", json={"password": PASSWORD}, headers=wren)


def library_title(library, item_id):
    return next(e["title"] for e in library["interventions"] if e["id"] == item_id)


def main():
    with TestClient(app) as client:
        questions, version = check_basics(client)
        answers = middle_answers(questions)
        check_auth(client, answers)
        check_survey(client, answers, version)
        check_validation(client, answers)
        check_journal(client, questions)
        check_data_controls(client, answers)
        check_suggestions(client, answers)
        check_consents(client)
        check_personalization(client, answers)
        check_ollama_status(client, client.app.state.service)
        check_radio(client)
        check_pets(client)
        check_quotes(client)
        check_app_origins(client)
        check_journal_ai(client)
    print(f"\n{sum(results)}/{len(results)} API checks passed")


main()
