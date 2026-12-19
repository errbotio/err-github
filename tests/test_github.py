import importlib.metadata
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import errbot.core_plugins
import pytest
from errbot.utils import entry_point_plugins, find_roots

from err_github.err_github import format_commits_message, parse_webhook_payload

pytest_plugins = ["errbot.backends.test"]

SAMPLE_PAYLOAD = {
    "ref": "refs/heads/master",
    "repository": {
        "name": "test",
        "url": "https://github.com/gbin/test",
    },
    "commits": [
        {
            "id": "833392a492453e6837173d7740c16f51e958e63f",
            "author": {"name": "Guillaume BINET", "username": "gbin"},
            "message": "this time ?",
            "url": "https://github.com/gbin/test/commit/833392a492453e6837173d7740c16f51e958e63f",
        }
    ],
}

MULTI_COMMIT_PAYLOAD = {
    "ref": "refs/heads/main",
    "repository": {"name": "err-github"},
    "commits": [
        {
            "author": {"name": "Alice"},
            "message": "Add feature",
            "url": "https://github.com/errbotio/err-github/commit/1111111",
        },
        {
            "author": {"name": "Bob"},
            "message": "Fix bug",
            "url": "https://github.com/errbotio/err-github/commit/2222222",
        },
    ],
}


class TestPackaging:
    def test_entry_point_registered(self):
        eps = importlib.metadata.entry_points(group="errbot.plugins")
        names = [ep.name for ep in eps]
        assert "github" in names

        ep = next(ep for ep in eps if ep.name == "github")
        plugin_cls = ep.load()
        assert plugin_cls.__name__ == "Github"

    def test_entry_point_discovers_plug_file(self):
        paths = entry_point_plugins("errbot.plugins")
        plug_files = [Path(p) / "github.plug" for p in paths if (Path(p) / "github.plug").exists()]
        assert plug_files, "Expected github.plug to be discoverable via errbot.plugins entry point"

    def test_repo_root_discovers_plug_file(self):
        repo_root = Path(__file__).resolve().parent.parent
        roots = find_roots(str(repo_root))
        expected = str(repo_root / "src" / "err_github")
        assert expected in roots


class TestHelpers:
    def test_parse_webhook_payload_dict(self):
        assert parse_webhook_payload(SAMPLE_PAYLOAD) == SAMPLE_PAYLOAD

    def test_parse_webhook_payload_json_string(self):
        assert parse_webhook_payload(json.dumps(SAMPLE_PAYLOAD)) == SAMPLE_PAYLOAD

    @pytest.mark.parametrize("raw", ["not json", "[]", '"just a string"', 123, None])
    def test_parse_webhook_payload_invalid(self, raw):
        assert parse_webhook_payload(raw) is None

    def test_parse_webhook_payload_form_request(self):
        req = SimpleNamespace(form={"payload": json.dumps(SAMPLE_PAYLOAD)})
        assert parse_webhook_payload(req) == SAMPLE_PAYLOAD

    def test_parse_webhook_payload_form_request_invalid_json(self):
        req = SimpleNamespace(form={"payload": "{bad json"})
        assert parse_webhook_payload(req) is None

    def test_parse_webhook_payload_json_request(self):
        req = SimpleNamespace(form={}, get_json=lambda force=True, silent=True: SAMPLE_PAYLOAD)
        assert parse_webhook_payload(req) == SAMPLE_PAYLOAD

    def test_format_commits_message_single(self):
        msg = format_commits_message(SAMPLE_PAYLOAD)
        assert msg == (
            "Github commits on test:\n"
            "Guillaume BINET: this time ? "
            "[ https://github.com/gbin/test/commit/833392a492453e6837173d7740c16f51e958e63f ]"
        )

    def test_format_commits_message_multiple(self):
        msg = format_commits_message(MULTI_COMMIT_PAYLOAD)
        assert msg is not None
        assert msg.startswith("Github commits on err-github:\n")
        assert "Alice: Add feature [ https://github.com/errbotio/err-github/commit/1111111 ]" in msg
        assert "Bob: Fix bug [ https://github.com/errbotio/err-github/commit/2222222 ]" in msg

    @pytest.mark.parametrize(
        "payload",
        [
            {"zen": "Speak like a human.", "hook_id": 1, "repository": {"name": "test"}},
            {"repository": {"name": "test"}, "commits": []},
            {"commits": SAMPLE_PAYLOAD["commits"]},
            {"repository": {"name": "test"}, "commits": ["not-a-dict"]},
        ],
    )
    def test_format_commits_message_ignores_non_commit_payloads(self, payload):
        assert format_commits_message(payload) is None


