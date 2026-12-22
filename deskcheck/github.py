"""Fixed GitHub endpoints for reading repositories and publishing issues."""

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


def list_repositories(github):
    """Read all pages and keep only validated names and visibility."""
    repos = {}
    page = 1
    while True:
        rows = github.repository_page(page)
        if not isinstance(rows, list) or len(rows) > 100:
            raise ValueError("Invalid repository list.")
        before = len(repos)
        for item in rows:
            name = item["full_name"]
            check_repo(name)
            visibility = item.get("visibility")
            if visibility not in ("private", "internal", "public"):
                visibility = "private" if item.get("private") else "public"
            repos[name] = {"name": name, "visibility": visibility}
        if len(rows) < 100:
            return list(repos.values())
        if len(repos) == before:
            raise ValueError("Repeated page from GitHub.")
        page += 1


def repository_path(page):
    return f"user/repos?per_page=100&sort=full_name&direction=asc&page={page}"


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

    def repository_page(self, page):
        result = subprocess.run(
            [self.executable, "api", "--hostname", "github.com", "--method", "GET",
             repository_path(page), "--jq", "[.[] | {full_name,visibility,private}]"],
            stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30,
            env={**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return json.loads(result.stdout)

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

    def repository_page(self, page):
        conn = http.client.HTTPSConnection("api.github.com", timeout=20)
        try:
            conn.request("GET", "/" + repository_path(page), headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "deskcheck-agent",
                "Authorization": f"Bearer {self.token}",
            })
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError("Repository listing unavailable.")
            return json.loads(response.read(4 * 1024 * 1024))
        finally:
            conn.close()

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
