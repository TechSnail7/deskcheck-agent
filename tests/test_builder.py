import http.client
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from deskcheck import builder, planner
from deskcheck.web import Server


class BuildTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite"
        self.github = Mock(repo="org/test")
        self.server = Server(0, self.path, github=self.github)
        self.server.online = Mock(return_value=False)
        self.addCleanup(self.server.server_close)

    def plan(self, text):
        return self.server.route("/api/plan", {"request": text})["review"]

    def decide(self, review, approved=True):
        return self.server.route("/api/decision", {"ticket": review["ticket"], "approve": approved})

    def build(self, text="Create a todo application"):
        result = self.decide(self.plan(text))["results"][0]
        self.assertEqual(result["tool"], "build_app")
        key = result["data"]["app"]
        return key, Path(str(self.path) + ".apps") / (key + ".html")

    @patch("deskcheck.planner.propose", side_effect=AssertionError("Unexpected model call"))
    def test_chat_creates_real_file_only_after_approval(self, model):
        review = self.plan("Create a todo application")
        self.assertEqual(review["tool"], "build_app")
        self.decide(review, False)
        self.assertFalse(Path(str(self.path) + ".apps").exists())
        with self.assertRaises(ValueError):
            self.decide(review)
        key, file = self.build()
        document = file.read_text(encoding="utf-8")
        self.assertIn("<script>", document)
        self.assertIn("localStorage.setItem", document)
        self.assertIn("<style>", document)
        self.assertNotIn("{{", document)
        self.assertNotIn("fetch(", document)
        board = self.server.route("/api/board", {})
        self.assertEqual(board["tasks"], [])
        self.assertEqual(board["notes"], [])
        self.assertEqual(board["builds"][0]["id"], key)
        self.github.post_issue.assert_not_called()
        self.github.repository_page.assert_not_called()

    def test_personalization_and_isolated_storage(self):
        prompt = 'Can you build a purple to-do app called "Study Plan" in dark mode?'
        first, file = self.build(prompt)
        second, _ = self.build(prompt)
        self.assertNotEqual(first, second)
        doc = file.read_text(encoding="utf-8")
        self.assertIn("<title>Study Plan</title>", doc)
        self.assertIn('data-theme="dark"', doc)
        self.assertIn(builder.COLORS["purple"], doc)

    def test_reminder_is_still_a_reminder(self):
        self.assertEqual(self.plan("Add a task to create a todo application")["tool"], "add_task")
        self.assertEqual(self.plan("Save a note: create a todo app")["tool"], "save_note")
        self.assertIsNone(builder.requested_app("Create a shopping application"))
        with self.assertRaises(ValueError):
            self.plan("Make a todo app and publish it on GitHub")
        with self.assertRaises(ValueError):
            planner.parse_plan('{"actions":[{"tool":"build_app"}]}')

    def test_title_is_only_display_text(self):
        key, path = self.build('Create a todo app named "<script>alert(1)</script>"')
        self.assertRegex(key, "^[0-9a-f]{64}$")
        doc = path.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", doc)
        self.assertEqual(doc.count("<script>"), 1)

    def test_open_download_and_reject_modified_files(self):
        key, path = self.build()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        conn = http.client.HTTPConnection(self.server.host, timeout=3)
        self.addCleanup(conn.close)
        url = "/apps/" + key
        for suffix in ("", "/download"):
            conn.request("GET", url + suffix)
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertIn("script-src 'sha256-", response.getheader("Content-Security-Policy"))
            self.assertEqual(bool(response.getheader("Content-Disposition")), bool(suffix))
            self.assertEqual(response.read(), path.read_bytes())
        path.write_text("modified", encoding="utf-8")
        for bad in (url, "/apps/../test.sqlite", "/apps/" + "a" * 64):
            conn.request("GET", bad)
            response = conn.getresponse()
            self.assertEqual(response.status, 404)
            response.read()
