import json
from typing import Any

from errbot import BotPlugin, webhook


def parse_webhook_payload(incoming: Any) -> dict[str, Any] | None:
    """Extract a GitHub webhook JSON payload from a Flask request, dict, or JSON string."""
    if isinstance(incoming, dict):
        return incoming

    if isinstance(incoming, str):
        try:
            data = json.loads(incoming)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    form = getattr(incoming, "form", None)
    if form and "payload" in form:
        try:
            data = json.loads(form["payload"])
        except (TypeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    get_json = getattr(incoming, "get_json", None)
    if callable(get_json):
        data = get_json(force=True, silent=True)
        return data if isinstance(data, dict) else None

    return None


def format_commits_message(payload: dict[str, Any]) -> str | None:
    """Format a GitHub push webhook payload into a chat notification message."""
    repository = payload.get("repository")
    commits = payload.get("commits")
    if not isinstance(repository, dict) or not isinstance(commits, list) or not commits:
        return None

    repo_name = repository.get("name", "unknown")
    commit_lines = [
        f"{(commit.get('author') or {}).get('name', 'unknown')}: "
        f"{commit.get('message', '')} [ {commit.get('url', '')} ]"
        for commit in commits
        if isinstance(commit, dict)
    ]
    if not commit_lines:
        return None

    return f"Github commits on {repo_name}:\n" + "\n".join(commit_lines)


class Github(BotPlugin):
    """Bridge GitHub webhook notifications to Errbot chatrooms."""

    def _get_target_room(self):
        presence = getattr(self.bot_config, "CHATROOM_PRESENCE", None) or ()
        if not presence:
            return None
        room = presence[0]
        if isinstance(room, (tuple, list)):
            room = room[0]
        return self.query_room(room)

    @webhook("/github/", raw=True)
    def gh_notifs(self, request: Any) -> str | tuple[str, int]:
        """Receive GitHub push webhooks and announce commits to the first configured chatroom."""
        payload = parse_webhook_payload(request)
        if payload is None:
            self.log.warning("Received invalid GitHub webhook payload.")
            return ("Invalid GitHub webhook payload", 400)

        msg = format_commits_message(payload)
        if msg is None:
            self.log.debug("Ignoring GitHub webhook event without commits.")
            return "OK"

        room = self._get_target_room()
        if room is None:
            self.log.warning("CHATROOM_PRESENCE is empty; cannot send GitHub notification.")
            return "No chatroom configured"

        self.send(room, msg)
        return "OK"
