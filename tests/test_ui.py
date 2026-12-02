import contextlib
import errno
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit


SKILL = Path(__file__).resolve().parents[1] / "skills" / "privacy-guard"
sys.path.insert(0, str(SKILL))
import ui


class SyncTests(unittest.TestCase):
    def setUp(self):
        scope = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(scope)
        self.enterContext(patch.multiple(
            ui, BACKUP_ROOT=self.root / "backups", PROFILES_PATH=self.root / "state" / "profiles.json",
            LEGACY_PROFILES_PATH=self.root / "legacy.json",
        ))
        self.payload = {
            "profiles": [{"id": "p", "name": "Work", "keywords": ["Review"], "permissions": {
                "bash": "deny", "write_edit": "deny", "web_fetch": "deny",
            }}],
            "bindings": {tool: {"enabled": True, "profile_id": "p"} for tool in (
                "antigravity", "opencode", "codex",
            )},
            "custom_dirs": {tool: str(self.root / tool) for tool in ("antigravity", "opencode", "codex")},
        }
        self.paths = ui._resolve_tool_paths(self.payload["custom_dirs"])

    def write(self, key, value):
        target = self.paths[key]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)

    def preview(self):
        return ui.save_state(self.payload, preview=True)

    def test_keyword_preview_matches_generated_rules(self):
        profile = ui._normalize_profiles_payload(self.payload)["profiles"][0]
        for word in ("DemoKey", "ß[Lab]!", "測試"):
            with self.subTest(keyword=word):
                profile["keywords"] = [word]
                preview = ui._keyword_preview(word)
                ignore, gemini = ui._antigravity_contents(profile, "", "")
                patterns = [line for line in ignore.splitlines() if line not in (ui.IGNORE_START, ui.IGNORE_END)]
                self.assertEqual(preview["ignore"], patterns)
                self.assertIn(preview["instruction"], gemini.splitlines())
                codex, _ = ui._codex_contents(profile, "", "")
                self.assertIn(preview["instruction"], codex.splitlines())
                native, _ = ui._opencode_contents(profile, None, {})
                read_rules = [r["resource"] for r in json.loads(native)["permissions"] if r["action"] == "read"]
                self.assertEqual(preview["native"], read_rules)
                legacy, _ = ui._opencode_contents(profile, b'{"permission":{}}', {})
                self.assertEqual(preview["legacy"], list(json.loads(legacy)["permission"]["read"]))

    def save(self, plan):
        return ui.save_state({**self.payload, "revision": plan["revision"]})

    def test_preview_and_save_preserve_unmanaged_rules_and_comments(self):
        ignore = b"# My comment\r\n*.cache\r\n!shared.cache\r\n"
        gemini = b"Existing heading\r\n\r\nExisting instruction\r\n"
        base_permissions = [{"action": "shell", "resource": "git push *", "effect": "deny"}]
        toml = b'# my comment\nsandbox_mode = "workspace-write"\n[sandbox_workspace_write] # keep\nnetwork_access = true # keep\n'
        self.write("geminiignore", ignore)
        self.write("gemini_md", gemini)
        self.write("opencode_json", ui._json_bytes({"permissions": base_permissions, "model": "local/model"}))
        self.write("codex_agents", b"Existing agent instructions\n")
        self.write("codex_config", toml)
        plan = self.preview()
        self.assertEqual(len(plan["changed_files"]), 6)
        self.assertEqual(self.paths["geminiignore"].read_bytes(), ignore)
        self.assertFalse(ui.BACKUP_ROOT.exists())

        result = self.save(plan)
        self.assertTrue(self.paths["geminiignore"].read_bytes().startswith(ignore))
        self.assertTrue(self.paths["gemini_md"].read_bytes().startswith(gemini))
        data = json.loads(self.paths["opencode_json"].read_bytes())
        self.assertIn(base_permissions[0], data["permissions"])
        self.assertEqual(data["model"], "local/model")
        self.assertTrue(self.paths["codex_agents"].read_bytes().startswith(b"Existing agent instructions\n"))
        codex = self.paths["codex_config"].read_bytes()
        self.assertIn(b"network_access = false # keep", codex)
        self.assertEqual(tomllib.loads(codex.decode())["sandbox_mode"], "read-only")
        backup = Path(result["backup_dir"])
        items = json.loads((backup / "manifest.json").read_bytes())
        codex_backup = next(item for item in items if item["target"].endswith("config.toml"))
        self.assertEqual((backup / codex_backup["original"]).read_bytes(), toml)

        self.assertEqual(self.preview()["changed_files"], [])

    def test_invalid_later_tool_stops_the_whole_save(self):
        original = b"# keep this rule\n*.cache\n"
        self.write("geminiignore", original)
        self.write("codex_config", b"invalid = [")
        with self.assertRaises(tomllib.TOMLDecodeError):
            self.preview()
        self.assertEqual(self.paths["geminiignore"].read_bytes(), original)
        self.assertFalse(ui.PROFILES_PATH.exists())
        self.assertFalse(ui.BACKUP_ROOT.exists())

    def test_external_edit_invalidates_preview(self):
        plan = self.preview()
        updated = b"# added after preview\n"
        self.write("geminiignore", updated)
        with self.assertRaisesRegex(ValueError, "preview"):
            self.save(plan)
        self.assertEqual(self.paths["geminiignore"].read_bytes(), updated)
        self.assertFalse(ui.PROFILES_PATH.exists())

    def test_failed_replace_restores_originals_and_removes_new_files(self):
        self.write("geminiignore", b"keep\n")
        plan = self.preview()
        real_write = ui._atomic_write

        def fail_on_opencode(path, data):
            if path == self.paths["opencode_json"]:
                raise OSError("test write error")
            real_write(path, data)

        with patch.object(ui, "_atomic_write", side_effect=fail_on_opencode):
            with self.assertRaisesRegex(RuntimeError, "reverted"):
                self.save(plan)
        self.assertEqual(self.paths["geminiignore"].read_bytes(), b"keep\n")
        self.assertFalse(self.paths["gemini_md"].exists())
        self.assertFalse(ui.PROFILES_PATH.exists())

    def test_jsonc_is_left_untouched_and_blocks_sync(self):
        jsonc = self.paths["opencode_json"].with_suffix(".jsonc")
        jsonc.parent.mkdir()
        jsonc.write_bytes(b"{ // comment\n}\n")
        with self.assertRaisesRegex(ValueError, "JSONC|jsonc"):
            self.preview()
        self.assertFalse(self.paths["opencode_json"].exists())
        self.assertFalse(ui.PROFILES_PATH.exists())

    def test_legacy_codex_approval_is_removed_only_from_known_block(self):
        self.write("codex_config", b'# --- Privacy Guard Managed Start ---\n'
                   b'approval_policy = "untrusted"\nsandbox_mode = "workspace-write"\n'
                   b'# --- Privacy Guard Managed End ---\n[custom]\nkeep = true\n')
        self.save(self.preview())
        codex = tomllib.loads(self.paths["codex_config"].read_text(encoding="utf-8"))
        self.assertNotIn("approval_policy", codex)
        self.assertEqual(codex["sandbox_mode"], "read-only")
        self.assertEqual(codex["custom"], {"keep": True})

    def test_legacy_opencode_rules_are_retained_and_guard_rules_can_be_removed(self):
        base = {"bash": {"*": "ask", "git push *": "deny"}, "websearch": "deny"}
        self.write("opencode_json", ui._json_bytes({"permission": base}))
        self.save(self.preview())
        current = json.loads(self.paths["opencode_json"].read_bytes())["permission"]
        self.assertEqual(current["bash"], {"git push *": "deny", "*": "deny"})
        self.assertEqual(current["websearch"], "deny")
        profile = self.payload["profiles"][0]
        profile["keywords"] = []
        profile["permissions"] = {"bash": "allow", "write_edit": "allow", "web_fetch": "allow"}
        self.save(self.preview())
        self.assertEqual(json.loads(self.paths["opencode_json"].read_bytes())["permission"], base)


