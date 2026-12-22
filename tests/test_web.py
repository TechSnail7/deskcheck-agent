import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from deskcheck.planner import Action
from deskcheck.web import Server


class BrowserTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = Server(0, Path(folder.name) / "board.sqlite")
        self.addCleanup(self.server.server_close)
        self.server.online = Mock(return_value=False)

    def board(self):
        return self.server.route("/api/board", {})

    def propose(self, **action):
        return self.server.route("/api/action", {"action": action})["review"]

    def decide(self, review, approve=True, **extra):
        return self.server.route("/api/decision", {
            "ticket": review["ticket"], "approve": approve, **extra
        })

    def test_no_write_before_approval_or_after_decline(self):
        item = self.propose(tool="add_task", title="Review links")
        self.assertEqual(self.board()["tasks"], [])
        self.decide(item, False)
        with self.assertRaises(ValueError):
            self.decide(item)
        self.assertEqual(self.board()["tasks"], [])

    def test_decision_cannot_edit_payload_or_be_reused(self):
        item = self.propose(tool="save_note", text="Approved text")
        with self.assertRaises(ValueError):
            self.decide(item, text="Replacement")
        with self.assertRaises(ValueError):
            self.decide(item, approve="yes")
        self.decide(item)
        with self.assertRaises(ValueError):
            self.decide(item)
        self.assertEqual(self.board()["notes"], [{"text": "Approved text", "id": 1}])

    def test_expiry(self):
        with patch("deskcheck.review.time.monotonic", return_value=10):
            item = self.propose(tool="add_task", title="Old request")
        with patch("deskcheck.review.time.monotonic", return_value=311):
            with self.assertRaises(ValueError):
                self.decide(item)
        self.assertFalse(self.board()["tasks"])

    @patch("deskcheck.planner.propose")
    def test_separate_approval_for_each_step(self, propose):
        propose.return_value = (Action("add_task", "Check"), Action("list_tasks"),
                                Action("save_note", "Pending"))
        first = self.server.route("/api/plan", {"request": "Check and remember"})["review"]
        self.assertEqual(len(first["remaining"]), 2)
        result = self.decide(first)
        self.assertEqual(result["results"][1]["data"][0]["title"], "Check")
        self.assertFalse(self.board()["notes"])
        self.assertNotEqual(first["ticket"], result["review"]["ticket"])
        self.decide(result["review"], False)
        self.assertFalse(self.board()["notes"])
        propose.assert_called_once_with("Check and remember", "local", 8080)

    def test_publication_only_from_explicit_button_with_review(self):
        self.decide(self.propose(tool="add_task", title="Ship feature"))
        with self.assertRaises(ValueError):
            self.propose(tool="publish_task", id=1)
        github = Mock(repo="org/project")
        github.post_issue.return_value = 7
        self.server.reviews.github = github
        with self.assertRaises(ValueError):
            self.propose(tool="publish_task", id=1, repo="other/project")
        item = self.propose(tool="publish_task", id=1)
        self.assertEqual(item["fields"], {"task": 1, "repository": "org/project",
                                           "payload": {"title": "Ship feature"}})
        github.post_issue.assert_not_called()
        self.decide(item)
        github.post_issue.assert_called_once_with("Ship feature")
        self.assertEqual(self.board()["tasks"][0]["issue"], 7)

    def test_origin_host_and_csrf_guards(self):
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.shutdown)
        conn = http.client.HTTPConnection(self.server.host, timeout=3)
        self.addCleanup(conn.close)
        conn.request("GET", "/")
        response = conn.getresponse()
        self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
        self.assertIn(self.server.csrf.encode(), response.read())
        headers = {"Content-Type": "application/json", "Origin": "http://" + self.server.host,
                   "X-Deskcheck": self.server.csrf}
        for change in [{"Origin": "https://example.com"}, {"Host": "other.test"},
                       {"X-Deskcheck": ""}, {"Content-Type": "text/plain"}, {}]:
            with self.subTest(change=change):
                conn.request("POST", "/api/board", json.dumps({}), headers | change)
                response = conn.getresponse()
                self.assertEqual(response.status, 403 if change else 200)
                response.read()
