import copy
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import app


class BlanketRunAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_data = app.DATA.read_text(encoding="utf-8") if app.DATA.exists() else None
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.API)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        if cls.original_data is None:
            app.DATA.unlink(missing_ok=True)
        else:
            app.DATA.write_text(cls.original_data, encoding="utf-8")

    def setUp(self):
        db = copy.deepcopy(app.SEED)
        self.fixture_users = [
            {"id": "coord-01", "name": "Test Coordinator", "email": "coord@example.org", "role": "coordinator", "status": "active"},
            {"id": "vol-01", "name": "Test Volunteer", "email": "volunteer@example.org", "role": "volunteer", "status": "active"},
            {"id": "vol-02", "name": "Other Volunteer", "email": "other@example.org", "role": "volunteer", "status": "active"},
            {"id": "shelter-01", "name": "Harbor House", "email": "shelter@example.org", "role": "shelter", "status": "active"},
        ]
        db["users"] = copy.deepcopy(self.fixture_users)
        self.tokens = {user["id"]: app.create_session(db, user) for user in self.fixture_users}
        self.fixture_sessions = copy.deepcopy(db["sessions"])
        self.last_cookie = None
        app.DATA.write_text(json.dumps(db), encoding="utf-8")

    def seeded_state(self):
        db = copy.deepcopy(app.SEED)
        db["users"] = copy.deepcopy(self.fixture_users)
        db["sessions"] = copy.deepcopy(self.fixture_sessions)
        return db

    def request(self, method, path, body=None, user="coord-01", cookie=None, extra_headers=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        if cookie:
            headers["Cookie"] = cookie.split(";", 1)[0]
        elif user is not None:
            token = self.tokens.get(user)
            if token:
                headers["Cookie"] = f"{app.SESSION_COOKIE}={token}"
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            method=method,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                self.last_cookie = response.headers.get("Set-Cookie")
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            self.last_cookie = error.headers.get("Set-Cookie")
            return error.code, json.loads(error.read())

    def test_donation_register_then_verify(self):
        status, lot = self.request("POST", "/donations/register", {
            "item": "blankets", "quantity": 12, "centre": "Test Centre"
        })
        self.assertEqual(status, 201)
        self.assertFalse(lot["verified"])

        status, verified = self.request("POST", f"/donations/{lot['id']}/verify", {"quantity": 10})
        self.assertEqual(status, 200)
        self.assertTrue(verified["verified"])
        self.assertEqual(verified["physical"], 10)

    def test_coordinator_lists_and_verifies_pending_lots(self):
        status, lot = self.request("POST", "/donations/register", {
            "item": "jackets", "quantity": 8, "centre": "Pending Centre"
        })
        self.assertEqual(status, 201)
        status, pending = self.request("GET", "/inventory/pending", None, "coord-01")
        self.assertEqual(status, 200)
        self.assertIn(lot["id"], [item["id"] for item in pending])
        status, verified = self.request("POST", f"/donations/{lot['id']}/verify", {"quantity": 7})
        self.assertEqual(status, 200)
        self.assertTrue(verified["verified"])
        self.assertEqual(verified["physical"], 7)

    def test_deterministic_matches(self):
        status, result = self.request("GET", "/requests/req-01/matches")
        self.assertEqual(status, 200)
        self.assertGreater(len(result["matches"]), 0)
        distances = [match["distanceKm"] for match in result["matches"]]
        self.assertEqual(distances, sorted(distances))

    def test_one_of_50_claims_succeeds(self):
        seeded = self.seeded_state()
        race_users = [
            {"id": f"race-vol-{index}", "name": f"Race Volunteer {index}", "role": "volunteer", "status": "active"}
            for index in range(50)
        ]
        seeded["users"].extend(race_users)
        self.tokens.update({user["id"]: app.create_session(seeded, user) for user in race_users})
        app.DATA.write_text(json.dumps(seeded), encoding="utf-8")

        statuses = []
        threads = [
            threading.Thread(target=lambda user=user: statuses.append(self.request(
                "POST", "/pickups/task-01/claim", None, user
            )[0]))
            for user in [f"race-vol-{index}" for index in range(50)]
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)

        self.assertEqual(statuses.count(200), 1)
        self.assertEqual(statuses.count(409), 49)

    def test_shelter_confirms_delivered_pickup(self):
        status, _ = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/pickups/task-01/advance", None, "vol-01")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/pickups/task-01/advance", None, "vol-01")
        self.assertEqual(status, 200)
        status, task = self.request("POST", "/pickups/task-01/advance", None, "vol-01")
        self.assertEqual(status, 200)
        self.assertEqual(task["status"], "DELIVERED")

        status, pending = self.request("GET", "/deliveries/pending", None, "shelter-01")
        self.assertEqual(status, 200)
        self.assertIn(task["id"], [item["id"] for item in pending])

        status, confirmed = self.request("POST", f"/deliveries/{task['id']}/confirm", {"quantity": 15}, "shelter-01")
        self.assertEqual(status, 200)
        self.assertEqual(confirmed["status"], "CONFIRMED")
        self.assertEqual(confirmed["confirmedQuantity"], 15)
        self.assertEqual(confirmed["discrepancy"], 5)

    def test_shelter_cannot_edit_another_shelters_request(self):
        status, _ = self.request("PATCH", "/requests/req-02", {
            "expectedVersion": 1,
            "quantity": 20
        }, "shelter-01")
        self.assertEqual(status, 403)

    def test_volunteer_signup_creates_hashed_account_and_authenticated_session(self):
        payload = {
            "accountType": "volunteer",
            "name": "New Volunteer",
            "email": " New.Volunteer@Example.org ",
            "password": "a-strong-local-password",
        }
        status, response = self.request("POST", "/auth/signup", payload, None)
        self.assertEqual(status, 201)
        self.assertEqual(response["user"]["email"], "new.volunteer@example.org")
        self.assertEqual(response["user"]["role"], "volunteer")
        self.assertNotIn("password", response["user"])
        self.assertNotIn("passwordHash", response["user"])
        self.assertIn("HttpOnly", self.last_cookie)
        self.assertIn("SameSite=Lax", self.last_cookie)

        cookie = self.last_cookie
        status, current = self.request("GET", "/auth/me", None, None, cookie)
        self.assertEqual(status, 200)
        self.assertEqual(current["user"]["id"], response["user"]["id"])

        db = json.loads(app.DATA.read_text(encoding="utf-8"))
        stored = next(user for user in db["users"] if user["id"] == response["user"]["id"])
        self.assertNotEqual(stored["passwordHash"], payload["password"])
        self.assertEqual(len(stored["passwordSalt"]), 32)

    def test_signin_logout_and_session_revocation(self):
        payload = {
            "accountType": "volunteer",
            "name": "New Volunteer",
            "email": "new@example.org",
            "password": "a-strong-local-password",
        }
        status, _ = self.request("POST", "/auth/signup", payload, None)
        self.assertEqual(status, 201)

        status, _ = self.request("POST", "/auth/signin", {
            "email": payload["email"], "password": "wrong-local-password"
        }, None)
        self.assertEqual(status, 401)
        status, response = self.request("POST", "/auth/signin", {
            "email": payload["email"], "password": payload["password"]
        }, None)
        self.assertEqual(status, 200)
        cookie = self.last_cookie

        status, _ = self.request("POST", "/auth/logout", {}, None, cookie)
        self.assertEqual(status, 200)
        status, _ = self.request("GET", "/auth/me", None, None, cookie)
        self.assertEqual(status, 401)
        self.assertEqual(response["user"]["email"], payload["email"])

    def test_shelter_signup_requires_coordinator_approval(self):
        payload = {
            "accountType": "shelter",
            "name": "North Shelter",
            "email": "north@example.org",
            "password": "a-strong-local-password",
        }
        status, response = self.request("POST", "/auth/signup", payload, None)
        self.assertEqual(status, 202)
        self.assertEqual(response["user"]["status"], "pending_approval")
        self.assertIsNone(self.last_cookie)

        status, _ = self.request("POST", "/auth/signin", {
            "email": payload["email"], "password": payload["password"]
        }, None)
        self.assertEqual(status, 403)

        status, pending = self.request("GET", "/admin/access-requests")
        self.assertEqual(status, 200)
        shelter = next(user for user in pending if user["email"] == payload["email"])
        status, approved = self.request("POST", f"/admin/users/{shelter['id']}/approve", {})
        self.assertEqual(status, 200)
        self.assertEqual(approved["user"]["status"], "active")

        status, signed_in = self.request("POST", "/auth/signin", {
            "email": payload["email"], "password": payload["password"]
        }, None)
        self.assertEqual(status, 200)
        self.assertEqual(signed_in["user"]["role"], "shelter")
        self.assertIsNotNone(self.last_cookie)

    def test_signup_validation_prevents_privileged_or_duplicate_accounts(self):
        volunteer = {
            "accountType": "volunteer",
            "name": "New Volunteer",
            "email": "same@example.org",
            "password": "a-strong-local-password",
        }
        status, _ = self.request("POST", "/auth/signup", volunteer, None)
        self.assertEqual(status, 201)
        status, _ = self.request("POST", "/auth/signup", volunteer, None)
        self.assertEqual(status, 409)

        for invalid in (
            {**volunteer, "email": "not-an-email", "name": "Different"},
            {**volunteer, "email": "admin@example.org", "accountType": "coordinator"},
            {**volunteer, "email": "short@example.org", "password": "short"},
        ):
            status, _ = self.request("POST", "/auth/signup", invalid, None)
            self.assertEqual(status, 422)

    def test_create_admin_replaces_unusable_legacy_coordinator(self):
        password = "coordinator-password-1234"
        with patch("builtins.input", side_effect=["New Coordinator", "new-coordinator@example.org"]), \
                patch("app.getpass", side_effect=[password, password]):
            app.create_admin()

        db = app.load()
        coordinator = next(user for user in db["users"] if user["email"] == "new-coordinator@example.org")
        self.assertEqual(coordinator["role"], "coordinator")
        self.assertEqual(coordinator["status"], "active")
        self.assertTrue(app.verify_password(coordinator, password))

    def test_protected_routes_ignore_spoofed_demo_identity_header(self):
        status, _ = self.request(
            "GET", "/inventory", None, None, extra_headers={"X-Demo-User": "coord-01"}
        )
        self.assertEqual(status, 401)
        status, _ = self.request("GET", "/auth/me", None, None)
        self.assertEqual(status, 401)

    def test_read_routes_enforce_roles_and_require_identity(self):
        forbidden = [
            ("/inventory", "vol-01"),
            ("/requests", "vol-01"),
            ("/pickups/available", "coord-01"),
            ("/pickups/mine", "coord-01"),
            ("/events", "shelter-01"),
            ("/deliveries/pending", "vol-01"),
            ("/dashboard/summary", "shelter-01"),
            ("/ledger/verify", "vol-01"),
            ("/requests/req-01/matches", "shelter-01"),
        ]
        for path, user in forbidden:
            with self.subTest(path=path, user=user):
                status, _ = self.request("GET", path, None, user)
                self.assertEqual(status, 403)

        status, _ = self.request("GET", "/inventory", None, None)
        self.assertEqual(status, 401)
        status, _ = self.request("GET", "/health", None, None)
        self.assertEqual(status, 200)

    def test_request_reduction_partially_releases_unpicked_reservation(self):
        status, claimed = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)

        status, updated = self.request("PATCH", "/requests/req-01", {
            "expectedVersion": 1,
            "quantity": 15
        }, "shelter-01")
        self.assertEqual(status, 200)
        self.assertEqual(updated["releasedReserved"], 5)
        self.assertEqual(updated["reserved"], 15)

        db = json.loads(app.DATA.read_text(encoding="utf-8"))
        task = next(item for item in db["tasks"] if item["id"] == claimed["id"])
        lot = next(item for item in db["lots"] if item["id"] == "lot-01")
        self.assertEqual(task["status"], "CLAIMED")
        self.assertEqual(task["volunteer"], "vol-01")
        self.assertEqual(task["quantity"], 15)
        self.assertEqual(lot["reserved"], 15)

    def test_request_reduction_cancels_fully_excess_pickup(self):
        db = self.seeded_state()
        db["requests"][0]["accepted"] = 10
        app.DATA.write_text(json.dumps(db), encoding="utf-8")
        status, updated = self.request("PATCH", "/requests/req-01", {
            "expectedVersion": 1,
            "quantity": 10
        }, "shelter-01")
        self.assertEqual(status, 200)
        self.assertEqual(updated["releasedReserved"], 20)
        self.assertEqual(updated["reserved"], 0)

        db = json.loads(app.DATA.read_text(encoding="utf-8"))
        task = next(item for item in db["tasks"] if item["id"] == "task-01")
        lot = next(item for item in db["lots"] if item["id"] == "lot-01")
        self.assertEqual(task["status"], "CANCELLED")
        self.assertEqual(task["quantity"], 20)
        self.assertEqual(lot["reserved"], 0)
        self.assertTrue(all(item["balanced"] for item in self.request("GET", "/ledger/verify")[1]["lots"]))

    def test_same_volunteer_claim_retry_is_idempotent(self):
        status, first = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        status, retry = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        self.assertEqual(retry, first)
        events = json.loads(app.DATA.read_text(encoding="utf-8"))["events"]
        self.assertEqual(sum(event["type"] == "PICKUP_CLAIMED" for event in events), 1)

    def test_assigned_volunteer_reports_auditable_delivery_issue(self):
        status, _ = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)

        payload = {"category": "DAMAGE", "description": "Outer blanket package is torn."}
        status, issue = self.request("POST", "/deliveries/task-01/issue", payload, "vol-01")
        self.assertEqual(status, 201)
        self.assertEqual(issue["category"], "DAMAGE")

        status, board = self.request("GET", "/pickups/board", None, "coord-01")
        task = next(item for item in board if item["id"] == "task-01")
        self.assertEqual(task["issues"], [issue])

        events = json.loads(app.DATA.read_text(encoding="utf-8"))["events"]
        event = next(item for item in events if item["type"] == "DELIVERY_ISSUE_REPORTED")
        self.assertEqual(event["entityId"], "task-01")
        self.assertEqual(event["metadata"]["description"], payload["description"])

    def test_issue_reporting_checks_owner_and_payload(self):
        status, _ = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        payload = {"category": "DELAY", "description": "Vehicle is delayed."}
        status, _ = self.request("POST", "/deliveries/task-01/issue", payload, "vol-02")
        self.assertEqual(status, 403)
        status, _ = self.request("POST", "/deliveries/task-01/issue", {
            "category": "UNKNOWN", "description": "Vehicle is delayed."
        }, "vol-01")
        self.assertEqual(status, 422)
        status, _ = self.request("POST", "/deliveries/task-01/issue", {
            "category": "DELAY", "description": " "
        }, "vol-01")
        self.assertEqual(status, 422)

    def test_canonical_complete_transition_and_ledger_balance(self):
        status, _ = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/pickups/task-01/pickup", None, "vol-01")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/deliveries/task-01/transit", None, "vol-01")
        self.assertEqual(status, 200)
        status, task = self.request("POST", "/deliveries/task-01/complete", None, "vol-01")
        self.assertEqual(status, 200)
        self.assertEqual(task["status"], "DELIVERED")
        status, ledger = self.request("GET", "/ledger/verify")
        self.assertEqual(status, 200)
        self.assertTrue(ledger["balanced"])

    def test_redirect_rejects_target_with_insufficient_remaining_need(self):
        status, _ = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/pickups/task-01/pickup", None, "vol-01")
        self.assertEqual(status, 200)
        status, _ = self.request("POST", "/deliveries/task-01/transit", None, "vol-01")
        self.assertEqual(status, 200)
        status, target = self.request("POST", "/requests", {
            "shelter": "Small Shelter",
            "item": "blankets",
            "quantity": 10,
            "urgency": "Normal",
            "needBy": "2026-12-23"
        }, "coord-01")
        self.assertEqual(status, 201)
        status, _ = self.request("POST", "/deliveries/task-01/redirect", {
            "requestId": target["id"]
        }, "coord-01")
        self.assertEqual(status, 409)

    def test_cancel_releases_reserved_stock_once(self):
        status, task = self.request("POST", "/pickups/task-01/cancel", None, "coord-01")
        self.assertEqual(status, 200)
        self.assertEqual(task["status"], "CANCELLED")
        status, _ = self.request("POST", "/pickups/task-01/cancel", None, "coord-01")
        self.assertEqual(status, 409)

    def test_canonical_states_redirect_and_return(self):
        status, task = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        status, task = self.request("POST", "/pickups/task-01/pickup", None, "vol-01")
        self.assertEqual(status, 200)
        self.assertEqual(task["status"], "PICKED_UP")
        status, task = self.request("POST", "/deliveries/task-01/transit", None, "vol-01")
        self.assertEqual(status, 200)
        self.assertEqual(task["status"], "IN_TRANSIT")

        status, target = self.request("POST", "/requests", {
            "shelter": "Redirect Shelter", "item": "blankets", "quantity": 30,
            "urgency": "Normal", "needBy": "2026-12-23"
        }, "coord-01")
        self.assertEqual(status, 201)
        status, redirected = self.request("POST", "/deliveries/task-01/redirect", {
            "requestId": target["id"]
        }, "coord-01")
        self.assertEqual(status, 200)
        self.assertEqual(redirected["requestId"], target["id"])

        status, result = self.request("POST", "/deliveries/task-01/return", None, "coord-01")
        self.assertEqual(status, 200)
        self.assertEqual(result["task"]["status"], "RETURNED")
        self.assertFalse(result["returnLot"]["verified"])

    def test_coordinator_pickup_board_includes_active_and_excludes_terminal_states(self):
        db = self.seeded_state()
        db["tasks"].append({
            "id": "task-transit", "requestId": "req-01", "shelter": "Harbor House",
            "centre": "Northside Collection Hub", "item": "blankets", "quantity": 3,
            "status": "IN_TRANSIT", "volunteer": "vol-01", "version": 3
        })
        for status in ("CANCELLED", "CONFIRMED", "RETURNED"):
            db["tasks"].append({
                "id": f"task-{status.lower()}", "status": status
            })
        app.DATA.write_text(json.dumps(db), encoding="utf-8")
        status, board = self.request("GET", "/pickups/board", None, "coord-01")
        self.assertEqual(status, 200)
        self.assertEqual({task["status"] for task in board}, {"AVAILABLE", "IN_TRANSIT"})
        status, _ = self.request("GET", "/pickups/board", None, "vol-01")
        self.assertEqual(status, 403)

    def test_deterministic_ai_fallback(self):
        status, parsed = self.request("POST", "/ai/parse-request", {
            "text": "We urgently need 40 blankets and 20 jackets for tomorrow."
        })
        self.assertEqual(status, 200)
        self.assertEqual(parsed["mode"], "deterministic-fallback")
        self.assertEqual(parsed["prioritySuggestion"], "URGENT")
        self.assertEqual({item["itemType"] for item in parsed["items"]}, {"BLANKET", "JACKET"})

    def test_stale_request_edit_is_rejected(self):
        status, _ = self.request("PATCH", "/requests/req-01", {
            "expectedVersion": 999,
            "quantity": 35
        }, "shelter-01")
        self.assertEqual(status, 409)

    def test_in_transit_change_marks_request_conflict(self):
        status, _ = self.request("POST", "/pickups/task-01/claim", None, "vol-01")
        self.assertEqual(status, 200)
        for _ in range(2):
            status, _ = self.request("POST", "/pickups/task-01/advance", None, "vol-01")
            self.assertEqual(status, 200)

        status, changed = self.request("PATCH", "/requests/req-01", {
            "expectedVersion": 1,
            "quantity": 10,
            "urgency": "Urgent",
            "needBy": "2026-12-18"
        }, "coord-01")
        self.assertEqual(status, 200)
        self.assertTrue(changed["conflict"])
        self.assertEqual(changed["surplus"], 10)


if __name__ == "__main__":
    unittest.main()
