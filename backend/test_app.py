import copy
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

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
        app.DATA.write_text(json.dumps(copy.deepcopy(app.SEED)), encoding="utf-8")

    def request(self, method, path, body=None, user="coord-01"):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json", "X-Demo-User": user},
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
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

    def test_deterministic_matches(self):
        status, result = self.request("GET", "/requests/req-01/matches")
        self.assertEqual(status, 200)
        self.assertGreater(len(result["matches"]), 0)
        distances = [match["distanceKm"] for match in result["matches"]]
        self.assertEqual(distances, sorted(distances))

    def test_one_of_50_claims_succeeds(self):
        seeded = copy.deepcopy(app.SEED)
        seeded["users"].extend({"id": f"race-vol-{index}", "name": f"Race Volunteer {index}", "role": "volunteer"} for index in range(50))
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

        status, confirmed = self.request("POST", f"/deliveries/{task['id']}/confirm", None, "shelter-01")
        self.assertEqual(status, 200)
        self.assertEqual(confirmed["status"], "CONFIRMED")


if __name__ == "__main__":
    unittest.main()
