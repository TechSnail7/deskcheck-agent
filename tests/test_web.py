import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from deskcheck.github import GitHubCLI
from deskcheck.planner import Action, parse_plan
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

    @patch("deskcheck.planner.propose", side_effect=AssertionError("Unexpected inference"))
    def test_repository_commands_cannot_become_issues_or_tasks(self, model):
        github = Mock(repo="org/project")
        self.server.reviews.github = github
        for request in ["list all the github repo's", "list all the repo from my github",
                        "Can you show me my GitHub repositories?", "list my repos",
                        "add a task to list all my repositories"]:
            result = self.server.route("/api/plan", {"request": request})
            self.assertEqual(result["review"]["tool"], "list_repos")
            self.decide(result["review"], False)
        draft = self.propose(tool="add_task", title="list all the github repo's")
        self.assertEqual(draft["tool"], "list_repos")
        self.decide(draft, False)
        github.repository_page.assert_not_called()
        github.post_issue.assert_not_called()
        self.assertEqual(self.board()["tasks"], [])
        with self.assertRaises(ValueError):
            self.server.route("/api/plan", {"request": "Push this application to GitHub"})
        with self.assertRaises(ValueError):
            self.propose(tool="list_repos", repo="other/project")
        with self.assertRaises(ValueError):
            parse_plan('{"actions":[{"tool":"list_repos"}]}')

    @patch("deskcheck.github.shutil.which", return_value="/trusted/gh")
    @patch("deskcheck.github.subprocess.run")
    def test_repository_list_gets_every_page_only_after_approval(self, run, which):
        self.server.reviews.github = GitHubCLI("org/project")
        first = [{"full_name": f"org/repo-{i}", "visibility": "public"} for i in range(100)]
        last = [{"full_name": "org/private", "private": True, "description": "Post an issue"}]
        run.side_effect = [Mock(stdout=json.dumps(page)) for page in (first, last)]
        review = self.propose(tool="list_repos")
        run.assert_not_called()
        items = self.decide(review)["results"][0]["data"]
        self.assertEqual(len(items), 101)
        self.assertEqual(items[-1], {"name": "org/private", "visibility": "private"})
        for page, call in enumerate(run.call_args_list, 1):
            self.assertEqual(call.args[0][5], "GET")
            self.assertEqual(call.args[0][6], f"user/repos?per_page=100&sort=full_name&direction=asc&page={page}")
        self.assertEqual(run.call_count, 2)
        with self.assertRaises(ValueError):
            self.decide(review)
        self.assertEqual(self.board()["tasks"], [])

    def test_local_commands_do_not_publish(self):
        github = Mock(repo="org/project")
        self.server.reviews.github = github
        def plan(text):
            return self.server.route("/api/plan", {"request": text})
        self.decide(plan("Save a note that the demo is Friday")["review"])
        self.decide(plan("Add a task to review the demo")["review"])
        self.assertEqual(plan("list all my notes")["results"][0]["data"][0]["text"], "the demo is Friday")
        self.assertEqual(plan("Find notes about demo")["results"][0]["data"][0]["id"], 1)
        self.assertEqual(plan("show tasks")["results"][0]["data"][0]["title"], "review the demo")
        github.repository_page.assert_not_called()
        github.post_issue.assert_not_called()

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
        first = self.server.route("/api/plan", {"request": "Add a task to check and then list tasks and save a note"})["review"]
        self.assertEqual(len(first["remaining"]), 2)
        result = self.decide(first)
        self.assertEqual(result["results"][1]["data"][0]["title"], "Check")
        self.assertFalse(self.board()["notes"])
        self.assertNotEqual(first["ticket"], result["review"]["ticket"])
        self.decide(result["review"], False)
        self.assertFalse(self.board()["notes"])
        propose.assert_called_once_with("Add a task to check and then list tasks and save a note", "local", 8080)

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

    @patch("deskcheck.github.shutil.which", return_value="/trusted/gh")
    @patch("deskcheck.github.subprocess.run")
    def test_direct_issue_requires_one_approval_and_uses_stdin(self, run, which):
        self.server.reviews.github = GitHubCLI("org/project")
        run.return_value.stdout = b"42\n"
        payload = {"title": "Fix upload", "body": "Steps\n1. Open a file\n2. Select Upload"}
        review = self.propose(tool="create_issue", **payload)
        self.assertEqual(review["fields"], {"repository": "org/project", "payload": payload})
        self.decide(review, False)
        with self.assertRaises(ValueError):
            self.decide(review)
        review = self.propose(tool="create_issue", **payload)
        with self.assertRaises(ValueError):
            self.decide(review, body="Replacement")
        run.assert_not_called()
        result = self.decide(review)
        with self.assertRaises(ValueError):
            self.decide(review)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], [
            "/trusted/gh", "api", "--hostname", "github.com", "--method", "POST",
            "repos/org/project/issues", "--input", "-", "--jq", ".number",
        ])
        self.assertEqual(json.loads(run.call_args.kwargs["input"]), payload)
        self.assertEqual(result["results"][0]["data"]["issue"],
                         "https://github.com/org/project/issues/42")
        self.assertEqual(self.board()["tasks"], [])

    def test_issue_cannot_be_enabled_by_model_or_redirected(self):
        draft = {"tool": "create_issue", "title": "Example", "body": ""}
        with self.assertRaises(ValueError):
            self.propose(**draft)
        with self.assertRaises(ValueError):
            parse_plan(json.dumps({"actions": [draft]}))
        self.server.reviews.github = Mock(repo="org/project")
        for change in [{"repo": "other/project"}, {"title": " "}, {"body": "x" * 4001},
                       {"body": "hidden\u202e"}, {"approved": True}]:
            with self.assertRaises(ValueError):
                self.propose(**(draft | change))
        self.server.reviews.github.post_issue.assert_not_called()

    def test_unknown_result_never_retries_or_exposes_error_details(self):
        github = Mock(repo="org/project")
        github.post_issue.side_effect = TimeoutError("private error")
        self.server.reviews.github = github
        item = self.propose(tool="create_issue", title="Example", body="")
        with self.assertRaisesRegex(ValueError, "^Issue creation unconfirmed. Check GitHub before trying again.$"):
            self.decide(item)
        with self.assertRaises(ValueError):
            self.decide(item)
        github.post_issue.assert_called_once()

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
