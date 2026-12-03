# 🛡️ Agent Privacy Guard

[![Latest Release](https://img.shields.io/github/v/release/imAdog231/agent-privacy-guard?style=flat-square)](https://github.com/imAdog231/agent-privacy-guard/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?style=flat-square)](https://github.com/imAdog231/agent-privacy-guard)

> **Stop hand-editing config files.** A clean, one-click visual dashboard to manage privacy & permissions for Antigravity, OpenCode, and Codex.

[English](#english) | [简体中文](#简体中文) | [繁體中文](#繁體中文)

[Download Latest Release](https://github.com/imAdog231/agent-privacy-guard/releases/latest) · [Changelog](CHANGELOG.md)

---

<a id="english"></a>
## English

![Privacy Guard demo in English with the Linear dark theme](./assets/preview-en.png)

**A clean, visual privacy & permission dashboard for AI coding agents — simple, effortless, and zero manual config editing.**

Manage folder rules, sensitive keywords, and tool permissions for Antigravity, OpenCode, and OpenAI Codex CLI without hunting down file paths or hand-editing JSON/TOML files.

- 👁️ **100% Visual**: Point and click to manage folder rules, keywords, and permissions at a glance.
- ⚡ **Simple & One-Click Sync**: Configure once and sync across Antigravity, OpenCode, and Codex effortlessly.
- 🧩 **Convenient & Out-of-the-Box**: Switch profiles in seconds, export/import backups, and run locally with zero external dependencies.

> [!NOTE]
> The dashboard runs locally on the Python standard library and HTML/CSS/JS. It configures each agent’s own controls; prompts and tool permissions do not block every path to a file.

### ✨ Key Features
- **Multi-Profile & Per-Tool Independent Binding (`profiles.json`)**:
  - Create, duplicate, rename, and delete rule profiles (e.g., *Default* vs. *Work Strict*).
  - **Export / Import (`.json`)**: One-click export of all profiles and tool bindings, or import `.json` backups with validation and confirmation prompt.
  - Independently enable/disable sync and assign a profile per tool (**Antigravity**, **OpenCode**, **Codex**), or click **Apply Current Profile to All 3 Tools**.
- **Cross-Tool Config Sync with Automatic Backups**:
  - **Antigravity**: Writes ignore patterns to `~/.gemini/.geminiignore` and guidance to `~/.gemini/GEMINI.md`, preserving unmanaged rules. Shell, editing, and network switches write guidance only.
  - **OpenCode**: Merges tool-enforced permissions in `~/.config/opencode/opencode.json`. Read/edit rules do not cover every search or shell operation; `webfetch` does not control all networking. JSONC or edits conflicting with managed permissions stop the save.
  - **Codex**: Folder, keyword, and shell rules in `~/.codex/AGENTS.md` are guidance only. Denying edits selects a read-only sandbox; denying network access can tighten workspace sandbox networking in `~/.codex/config.toml`. These switches cannot disable shell or web search. `Allow` does not loosen existing Codex restrictions.
  - New installations require opting in to sync. The panel validates the plan and lists the changed files before applying. Changed files are backed up under `~/.gemini/privacy-guard-backups/` with a restore manifest. If a write fails, prior changes are rolled back where the files have not changed externally.
- **Modern Offline-First UI**:
  - **3 Languages**: English / 简体中文 / 繁體中文 (auto-detected & persisted in `localStorage`).
  - **4 Themes**: Linear Dark, Notion Light, Frosted Glass, and Terminal.
  - **Layout Switcher**: Two-column dashboard or classic single-column view.
  - **Tag Cloud**: Compact horizontal keyword badges with auto-generated case variants.
- **Windows-Native Ergonomics**:
  - Native Windows folder picker executed in an isolated short-lived subprocess so the UI server never blocks.
  - The Windows task (`PrivacyGuardOpenChrome`) opens the authenticated local panel in your default browser.
- **Safe Demo Mode**: Run `python skills/privacy-guard/ui.py --demo` to preview the UI with sample data without touching real config files.

### 🚀 One-Click Installation (Windows)
**Requires Python 3.11+ with tkinter.** Close any older panel before upgrading. v3 reuses your shared v2 profiles in `%LOCALAPPDATA%\AgentPrivacyGuard`. If no shared profile exists, the launcher uses its own v1 profile; copies in other skill directories are preserved.

1. Download **Source code (zip)** from the [latest release](https://github.com/imAdog231/agent-privacy-guard/releases/latest) and extract the whole archive.
2. Double-click **`install.bat`** and choose your target(s):
   - `[1]` Antigravity (`~/.gemini/skills/privacy-guard/`, `~/.gemini/config/skills/privacy-guard/`, `~/.gemini/workflows/privacy-guard.md`)
   - `[2]` OpenCode (`~/.config/opencode/skills/privacy-guard/`)
   - `[3]` Codex (`~/.codex/skills/privacy-guard/`)
   - `[4]` All of the above
3. The installer attempts to register `PrivacyGuardOpenChrome`. If registration fails, use `launch.bat` from the installed skill directory.
4. Type `/privacy-guard` in Antigravity or double-click `launch.bat` to open the authenticated panel.

### 🛠️ Manual Installation
- **Antigravity**: Copy `skills/privacy-guard/*` into `%USERPROFILE%\.gemini\skills\privacy-guard\` (and `SKILL.md` into `%USERPROFILE%\.gemini\config\skills\privacy-guard\`), and copy `workflows/privacy-guard.md` into `%USERPROFILE%\.gemini\workflows\`.
- **OpenCode**: Copy `skills/privacy-guard/*` into `%USERPROFILE%\.config\opencode\skills\privacy-guard\`.
- **Codex**: Copy `skills/privacy-guard/*` into `%USERPROFILE%\.codex\skills\privacy-guard\`.

### 🧹 Uninstall
Double-click **`uninstall.bat`** to remove the installed skill files, workflow, and `PrivacyGuardOpenChrome` scheduled task. Your profiles, applied settings, and backups stay in place; uninstalling does not undo applied rules.

### Troubleshooting and recovery
- **Session expired or port `18888` is busy:** Use `launch.bat`. It reopens a verified session on its actual port, or tries `18888` through `18899` in order for a new session. If none is available, see `%LOCALAPPDATA%\AgentPrivacyGuard\server.log` and retry once a port is free. Uninstall only requests shutdown from a verified session.
- **OpenCode JSONC or a permission conflict:** Leave your file in place. Disable OpenCode sync to apply your other tools, or review the reported conflict before trying again. No part of a rejected plan is applied.
- **Restore an earlier setup:** Open the backup folder shown after applying, or browse `~/.gemini/privacy-guard-backups/`. In `manifest.json`, `target` is the original path and `original` is the backup filename. Compare the backup with any newer edits before restoring it. `original: null` means the target did not exist before that save.

---

<a id="简体中文"></a>
## 简体中文

![Privacy Guard 简体中文演示面板，使用 Notion 极简白主题](./assets/preview-zh-cn.png)

**专为 AI 编程助手打造的「可视化」隐私与权限管理面板——简单、好用、免手写配置文件。**

管理 Antigravity、OpenCode 与 OpenAI Codex CLI 的隐私规则，不用再去翻文件路径或手改 JSON/TOML。打开面板点几下鼠标，就能轻松管好敏感目录、关键词与工具权限。

- 👁️ **完全可视化**：告别繁琐配置文件，目录规则、敏感关键词与权限开关一目了然。
- ⚡ **简单好用**：一份规则一键同步到三个 AI 工具，省去重复配置的麻烦。
- 🧩 **方便省事**：支持多组配置快速切换与导出导入，双击脚本即可开箱即用，纯本地运行无负担。

> [!NOTE]
> 面板使用 Python 标准库和 HTML/CSS/JS 在本地运行。它管理各工具自身的配置；提示和工具权限不能阻止所有文件访问。

### ✨ 功能特性
- **多配置文件（Multi-Profile）与三工具独立绑定（`profiles.json`）**：
  - 支持新建、复制、重命名与删除多组规则配置文件。
  - **导出 / 导入（`.json`）**：一键将所有配置文件与三工具绑定导出为 `.json`，或导入校验后的配置文件（导入前带确认提示）。
  - 可分别为 **Antigravity**、**OpenCode**、**Codex** 开关同步并指定绑定的配置文件，或一键全部应用当前配置。
- **跨工具配置同步与自动备份**：
  - **Antigravity**：在 `~/.gemini/.geminiignore` 写入忽略规则，在 `~/.gemini/GEMINI.md` 写入提示，保留标记区块外的自定义规则。终端、编辑和网络开关仅生成提示规则。
  - **OpenCode**：合并 `~/.config/opencode/opencode.json` 中由工具强制执行的权限。读取和编辑规则不能涵盖所有搜索或终端操作；`webfetch` 不控制全部网络连接。发现 JSONC 或托管权限冲突时停止应用。
  - **Codex**：`~/.codex/AGENTS.md` 中的文件夹、关键字和终端规则仅为提示，不会强制阻止访问。禁止编辑会选择只读沙箱；禁止网络可收紧 `~/.codex/config.toml` 的工作区沙箱网络设置。这些开关不能禁用终端或网页搜索；选择「允许」不会解除已有的限制。
  - 全新安装需自行启用同步。应用前会验证全部改动并列出文件；将修改的原文件与恢复清单会备份至 `~/.gemini/privacy-guard-backups/`。中途失败时，未被外部修改的文件会恢复。
- **离线可用高质感界面**：
  - **三种界面语言**：英语、简体中文和繁体中文。自动检测语言，并使用 `localStorage` 记住选择。
  - **4 套主题**：Linear 质感黑、Notion 极简白、磨砂毛玻璃、终端风格。
  - **布局切换**：支持双栏仪表板与经典单栏视图。
  - **关键字标签云**：横向流动 Badge 展示关键字与自动大小写变体数量。
- **Windows 原生体验优化**：
  - 通过独立短命 Python 子进程调用 `tkinter` 原生文件夹选择窗口，避免 HTTP 线程阻塞。
  - Windows 交互式计划任务 `PrivacyGuardOpenChrome` 会在默认浏览器打开有会话验证的本地面板。
- **安全演示模式（Demo Mode）**：运行 `python skills/privacy-guard/ui.py --demo` 即可使用演示数据预览界面，不会读取或改动真实配置文件。

### 🚀 一键安装（Windows）
**需要 Python 3.11 或更高版本，并包含 tkinter。** 升级前请关闭旧版面板。v3 会沿用 `%LOCALAPPDATA%\AgentPrivacyGuard` 下的 v2 共享配置。如果没有共享配置，会沿用当前启动器目录的 v1 配置；其他技能目录的旧文件会保留。

1. 从[最新版本](https://github.com/imAdog231/agent-privacy-guard/releases/latest)下载 **Source code (zip)** 并完整解压。
2. 双击 **`install.bat`** 并选择安装目标：
   - `[1]` Antigravity（`~/.gemini/skills/` 与 `~/.gemini/workflows/`）
   - `[2]` OpenCode（`~/.config/opencode/skills/`）
   - `[3]` Codex（`~/.codex/skills/`）
   - `[4]` 全部安装
3. 安装程序会尝试注册交互式计划任务 `PrivacyGuardOpenChrome`。若注册失败，请使用已安装技能目录中的 `launch.bat`。
4. 在 Antigravity 中输入 `/privacy-guard`，或双击 `launch.bat` 打开面板。

### 🛠️ 手动安装
- **Antigravity**：将 `skills/privacy-guard/*` 复制到 `%USERPROFILE%\.gemini\skills\privacy-guard\`（并将 `SKILL.md` 复制到 `%USERPROFILE%\.gemini\config\skills\privacy-guard\`），再将 `workflows/privacy-guard.md` 复制到 `%USERPROFILE%\.gemini\workflows\`。
- **OpenCode**：将 `skills/privacy-guard/*` 复制到 `%USERPROFILE%\.config\opencode\skills\privacy-guard\`。
- **Codex**：将 `skills/privacy-guard/*` 复制到 `%USERPROFILE%\.codex\skills\privacy-guard\`。

### 🧹 卸载
双击 **`uninstall.bat`** 可移除 Skill、Workflow 和 `PrivacyGuardOpenChrome` 计划任务。配置文件、已应用的规则和备份会保留；卸载不会撤销已应用的规则。

### 故障排查与恢复
- **会话过期或 `18888` 已被占用：** 使用 `launch.bat`。启动器会在实际端口重新打开已验证的会话；新建会话时则依次尝试 `18888` 至 `18899`。如果全部不可用，请查看 `%LOCALAPPDATA%\AgentPrivacyGuard\server.log`，待有空闲端口后重试。卸载只会向通过身份验证的面板发送关闭请求。
- **OpenCode 使用 JSONC 或发生权限冲突：** 保留原文件。可先关闭 OpenCode 同步，再应用其他工具的设置；也可查看冲突后重试。验证失败的变更不会应用。
- **需要恢复旧配置：** 打开应用后显示的备份目录，或到 `~/.gemini/privacy-guard-backups/` 找到对应批次。`manifest.json` 的 `target` 是原路径，`original` 是备份文件名；恢复前请与当前文件比较。`original: null` 表示该文件在保存前不存在。

---

<a id="繁體中文"></a>
## 繁體中文

![Privacy Guard 繁體中文展示面板，使用霧面毛玻璃主題](./assets/preview-zh-tw.png)

**專為 AI 編程助手打造的「可視化」隱私與權限管理面板——簡單、好用、免手寫設定檔。**

管理 Antigravity、OpenCode 與 OpenAI Codex CLI 的隱私規則，不用再去翻資料夾路徑或手改 JSON/TOML。打開面板點幾下滑鼠，就能輕鬆管好敏感資料夾、關鍵字與工具權限。

- 👁️ **完全可視化**：告別繁瑣設定檔，資料夾規則、敏感關鍵字與權限開關一目了然。
- ⚡ **簡單好用**：一份規則一鍵同步到三個 AI 工具，省去重複設定的麻煩。
- 🧩 **方便省事**：支援多組設定檔快速切換與匯出匯入，雙擊腳本就能開箱即用，純本機運行無負擔。

> [!NOTE]
> 面板使用 Python 標準函式庫與 HTML/CSS/JS 在本機執行。它管理各工具本身的設定；提示與工具權限無法封鎖所有檔案存取途徑。

### ✨ 功能特色
- **多設定檔（Multi-Profile）與三工具獨立綁定（`profiles.json`）**：
  - 支援新增、複製、重命名與刪除多組規則設定檔。
  - **匯出 / 匯入（`.json`）**：一鍵將所有設定檔與三工具綁定匯出為 `.json`，或匯入驗證後的設定檔（匯入前具確認提示）。
  - 可分別為 **Antigravity**、**OpenCode**、**Codex** 開關同步並指定綁定的設定檔，或一鍵「三個軟體全部套用目前設定檔」。
- **跨工具設定同步與自動備份**：
  - **Antigravity**：在 `~/.gemini/.geminiignore` 寫入忽略規則，在 `~/.gemini/GEMINI.md` 寫入提示，保留標記區塊外的自訂規則。終端機、編輯與網路開關僅產生提示規則。
  - **OpenCode**：合併 `~/.config/opencode/opencode.json` 中由工具強制執行的權限。讀取與編輯規則無法涵蓋所有搜尋或終端機操作；`webfetch` 不控制所有網路連線。偵測到 JSONC 或受管權限衝突時停止套用。
  - **Codex**：`~/.codex/AGENTS.md` 中的資料夾、關鍵字與終端機規則僅為提示，不會強制封鎖。禁止編輯會選用唯讀沙箱；禁止網路可收緊 `~/.codex/config.toml` 的工作區沙箱網路設定。這些開關不能停用終端機或網頁搜尋；選「允許」不會解除既有的限制。
  - 全新安裝需自行啟用同步。套用前會驗證整批變更並列出檔案；要變更的原檔與回復清單會備份至 `~/.gemini/privacy-guard-backups/`。中途失敗時，未被外部變更的檔案會回復。
- **高質感離線可用介面**：
  - **三種介面語言**：英文、簡體中文與繁體中文。自動偵測語言，並透過 `localStorage` 記住選擇。
  - **4 套質感主題**：Linear 質感黑、Notion 極簡白、霧面毛玻璃、終端機風格。
  - **版面切換**：支援雙欄儀表板與經典單欄排版。
  - **關鍵字標籤雲**：以橫向流動 Badge 顯示關鍵字與自動大小寫變體數量。
- **Windows 原生體驗最佳化**：
  - 使用獨立短命 Python 子程序執行 `tkinter` 原生資料夾選擇視窗，避免 HTTP 執行緒卡死。
  - Windows 互動式排程任務 `PrivacyGuardOpenChrome` 會在預設瀏覽器開啟有工作階段驗證的本機面板。
- **安全展示模式（Demo Mode）**：執行 `python skills/privacy-guard/ui.py --demo` 即可載入展示假資料預覽介面，不會讀取或修改本機真實設定檔。

### 🚀 一鍵安裝（Windows）
**需要 Python 3.11 以上，並包含 tkinter。** 升級前請先關閉舊版面板。v3 會沿用 `%LOCALAPPDATA%\AgentPrivacyGuard` 的 v2 共用設定檔。若尚無共用設定檔，會沿用當前啟動器所在目錄的 v1 設定；其他技能目錄的舊檔仍會保留。

1. 從[最新版本](https://github.com/imAdog231/agent-privacy-guard/releases/latest)下載 **Source code (zip)**，並完整解壓縮。
2. 雙擊 **`install.bat`** 並選擇安裝目標：
   - `[1]` Antigravity（`~/.gemini/skills/` 與 `~/.gemini/workflows/`）
   - `[2]` OpenCode（`~/.config/opencode/skills/`）
   - `[3]` Codex（`~/.codex/skills/`）
   - `[4]` 全部安裝
3. 安裝程式會嘗試註冊互動式排程 `PrivacyGuardOpenChrome`。若註冊失敗，可直接使用已安裝技能目錄中的 `launch.bat`。
4. 在 Antigravity 輸入 `/privacy-guard`，或雙擊 `launch.bat` 開啟面板。

### 🛠️ 手動安裝
- **Antigravity**：將 `skills/privacy-guard/*` 複製到 `%USERPROFILE%\.gemini\skills\privacy-guard\`（並將 `SKILL.md` 複製到 `%USERPROFILE%\.gemini\config\skills\privacy-guard\`），再將 `workflows/privacy-guard.md` 複製到 `%USERPROFILE%\.gemini\workflows\`。
- **OpenCode**：將 `skills/privacy-guard/*` 複製到 `%USERPROFILE%\.config\opencode\skills\privacy-guard\`。
- **Codex**：將 `skills/privacy-guard/*` 複製到 `%USERPROFILE%\.codex\skills\privacy-guard\`。

### 🧹 移除安裝
雙擊 **`uninstall.bat`** 可移除 Skill、Workflow 與 `PrivacyGuardOpenChrome` 排程。設定檔、已套用的規則與備份會保留；卸載不會撤銷已套用的規則。

### 疑難排解與回復
- **工作階段過期或 `18888` 已被占用：** 使用 `launch.bat`。啟動器會在實際埠號重新開啟已驗證的面板；建立新工作階段時則依序嘗試 `18888` 至 `18899`。若全數不可用，可查看 `%LOCALAPPDATA%\AgentPrivacyGuard\server.log`，等有可用埠號再重試。卸載只會向通過身分驗證的面板送出關閉請求。
- **OpenCode 使用 JSONC 或遇到權限衝突：** 保留原檔。可先停用 OpenCode 同步，讓其他工具照常套用；也可以檢查畫面顯示的衝突再重試。驗證未通過的變更不會套用。
- **需要回復舊設定：** 開啟套用後顯示的備份目錄，或到 `~/.gemini/privacy-guard-backups/` 找對應批次。`manifest.json` 的 `target` 是原本的路徑，`original` 是備份檔名；回復前請和目前的檔案比對，以免蓋掉新版編輯。`original: null` 代表該檔案在儲存前不存在。

---

## License
[MIT](./LICENSE)
