#!/usr/bin/env python3
"""
Privacy Guard - 本機視覺化互動設定面板
零額外套件依賴（僅使用 Python 內建標準函式庫）：
http.server, tkinter.filedialog, json, pathlib, shutil, socket, subprocess, threading, tomllib
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import tomllib
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 設定檔路徑
# ---------------------------------------------------------------------------
HOME = Path.home()
BACKUP_ROOT = HOME / ".gemini" / "privacy-guard-backups"

SKILL_DIR = Path(__file__).resolve().parent
SERVER_LOG_PATH = SKILL_DIR / "server.log"
LAST_URL_PATH = SKILL_DIR / "last_url.txt"
PROFILES_PATH = SKILL_DIR / "profiles.json"

DEFAULT_PORT = 18888
DEMO_MODE = "--demo" in sys.argv
_BROWSE_LOCK = threading.Lock()


def _get_default_tool_dirs() -> dict[str, Path]:
    """優先讀取環境變數（GEMINI_HOME / OPENCODE_CONFIG_DIR / XDG_CONFIG_HOME / CODEX_HOME），未設定則退回 Path.home()。"""
    gemini_env = (os.environ.get("GEMINI_HOME") or os.environ.get("ANTIGRAVITY_HOME") or "").strip()
    antigravity_dir = Path(gemini_env).expanduser() if gemini_env else (HOME / ".gemini")

    opencode_env = (os.environ.get("OPENCODE_CONFIG_DIR") or "").strip()
    xdg_env = (os.environ.get("XDG_CONFIG_HOME") or "").strip()
    if opencode_env:
        opencode_dir = Path(opencode_env).expanduser()
    elif xdg_env:
        opencode_dir = Path(xdg_env).expanduser() / "opencode"
    else:
        opencode_dir = HOME / ".config" / "opencode"

    codex_env = (os.environ.get("CODEX_HOME") or "").strip()
    codex_dir = Path(codex_env).expanduser() if codex_env else (HOME / ".codex")

    return {
        "antigravity": antigravity_dir,
        "opencode": opencode_dir,
        "codex": codex_dir,
    }


def _normalize_custom_dirs(raw_custom: Any) -> dict[str, str]:
    out = {"antigravity": "", "opencode": "", "codex": ""}
    if not isinstance(raw_custom, dict):
        return out
    for tool in ("antigravity", "opencode", "codex"):
        val = str(raw_custom.get(tool) or "").strip()
        out[tool] = val
    return out


def _resolve_tool_paths(custom_dirs: dict[str, str] | None = None) -> dict[str, Path]:
    """依自訂目錄 -> 環境變數 -> Path.home() 順序解析三工具的實際檔案路徑。"""
    defaults = _get_default_tool_dirs()
    cdirs = _normalize_custom_dirs(custom_dirs)

    agy_dir = Path(cdirs["antigravity"]).expanduser() if cdirs["antigravity"] else defaults["antigravity"]
    oc_dir = Path(cdirs["opencode"]).expanduser() if cdirs["opencode"] else defaults["opencode"]
    cx_dir = Path(cdirs["codex"]).expanduser() if cdirs["codex"] else defaults["codex"]

    return {
        "antigravity_dir": agy_dir,
        "geminiignore": agy_dir / ".geminiignore",
        "gemini_md": agy_dir / "GEMINI.md",
        "opencode_dir": oc_dir,
        "opencode_json": oc_dir / "opencode.json",
        "codex_dir": cx_dir,
        "codex_agents": cx_dir / "AGENTS.md",
        "codex_config": cx_dir / "config.toml",
    }

# ---------------------------------------------------------------------------
# 關鍵字與路徑處理工具
# ---------------------------------------------------------------------------

def generate_case_variants(keyword: str) -> list[str]:
    """產生關鍵字的大小寫變體（原樣、全小寫、全大寫、首字大寫），並去重。"""
    kw = keyword.strip()
    if not kw:
        return []
    candidates = [kw, kw.lower(), kw.upper(), kw.capitalize()]
    seen: set[str] = set()
    variants: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            variants.append(c)
    return variants


def normalize_folder_path(raw_path: str) -> str:
    """標準化資料夾路徑為正斜線格式並移除尾端斜線。"""
    p = raw_path.strip().replace("\\", "/")
    while len(p) > 3 and p.endswith("/"):
        p = p[:-1]
    return p


def _extract_keyword_from_glob(pattern: str) -> str | None:
    """從 **/*Secret*/** 或 *Secret* 格式中擷取關鍵字。"""
    m = re.fullmatch(r"\*\*/\*([^*?/\\]+)\*/\*\*", pattern.strip())
    if m:
        return m.group(1)
    m2 = re.fullmatch(r"\*([^*?/\\]+)\*", pattern.strip())
    if m2:
        return m2.group(1)
    return None


def _is_folder_glob(pattern: str) -> str | None:
    """判斷是否為資料夾路徑規則（非關鍵字萬用字元），並回傳乾淨的資料夾路徑。"""
    p = pattern.strip()
    if not p or p == "*":
        return None
    if _extract_keyword_from_glob(p) is not None:
        return None
    if p.endswith("/**"):
        p = p[:-3]
    elif p.endswith("/*"):
        p = p[:-2]
    p = normalize_folder_path(p)
    if p and not p.startswith("*"):
        return p
    return None


# ---------------------------------------------------------------------------
# 讀取現有設定與多設定檔管理 (profiles.json)
# ---------------------------------------------------------------------------

MANAGED_KEYWORD_RE = re.compile(
    r'^\[安全禁令\]\s*嚴禁讀取、列出、搜尋或透過任何終端機指令（PowerShell / CMD）存取路徑或名稱包含\s*"([^"]+)"（不分大小寫）的任何資料夾與內部檔案。$'
)
MANAGED_FOLDER_RE = re.compile(
    r'^\[安全禁令\]\s*嚴禁讀取、列出、搜尋或透過任何終端機指令（PowerShell / CMD）存取資料夾\s*"([^"]+)"\s*及其內部任何檔案。$'
)
MANAGED_FEATURE_LINES = {
    "[安全禁令] 嚴禁執行任何終端機指令（PowerShell / CMD / Bash）。",
    "[安全規範] 執行任何終端機指令（PowerShell / CMD / Bash）前，必須先向使用者說明並取得明確同意。",
    "[安全禁令] 嚴禁修改、建立或刪除任何檔案（Write / Edit / Delete）。",
    "[安全規範] 修改、建立或刪除任何檔案前，必須先向使用者說明並取得明確同意。",
    "[安全禁令] 嚴禁進行任何網路連線、網頁讀取或外部請求（Web / Fetch）。",
    "[安全規範] 進行網路連線或網頁讀取前，必須先向使用者說明並取得明確同意。",
}

CODEX_START_MARKER = "<!-- PRIVACY_GUARD_START -->"
CODEX_END_MARKER = "<!-- PRIVACY_GUARD_END -->"
CODEX_TOML_START = "# --- Privacy Guard Managed Start ---"
CODEX_TOML_END = "# --- Privacy Guard Managed End ---"


def _get_wildcard_perm(perm: dict[str, Any], key: str, default: str = "allow") -> str:
    val = perm.get(key)
    if isinstance(val, dict):
        mode = val.get("*", default)
        if mode in ("allow", "ask", "deny"):
            return mode
    elif isinstance(val, str) and val in ("allow", "ask", "deny"):
        return val
    return default


def _stricter_mode(a: str, b: str) -> str:
    rank = {"allow": 0, "ask": 1, "deny": 2}
    return a if rank.get(a, 0) >= rank.get(b, 0) else b


def _scan_existing_configs(paths: dict[str, Path] | None = None) -> dict[str, Any]:
    """掃描現有的 .geminiignore、GEMINI.md、opencode.json 與 AGENTS.md 作為初始設定檔。"""
    if paths is None:
        paths = _resolve_tool_paths()
    gemini_ignore_path = paths["geminiignore"]
    gemini_md_path = paths["gemini_md"]
    opencode_json_path = paths["opencode_json"]
    codex_agents_path = paths["codex_agents"]

    keywords_map: dict[str, str] = {}
    folders_set: dict[str, str] = {}

    def add_keyword(kw: str) -> None:
        kw = kw.strip()
        if not kw:
            return
        low = kw.lower()
        if low not in keywords_map or (keywords_map[low].islower() and not kw.islower()):
            keywords_map[low] = kw

    def add_folder(path_str: str) -> None:
        norm = normalize_folder_path(path_str)
        if not norm:
            return
        low = norm.lower()
        if low not in folders_set:
            folders_set[low] = norm

    # 1. .geminiignore
    if gemini_ignore_path.exists():
        for raw_line in gemini_ignore_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            kw = _extract_keyword_from_glob(line)
            if kw:
                add_keyword(kw)
            else:
                folder = _is_folder_glob(line)
                if folder:
                    add_folder(folder)

    # 2. GEMINI.md & AGENTS.md
    for md_path in (gemini_md_path, codex_agents_path):
        if md_path.exists():
            for raw_line in md_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                m_kw = MANAGED_KEYWORD_RE.match(line)
                if m_kw:
                    add_keyword(m_kw.group(1))
                    continue
                m_fd = MANAGED_FOLDER_RE.match(line)
                if m_fd:
                    add_folder(m_fd.group(1))
                    continue

    # 3. opencode.json
    opencode_data: dict[str, Any] = {}
    if opencode_json_path.exists():
        try:
            opencode_data = json.loads(opencode_json_path.read_text(encoding="utf-8"))
        except Exception:
            opencode_data = {}

    perm = opencode_data.get("permission", {}) if isinstance(opencode_data, dict) else {}
    for tool_key in ("read", "list", "glob", "edit", "write"):
        tool_rules = perm.get(tool_key, {})
        if isinstance(tool_rules, dict):
            for pat, action in tool_rules.items():
                if pat == "*" or action != "deny":
                    continue
                kw = _extract_keyword_from_glob(pat)
                if kw:
                    add_keyword(kw)
                else:
                    folder = _is_folder_glob(pat)
                    if folder:
                        add_folder(folder)

    bash_rules = perm.get("bash", {})
    if isinstance(bash_rules, dict):
        for pat, action in bash_rules.items():
            if pat == "*" or action != "deny":
                continue
            kw = _extract_keyword_from_glob(pat)
            if kw and "/" not in kw and "\\" not in kw and ":" not in kw:
                add_keyword(kw)

    bash_mode = _get_wildcard_perm(perm, "bash", default="ask")
    edit_mode = _get_wildcard_perm(perm, "edit", default="allow")
    write_mode = _get_wildcard_perm(perm, "write", default=edit_mode)
    write_edit_mode = _stricter_mode(edit_mode, write_mode)
    web_fetch_mode = _get_wildcard_perm(perm, "webfetch", default="allow")

    return {
        "folders": list(folders_set.values()),
        "keywords": list(keywords_map.values()),
        "permissions": {
            "bash": bash_mode,
            "write_edit": write_edit_mode,
            "web_fetch": web_fetch_mode,
        },
    }


def _normalize_profile(raw: dict[str, Any], fallback_id: str, fallback_name: str) -> dict[str, Any]:
    pid = str(raw.get("id") or fallback_id).strip() or fallback_id
    name = str(raw.get("name") or fallback_name).strip() or fallback_name

    folders: list[str] = []
    seen_f: set[str] = set()
    for f in raw.get("folders", []):
        norm = normalize_folder_path(str(f))
        if norm and norm.lower() not in seen_f:
            seen_f.add(norm.lower())
            folders.append(norm)

    keywords: list[str] = []
    seen_k: set[str] = set()
    for k in raw.get("keywords", []):
        if isinstance(k, dict):
            k = k.get("keyword", "")
        kw = str(k).strip()
        if kw and kw.lower() not in seen_k:
            seen_k.add(kw.lower())
            keywords.append(kw)

    perms_raw = raw.get("permissions", {}) if isinstance(raw.get("permissions"), dict) else {}
    bash_m = perms_raw.get("bash", "ask")
    write_m = perms_raw.get("write_edit", "allow")
    web_m = perms_raw.get("web_fetch", "allow")
    if bash_m not in ("allow", "ask", "deny"):
        bash_m = "ask"
    if write_m not in ("allow", "ask", "deny"):
        write_m = "allow"
    if web_m not in ("allow", "ask", "deny"):
        web_m = "allow"

    return {
        "id": pid,
        "name": name,
        "folders": folders,
        "keywords": keywords,
        "permissions": {
            "bash": bash_m,
            "write_edit": write_m,
            "web_fetch": web_m,
        },
    }


def _normalize_profiles_payload(data: dict[str, Any]) -> dict[str, Any]:
    raw_profiles = data.get("profiles") or []
    profiles: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, rp in enumerate(raw_profiles, start=1):
        if not isinstance(rp, dict):
            continue
        p = _normalize_profile(rp, f"profile-{idx}", f"Profile {idx}")
        if p["id"] in seen_ids:
            continue
        seen_ids.add(p["id"])
        profiles.append(p)

    if not profiles:
        profiles = [_normalize_profile({}, "profile-1", "Profile 1")]

    valid_ids = {p["id"] for p in profiles}
    active_id = str(data.get("active_profile_id") or profiles[0]["id"])
    if active_id not in valid_ids:
        active_id = profiles[0]["id"]

    raw_bindings = data.get("bindings") if isinstance(data.get("bindings"), dict) else {}
    bindings: dict[str, dict[str, Any]] = {}
    for tool in ("antigravity", "opencode", "codex"):
        tb = raw_bindings.get(tool) if isinstance(raw_bindings.get(tool), dict) else {}
        enabled = bool(tb.get("enabled", True))
        pid = str(tb.get("profile_id") or active_id)
        if pid not in valid_ids:
            pid = active_id
        bindings[tool] = {"enabled": enabled, "profile_id": pid}

    return {
        "active_profile_id": active_id,
        "profiles": profiles,
        "bindings": bindings,
        "custom_dirs": _normalize_custom_dirs(data.get("custom_dirs")),
    }


BEGINNER_DEFAULT_KEYWORDS = ["Password", "Secret", "API_KEY", ".env"]


def _demo_state() -> dict[str, Any]:
    """產生 --demo 展示模式專用的純假資料（不觸碰任何本機真實設定檔）。"""
    return {
        "demo": True,
        "active_profile_id": "profile-1",
        "profiles": [
            {
                "id": "profile-1",
                "name": "Default",
                "folders": [],
                "keywords": list(BEGINNER_DEFAULT_KEYWORDS),
                "permissions": {
                    "bash": "ask",
                    "write_edit": "allow",
                    "web_fetch": "allow",
                },
            }
        ],
        "bindings": {
            "antigravity": {"enabled": True, "profile_id": "profile-1"},
            "opencode": {"enabled": True, "profile_id": "profile-1"},
            "codex": {"enabled": True, "profile_id": "profile-1"},
        },
        "custom_dirs": {
            "antigravity": "",
            "opencode": "",
            "codex": "",
        },
        "default_dirs": {
            "antigravity": r"C:\Users\YourName\.gemini",
            "opencode": r"C:\Users\YourName\.config\opencode",
            "codex": r"C:\Users\YourName\.codex",
        },
        "files": {
            "geminiignore": r"C:\Users\YourName\.gemini\.geminiignore",
            "gemini_md": r"C:\Users\YourName\.gemini\GEMINI.md",
            "opencode_json": r"C:\Users\YourName\.config\opencode\opencode.json",
            "codex_agents": r"C:\Users\YourName\.codex\AGENTS.md",
            "codex_config": r"C:\Users\YourName\.codex\config.toml",
        },
    }


def load_current_state() -> dict[str, Any]:
    """讀取 profiles.json（若不存在則由現有設定或新手預設範本初始化），彙整為前端面板狀態。"""
    if DEMO_MODE:
        return _demo_state()

    default_dirs = _get_default_tool_dirs()
    default_dirs_str = {k: str(v) for k, v in default_dirs.items()}

    if PROFILES_PATH.exists():
        try:
            raw_data = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))
            if isinstance(raw_data, dict):
                state = _normalize_profiles_payload(raw_data)
                paths = _resolve_tool_paths(state["custom_dirs"])
                state["default_dirs"] = default_dirs_str
                state["files"] = {
                    "geminiignore": str(paths["geminiignore"]),
                    "gemini_md": str(paths["gemini_md"]),
                    "opencode_json": str(paths["opencode_json"]),
                    "codex_agents": str(paths["codex_agents"]),
                    "codex_config": str(paths["codex_config"]),
                }
                state["demo"] = False
                return state
        except Exception:
            write_log("讀取 profiles.json 失敗，改由現有設定重建：\n" + traceback.format_exc())

    paths = _resolve_tool_paths()
    has_existing_files = any(
        paths[k].exists() for k in ("geminiignore", "gemini_md", "opencode_json", "codex_agents")
    )
    if has_existing_files:
        scanned = _scan_existing_configs(paths)
        init_folders = scanned["folders"]
        init_keywords = scanned["keywords"]
        init_perms = scanned["permissions"]
    else:
        init_folders = []
        init_keywords = list(BEGINNER_DEFAULT_KEYWORDS)
        init_perms = {"bash": "ask", "write_edit": "allow", "web_fetch": "allow"}

    initial = _normalize_profiles_payload({
        "active_profile_id": "profile-1",
        "profiles": [
            {
                "id": "profile-1",
                "name": "Default",
                "folders": init_folders,
                "keywords": init_keywords,
                "permissions": init_perms,
            }
        ],
        "bindings": {
            "antigravity": {"enabled": True, "profile_id": "profile-1"},
            "opencode": {"enabled": True, "profile_id": "profile-1"},
            "codex": {"enabled": True, "profile_id": "profile-1"},
        },
        "custom_dirs": {"antigravity": "", "opencode": "", "codex": ""},
    })
    initial["default_dirs"] = default_dirs_str
    initial["files"] = {
        "geminiignore": str(paths["geminiignore"]),
        "gemini_md": str(paths["gemini_md"]),
        "opencode_json": str(paths["opencode_json"]),
        "codex_agents": str(paths["codex_agents"]),
        "codex_config": str(paths["codex_config"]),
    }
    initial["demo"] = False
    return initial


# ---------------------------------------------------------------------------
# 備份與寫入各工具設定 (Antigravity / OpenCode / Codex)
# ---------------------------------------------------------------------------

def backup_configs(paths: dict[str, Path] | None = None) -> str:
    """將現有設定檔備份到 ~/.gemini/privacy-guard-backups/<timestamp>/。"""
    if paths is None:
        paths = _resolve_tool_paths()
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = BACKUP_ROOT / ts
    dest_dir.mkdir(parents=True, exist_ok=True)
    for src, rel in [
        (PROFILES_PATH, "profiles.json"),
        (paths["geminiignore"], ".geminiignore"),
        (paths["gemini_md"], "GEMINI.md"),
        (paths["opencode_json"], "opencode.json"),
        (paths["codex_agents"], "codex_AGENTS.md"),
        (paths["codex_config"], "codex_config.toml"),
    ]:
        if src.exists():
            shutil.copy2(src, dest_dir / rel)
    return str(dest_dir)


def _build_managed_rules_lines(profile: dict[str, Any]) -> list[str]:
    folders: list[str] = profile["folders"]
    keywords: list[str] = profile["keywords"]
    perms: dict[str, str] = profile["permissions"]
    bash_mode = perms["bash"]
    write_edit_mode = perms["write_edit"]
    web_fetch_mode = perms["web_fetch"]

    lines: list[str] = []
    for kw in keywords:
        lines.append(
            f'[安全禁令] 嚴禁讀取、列出、搜尋或透過任何終端機指令（PowerShell / CMD）存取路徑或名稱包含 "{kw}"（不分大小寫）的任何資料夾與內部檔案。'
        )
    for folder in folders:
        lines.append(
            f'[安全禁令] 嚴禁讀取、列出、搜尋或透過任何終端機指令（PowerShell / CMD）存取資料夾 "{folder}" 及其內部任何檔案。'
        )

    if bash_mode == "deny":
        lines.append("[安全禁令] 嚴禁執行任何終端機指令（PowerShell / CMD / Bash）。")
    elif bash_mode == "ask":
        lines.append("[安全規範] 執行任何終端機指令（PowerShell / CMD / Bash）前，必須先向使用者說明並取得明確同意。")

    if write_edit_mode == "deny":
        lines.append("[安全禁令] 嚴禁修改、建立或刪除任何檔案（Write / Edit / Delete）。")
    elif write_edit_mode == "ask":
        lines.append("[安全規範] 修改、建立或刪除任何檔案前，必須先向使用者說明並取得明確同意。")

    if web_fetch_mode == "deny":
        lines.append("[安全禁令] 嚴禁進行任何網路連線、網頁讀取或外部請求（Web / Fetch）。")
    elif web_fetch_mode == "ask":
        lines.append("[安全規範] 進行網路連線或網頁讀取前，必須先向使用者說明並取得明確同意。")

    return lines


def _sync_antigravity(profile: dict[str, Any], paths: dict[str, Path] | None = None) -> None:
    if paths is None:
        paths = _resolve_tool_paths()
    gemini_dir = paths["antigravity_dir"]
    gemini_ignore_path = paths["geminiignore"]
    gemini_md_path = paths["gemini_md"]

    gemini_dir.mkdir(parents=True, exist_ok=True)
    folders: list[str] = profile["folders"]
    keywords: list[str] = profile["keywords"]

    ignore_lines: list[str] = []
    for folder in folders:
        ignore_lines.append(f"{folder}/**")
    for kw in keywords:
        for var in generate_case_variants(kw):
            ignore_lines.append(f"**/*{var}*/**")
    gemini_ignore_path.write_text(
        "\n".join(ignore_lines) + ("\n" if ignore_lines else ""),
        encoding="utf-8",
    )

    preserved_lines: list[str] = []
    if gemini_md_path.exists():
        for raw_line in gemini_md_path.read_text(encoding="utf-8").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if MANAGED_KEYWORD_RE.match(stripped) or MANAGED_FOLDER_RE.match(stripped):
                continue
            if stripped in MANAGED_FEATURE_LINES:
                continue
            preserved_lines.append(raw_line)

    managed_lines = _build_managed_rules_lines(profile)
    final_md_lines = managed_lines + preserved_lines
    gemini_md_path.write_text(
        "\n".join(final_md_lines) + ("\n" if final_md_lines else ""),
        encoding="utf-8",
    )


def _sync_opencode(profile: dict[str, Any], paths: dict[str, Path] | None = None) -> None:
    if paths is None:
        paths = _resolve_tool_paths()
    opencode_json_path = paths["opencode_json"]

    folders: list[str] = profile["folders"]
    keywords: list[str] = profile["keywords"]
    perms: dict[str, str] = profile["permissions"]
    bash_mode = perms["bash"]
    write_edit_mode = perms["write_edit"]
    web_fetch_mode = perms["web_fetch"]

    opencode_json_path.parent.mkdir(parents=True, exist_ok=True)
    if opencode_json_path.exists():
        opencode_data = json.loads(opencode_json_path.read_text(encoding="utf-8"))
        if not isinstance(opencode_data, dict):
            opencode_data = {}
    else:
        opencode_data = {"$schema": "https://opencode.ai/config.json"}

    existing_perm = opencode_data.get("permission", {})
    if not isinstance(existing_perm, dict):
        existing_perm = {}

    def build_path_tool_rules(default_action: str) -> dict[str, str]:
        rules: dict[str, str] = {"*": default_action}
        for folder in folders:
            rules[f"{folder}/**"] = "deny"
        for kw in keywords:
            for var in generate_case_variants(kw):
                rules[f"**/*{var}*/**"] = "deny"
        return rules

    def build_bash_rules(default_action: str) -> dict[str, str]:
        rules: dict[str, str] = {"*": default_action}
        for folder in folders:
            win_folder = folder.replace("/", "\\")
            rules[f"*{folder}*"] = "deny"
            if win_folder != folder:
                rules[f"*{win_folder}*"] = "deny"
        for kw in keywords:
            for var in generate_case_variants(kw):
                rules[f"*{var}*"] = "deny"
        return rules

    new_perm = dict(existing_perm)
    new_perm["read"] = build_path_tool_rules(_get_wildcard_perm(existing_perm, "read", "allow"))
    new_perm["list"] = build_path_tool_rules(_get_wildcard_perm(existing_perm, "list", "allow"))
    new_perm["glob"] = build_path_tool_rules(_get_wildcard_perm(existing_perm, "glob", "allow"))
    new_perm["edit"] = build_path_tool_rules(write_edit_mode)
    new_perm["write"] = build_path_tool_rules(write_edit_mode)
    new_perm["bash"] = build_bash_rules(bash_mode)
    new_perm["webfetch"] = {"*": web_fetch_mode}

    opencode_data["permission"] = new_perm
    opencode_json_path.write_text(
        json.dumps(opencode_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _sync_codex(profile: dict[str, Any], paths: dict[str, Path] | None = None) -> None:
    """同步寫入 AGENTS.md 與 config.toml（保留使用者既有內容）。"""
    if paths is None:
        paths = _resolve_tool_paths()
    codex_dir = paths["codex_dir"]
    codex_agents_path = paths["codex_agents"]
    codex_config_path = paths["codex_config"]

    codex_dir.mkdir(parents=True, exist_ok=True)
    folders: list[str] = profile["folders"]
    keywords: list[str] = profile["keywords"]
    perms: dict[str, str] = profile["permissions"]
    bash_mode = perms["bash"]
    write_edit_mode = perms["write_edit"]
    web_fetch_mode = perms["web_fetch"]

    # 1. 更新 AGENTS.md（使用標記區塊保留使用者自訂內容）
    existing_agents = ""
    if codex_agents_path.exists():
        existing_agents = codex_agents_path.read_text(encoding="utf-8")

    cleaned_agents = re.sub(
        re.escape(CODEX_START_MARKER) + r".*?" + re.escape(CODEX_END_MARKER) + r"\s*",
        "",
        existing_agents,
        flags=re.DOTALL,
    ).strip()

    block_lines = [
        CODEX_START_MARKER,
        f"# Privacy Guard Rules (Profile: {profile['name']})",
        "",
        *_build_managed_rules_lines(profile),
    ]
    if folders or keywords:
        block_lines.append("")
        block_lines.append("## Blocked Patterns")
        for folder in folders:
            block_lines.append(f"- `{folder}/**`")
        for kw in keywords:
            vars_str = ", ".join(f"`*{v}*`" for v in generate_case_variants(kw))
            block_lines.append(f"- Keyword `{kw}` ({vars_str})")
    block_lines.append(CODEX_END_MARKER)

    new_agents = "\n".join(block_lines)
    if cleaned_agents:
        new_agents = new_agents + "\n\n" + cleaned_agents + "\n"
    else:
        new_agents = new_agents + "\n"
    codex_agents_path.write_text(new_agents, encoding="utf-8")

    # 2. 更新 config.toml（保留其他 TOML 設定與註解）
    if bash_mode == "allow":
        approval_policy = "never"
    elif bash_mode == "ask":
        approval_policy = "on-request"
    else:
        approval_policy = "untrusted"

    sandbox_mode = "read-only" if write_edit_mode == "deny" else "workspace-write"
    network_access = "true" if web_fetch_mode == "allow" else "false"

    existing_toml = ""
    if codex_config_path.exists():
        existing_toml = codex_config_path.read_text(encoding="utf-8")

    # 移除舊的 Privacy Guard 受管區段
    cleaned_toml = re.sub(
        re.escape(CODEX_TOML_START) + r".*?" + re.escape(CODEX_TOML_END) + r"\s*",
        "",
        existing_toml,
        flags=re.DOTALL,
    )

    # 移除既有的頂層 approval_policy / sandbox_mode，避免 TOML 重複鍵衝突
    lines = cleaned_toml.splitlines()
    filtered_lines: list[str] = []
    in_table = False
    in_sandbox_ws_table = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and not stripped.startswith("[["):
            in_table = True
            in_sandbox_ws_table = stripped == "[sandbox_workspace_write]"
            filtered_lines.append(line)
            continue
        if not in_table and re.match(r"^(approval_policy|sandbox_mode)\s*=", stripped):
            continue
        if in_sandbox_ws_table and re.match(r"^network_access\s*=", stripped):
            continue
        filtered_lines.append(line)

    body_without_top = "\n".join(filtered_lines).strip()
    top_block = "\n".join([
        CODEX_TOML_START,
        f'approval_policy = "{approval_policy}"',
        f'sandbox_mode = "{sandbox_mode}"',
        CODEX_TOML_END,
    ])

    # 處理 [sandbox_workspace_write] network_access
    if "[sandbox_workspace_write]" in body_without_top:
        final_toml_body = re.sub(
            r"(\[sandbox_workspace_write\][^\S\r\n]*\r?\n)",
            rf"\1network_access = {network_access}\n",
            body_without_top,
            count=1,
        )
        final_toml = top_block + "\n\n" + final_toml_body + "\n"
    else:
        ws_block = f"\n[sandbox_workspace_write]\nnetwork_access = {network_access}\n"
        if body_without_top:
            final_toml = top_block + "\n\n" + body_without_top + "\n" + ws_block
        else:
            final_toml = top_block + "\n" + ws_block

    # 寫入前以 Python 內建 tomllib 驗證 TOML 語法完全合法
    tomllib.loads(final_toml)
    codex_config_path.write_text(final_toml, encoding="utf-8")


def save_state(payload: dict[str, Any]) -> dict[str, Any]:
    """儲存 profiles.json 並依照各軟體綁定的設定檔寫入對應設定檔。"""
    if DEMO_MODE:
        return {
            "ok": True,
            "demo": True,
            "backup_dir": r"C:\Users\YourName\.gemini\privacy-guard-backups\demo",
            "synced_tools": ["antigravity", "opencode", "codex"],
        }

    # 相容舊版單一 payload 格式
    if "profiles" not in payload:
        normalized = _normalize_profiles_payload({
            "active_profile_id": "profile-1",
            "profiles": [
                {
                    "id": "profile-1",
                    "name": "Default",
                    "folders": payload.get("folders", []),
                    "keywords": payload.get("keywords", []),
                    "permissions": payload.get("permissions", {}),
                }
            ],
            "bindings": {
                "antigravity": {"enabled": True, "profile_id": "profile-1"},
                "opencode": {"enabled": True, "profile_id": "profile-1"},
                "codex": {"enabled": True, "profile_id": "profile-1"},
            },
            "custom_dirs": payload.get("custom_dirs", {}),
        })
    else:
        normalized = _normalize_profiles_payload(payload)

    paths = _resolve_tool_paths(normalized["custom_dirs"])
    backup_dir = backup_configs(paths)

    PROFILES_PATH.write_text(
        json.dumps(normalized, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    profile_map = {p["id"]: p for p in normalized["profiles"]}
    bindings = normalized["bindings"]
    synced_tools: list[str] = []

    if bindings["antigravity"]["enabled"]:
        _sync_antigravity(profile_map[bindings["antigravity"]["profile_id"]], paths)
        synced_tools.append("antigravity")

    if bindings["opencode"]["enabled"]:
        _sync_opencode(profile_map[bindings["opencode"]["profile_id"]], paths)
        synced_tools.append("opencode")

    if bindings["codex"]["enabled"]:
        _sync_codex(profile_map[bindings["codex"]["profile_id"]], paths)
        synced_tools.append("codex")

    return {
        "ok": True,
        "backup_dir": backup_dir,
        "synced_tools": synced_tools,
    }


# ---------------------------------------------------------------------------
# 前端網頁 HTML (三語切換 + 4 套主題 + 雙欄/單欄 + 多設定檔與三工具綁定)
# ---------------------------------------------------------------------------
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Privacy Guard — AI Agent 隱私與權限控制台</title>
<style>
  :root,
  [data-theme="linear"] {
    --bg: #09090b;
    --bg-extra: radial-gradient(circle at 18% 0%, rgba(129, 140, 248, 0.08), transparent 45%);
    --card: #111114;
    --card-border: #27272a;
    --surface: #18181b;
    --surface-hover: #1f1f23;
    --text: #f4f4f5;
    --muted: #a1a1aa;
    --accent: #818cf8;
    --accent-hover: #6366f1;
    --accent-text: #ffffff;
    --accent-soft: rgba(129, 140, 248, 0.14);
    --accent-border: rgba(129, 140, 248, 0.32);
    --danger: #ef4444;
    --danger-bg: rgba(239, 68, 68, 0.12);
    --danger-text: #fca5a5;
    --warn: #f59e0b;
    --warn-bg: rgba(245, 158, 11, 0.12);
    --warn-text: #fcd34d;
    --ok: #10b981;
    --ok-bg: rgba(16, 185, 129, 0.14);
    --ok-text: #6ee7b7;
    --save-bg: #10b981;
    --save-hover: #34d399;
    --save-text: #022c22;
    --code-bg: #18181b;
    --radius: 12px;
    --blur: none;
    --shadow: 0 1px 2px rgba(0, 0, 0, 0.45);
    --font-main: "Microsoft JhengHei", "Segoe UI", system-ui, -apple-system, sans-serif;
  }

  [data-theme="notion"] {
    --bg: #f7f7f5;
    --bg-extra: none;
    --card: #ffffff;
    --card-border: #e5e5e3;
    --surface: #f7f7f5;
    --surface-hover: #efefec;
    --text: #191919;
    --muted: #6b6b68;
    --accent: #2383e2;
    --accent-hover: #1a6fc4;
    --accent-text: #ffffff;
    --accent-soft: rgba(35, 131, 226, 0.10);
    --accent-border: rgba(35, 131, 226, 0.28);
    --danger: #dc2626;
    --danger-bg: rgba(220, 38, 38, 0.08);
    --danger-text: #b91c1c;
    --warn: #d97706;
    --warn-bg: rgba(217, 119, 6, 0.10);
    --warn-text: #b45309;
    --ok: #0f7b6c;
    --ok-bg: rgba(15, 123, 108, 0.10);
    --ok-text: #0f7b6c;
    --save-bg: #191919;
    --save-hover: #373737;
    --save-text: #ffffff;
    --code-bg: #efefec;
    --radius: 10px;
    --blur: none;
    --shadow: 0 1px 3px rgba(15, 15, 15, 0.05);
    --font-main: "Microsoft JhengHei", "Segoe UI", system-ui, -apple-system, sans-serif;
  }

  [data-theme="glass"] {
    --bg: #0f172a;
    --bg-extra:
      radial-gradient(circle at 12% 15%, rgba(56, 189, 248, 0.28), transparent 42%),
      radial-gradient(circle at 86% 18%, rgba(168, 85, 247, 0.25), transparent 44%),
      radial-gradient(circle at 55% 92%, rgba(20, 184, 166, 0.20), transparent 45%);
    --card: rgba(255, 255, 255, 0.075);
    --card-border: rgba(255, 255, 255, 0.18);
    --surface: rgba(15, 23, 42, 0.45);
    --surface-hover: rgba(255, 255, 255, 0.11);
    --text: #f8fafc;
    --muted: #cbd5e1;
    --accent: #38bdf8;
    --accent-hover: #0ea5e9;
    --accent-text: #082f49;
    --accent-soft: rgba(56, 189, 248, 0.18);
    --accent-border: rgba(56, 189, 248, 0.40);
    --danger: #fb7185;
    --danger-bg: rgba(244, 63, 94, 0.18);
    --danger-text: #fda4af;
    --warn: #fbbf24;
    --warn-bg: rgba(251, 191, 36, 0.18);
    --warn-text: #fde68a;
    --ok: #34d399;
    --ok-bg: rgba(52, 211, 153, 0.18);
    --ok-text: #6ee7b7;
    --save-bg: #38bdf8;
    --save-hover: #7dd3fc;
    --save-text: #082f49;
    --code-bg: rgba(15, 23, 42, 0.55);
    --radius: 16px;
    --blur: blur(18px) saturate(145%);
    --shadow: 0 12px 36px rgba(2, 6, 23, 0.42);
    --font-main: "Microsoft JhengHei", "Segoe UI", system-ui, -apple-system, sans-serif;
  }

  [data-theme="terminal"] {
    --bg: #030704;
    --bg-extra: radial-gradient(circle at 50% 0%, rgba(34, 197, 94, 0.09), transparent 55%);
    --card: #071009;
    --card-border: #14532d;
    --surface: #040a05;
    --surface-hover: #0a190d;
    --text: #dcfce7;
    --muted: #86efac;
    --accent: #22c55e;
    --accent-hover: #4ade80;
    --accent-text: #022c22;
    --accent-soft: rgba(34, 197, 94, 0.14);
    --accent-border: rgba(34, 197, 94, 0.42);
    --danger: #f87171;
    --danger-bg: rgba(239, 68, 68, 0.14);
    --danger-text: #fca5a5;
    --warn: #facc15;
    --warn-bg: rgba(250, 204, 21, 0.14);
    --warn-text: #fde047;
    --ok: #22c55e;
    --ok-bg: rgba(34, 197, 94, 0.18);
    --ok-text: #4ade80;
    --save-bg: #22c55e;
    --save-hover: #4ade80;
    --save-text: #022c22;
    --code-bg: #020503;
    --radius: 6px;
    --blur: none;
    --shadow: 0 0 0 1px rgba(34, 197, 94, 0.12);
    --font-main: "Cascadia Mono", "JetBrains Mono", "Consolas", "Microsoft JhengHei", monospace;
  }

  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    font-family: var(--font-main);
    background-color: var(--bg);
    background-image: var(--bg-extra);
    background-attachment: fixed;
    color: var(--text);
    line-height: 1.55;
    padding: 22px 18px 48px;
    transition: background-color 0.2s ease, color 0.2s ease;
  }
  code {
    background: var(--code-bg);
    border: 1px solid var(--card-border);
    padding: 1px 6px;
    border-radius: 5px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 0.83em;
    word-break: break-all;
  }
  .container {
    max-width: 1240px;
    margin: 0 auto;
    transition: max-width 0.2s ease;
  }
  .container.layout-single {
    max-width: 860px;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 18px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--card-border);
    flex-wrap: wrap;
  }
  .title-wrap h1 {
    margin: 0;
    font-size: 1.48rem;
    font-weight: 700;
    letter-spacing: -0.015em;
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  .title-wrap p {
    margin: 4px 0 0;
    color: var(--muted);
    font-size: 0.86rem;
  }
  .badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 600;
    background: var(--accent-soft);
    color: var(--accent);
    border: 1px solid var(--accent-border);
  }
  .badge-demo {
    background: var(--warn-bg);
    color: var(--warn-text);
    border-color: rgba(245, 158, 11, 0.35);
  }
  .header-controls {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  select.ui-select {
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--card-border);
    border-radius: 8px;
    padding: 7px 11px;
    font-size: 0.84rem;
    font-family: inherit;
    font-weight: 600;
    cursor: pointer;
    outline: none;
  }
  select.ui-select:focus {
    border-color: var(--accent);
  }

  /* 設定檔與工具綁定卡片 */
  .profiles-card {
    margin-bottom: 18px;
  }
  .profile-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--card-border);
  }
  .profile-selector-group {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .profile-actions {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }
  .rename-bar {
    display: none;
    align-items: center;
    gap: 8px;
    margin-top: 10px;
    flex-wrap: wrap;
  }
  .rename-bar.open {
    display: flex;
  }

  .bindings-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-top: 14px;
  }
  @media (max-width: 820px) {
    .bindings-grid {
      grid-template-columns: 1fr;
    }
  }
  .tool-bind-box {
    background: var(--surface);
    border: 1px solid var(--card-border);
    border-radius: 10px;
    padding: 12px 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    transition: opacity 0.15s, border-color 0.15s;
  }
  .tool-bind-box.disabled {
    opacity: 0.62;
  }
  .tool-bind-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .tool-bind-name {
    font-weight: 700;
    font-size: 0.92rem;
  }
  .tool-bind-sub {
    font-size: 0.74rem;
    color: var(--muted);
    word-break: break-all;
  }
  .tool-bind-actions {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
  }
  .btn-icon-sm {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    padding: 4px 9px;
    font-size: 0.76rem;
    border-radius: 6px;
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--card-border);
  }
  .btn-icon-sm:hover:not(:disabled),
  .btn-icon-sm.active {
    color: var(--accent);
    border-color: var(--accent-border);
    background: var(--accent-soft);
  }
  .custom-dir-panel {
    display: none;
    flex-direction: column;
    gap: 6px;
    padding-top: 8px;
    border-top: 1px dashed var(--card-border);
  }
  .custom-dir-panel.open {
    display: flex;
  }
  .custom-dir-row {
    display: flex;
    align-items: center;
    gap: 5px;
  }
  .custom-dir-row input[type="text"] {
    min-width: 0;
    padding: 5px 8px;
    font-size: 0.78rem;
  }
  .btn-xs {
    padding: 5px 8px;
    font-size: 0.76rem;
  }

  /* Toggle Switch */
  .switch {
    position: relative;
    display: inline-block;
    width: 38px;
    height: 22px;
    flex-shrink: 0;
  }
  .switch input {
    opacity: 0;
    width: 0;
    height: 0;
  }
  .slider {
    position: absolute;
    cursor: pointer;
    inset: 0;
    background: var(--card-border);
    border-radius: 999px;
    transition: background 0.18s;
  }
  .slider::before {
    content: "";
    position: absolute;
    height: 16px;
    width: 16px;
    left: 3px;
    bottom: 3px;
    background: #ffffff;
    border-radius: 50%;
    transition: transform 0.18s;
  }
  .switch input:checked + .slider {
    background: var(--accent);
  }
  .switch input:checked + .slider::before {
    transform: translateX(16px);
  }

  /* 雙欄儀表板 / 單欄切換 */
  .dashboard-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
    gap: 18px;
    align-items: start;
  }
  .container.layout-single .dashboard-grid {
    grid-template-columns: 1fr;
  }
  @media (max-width: 920px) {
    .dashboard-grid {
      grid-template-columns: 1fr;
    }
  }
  .col-stack {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-width: 0;
  }

  .card {
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: var(--radius);
    padding: 20px;
    box-shadow: var(--shadow);
    backdrop-filter: var(--blur);
    -webkit-backdrop-filter: var(--blur);
  }
  .card h2 {
    margin: 0 0 4px;
    font-size: 1.06rem;
    font-weight: 700;
    color: var(--text);
  }
  .card .desc {
    margin: 0 0 14px;
    color: var(--muted);
    font-size: 0.84rem;
  }
  .sub-title {
    font-size: 0.9rem;
    font-weight: 600;
    margin: 18px 0 10px;
    color: var(--text);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .sub-title:first-of-type {
    margin-top: 4px;
  }
  .count-pill {
    font-size: 0.74rem;
    padding: 1px 8px;
    border-radius: 999px;
    background: var(--surface);
    border: 1px solid var(--card-border);
    color: var(--muted);
    font-weight: 600;
  }
  .row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
  }
  input[type="text"] {
    flex: 1;
    min-width: 180px;
    background: var(--surface);
    border: 1px solid var(--card-border);
    color: var(--text);
    padding: 8px 12px;
    border-radius: 8px;
    font-size: 0.88rem;
    font-family: inherit;
    outline: none;
    transition: border-color 0.15s;
  }
  input[type="text"]:focus {
    border-color: var(--accent);
  }
  button {
    cursor: pointer;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 8px 13px;
    font-size: 0.84rem;
    font-weight: 600;
    font-family: inherit;
    transition: background 0.15s, border-color 0.15s, transform 0.05s, opacity 0.15s;
    white-space: nowrap;
  }
  button:active { transform: translateY(1px); }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  .btn-primary {
    background: var(--accent);
    color: var(--accent-text);
  }
  .btn-primary:hover:not(:disabled) { background: var(--accent-hover); }
  .btn-secondary {
    background: var(--surface);
    color: var(--text);
    border-color: var(--card-border);
  }
  .btn-secondary:hover:not(:disabled) { background: var(--surface-hover); }
  .btn-danger-sm {
    background: var(--danger-bg);
    color: var(--danger-text);
    border-color: rgba(239, 68, 68, 0.30);
    padding: 4px 10px;
    font-size: 0.78rem;
  }
  .btn-danger-sm:hover:not(:disabled) { background: rgba(239, 68, 68, 0.24); }
  .btn-save {
    width: 100%;
    background: var(--save-bg);
    color: var(--save-text);
    padding: 12px 20px;
    font-size: 0.96rem;
    font-weight: 700;
  }
  .btn-save:hover:not(:disabled) { background: var(--save-hover); }

  .list-box {
    margin-top: 10px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .empty-hint {
    color: var(--muted);
    font-size: 0.84rem;
    padding: 11px 12px;
    border: 1px dashed var(--card-border);
    border-radius: 8px;
    text-align: center;
  }
  .item-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: var(--surface);
    border: 1px solid var(--card-border);
    border-radius: 8px;
    padding: 8px 12px;
  }
  .item-main {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
    word-break: break-all;
  }
  .item-title {
    font-weight: 600;
    font-size: 0.88rem;
  }
  .item-sub {
    font-size: 0.76rem;
    color: var(--muted);
  }
  .preview-variants {
    margin-top: 6px;
    font-size: 0.78rem;
    color: var(--muted);
    min-height: 1.2em;
  }

  /* 關鍵字橫向流動標籤 */
  .tag-cloud {
    margin-top: 10px;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }
  .kw-tag {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 8px 5px 11px;
    border-radius: 999px;
    background: var(--accent-soft);
    border: 1px solid var(--accent-border);
    color: var(--text);
    font-size: 0.83rem;
    font-weight: 600;
    max-width: 100%;
  }
  .kw-tag-text {
    word-break: break-all;
  }
  .kw-tag-meta {
    font-size: 0.72rem;
    color: var(--muted);
    font-weight: 500;
  }
  .kw-tag-remove {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 18px;
    height: 18px;
    padding: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--muted);
    font-size: 0.78rem;
    line-height: 1;
  }
  .kw-tag-remove:hover {
    background: var(--danger-bg);
    color: var(--danger-text);
  }

  .perm-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px;
    background: var(--surface);
    border: 1px solid var(--card-border);
    border-radius: 10px;
    margin-bottom: 10px;
    flex-wrap: wrap;
  }
  .perm-item:last-child {
    margin-bottom: 0;
  }
  .perm-info {
    flex: 1;
    min-width: 180px;
  }
  .perm-info .perm-name {
    font-weight: 600;
    font-size: 0.91rem;
  }
  .perm-info .perm-desc {
    font-size: 0.78rem;
    color: var(--muted);
    margin-top: 2px;
  }
  .segmented {
    display: inline-flex;
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 8px;
    padding: 3px;
    gap: 3px;
  }
  .segmented button {
    padding: 5px 10px;
    font-size: 0.8rem;
    border-radius: 6px;
    background: transparent;
    color: var(--muted);
    border: 1px solid transparent;
  }
  .segmented button:hover:not(:disabled) {
    color: var(--text);
  }
  .segmented button.active-allow {
    background: var(--ok-bg);
    color: var(--ok-text);
    border-color: rgba(16, 185, 129, 0.4);
  }
  .segmented button.active-ask {
    background: var(--warn-bg);
    color: var(--warn-text);
    border-color: rgba(245, 158, 11, 0.4);
  }
  .segmented button.active-deny {
    background: var(--danger-bg);
    color: var(--danger-text);
    border-color: rgba(239, 68, 68, 0.4);
  }

  .sync-box {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .paths-note {
    font-size: 0.79rem;
    color: var(--muted);
    line-height: 1.7;
    background: var(--surface);
    border: 1px solid var(--card-border);
    border-radius: 8px;
    padding: 10px 12px;
  }
  .toast {
    display: none;
    margin-top: 12px;
    padding: 12px 14px;
    border-radius: 10px;
    font-size: 0.86rem;
  }
  .toast.ok {
    display: block;
    background: var(--ok-bg);
    border: 1px solid rgba(16, 185, 129, 0.45);
    color: var(--ok-text);
  }
  .toast.err {
    display: block;
    background: var(--danger-bg);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: var(--danger-text);
  }
</style>
</head>
<body>
<div id="appContainer" class="container">
  <header>
    <div class="title-wrap">
      <h1>
        🛡️ Privacy Guard
        <span id="syncBadge" class="badge">Antigravity + OpenCode + Codex</span>
        <span id="demoBadge" class="badge badge-demo" style="display:none;">DEMO</span>
      </h1>
      <p id="appSubtitle">統一管理敏感資料夾、關鍵字遮罩與 AI 工具執行權限</p>
    </div>
    <div class="header-controls">
      <select id="langSelect" class="ui-select" aria-label="Language" onchange="setLang(this.value)">
        <option value="en">🌐 English</option>
        <option value="zh-TW">🌐 繁體中文</option>
        <option value="zh-CN">🌐 简体中文</option>
      </select>
      <select id="themeSelect" class="ui-select" aria-label="Theme" onchange="setTheme(this.value)">
        <option value="linear" id="optThemeLinear">🎨 Linear 質感黑</option>
        <option value="notion" id="optThemeNotion">📄 Notion 極簡白</option>
        <option value="glass" id="optThemeGlass">🫧 霧面毛玻璃</option>
        <option value="terminal" id="optThemeTerminal">💻 終端機風格</option>
      </select>
      <button id="btnExport" class="btn-secondary" onclick="exportProfiles()">📤 匯出設定</button>
      <button id="btnImport" class="btn-secondary" onclick="triggerImport()">📥 匯入設定</button>
      <input type="file" id="importFileInput" accept=".json,application/json" style="display:none;" onchange="handleImportFile(event)" />
      <button id="btnLayoutToggle" class="btn-secondary" onclick="toggleLayout()">▭ 切換單欄</button>
      <button id="btnShutdown" class="btn-secondary" onclick="shutdownOnly()">關閉面板</button>
    </div>
  </header>

  <!-- 設定檔與工具綁定 -->
  <section class="card profiles-card">
    <h2 id="profilesTitle">設定檔與工具綁定</h2>
    <p id="profilesDesc" class="desc">建立多組設定檔並為 Antigravity、OpenCode、Codex 分別指派要套用的規則集。</p>

    <div class="profile-toolbar">
      <div class="profile-selector-group">
        <span id="lblEditingProfile" style="font-size:0.86rem;font-weight:600;">目前編輯設定檔：</span>
        <select id="activeProfileSelect" class="ui-select" onchange="selectActiveProfile(this.value)"></select>
        <button id="btnApplyAllTools" class="btn-secondary" onclick="applyCurrentProfileToAllTools()">⚡ 全部套用目前設定檔</button>
      </div>
      <div class="profile-actions">
        <button id="btnNewProfile" class="btn-secondary" onclick="createNewProfile()">＋ 新增</button>
        <button id="btnDupProfile" class="btn-secondary" onclick="duplicateCurrentProfile()">⧉ 複製</button>
        <button id="btnRenameProfile" class="btn-secondary" onclick="toggleRenameBar()">✎ 重命名</button>
        <button id="btnDelProfile" class="btn-danger-sm" style="padding:8px 11px;font-size:0.84rem;" onclick="deleteCurrentProfile()">🗑 刪除</button>
      </div>
    </div>

    <div id="renameBar" class="rename-bar">
      <input type="text" id="renameInput" onkeydown="if(event.key==='Enter') confirmRenameProfile()" />
      <button id="btnConfirmRename" class="btn-primary" onclick="confirmRenameProfile()">確認</button>
      <button id="btnCancelRename" class="btn-secondary" onclick="toggleRenameBar(false)">取消</button>
    </div>

    <div class="bindings-grid">
      <div class="tool-bind-box" id="bindCard-antigravity">
        <div class="tool-bind-top">
          <div style="min-width:0;">
            <div class="tool-bind-name">Antigravity</div>
            <div class="tool-bind-sub" id="bindSub-antigravity">~/.gemini/.geminiignore &amp; GEMINI.md</div>
          </div>
          <div class="tool-bind-actions">
            <button class="btn-icon-sm" id="btnCustomDir-antigravity" onclick="toggleCustomDir('antigravity')" title="Custom Path">⚙</button>
            <label class="switch">
              <input type="checkbox" id="chk-antigravity" onchange="setToolEnabled('antigravity', this.checked)" />
              <span class="slider"></span>
            </label>
          </div>
        </div>
        <select id="bindSel-antigravity" class="ui-select" onchange="setToolProfile('antigravity', this.value)"></select>
        <div class="custom-dir-panel" id="customDirPanel-antigravity">
          <div class="custom-dir-row">
            <input type="text" id="customDirInput-antigravity" oninput="setCustomDir('antigravity', this.value)" />
            <button class="btn-secondary btn-xs" id="btnBrowseDir-antigravity" onclick="browseCustomDir('antigravity')">📂</button>
            <button class="btn-secondary btn-xs" id="btnResetDir-antigravity" onclick="resetCustomDir('antigravity')">↺</button>
          </div>
        </div>
      </div>

      <div class="tool-bind-box" id="bindCard-opencode">
        <div class="tool-bind-top">
          <div style="min-width:0;">
            <div class="tool-bind-name">OpenCode</div>
            <div class="tool-bind-sub" id="bindSub-opencode">~/.config/opencode/opencode.json</div>
          </div>
          <div class="tool-bind-actions">
            <button class="btn-icon-sm" id="btnCustomDir-opencode" onclick="toggleCustomDir('opencode')" title="Custom Path">⚙</button>
            <label class="switch">
              <input type="checkbox" id="chk-opencode" onchange="setToolEnabled('opencode', this.checked)" />
              <span class="slider"></span>
            </label>
          </div>
        </div>
        <select id="bindSel-opencode" class="ui-select" onchange="setToolProfile('opencode', this.value)"></select>
        <div class="custom-dir-panel" id="customDirPanel-opencode">
          <div class="custom-dir-row">
            <input type="text" id="customDirInput-opencode" oninput="setCustomDir('opencode', this.value)" />
            <button class="btn-secondary btn-xs" id="btnBrowseDir-opencode" onclick="browseCustomDir('opencode')">📂</button>
            <button class="btn-secondary btn-xs" id="btnResetDir-opencode" onclick="resetCustomDir('opencode')">↺</button>
          </div>
        </div>
      </div>

      <div class="tool-bind-box" id="bindCard-codex">
        <div class="tool-bind-top">
          <div style="min-width:0;">
            <div class="tool-bind-name">Codex</div>
            <div class="tool-bind-sub" id="bindSub-codex">~/.codex/AGENTS.md &amp; config.toml</div>
          </div>
          <div class="tool-bind-actions">
            <button class="btn-icon-sm" id="btnCustomDir-codex" onclick="toggleCustomDir('codex')" title="Custom Path">⚙</button>
            <label class="switch">
              <input type="checkbox" id="chk-codex" onchange="setToolEnabled('codex', this.checked)" />
              <span class="slider"></span>
            </label>
          </div>
        </div>
        <select id="bindSel-codex" class="ui-select" onchange="setToolProfile('codex', this.value)"></select>
        <div class="custom-dir-panel" id="customDirPanel-codex">
          <div class="custom-dir-row">
            <input type="text" id="customDirInput-codex" oninput="setCustomDir('codex', this.value)" />
            <button class="btn-secondary btn-xs" id="btnBrowseDir-codex" onclick="browseCustomDir('codex')">📂</button>
            <button class="btn-secondary btn-xs" id="btnResetDir-codex" onclick="resetCustomDir('codex')">↺</button>
          </div>
        </div>
      </div>
    </div>
  </section>

  <div class="dashboard-grid">
    <!-- 左欄：屏蔽資料夾與關鍵字 -->
    <div class="col-stack">
      <section class="card">
        <h2 id="cardATitle">區塊 A：屏蔽資料夾與關鍵字</h2>
        <p id="cardADesc" class="desc">目前編輯中的設定檔規則清單，儲存時將依照上方綁定指派同步寫入各工具。</p>

        <div class="sub-title">
          <span id="subFoldersTitle">📁 已屏蔽的資料夾路徑</span>
          <span id="folderCount" class="count-pill">0</span>
        </div>
        <div class="row">
          <button class="btn-primary" id="btnPickFolder" onclick="pickFolder()">📂 選擇資料夾</button>
          <input type="text" id="manualFolderInput" placeholder="或貼上路徑，例如 C:\Users\YourName\Private" onkeydown="if(event.key==='Enter') addManualFolder()" />
          <button id="btnAddFolder" class="btn-secondary" onclick="addManualFolder()">新增</button>
        </div>
        <div id="folderList" class="list-box"></div>

        <div class="sub-title">
          <span id="subKeywordsTitle">🔑 已屏蔽的關鍵字（自動產生大小寫變體）</span>
          <span id="keywordCount" class="count-pill">0</span>
        </div>
        <div class="row">
          <input type="text" id="keywordInput" placeholder="輸入關鍵字，例如 Secret、ApiKey、私密" oninput="updateKeywordPreview()" onkeydown="if(event.key==='Enter') addKeyword()" />
          <button id="btnAddKeyword" class="btn-primary" onclick="addKeyword()">新增關鍵字</button>
        </div>
        <div id="keywordPreview" class="preview-variants"></div>
        <div id="keywordList" class="tag-cloud"></div>
      </section>
    </div>

    <!-- 右欄：AI 工具權限與同步狀態 -->
    <div class="col-stack">
      <section class="card">
        <h2 id="cardBTitle">區塊 B：AI 工具權限開關</h2>
        <p id="cardBDesc" class="desc">設定此設定檔在執行終端機指令、修改檔案或存取網路時的預設權限。</p>

        <div class="perm-item">
          <div class="perm-info">
            <div id="permBashName" class="perm-name">禁止執行終端機指令 (Bash / PowerShell)</div>
            <div id="permBashDesc" class="perm-desc">控制 AI 是否可以執行系統指令或背景腳本</div>
          </div>
          <div class="segmented" id="seg-bash">
            <button data-val="allow" onclick="setPerm('bash','allow')">允許</button>
            <button data-val="ask" onclick="setPerm('bash','ask')">詢問</button>
            <button data-val="deny" onclick="setPerm('bash','deny')">禁止</button>
          </div>
        </div>

        <div class="perm-item">
          <div class="perm-info">
            <div id="permWriteName" class="perm-name">禁止修改或刪除檔案 (Write / Edit)</div>
            <div id="permWriteDesc" class="perm-desc">控制 AI 是否可以建立、編輯或覆寫本機檔案</div>
          </div>
          <div class="segmented" id="seg-write_edit">
            <button data-val="allow" onclick="setPerm('write_edit','allow')">允許</button>
            <button data-val="ask" onclick="setPerm('write_edit','ask')">詢問</button>
            <button data-val="deny" onclick="setPerm('write_edit','deny')">禁止</button>
          </div>
        </div>

        <div class="perm-item">
          <div class="perm-info">
            <div id="permWebName" class="perm-name">禁止網路連線與網頁讀取 (Web / Fetch)</div>
            <div id="permWebDesc" class="perm-desc">控制 AI 是否可以抓取外部網頁或發送 HTTP 請求</div>
          </div>
          <div class="segmented" id="seg-web_fetch">
            <button data-val="allow" onclick="setPerm('web_fetch','allow')">允許</button>
            <button data-val="ask" onclick="setPerm('web_fetch','ask')">詢問</button>
            <button data-val="deny" onclick="setPerm('web_fetch','deny')">禁止</button>
          </div>
        </div>
      </section>

      <section class="card">
        <h2 id="cardCTitle">同步狀態與套用</h2>
        <p id="cardCDesc" class="desc">套用前會自動備份現有組態，完成後伺服器會自動安全關閉。</p>
        <div class="sync-box">
          <div class="paths-note" id="pathsNote">載入設定檔路徑中...</div>
          <button class="btn-save" id="btnSave" onclick="saveAndExit()">💾 儲存並套用設定</button>
        </div>
        <div id="toast" class="toast"></div>
      </section>
    </div>
  </div>
</div>

<script>
const I18N = {
  "en": {
    docTitle: "Privacy Guard — AI Agent Privacy & Permission Console",
    subtitle: "Manage blocked folders, keyword masks, and AI tool execution permissions across profiles",
    syncSuffix: "Sync",
    noSync: "No Sync Enabled",
    themes: {
      linear: "🎨 Linear Dark",
      notion: "📄 Notion Light",
      glass: "🫧 Frosted Glass",
      terminal: "💻 Terminal"
    },
    toSingle: "▭ Single Column",
    toTwoCol: "◫ Two Columns",
    exportBtn: "📤 Export",
    importBtn: "📥 Import",
    importConfirm: (n) => `Import ${n} profile(s) and tool bindings? This will replace the current view until you click Save.`,
    importOkMsg: "✅ Profiles & bindings imported! Click \"Save & Apply Settings\" to write to disk.",
    importErrPrefix: "❌ Import failed: ",
    invalidJsonErr: "Invalid JSON format: expected non-empty 'profiles' array and 'bindings' object.",
    shutdown: "Close Panel",
    profilesTitle: "Profiles & Tool Bindings",
    profilesDesc: "Manage multiple rule profiles and independently assign each AI tool (Antigravity, OpenCode, Codex).",
    editingProfile: "Editing Profile:",
    applyAllTools: "⚡ Apply Current Profile to All 3 Tools",
    newProfile: "+ New",
    dupProfile: "⧉ Duplicate",
    renameProfile: "✎ Rename",
    delProfile: "🗑 Delete",
    confirm: "Confirm",
    cancel: "Cancel",
    renamePlaceholder: "Enter profile name",
    newProfilePrefix: "Profile",
    copySuffix: "Copy",
    cardATitle: "Section A: Blocked Folders & Keywords",
    cardADesc: "Rules for the currently selected profile. Saving writes each tool's assigned profile to disk.",
    subFoldersTitle: "📁 Blocked Folder Paths",
    btnPickFolder: "📂 Choose Folder",
    waitingBrowse: "⏳ Waiting for folder dialog...",
    folderPlaceholder: "Or paste path, e.g. C:\\Users\\YourName\\Private",
    btnAdd: "Add",
    emptyFolders: "No blocked folders configured in this profile",
    rulePrefix: "Rule: ",
    remove: "Remove",
    subKeywordsTitle: "🔑 Blocked Keywords (Auto Case Variants)",
    keywordPlaceholder: "Enter keyword, e.g. Secret, ApiKey, Private",
    btnAddKeyword: "Add Keyword",
    previewPrefix: "Auto-generated variants: ",
    emptyKeywords: "No blocked keywords configured in this profile",
    variantTooltip: "Variants: ",
    cardBTitle: "Section B: AI Tool Permissions",
    cardBDesc: "Configure default permissions for terminal commands, file writes, and network access in this profile.",
    permBashName: "Terminal Commands (Bash / PowerShell)",
    permBashDesc: "Control whether AI can run shell commands or background scripts",
    permWriteName: "File Modifications (Write / Edit)",
    permWriteDesc: "Control whether AI can create, edit, or overwrite local files",
    permWebName: "Network & Web Fetch (Web / Fetch)",
    permWebDesc: "Control whether AI can fetch external URLs or make HTTP requests",
    allow: "Allow",
    ask: "Ask",
    deny: "Deny",
    cardCTitle: "Sync Targets & Apply",
    cardCDesc: "Existing configs are backed up automatically before writing; the local server exits safely after saving.",
    syncTargetsHeader: "Active Tool Bindings:",
    customPathTitle: "Custom Config Directory",
    customPathBtn: "⚙ Path",
    customPathTag: "Custom",
    browseDirTitle: "Browse Folder",
    resetDirBtn: "Reset",
    disabledText: "Disabled",
    btnSave: "💾 Save & Apply Settings",
    btnSaving: "⏳ Backing up & applying...",
    btnSaved: "✅ Saved & Server Stopped",
    saveOkMsg: (dir, tools) => `✅ Settings backed up & synced (${tools})!<br>Backup: <code>${dir}</code><br>Server will stop safely in 1s. You may close this tab.`,
    saveDemoMsg: "✅ Demo Mode: Changes simulated in memory (real config files were not touched).",
    saveErrPrefix: "❌ Save failed: ",
    browseErrPrefix: "Unable to open folder dialog: ",
    loadErrPrefix: "Failed to load current settings: ",
    shutdownMsg: "Local server stopped. You may close this browser tab."
  },
  "zh-TW": {
    docTitle: "Privacy Guard — AI Agent 隱私與權限控制台",
    subtitle: "統一管理敏感資料夾、關鍵字遮罩與各 AI 工具執行權限",
    syncSuffix: "同步",
    noSync: "未啟用同步",
    themes: {
      linear: "🎨 Linear 質感黑",
      notion: "📄 Notion 極簡白",
      glass: "🫧 霧面毛玻璃",
      terminal: "💻 終端機風格"
    },
    toSingle: "▭ 切換單欄",
    toTwoCol: "◫ 切換雙欄",
    exportBtn: "📤 匯出設定",
    importBtn: "📥 匯入設定",
    importConfirm: (n) => `確定要匯入這份設定檔（共 ${n} 組設定與工具綁定）嗎？匯入後將會覆蓋目前畫面上的編輯內容。`,
    importOkMsg: "✅ 設定已成功匯入畫面！若要寫入本機設定檔，請記得點擊「儲存並套用設定」。",
    importErrPrefix: "❌ 匯入失敗：",
    invalidJsonErr: "JSON 格式不符：必須包含非空的 profiles 陣列與 bindings 物件。",
    shutdown: "關閉面板",
    profilesTitle: "設定檔與工具綁定",
    profilesDesc: "建立多組設定檔並為 Antigravity、OpenCode、Codex 分別指派要套用的規則集。",
    editingProfile: "目前編輯設定檔：",
    applyAllTools: "⚡ 三個軟體全部套用目前設定檔",
    newProfile: "＋ 新增",
    dupProfile: "⧉ 複製",
    renameProfile: "✎ 重命名",
    delProfile: "🗑 刪除",
    confirm: "確認",
    cancel: "取消",
    renamePlaceholder: "輸入新的設定檔名稱",
    newProfilePrefix: "設定檔",
    copySuffix: "副本",
    cardATitle: "區塊 A：屏蔽資料夾與關鍵字",
    cardADesc: "目前編輯中設定檔的屏蔽清單；儲存時將依上方綁定指派寫入各軟體設定檔。",
    subFoldersTitle: "📁 已屏蔽的資料夾路徑",
    btnPickFolder: "📂 選擇資料夾",
    waitingBrowse: "⏳ 等待 Windows 視窗選擇...",
    folderPlaceholder: "或貼上路徑，例如 C:\\Users\\YourName\\Private",
    btnAdd: "新增",
    emptyFolders: "此設定檔尚未設定任何屏蔽資料夾",
    rulePrefix: "規則：",
    remove: "移除",
    subKeywordsTitle: "🔑 已屏蔽的關鍵字（自動產生大小寫變體）",
    keywordPlaceholder: "輸入關鍵字，例如 Secret、ApiKey、私密",
    btnAddKeyword: "新增關鍵字",
    previewPrefix: "將自動產生變體：",
    emptyKeywords: "此設定檔尚未設定任何屏蔽關鍵字",
    variantTooltip: "變體：",
    cardBTitle: "區塊 B：AI 工具權限開關",
    cardBDesc: "設定此設定檔在執行終端機指令、修改檔案或存取網路時的預設權限。",
    permBashName: "禁止執行終端機指令 (Bash / PowerShell)",
    permBashDesc: "控制 AI 是否可以執行系統指令或背景腳本",
    permWriteName: "禁止修改或刪除檔案 (Write / Edit)",
    permWriteDesc: "控制 AI 是否可以建立、編輯或覆寫本機檔案",
    permWebName: "禁止網路連線與網頁讀取 (Web / Fetch)",
    permWebDesc: "控制 AI 是否可以抓取外部網頁或發送 HTTP 請求",
    allow: "允許",
    ask: "詢問",
    deny: "禁止",
    cardCTitle: "同步狀態與套用",
    cardCDesc: "套用前會自動備份現有組態，完成後伺服器會自動安全關閉。",
    syncTargetsHeader: "同步目標與綁定：",
    customPathTitle: "自訂設定檔目錄",
    customPathBtn: "⚙ 路徑",
    customPathTag: "自訂",
    browseDirTitle: "瀏覽選擇目錄",
    resetDirBtn: "還原預設",
    disabledText: "已停用",
    btnSave: "💾 儲存並套用設定",
    btnSaving: "⏳ 備份並套用設定中...",
    btnSaved: "✅ 已儲存並關閉伺服器",
    saveOkMsg: (dir, tools) => `✅ 設定已成功備份並同步套用（${tools}）！<br>備份位置：<code>${dir}</code><br>本機設定伺服器將在 1 秒後自動安全關閉，您現在可以關閉此分頁。`,
    saveDemoMsg: "✅ 展示模式：已模擬套用成功（不會寫入真實設定檔）。",
    saveErrPrefix: "❌ 儲存失敗：",
    browseErrPrefix: "無法開啟資料夾選擇視窗：",
    loadErrPrefix: "讀取現有設定失敗：",
    shutdownMsg: "伺服器已關閉，您可關閉此瀏覽器分頁。"
  },
  "zh-CN": {
    docTitle: "Privacy Guard — AI Agent 隐私与权限控制台",
    subtitle: "统一管理敏感文件夹、关键字遮罩与各 AI 工具执行权限",
    syncSuffix: "同步",
    noSync: "未启用同步",
    themes: {
      linear: "🎨 Linear 质感黑",
      notion: "📄 Notion 极简白",
      glass: "🫧 磨砂毛玻璃",
      terminal: "💻 终端风格"
    },
    toSingle: "▭ 切换单栏",
    toTwoCol: "◫ 切换双栏",
    exportBtn: "📤 导出设置",
    importBtn: "📥 导入设置",
    importConfirm: (n) => `确定要导入这份配置文件（共 ${n} 组配置与工具绑定）吗？导入后将会覆盖当前画面上的编辑内容。`,
    importOkMsg: "✅ 设置已成功导入画面！如需写入本地配置文件，请记得点击“保存并应用设置”。",
    importErrPrefix: "❌ 导入失败：",
    invalidJsonErr: "JSON 格式不符：必须包含非空的 profiles 数组与 bindings 对象。",
    shutdown: "关闭面板",
    profilesTitle: "配置文件与工具绑定",
    profilesDesc: "创建多组配置文件，并为 Antigravity、OpenCode、Codex 分别指派要应用的规则集。",
    editingProfile: "当前编辑配置文件：",
    applyAllTools: "⚡ 三个软件全部应用当前配置",
    newProfile: "＋ 新增",
    dupProfile: "⧉ 复制",
    renameProfile: "✎ 重命名",
    delProfile: "🗑 删除",
    confirm: "确认",
    cancel: "取消",
    renamePlaceholder: "输入新的配置文件名称",
    newProfilePrefix: "配置文件",
    copySuffix: "副本",
    cardATitle: "区块 A：屏蔽文件夹与关键字",
    cardADesc: "当前编辑中配置文件的屏蔽列表；保存时将按上方绑定指派写入各软件配置。",
    subFoldersTitle: "📁 已屏蔽的文件夹路径",
    btnPickFolder: "📂 选择文件夹",
    waitingBrowse: "⏳ 等待 Windows 窗口选择...",
    folderPlaceholder: "或粘贴路径，例如 C:\\Users\\YourName\\Private",
    btnAdd: "添加",
    emptyFolders: "此配置文件尚未设置任何屏蔽文件夹",
    rulePrefix: "规则：",
    remove: "移除",
    subKeywordsTitle: "🔑 已屏蔽的关键字（自动生成大小写变体）",
    keywordPlaceholder: "输入关键字，例如 Secret、ApiKey、私密",
    btnAddKeyword: "添加关键字",
    previewPrefix: "将自动生成变体：",
    emptyKeywords: "此配置文件尚未设置任何屏蔽关键字",
    variantTooltip: "变体：",
    cardBTitle: "区块 B：AI 工具权限开关",
    cardBDesc: "设置此配置文件在执行终端命令、修改文件或访问网络时的默认权限。",
    permBashName: "禁止执行终端命令 (Bash / PowerShell)",
    permBashDesc: "控制 AI 是否可以执行系统命令或后台脚本",
    permWriteName: "禁止修改或删除文件 (Write / Edit)",
    permWriteDesc: "控制 AI 是否可以创建、编辑或覆盖本地文件",
    permWebName: "禁止网络连接与网页读取 (Web / Fetch)",
    permWebDesc: "控制 AI 是否可以抓取外部网页或发送 HTTP 请求",
    allow: "允许",
    ask: "询问",
    deny: "禁止",
    cardCTitle: "同步状态与应用",
    cardCDesc: "应用前会自动备份现有配置，完成后服务器会自动安全关闭。",
    syncTargetsHeader: "同步目标与绑定：",
    customPathTitle: "自定义配置文件目录",
    customPathBtn: "⚙ 路径",
    customPathTag: "自定义",
    browseDirTitle: "浏览选择目录",
    resetDirBtn: "恢复默认",
    disabledText: "已停用",
    btnSave: "💾 保存并应用设置",
    btnSaving: "⏳ 备份并应用设置中...",
    btnSaved: "✅ 已保存并关闭服务器",
    saveOkMsg: (dir, tools) => `✅ 设置已成功备份并同步应用（${tools}）！<br>备份位置：<code>${dir}</code><br>本地配置服务器将在 1 秒后自动安全关闭，您现在可以关闭此标签页。`,
    saveDemoMsg: "✅ 演示模式：已模拟应用成功（不会写入真实配置文件）。",
    saveErrPrefix: "❌ 保存失败：",
    browseErrPrefix: "无法打开文件夹选择窗口：",
    loadErrPrefix: "读取现有设置失败：",
    shutdownMsg: "服务器已关闭，您可以关闭此浏览器标签页。"
  }
};

const THEME_STORAGE_KEY = "pg_theme";
const LAYOUT_STORAGE_KEY = "pg_layout";
const LANG_STORAGE_KEY = "pg_lang";
const VALID_THEMES = ["linear", "notion", "glass", "terminal"];
const VALID_LANGS = ["en", "zh-TW", "zh-CN"];

let currentLang = "zh-TW";
const appState = {
  demo: false,
  active_profile_id: "profile-1",
  profiles: [
    {
      id: "profile-1",
      name: "Default",
      folders: [],
      keywords: [],
      permissions: { bash: "ask", write_edit: "allow", web_fetch: "allow" }
    }
  ],
  bindings: {
    antigravity: { enabled: true, profile_id: "profile-1" },
    opencode: { enabled: true, profile_id: "profile-1" },
    codex: { enabled: true, profile_id: "profile-1" }
  },
  custom_dirs: {
    antigravity: "",
    opencode: "",
    codex: ""
  },
  default_dirs: {
    antigravity: "~/.gemini",
    opencode: "~/.config/opencode",
    codex: "~/.codex"
  },
  files: {}
};

function detectDefaultLang() {
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (saved && VALID_LANGS.includes(saved)) return saved;
  } catch (_) {}
  const nav = (navigator.language || "en").toLowerCase();
  if (nav.startsWith("zh-tw") || nav.startsWith("zh-hk") || nav.startsWith("zh-mo") || nav.includes("hant")) {
    return "zh-TW";
  }
  if (nav.startsWith("zh")) {
    return "zh-CN";
  }
  return "en";
}

function t() {
  return I18N[currentLang] || I18N["en"];
}

function getActiveProfile() {
  let p = appState.profiles.find(x => x.id === appState.active_profile_id);
  if (!p && appState.profiles.length > 0) {
    p = appState.profiles[0];
    appState.active_profile_id = p.id;
  }
  return p;
}

function applyUiPreferences() {
  currentLang = detectDefaultLang();
  const langSel = document.getElementById("langSelect");
  if (langSel) langSel.value = currentLang;

  let savedTheme = "linear";
  let savedLayout = "two-col";
  try {
    const th = localStorage.getItem(THEME_STORAGE_KEY);
    if (th && VALID_THEMES.includes(th)) savedTheme = th;
    const ly = localStorage.getItem(LAYOUT_STORAGE_KEY);
    if (ly === "single" || ly === "two-col") savedLayout = ly;
  } catch (_) {}

  document.documentElement.setAttribute("data-theme", savedTheme);
  const themeSel = document.getElementById("themeSelect");
  if (themeSel) themeSel.value = savedTheme;

  const container = document.getElementById("appContainer");
  if (savedLayout === "single") {
    container.classList.add("layout-single");
  } else {
    container.classList.remove("layout-single");
  }
}

function setLang(lang) {
  currentLang = VALID_LANGS.includes(lang) ? lang : "en";
  try {
    localStorage.setItem(LANG_STORAGE_KEY, currentLang);
  } catch (_) {}
  render();
}

function setTheme(theme) {
  const target = VALID_THEMES.includes(theme) ? theme : "linear";
  document.documentElement.setAttribute("data-theme", target);
  try {
    localStorage.setItem(THEME_STORAGE_KEY, target);
  } catch (_) {}
}

function toggleLayout() {
  const container = document.getElementById("appContainer");
  const isSingle = container.classList.toggle("layout-single");
  const nextLayout = isSingle ? "single" : "two-col";
  try {
    localStorage.setItem(LAYOUT_STORAGE_KEY, nextLayout);
  } catch (_) {}
  renderStaticTexts();
}

function computeVariants(kw) {
  const s = kw.trim();
  if (!s) return [];
  const cap = s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
  return [...new Set([s, s.toLowerCase(), s.toUpperCase(), cap])];
}

function updateKeywordPreview() {
  const val = document.getElementById("keywordInput").value.trim();
  const el = document.getElementById("keywordPreview");
  if (!val) {
    el.textContent = "";
    return;
  }
  const vars = computeVariants(val);
  el.textContent = t().previewPrefix + vars.map(v => `**/*${v}*/**`).join("、");
}

function renderStaticTexts() {
  const tr = t();
  document.title = tr.docTitle;
  document.getElementById("appSubtitle").textContent = tr.subtitle;
  document.getElementById("optThemeLinear").textContent = tr.themes.linear;
  document.getElementById("optThemeNotion").textContent = tr.themes.notion;
  document.getElementById("optThemeGlass").textContent = tr.themes.glass;
  document.getElementById("optThemeTerminal").textContent = tr.themes.terminal;

  const isSingle = document.getElementById("appContainer").classList.contains("layout-single");
  document.getElementById("btnExport").textContent = tr.exportBtn;
  document.getElementById("btnImport").textContent = tr.importBtn;
  document.getElementById("btnLayoutToggle").textContent = isSingle ? tr.toTwoCol : tr.toSingle;
  document.getElementById("btnShutdown").textContent = tr.shutdown;

  document.getElementById("profilesTitle").textContent = tr.profilesTitle;
  document.getElementById("profilesDesc").textContent = tr.profilesDesc;
  document.getElementById("lblEditingProfile").textContent = tr.editingProfile;
  document.getElementById("btnApplyAllTools").textContent = tr.applyAllTools;
  document.getElementById("btnNewProfile").textContent = tr.newProfile;
  document.getElementById("btnDupProfile").textContent = tr.dupProfile;
  document.getElementById("btnRenameProfile").textContent = tr.renameProfile;
  document.getElementById("btnDelProfile").textContent = tr.delProfile;
  document.getElementById("btnConfirmRename").textContent = tr.confirm;
  document.getElementById("btnCancelRename").textContent = tr.cancel;
  document.getElementById("renameInput").placeholder = tr.renamePlaceholder;

  document.getElementById("cardATitle").textContent = tr.cardATitle;
  document.getElementById("cardADesc").textContent = tr.cardADesc;
  document.getElementById("subFoldersTitle").textContent = tr.subFoldersTitle;
  const btnPick = document.getElementById("btnPickFolder");
  if (!btnPick.disabled) btnPick.textContent = tr.btnPickFolder;
  document.getElementById("manualFolderInput").placeholder = tr.folderPlaceholder;
  document.getElementById("btnAddFolder").textContent = tr.btnAdd;

  document.getElementById("subKeywordsTitle").textContent = tr.subKeywordsTitle;
  document.getElementById("keywordInput").placeholder = tr.keywordPlaceholder;
  document.getElementById("btnAddKeyword").textContent = tr.btnAddKeyword;

  document.getElementById("cardBTitle").textContent = tr.cardBTitle;
  document.getElementById("cardBDesc").textContent = tr.cardBDesc;
  document.getElementById("permBashName").textContent = tr.permBashName;
  document.getElementById("permBashDesc").textContent = tr.permBashDesc;
  document.getElementById("permWriteName").textContent = tr.permWriteName;
  document.getElementById("permWriteDesc").textContent = tr.permWriteDesc;
  document.getElementById("permWebName").textContent = tr.permWebName;
  document.getElementById("permWebDesc").textContent = tr.permWebDesc;

  for (const key of ["bash", "write_edit", "web_fetch"]) {
    const seg = document.getElementById("seg-" + key);
    seg.querySelector('[data-val="allow"]').textContent = tr.allow;
    seg.querySelector('[data-val="ask"]').textContent = tr.ask;
    seg.querySelector('[data-val="deny"]').textContent = tr.deny;
  }

  document.getElementById("cardCTitle").textContent = tr.cardCTitle;
  document.getElementById("cardCDesc").textContent = tr.cardCDesc;
  const btnSave = document.getElementById("btnSave");
  if (!btnSave.disabled) btnSave.textContent = tr.btnSave;
  updateKeywordPreview();
}

function joinToolFile(dirStr, filename) {
  const clean = (dirStr || "").replace(/[\\/]+$/, "");
  if (!clean) return filename;
  const sep = clean.includes("\\") ? "\\" : "/";
  return clean + sep + filename;
}

function getEffectiveToolDir(tool) {
  const custom = (appState.custom_dirs && appState.custom_dirs[tool] || "").trim();
  if (custom) return custom;
  return (appState.default_dirs && appState.default_dirs[tool]) || "";
}

function renderSyncBadgeAndPaths() {
  const tr = t();
  const names = [];
  if (appState.bindings.antigravity.enabled) names.push("Antigravity");
  if (appState.bindings.opencode.enabled) names.push("OpenCode");
  if (appState.bindings.codex.enabled) names.push("Codex");

  const badge = document.getElementById("syncBadge");
  badge.textContent = names.length > 0 ? `${names.join(" + ")} ${tr.syncSuffix}` : tr.noSync;
  document.getElementById("demoBadge").style.display = appState.demo ? "inline-block" : "none";

  const profileMap = new Map(appState.profiles.map(p => [p.id, p.name]));
  const toolsMeta = [
    { key: "antigravity", label: "Antigravity", path: joinToolFile(getEffectiveToolDir("antigravity"), ".geminiignore") },
    { key: "opencode", label: "OpenCode", path: joinToolFile(getEffectiveToolDir("opencode"), "opencode.json") },
    { key: "codex", label: "Codex", path: joinToolFile(getEffectiveToolDir("codex"), "AGENTS.md") }
  ];

  const lines = toolsMeta.map(tm => {
    const b = appState.bindings[tm.key];
    const pName = b.enabled ? (profileMap.get(b.profile_id) || "-") : tr.disabledText;
    return `• <strong>${escapeHtml(tm.label)}</strong>: <code>${escapeHtml(pName)}</code> — <code>${escapeHtml(tm.path)}</code>`;
  });
  document.getElementById("pathsNote").innerHTML = `${escapeHtml(tr.syncTargetsHeader)}<br>${lines.join("<br>")}`;
}

function renderProfilesAndBindings() {
  const tr = t();
  const active = getActiveProfile();
  const activeSel = document.getElementById("activeProfileSelect");
  activeSel.innerHTML = appState.profiles
    .map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
    .join("");
  if (active) activeSel.value = active.id;

  document.getElementById("btnDelProfile").disabled = appState.profiles.length <= 1;

  const defaultSubs = {
    antigravity: ".geminiignore & GEMINI.md",
    opencode: "opencode.json",
    codex: "AGENTS.md & config.toml"
  };

  for (const tool of ["antigravity", "opencode", "codex"]) {
    const b = appState.bindings[tool];
    const chk = document.getElementById("chk-" + tool);
    const sel = document.getElementById("bindSel-" + tool);
    const card = document.getElementById("bindCard-" + tool);
    const sub = document.getElementById("bindSub-" + tool);
    const btnCustom = document.getElementById("btnCustomDir-" + tool);
    const inpCustom = document.getElementById("customDirInput-" + tool);
    const btnBrowse = document.getElementById("btnBrowseDir-" + tool);
    const btnReset = document.getElementById("btnResetDir-" + tool);

    chk.checked = !!b.enabled;
    card.classList.toggle("disabled", !b.enabled);

    sel.innerHTML = appState.profiles
      .map(p => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
      .join("");
    sel.value = b.profile_id;
    sel.disabled = !b.enabled;

    const customDir = (appState.custom_dirs && appState.custom_dirs[tool]) || "";
    const defDir = (appState.default_dirs && appState.default_dirs[tool]) || "";
    if (customDir) {
      sub.textContent = `[${tr.customPathTag}] ${customDir}`;
      btnCustom.classList.add("active");
    } else {
      sub.textContent = defDir ? `${defDir} (${defaultSubs[tool]})` : defaultSubs[tool];
      btnCustom.classList.remove("active");
    }
    btnCustom.textContent = tr.customPathBtn;
    btnCustom.title = tr.customPathTitle;
    inpCustom.placeholder = defDir || tr.customPathTitle;
    if (document.activeElement !== inpCustom) {
      inpCustom.value = customDir;
    }
    btnBrowse.title = tr.browseDirTitle;
    btnReset.textContent = tr.resetDirBtn;
    btnReset.disabled = !customDir;
  }
}

function render() {
  renderStaticTexts();
  renderProfilesAndBindings();
  renderSyncBadgeAndPaths();

  const tr = t();
  const profile = getActiveProfile();
  if (!profile) return;

  document.getElementById("folderCount").textContent = String(profile.folders.length);
  document.getElementById("keywordCount").textContent = String(profile.keywords.length);

  const fBox = document.getElementById("folderList");
  if (profile.folders.length === 0) {
    fBox.innerHTML = `<div class="empty-hint">${escapeHtml(tr.emptyFolders)}</div>`;
  } else {
    fBox.innerHTML = profile.folders.map((f, idx) => `
      <div class="item-row">
        <div class="item-main">
          <div class="item-title">📁 ${escapeHtml(f)}</div>
          <div class="item-sub">${escapeHtml(tr.rulePrefix)}${escapeHtml(f)}/**</div>
        </div>
        <button class="btn-danger-sm" onclick="removeFolder(${idx})">${escapeHtml(tr.remove)}</button>
      </div>
    `).join("");
  }

  const kBox = document.getElementById("keywordList");
  if (profile.keywords.length === 0) {
    kBox.innerHTML = `<div class="empty-hint" style="width:100%;">${escapeHtml(tr.emptyKeywords)}</div>`;
  } else {
    kBox.innerHTML = profile.keywords.map((kw, idx) => {
      const vars = computeVariants(kw);
      const titleTip = tr.variantTooltip + vars.join(" / ");
      return `
        <span class="kw-tag" title="${escapeHtml(titleTip)}">
          <span class="kw-tag-text">🔑 ${escapeHtml(kw)}</span>
          <span class="kw-tag-meta">(${vars.length})</span>
          <button class="kw-tag-remove" aria-label="${escapeHtml(tr.remove)} ${escapeHtml(kw)}" onclick="removeKeyword(${idx})">✕</button>
        </span>
      `;
    }).join("");
  }

  for (const key of ["bash", "write_edit", "web_fetch"]) {
    const seg = document.getElementById("seg-" + key);
    const cur = profile.permissions[key] || "allow";
    seg.querySelectorAll("button").forEach(btn => {
      btn.className = "";
      if (btn.dataset.val === cur) {
        btn.className = "active-" + cur;
      }
    });
  }
}

function escapeHtml(str) {
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function selectActiveProfile(pid) {
  appState.active_profile_id = pid;
  toggleRenameBar(false);
  render();
}

function createNewProfile() {
  const tr = t();
  const nextNum = appState.profiles.length + 1;
  const newId = "profile-" + Date.now();
  appState.profiles.push({
    id: newId,
    name: `${tr.newProfilePrefix} ${nextNum}`,
    folders: [],
    keywords: [],
    permissions: { bash: "ask", write_edit: "allow", web_fetch: "allow" }
  });
  appState.active_profile_id = newId;
  toggleRenameBar(false);
  render();
}

function duplicateCurrentProfile() {
  const cur = getActiveProfile();
  if (!cur) return;
  const tr = t();
  const newId = "profile-" + Date.now();
  appState.profiles.push({
    id: newId,
    name: `${cur.name} (${tr.copySuffix})`,
    folders: [...cur.folders],
    keywords: [...cur.keywords],
    permissions: { ...cur.permissions }
  });
  appState.active_profile_id = newId;
  toggleRenameBar(false);
  render();
}

function toggleRenameBar(forceState) {
  const bar = document.getElementById("renameBar");
  const shouldOpen = typeof forceState === "boolean" ? forceState : !bar.classList.contains("open");
  bar.classList.toggle("open", shouldOpen);
  if (shouldOpen) {
    const cur = getActiveProfile();
    const inp = document.getElementById("renameInput");
    inp.value = cur ? cur.name : "";
    inp.focus();
    inp.select();
  }
}

function confirmRenameProfile() {
  const cur = getActiveProfile();
  const val = document.getElementById("renameInput").value.trim();
  if (cur && val) {
    cur.name = val;
  }
  toggleRenameBar(false);
  render();
}

function deleteCurrentProfile() {
  if (appState.profiles.length <= 1) return;
  const curId = appState.active_profile_id;
  appState.profiles = appState.profiles.filter(p => p.id !== curId);
  const fallbackId = appState.profiles[0].id;
  appState.active_profile_id = fallbackId;
  for (const tool of ["antigravity", "opencode", "codex"]) {
    if (appState.bindings[tool].profile_id === curId) {
      appState.bindings[tool].profile_id = fallbackId;
    }
  }
  toggleRenameBar(false);
  render();
}

function toggleCustomDir(tool) {
  const panel = document.getElementById("customDirPanel-" + tool);
  panel.classList.toggle("open");
}

function setCustomDir(tool, val) {
  if (!appState.custom_dirs) appState.custom_dirs = { antigravity: "", opencode: "", codex: "" };
  appState.custom_dirs[tool] = val.trim();
  const btnReset = document.getElementById("btnResetDir-" + tool);
  if (btnReset) btnReset.disabled = !appState.custom_dirs[tool];
  renderProfilesAndBindings();
  renderSyncBadgeAndPaths();
}

function resetCustomDir(tool) {
  if (!appState.custom_dirs) appState.custom_dirs = { antigravity: "", opencode: "", codex: "" };
  appState.custom_dirs[tool] = "";
  const inp = document.getElementById("customDirInput-" + tool);
  if (inp) inp.value = "";
  renderProfilesAndBindings();
  renderSyncBadgeAndPaths();
}

async function browseCustomDir(tool) {
  const tr = t();
  const btn = document.getElementById("btnBrowseDir-" + tool);
  btn.disabled = true;
  try {
    const res = await fetch("/api/browse", { method: "POST" });
    const data = await res.json();
    if (data.path) {
      setCustomDir(tool, data.path);
    }
  } catch (e) {
    showToast(tr.browseErrPrefix + e, false);
  } finally {
    btn.disabled = false;
  }
}

function setToolEnabled(tool, enabled) {
  appState.bindings[tool].enabled = !!enabled;
  render();
}

function setToolProfile(tool, profileId) {
  appState.bindings[tool].profile_id = profileId;
  render();
}

function applyCurrentProfileToAllTools() {
  const cur = getActiveProfile();
  if (!cur) return;
  for (const tool of ["antigravity", "opencode", "codex"]) {
    appState.bindings[tool].enabled = true;
    appState.bindings[tool].profile_id = cur.id;
  }
  render();
}

function setPerm(key, val) {
  const profile = getActiveProfile();
  if (!profile) return;
  profile.permissions[key] = val;
  render();
}

function removeFolder(idx) {
  const profile = getActiveProfile();
  if (!profile) return;
  profile.folders.splice(idx, 1);
  render();
}

function removeKeyword(idx) {
  const profile = getActiveProfile();
  if (!profile) return;
  profile.keywords.splice(idx, 1);
  render();
}

function addFolderPath(raw) {
  const profile = getActiveProfile();
  if (!profile) return;
  const norm = raw.trim().replace(/\\/g, "/").replace(/\/+$/, "");
  if (!norm) return;
  if (!profile.folders.some(f => f.toLowerCase() === norm.toLowerCase())) {
    profile.folders.push(norm);
    render();
  }
}

function addManualFolder() {
  const input = document.getElementById("manualFolderInput");
  if (input.value.trim()) {
    addFolderPath(input.value);
    input.value = "";
  }
}

function addKeyword() {
  const profile = getActiveProfile();
  if (!profile) return;
  const input = document.getElementById("keywordInput");
  const kw = input.value.trim();
  if (!kw) return;
  if (!profile.keywords.some(k => k.toLowerCase() === kw.toLowerCase())) {
    profile.keywords.push(kw);
    render();
  }
  input.value = "";
  updateKeywordPreview();
}

async function pickFolder() {
  const tr = t();
  const btn = document.getElementById("btnPickFolder");
  btn.disabled = true;
  btn.textContent = tr.waitingBrowse;
  try {
    const res = await fetch("/api/browse", { method: "POST" });
    const data = await res.json();
    if (data.path) {
      addFolderPath(data.path);
    }
  } catch (e) {
    showToast(tr.browseErrPrefix + e, false);
  } finally {
    btn.disabled = false;
    btn.textContent = t().btnPickFolder;
  }
}

async function saveAndExit() {
  const tr = t();
  const btn = document.getElementById("btnSave");
  btn.disabled = true;
  btn.textContent = tr.btnSaving;
  try {
    const payload = {
      active_profile_id: appState.active_profile_id,
      profiles: appState.profiles,
      bindings: appState.bindings,
      custom_dirs: appState.custom_dirs
    };
    const res = await fetch("/api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(data.error || "Save failed");
    }
    if (data.demo) {
      showToast(tr.saveDemoMsg, true);
      btn.disabled = false;
      btn.textContent = tr.btnSave;
      return;
    }
    const toolsText = (data.synced_tools || []).join(", ") || "-";
    showToast(tr.saveOkMsg(escapeHtml(data.backup_dir), escapeHtml(toolsText)), true);
    btn.textContent = tr.btnSaved;
  } catch (e) {
    showToast(tr.saveErrPrefix + e.message, false);
    btn.disabled = false;
    btn.textContent = t().btnSave;
  }
}

function exportProfiles() {
  const payload = {
    active_profile_id: appState.active_profile_id,
    profiles: appState.profiles,
    bindings: appState.bindings,
    custom_dirs: appState.custom_dirs
  };
  const blob = new Blob([JSON.stringify(payload, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "privacy-guard-profiles.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function triggerImport() {
  const inp = document.getElementById("importFileInput");
  inp.value = "";
  inp.click();
}

function handleImportFile(event) {
  const tr = t();
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const parsed = JSON.parse(String(reader.result || ""));
      if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.profiles) || parsed.profiles.length === 0 || !parsed.bindings || typeof parsed.bindings !== "object") {
        throw new Error(tr.invalidJsonErr);
      }
      const normalizedProfiles = parsed.profiles.map((p, idx) => {
        if (!p || typeof p !== "object") throw new Error(tr.invalidJsonErr);
        const perms = p.permissions && typeof p.permissions === "object" ? p.permissions : {};
        return {
          id: String(p.id || `profile-${idx + 1}`),
          name: String(p.name || `Profile ${idx + 1}`),
          folders: Array.isArray(p.folders) ? p.folders.map(x => String(x)) : [],
          keywords: Array.isArray(p.keywords) ? p.keywords.map(x => (x && typeof x === "object" ? String(x.keyword || "") : String(x))).filter(Boolean) : [],
          permissions: {
            bash: ["allow", "ask", "deny"].includes(perms.bash) ? perms.bash : "ask",
            write_edit: ["allow", "ask", "deny"].includes(perms.write_edit) ? perms.write_edit : "allow",
            web_fetch: ["allow", "ask", "deny"].includes(perms.web_fetch) ? perms.web_fetch : "allow"
          }
        };
      });
      if (!window.confirm(tr.importConfirm(normalizedProfiles.length))) {
        return;
      }
      const validIds = new Set(normalizedProfiles.map(p => p.id));
      const nextActive = validIds.has(parsed.active_profile_id) ? parsed.active_profile_id : normalizedProfiles[0].id;
      const nextBindings = {};
      for (const tool of ["antigravity", "opencode", "codex"]) {
        const b = parsed.bindings[tool] && typeof parsed.bindings[tool] === "object" ? parsed.bindings[tool] : {};
        const pid = validIds.has(b.profile_id) ? b.profile_id : nextActive;
        nextBindings[tool] = { enabled: b.enabled !== false, profile_id: pid };
      }
      appState.active_profile_id = nextActive;
      appState.profiles = normalizedProfiles;
      appState.bindings = nextBindings;
      if (parsed.custom_dirs && typeof parsed.custom_dirs === "object") {
        appState.custom_dirs = {
          antigravity: String(parsed.custom_dirs.antigravity || "").trim(),
          opencode: String(parsed.custom_dirs.opencode || "").trim(),
          codex: String(parsed.custom_dirs.codex || "").trim()
        };
      }
      toggleRenameBar(false);
      render();
      showToast(tr.importOkMsg, true);
    } catch (e) {
      showToast(tr.importErrPrefix + (e.message || String(e)), false);
    }
  };
  reader.readAsText(file, "utf-8");
}

async function shutdownOnly() {
  try {
    await fetch("/api/shutdown", { method: "POST" });
  } catch (_) {}
  showToast(t().shutdownMsg, true);
}

function showToast(html, isOk) {
  const el = document.getElementById("toast");
  el.className = "toast " + (isOk ? "ok" : "err");
  el.innerHTML = html;
}

async function init() {
  try {
    const res = await fetch("/api/state");
    const data = await res.json();
    appState.demo = !!data.demo;
    appState.active_profile_id = data.active_profile_id || "profile-1";
    appState.profiles = data.profiles || appState.profiles;
    appState.bindings = data.bindings || appState.bindings;
    appState.custom_dirs = data.custom_dirs || appState.custom_dirs;
    appState.default_dirs = data.default_dirs || appState.default_dirs;
    appState.files = data.files || {};
    render();
  } catch (e) {
    showToast(t().loadErrPrefix + e, false);
  }
}

applyUiPreferences();
init();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 本機 HTTP 伺服器、Windows 原生資料夾選擇視窗與固定埠啟動
# ---------------------------------------------------------------------------

def write_log(message: str) -> None:
    """將伺服器訊息與錯誤追蹤寫入 server.log（Demo 模式不寫入本機檔案）。"""
    if DEMO_MODE:
        return
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {message}\n"
    try:
        with SERVER_LOG_PATH.open("a", encoding="utf-8") as fp:
            fp.write(line)
    except Exception:
        pass


def browse_folder_dialog() -> str:
    """透過獨立短命子程序在主執行緒呼叫 tkinter.filedialog.askdirectory()，避免 HTTP 工作執行緒卡死。"""
    with _BROWSE_LOCK:
        script = (
            "import tkinter as tk\n"
            "from tkinter import filedialog\n"
            "root = tk.Tk()\n"
            "root.withdraw()\n"
            "root.attributes('-topmost', True)\n"
            "root.update()\n"
            "root.focus_force()\n"
            "selected = filedialog.askdirectory(parent=root, title='Select Folder')\n"
            "print(selected or '', end='')\n"
            "root.destroy()\n"
        )
        try:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            kwargs: dict[str, Any] = {
                "capture_output": True,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "env": env,
                "timeout": 300,
            }
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run([sys.executable, "-c", script], **kwargs)
            if res.returncode != 0 and res.stderr.strip():
                write_log(f"資料夾選擇子程序錯誤 (rc={res.returncode})：{res.stderr.strip()}")
            return (res.stdout or "").strip()
        except Exception:
            write_log("開啟資料夾選擇視窗失敗：\n" + traceback.format_exc())
            return ""


def is_port_listening(port: int) -> bool:
    """檢查本機指定連接埠是否已有伺服器在監聽。"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _parse_port_arg() -> int:
    for idx, arg in enumerate(sys.argv):
        if arg == "--port" and idx + 1 < len(sys.argv):
            try:
                return int(sys.argv[idx + 1])
            except ValueError:
                pass
        if arg.startswith("--port="):
            try:
                return int(arg.split("=", 1)[1])
            except ValueError:
                pass
    return 0 if DEMO_MODE else DEFAULT_PORT


