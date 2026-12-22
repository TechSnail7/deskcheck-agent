"""The only outbound integration. One fixed host, method and path shape."""

import http.client
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field


def check_repo(repo):
    if (not re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}", repo)
            or repo.split("/")[1] in {".", ".."}):
        raise ValueError("Expected a GitHub repository in owner/repository format.")


def issue_number(number):
    if type(number) is not int or number < 1:
        raise ValueError("Invalid issue number.")
    return number


@dataclass(frozen=True)
class GitHubCLI:
    """Use the existing gh session. No CLI arguments come from issue text."""
    repo: str
    executable: str = field(init=False)

    def __post_init__(self):
        check_repo(self.repo)
        path = shutil.which("gh.exe" if os.name == "nt" else "gh")
        if not path:
            raise ValueError("Install GitHub CLI and sign in first.")
        object.__setattr__(self, "executable", path)

    def post_issue(self, title, body=""):
        payload = {"title": title}
        if body:
            payload["body"] = body
        result = subprocess.run(
            [self.executable, "api", "--hostname", "github.com", "--method", "POST",
             f"repos/{self.repo}/issues", "--input", "-", "--jq", ".number"],
            input=json.dumps(payload).encode(), capture_output=True, check=True, timeout=30,
            env={**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return issue_number(json.loads(result.stdout))


@dataclass(frozen=True)
class GitHub:
    repo: str
    token: str = field(repr=False)

    @classmethod
    def configured(cls):
        repo = os.getenv("DESKCHECK_REPO", "")
        token = os.getenv("DESKCHECK_TOKEN", "")
        check_repo(repo)
        if not token:
            raise ValueError("Check DESKCHECK_REPO and DESKCHECK_TOKEN.")
        return cls(repo, token)

    def post_issue(self, title, body=""):
        payload = {"title": title}
        if body:
            payload["body"] = body
        conn = http.client.HTTPSConnection("api.github.com", timeout=20)
        try:
            conn.request("POST", f"/repos/{self.repo}/issues", json.dumps(payload), {
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "deskcheck-agent",
                "Authorization": f"Bearer {self.token}",
            })
            response = conn.getresponse()
            if response.status != 201:
                raise ValueError(f"Issue creation returned HTTP {response.status}.")
            return issue_number(json.loads(response.read(65536))["number"])
        finally:
            conn.close()