class TestGithubPlugin:
    def test_plugin_loads_and_shows_in_status(self, testbot):
        testbot.push_message("!status plugins")
        assert "Github" in testbot.pop_message()

    def test_webhook_route_registered(self, testbot):
        rules = {rule.rule for rule in errbot.core_plugins.flask_app.url_map.iter_rules()}
        assert "/github" in rules

    def test_webhook_json_payload(self, testbot):
        client = errbot.core_plugins.flask_app.test_client()
        response = client.post("/github", json=SAMPLE_PAYLOAD)

        assert response.status_code == 200
        assert response.get_data(as_text=True) == "OK"

        msg = testbot.pop_message()
        assert "Github commits on test:" in msg
        assert "Guillaume BINET: this time ?" in msg
        assert "https://github.com/gbin/test/commit/833392a492453e6837173d7740c16f51e958e63f" in msg

    def test_webhook_form_encoded_payload(self, testbot):
        client = errbot.core_plugins.flask_app.test_client()
        response = client.post("/github/", data={"payload": json.dumps(MULTI_COMMIT_PAYLOAD)})

        assert response.status_code == 200
        assert response.get_data(as_text=True) == "OK"

        msg = testbot.pop_message()
        assert "Github commits on err-github:" in msg
        assert "Alice: Add feature" in msg
        assert "Bob: Fix bug" in msg

    def test_webhook_direct_dict_call(self, testbot):
        plugin = testbot.bot.plugin_manager.plugins["Github"]
        result = plugin.gh_notifs(SAMPLE_PAYLOAD)

        assert result == "OK"
        msg = testbot.pop_message()
        assert "Github commits on test:" in msg

    def test_webhook_ping_event_ignored(self, testbot):
        plugin = testbot.bot.plugin_manager.plugins["Github"]
        client = errbot.core_plugins.flask_app.test_client()
        ping_payload = {"zen": "Practicality beats purity.", "hook_id": 42, "repository": {"name": "test"}}

        with patch.object(plugin, "send") as mock_send:
            response = client.post("/github", json=ping_payload)

        assert response.status_code == 200
        assert response.get_data(as_text=True) == "OK"
        mock_send.assert_not_called()

    def test_webhook_invalid_payload_returns_400(self, testbot):
        client = errbot.core_plugins.flask_app.test_client()

        resp_json = client.post("/github", data="not valid json", content_type="application/json")
        assert resp_json.status_code == 400
        assert "Invalid GitHub webhook payload" in resp_json.get_data(as_text=True)

        resp_form = client.post("/github", data={"payload": "not valid json"})
        assert resp_form.status_code == 400
        assert "Invalid GitHub webhook payload" in resp_form.get_data(as_text=True)

    def test_webhook_handles_room_password_tuple(self, testbot):
        plugin = testbot.bot.plugin_manager.plugins["Github"]
        testbot.bot.bot_config.CHATROOM_PRESENCE = (("secretroom", "hunter2"),)

        with patch.object(plugin, "send") as mock_send:
            result = plugin.gh_notifs(SAMPLE_PAYLOAD)

        assert result == "OK"
        mock_send.assert_called_once()
        target_room, sent_msg = mock_send.call_args[0]
        assert str(target_room) == "secretroom"
        assert "Github commits on test:" in sent_msg

    def test_webhook_handles_empty_chatroom_presence(self, testbot):
        plugin = testbot.bot.plugin_manager.plugins["Github"]
        testbot.bot.bot_config.CHATROOM_PRESENCE = ()

        with patch.object(plugin, "send") as mock_send:
            result = plugin.gh_notifs(SAMPLE_PAYLOAD)

        assert result == "No chatroom configured"
        mock_send.assert_not_called()
