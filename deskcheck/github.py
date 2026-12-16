"""The only outbound integration. One fixed host, method and path shape."""

import http.client
import json
import os
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class GitHub:
    repo: str
    token: str = field(repr=False)

    @classmethod
    def configured(cls):
        repo = os.getenv("DESKCHECK_REPO", "")
        token = os.getenv("DESKCHECK_TOKEN", "")
        if not re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}", repo):
            raise ValueError("Set DESKCHECK_REPO to owner/repository.")
        if repo.split("/")[1] in {".", ".."} or not token:
            raise ValueError("Check DESKCHECK_REPO and DESKCHECK_TOKEN.")
        return cls(repo, token)

    def post_issue(self, title):
        conn = http.client.HTTPSConnection("api.github.com", timeout=20)
        try:
            conn.request("POST", f"/repos/{self.repo}/issues", json.dumps({"title": title}), {
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "deskcheck-agent",
                "Authorization": f"Bearer {self.token}",
            })
            response = conn.getresponse()
            if response.status != 201:
                raise ValueError(f"Issue creation returned HTTP {response.status}.")
            number = json.loads(response.read(65536))["number"]
            if type(number) is not int or number < 1:
                raise ValueError("Invalid issue number.")
            return number
        finally:
            conn.close()