class ServerTests(unittest.TestCase):
    def test_demo_stop_rejected_before_any_session_lookup(self):
        # Even checking whether the file exists would cross the demo boundary.
        with patch.object(sys, "argv", ["ui.py", "--demo", "--stop"]), \
                patch.object(ui, "DEMO_MODE", True), \
                patch.object(ui, "RUNTIME_PATH", autospec=Path) as runtime, \
                patch.object(ui, "_existing_session") as lookup, \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(ui.main(), 2)
            self.assertIn("--demo and --stop", errors.getvalue())
            lookup.assert_not_called()
            self.assertEqual(runtime.mock_calls, [])

    def spawn(self, *args, env=None):
        process = subprocess.Popen(
            [sys.executable, "-u", str(SKILL / "ui.py"), *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
        )
        self.addCleanup(self.finish, process)
        return process

    @staticmethod
    def finish(process):
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=5)

    @staticmethod
    def request(address, method, path, headers=None, body=None):
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", address.port, timeout=5)) as conn:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            return response.status, response.read()

    def test_demo_authentication_and_save(self):
        process = self.spawn("--demo")
        address = urlsplit(process.stdout.readline().split()[-1])
        headers = {ui.API_HEADER: address.fragment}
        self.assertEqual(self.request(address, "GET", "/api/state")[0], 403)
        self.assertEqual(self.request(address, "POST", "/api/shutdown")[0], 403)
        self.assertEqual(self.request(address, "GET", "/api/state", {**headers, "Host": "other.invalid"})[0], 403)
        self.assertEqual(self.request(address, "POST", "/api/shutdown", {**headers, "Origin": "https://other.invalid"})[0], 403)
        status, response = self.request(address, "GET", "/api/state", headers)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(response)["demo"])
        status, _ = self.request(address, "POST", "/api/keyword-preview", {"Content-Type": "application/json"}, b'{"keyword":"Example"}')
        self.assertEqual(status, 403)
        status, response = self.request(address, "POST", "/api/keyword-preview", {**headers, "Content-Type": "application/json"}, b'{"keyword":"Example"}')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(response), ui._keyword_preview("Example"))
        self.assertEqual(self.request(address, "POST", "/api/save", headers, b"{}")[0], 415)
        headers["Content-Type"] = "application/json"
        status, response = self.request(address, "POST", "/api/save", headers, b'{"revision":"demo"}')
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(response)["demo"])
        self.assertEqual(self.request(address, "POST", "/api/shutdown", headers)[0], 200)
        self.assertEqual(process.wait(timeout=5), 0)

    def test_port_collision_never_reuses_unrelated_listener(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            process = self.spawn("--demo", "--port", str(port))
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 1)
            self.assertNotIn(f"127.0.0.1:{port}/#", stdout)
            self.assertIn("Cannot listen", stderr)
            self.assertEqual(listener.getsockname()[1], port)

    def test_verify_reuse_and_stop_without_targeting_real_installation(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        root = self.enterContext(tempfile.TemporaryDirectory())
        env = {**os.environ, "LOCALAPPDATA": root}
        code = f"import ui; ui.DEFAULT_PORT = {port}; sys_exit = ui.main(); raise SystemExit(sys_exit)"
        command = [sys.executable, "-u", "-c", code]
        process = subprocess.Popen(command, cwd=SKILL, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.finish, process)
        first_url = process.stdout.readline().strip()
        self.assertIn(f"127.0.0.1:{port}/#", first_url)
        # v2 recorded only the token; discovery and stop must default to its original port.
        record = Path(root) / "AgentPrivacyGuard" / "session.json"
        token = json.loads(record.read_bytes())["token"]
        record.write_text(json.dumps({"token": token}), encoding="utf-8")
        repeat = subprocess.run(command, cwd=SKILL, env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertTrue(repeat.stdout.strip() == first_url, "Second launcher did not reuse the verified instance")
        stop = subprocess.run([*command, "--stop"], cwd=SKILL, env=env, capture_output=True, text=True, timeout=7)
        self.assertEqual(stop.returncode, 0, stop.stderr)
        self.assertEqual(process.wait(timeout=5), 0)

    def test_fallback_concurrent_reopen_and_uninstall_leave_other_service_running(self):
        requests = []

        class OtherApp(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, self.headers.get(ui.API_HEADER)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"other app")

            def do_POST(self):
                requests.append((self.path, self.headers.get(ui.API_HEADER)))
                self.send_error(403)

            def log_message(self, *args):
                pass

        while True:
            other = ThreadingHTTPServer(("127.0.0.1", 0), OtherApp)
            if other.server_port + ui.PORT_COUNT <= 65536:
                break
            other.server_close()
        self.enterContext(other)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        self.addCleanup(other.shutdown)
        port = other.server_port
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        env = {**os.environ, "LOCALAPPDATA": str(root), "USERPROFILE": str(root / "home")}
        package = root / "package"
        skill = package / "skills" / "privacy-guard"
        skill.mkdir(parents=True)
        # Keep this test away from the user's real ports, skill folders and scheduled task.
        source = (SKILL / "ui.py").read_text(encoding="utf-8")
        self.assertIn("DEFAULT_PORT = 18888", source)
        (skill / "ui.py").write_text(source.replace("DEFAULT_PORT = 18888", f"DEFAULT_PORT = {port}"), encoding="utf-8")
        runtime = root / "AgentPrivacyGuard" / "session.json"
        runtime.parent.mkdir()
        # Simulate a stale v2 record pointing at an unrelated service.
        runtime.write_text(json.dumps({"token": "A" * 43}), encoding="utf-8")
        cmd = [sys.executable, "-u", str(skill / "ui.py")]
        launches = []
        for _ in range(2):
            process = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(self.finish, process)
            launches.append(process)
        urls = [process.stdout.readline().strip().split()[-1] for process in launches]
        self.assertTrue(urls[0] == urls[1], "Concurrent launches must share one verified session")
        chosen = urlsplit(urls[0]).port
        self.assertLess(port, chosen)
        self.assertLess(chosen, port + ui.PORT_COUNT)
        self.assertEqual(json.loads(runtime.read_bytes())["port"], chosen)

        reopen = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=8)
        self.assertEqual(reopen.returncode, 0, reopen.stderr)
        self.assertTrue(reopen.stdout.strip().endswith(urls[0]), "Reopen must reuse the fallback instance")
        if os.name == "nt":
            shutil.copy2(SKILL.parents[1] / "uninstall.bat", package)
            shutil.copy2(SKILL / "open_chrome.ps1", skill / "real-launcher.ps1")
            (skill / "open_chrome.ps1").write_text(
                "param([switch]$Stop, [switch]$Unregister)\n"
                "if ($Unregister) { exit 0 }\n"
                "if (-not $Stop) { exit 1 }\n"
                "& (Join-Path $PSScriptRoot 'real-launcher.ps1') -Stop\nexit $LASTEXITCODE\n",
                encoding="ascii",
            )
            stop_cmd = ["cmd.exe", "/d", "/c", "uninstall.bat", "--yes"]
        else:
            stop_cmd = [*cmd, "--stop"]
        stop = subprocess.run(stop_cmd, cwd=package, env=env, capture_output=True, timeout=20)
        self.assertEqual(stop.returncode, 0, stop.stderr)
        for process in launches:
            self.assertEqual(process.wait(timeout=5), 0)
        self.assertFalse(runtime.exists())
        self.assertTrue(requests and all(path.startswith("/health/") and token is None for path, token in requests))
        self.assertEqual(self.request(urlsplit(f"http://127.0.0.1:{port}"), "GET", "/")[1], b"other app")

    def test_exhausted_port_range_leaves_no_session(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        record = root / "session.json"
        with patch.multiple(ui, STATE_DIR=root, RUNTIME_PATH=record, SERVER_LOG_PATH=root / "server.log"), \
                patch.object(ui, "LoopbackServer", side_effect=OSError(errno.EADDRINUSE, "busy")) as bind, \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(ui.run_server(), 1)
        self.assertEqual([call.args[0][1] for call in bind.call_args_list], list(range(18888, 18900)))
        self.assertIn("18888-18899", errors.getvalue())
        self.assertFalse(record.exists())


if __name__ == "__main__":
    unittest.main()