def run_server() -> int:
    """啟動 ThreadingHTTPServer（正常模式固定綁定 18888；若已在執行則直接沿用）。"""
    target_port = _parse_port_arg()
    if target_port > 0 and is_port_listening(target_port):
        url = f"http://127.0.0.1:{target_port}/"
        if not DEMO_MODE:
            LAST_URL_PATH.write_text(url, encoding="utf-8")
            write_log(f"連接埠 {target_port} 已有伺服器在執行，直接沿用 {url}")
        print(f"[Privacy Guard] 本機設定面板已在執行：{url}", flush=True)
        return 0

    server_ref: list[ThreadingHTTPServer] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, code: int, data: Any) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/state":
                try:
                    self._send_json(200, load_current_state())
                except Exception as exc:
                    write_log("讀取 /api/state 失敗：\n" + traceback.format_exc())
                    self._send_json(500, {"error": str(exc)})
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            if self.path in ("/api/browse", "/api/pick-folder"):
                selected = "C:/Users/YourName/Private" if DEMO_MODE else browse_folder_dialog()
                self._send_json(200, {"path": selected})
            elif self.path == "/api/save":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length)
                    payload = json.loads(raw.decode("utf-8"))
                    result = save_state(payload)
                    self._send_json(200, result)
                    if not DEMO_MODE:
                        write_log("設定已儲存並套用，準備關閉伺服器。")
                        if server_ref:
                            threading.Timer(0.8, server_ref[0].shutdown).start()
                except Exception as exc:
                    write_log("儲存 /api/save 失敗：\n" + traceback.format_exc())
                    self._send_json(400, {"ok": False, "error": str(exc)})
            elif self.path == "/api/shutdown":
                self._send_json(200, {"ok": True})
                write_log("使用者手動關閉面板，準備關閉伺服器。")
                if server_ref:
                    threading.Timer(0.3, server_ref[0].shutdown).start()
            else:
                self.send_error(404)

    try:
        server = ThreadingHTTPServer(("127.0.0.1", target_port), Handler)
        server_ref.append(server)
        actual_port = server.server_address[1]
        url = f"http://127.0.0.1:{actual_port}/"
        if not DEMO_MODE:
            LAST_URL_PATH.write_text(url, encoding="utf-8")
            write_log(f"伺服器已啟動於 {url} (PID={os.getpid()})")
        print(f"[Privacy Guard] 本機設定面板已啟動：{url}", flush=True)

        server.serve_forever()
    except KeyboardInterrupt:
        write_log("收到 KeyboardInterrupt，結束伺服器。")
    except Exception:
        write_log("伺服器執行發生未預期錯誤：\n" + traceback.format_exc())
        return 1
    finally:
        if server_ref:
            try:
                server_ref[0].server_close()
            except Exception:
                pass
        if not DEMO_MODE:
            write_log("本機伺服器已安全關閉。")
    return 0


def spawn_detached() -> int:
    """以 CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS 與 close_fds=True 在背景獨立啟動。"""
    import time

    LAST_URL_PATH.unlink(missing_ok=True)
    creationflags = 0
    if os.name == "nt":
        creationflags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )

    log_fp = SERVER_LOG_PATH.open("a", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--serve"],
            stdin=subprocess.DEVNULL,
            stdout=log_fp,
            stderr=log_fp,
            creationflags=creationflags,
            close_fds=True,
        )
    finally:
        log_fp.close()

    for _ in range(30):
        if LAST_URL_PATH.exists():
            url = LAST_URL_PATH.read_text(encoding="utf-8").strip()
            if url:
                print(f"PID={proc.pid}", flush=True)
                print(f"URL={url}", flush=True)
                return 0
        time.sleep(0.2)

    print("啟動逾時，請查看 server.log", file=sys.stderr, flush=True)
    return 1


def main() -> int:
    if "--detach" in sys.argv:
        return spawn_detached()
    return run_server()


if __name__ == "__main__":
    sys.exit(main())
