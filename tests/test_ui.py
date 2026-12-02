import contextlib
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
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
        repeat = subprocess.run(command, cwd=SKILL, env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertTrue(repeat.stdout.strip() == first_url, "Second launcher did not reuse the verified instance")
        stop = subprocess.run([*command, "--stop"], cwd=SKILL, env=env, capture_output=True, text=True, timeout=7)
        self.assertEqual(stop.returncode, 0, stop.stderr)
        self.assertEqual(process.wait(timeout=5), 0)


if __name__ == "__main__":
    unittest.main()
