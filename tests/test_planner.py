import json
import unittest
from unittest.mock import patch

from deskcheck.planner import Action, parse_plan, propose


class PlannerTests(unittest.TestCase):
    def test_multiple_tools(self):
        raw = '{"actions":[{"tool":"add_task","title":"Review"},{"tool":"list_tasks"}]}'
        self.assertEqual(parse_plan(raw), (Action("add_task", "Review"), Action("list_tasks")))

    def test_reject_entire_invalid_plan(self):
        bad_steps = [
            {"tool": "shell", "command": "anything"},
            {"tool": "add_task", "title": "OK", "approved": True},
            {"tool": "add_task", "title": "A" * 161},
            {"tool": "complete_task", "id": True},
            {"tool": "complete_task", "id": "1"},
            {"tool": "complete_task", "id": 0},
            {"tool": "save_note", "text": "Spoof\u202e"},
            {"tool": "save_note", "text": "\x1b[2J"},
            {"tool": "save_note", "text": "  "},
            {"tool": "search_notes"},
            {"tool": "list_tasks", "path": "/tmp"},
            {"tool": "publish_task", "id": 1},
            {"tool": []}, None,
        ]
        for step in bad_steps:
            with self.subTest(step=step), self.assertRaises(ValueError):
                parse_plan(json.dumps({"actions": [{"tool": "list_tasks"}, step]}))

    def test_reject_duplicate_fields_and_extra_steps(self):
        for raw in ['{"actions":[],"actions":[]}', '{"actions":[],"approved":true}',
                    '{"actions":[{"tool":"list_tasks","tool":"list_tasks"}]}',
                    json.dumps({"actions": [{"tool": "list_tasks"}] * 7})]:
            with self.assertRaises(ValueError):
                parse_plan(raw)

    def test_publication_requires_exact_scope(self):
        action = {"tool": "publish_task", "id": 7}
        raw = json.dumps({"actions": [action]})
        self.assertEqual(parse_plan(raw, 7), (Action("publish_task", 7),))
        for allowed, steps in [(None, [action]), (6, [action]), (7, [action, action]),
                               (7, [dict(action, repo="other/repo")]), (7, [{"tool": "list_tasks"}])]:
            with self.assertRaises(ValueError):
                parse_plan(json.dumps({"actions": steps}), allowed)

    @patch("deskcheck.planner.http.client.HTTPConnection")
    def test_only_local_model_and_no_publish_by_default(self, connect):
        conn = connect.return_value
        response = conn.getresponse.return_value
        response.status = 200
        choice = {"finish_reason": "stop", "message": {"content": '{"actions":[{"tool":"list_tasks"}]}'}}
        response.read.return_value = json.dumps({"choices": [choice]}).encode()
        with patch.dict("os.environ", DESKCHECK_TOKEN="example-secret"):
            self.assertEqual(propose("Show tasks", "local", 8080), (Action("list_tasks"),))
        connect.assert_called_once_with("127.0.0.1", 8080, timeout=120)
        body = conn.request.call_args.args[2]
        self.assertNotIn("example-secret", body)
        self.assertNotIn("publish_task", body)
        choice["finish_reason"] = "length"
        response.read.return_value = json.dumps({"choices": [choice]}).encode()
        with self.assertRaises(ValueError):
            propose("Show tasks", "local", 8080)
