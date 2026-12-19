err-github
==========

*This is a plugin for [errbot](https://errbot.io/)
to bridge GitHub webhook push notifications to chatrooms.*


Installation
------------

### Using Errbot's `!repos install`

Execute `!repos install errbotio/err-github`.

### Using `pip` (entry point package)

```bash
pip install git+https://github.com/errbotio/err-github.git
```

Errbot will automatically discover the plugin via the `errbot.plugins` entry point.


Usage
-----

Execute `!help Github` to verify the plugin is loaded.

1. Configure and enable Errbot's built-in `Webserver` plugin:

   ```text
   !plugin config Webserver {'HOST': '0.0.0.0', 'PORT': 3141}
   !webstatus
   ```

2. Ensure at least one chatroom is configured in `CHATROOM_PRESENCE` in your `config.py`.

3. Add a webhook in your GitHub repository settings pointing to `http://<errbot-host>:3141/github/`
   using either `application/json` or `application/x-www-form-urlencoded` payloads.

### Examples

Test the webhook locally from chat using Errbot's `!webhook test` command:

```text
!webhook test /github {"repository": {"name": "demo"}, "commits": [{"author": {"name": "Alice"}, "message": "Initial commit", "url": "https://github.com/org/demo/commit/abc1234"}]}
```


Testing & Development
---------------------

Requires Python 3.12 or newer.

1. Create a virtual environment and install the plugin with development dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install ".[dev]"
   ```

2. Run the test suite:

   ```bash
   pytest -v
   ```

3. Run linting, import sorting, and formatting checks (or install the git pre-commit hook):

   ```bash
   ruff check .
   ruff format --check .
   ```

   To run checks automatically before every commit:

   ```bash
   pre-commit install
   pre-commit run --all-files
   ```
