# 🛡️ Agent Privacy Guard

**[English](#english) | [繁體中文](#繁體中文) | [简体中文](#简体中文)**

![Privacy Guard Console](./assets/preview.png)

---

<a id="english"></a>
## English

**Agent Privacy Guard** is a zero-dependency local visual web console (Python stdlib + pure HTML/CSS/JS) for centrally managing blocked folders, case-variant keyword masks, and AI tool execution permissions across **Antigravity**, **OpenCode**, and **OpenAI Codex CLI**.

### ✨ Key Features
- **Multi-Profile & Per-Tool Independent Binding (`profiles.json`)**:
  - Create, duplicate, rename, and delete rule profiles (e.g., *Default* vs. *Work Strict*).
  - **Export / Import (`.json`)**: One-click export of all profiles and tool bindings, or import `.json` backups with validation and confirmation prompt.
  - Independently enable/disable sync and assign a profile per tool (**Antigravity**, **OpenCode**, **Codex**), or click **Apply Current Profile to All 3 Tools**.
- **Cross-Tool Config Sync with Automatic Backups**:
  - **Antigravity**: `~/.gemini/.geminiignore` & `~/.gemini/GEMINI.md` (preserves unmanaged user rules).
  - **OpenCode**: `~/.config/opencode/opencode.json` (preserves `provider`, `plugin`, `mcp`, etc.).
  - **Codex**: `~/.codex/AGENTS.md` (managed marker block) & `~/.codex/config.toml` (`approval_policy`, `sandbox_mode`, `network_access`, validated with `tomllib` while preserving existing TOML sections).
  - Every save creates a timestamped backup under `~/.gemini/privacy-guard-backups/<timestamp>/`.
- **Modern Offline-First UI**:
  - **3 Languages**: English / 繁體中文 / 简体中文 (auto-detected & persisted in `localStorage`).
  - **4 Themes**: Linear Dark, Notion Light, Frosted Glass, and Terminal.
  - **Layout Switcher**: Two-column dashboard or classic single-column view.
  - **Tag Cloud**: Compact horizontal keyword badges with auto-generated case variants.
- **Windows-Native Ergonomics**:
  - Native Windows folder picker executed in an isolated short-lived subprocess so the UI server never blocks.
  - Interactive Windows Scheduled Task (`PrivacyGuardOpenChrome`) launches `ui.py` silently on `http://127.0.0.1:18888/` and brings Chrome/browser to the foreground when running `/privacy-guard`.
- **Safe Demo Mode**: Run `python skills/privacy-guard/ui.py --demo` to preview the UI with sample data without touching real config files.

### 🚀 One-Click Installation (Windows)
1. Clone or download this repository.
2. Double-click **`install.bat`** and choose your target(s):
   - `[1]` Antigravity (`~/.gemini/skills/privacy-guard/`, `~/.gemini/config/skills/privacy-guard/`, `~/.gemini/workflows/privacy-guard.md`)
   - `[2]` OpenCode (`~/.config/opencode/skills/privacy-guard/`)
   - `[3]` Codex (`~/.codex/skills/privacy-guard/`)
   - `[4]` All of the above (Default)
3. The installer automatically registers the `PrivacyGuardOpenChrome` interactive scheduled task.
4. Type `/privacy-guard` in Antigravity or double-click `launch.bat` to open `http://127.0.0.1:18888/`.

### 🛠️ Manual Installation
- **Antigravity**: Copy `skills/privacy-guard/*` into `%USERPROFILE%\.gemini\skills\privacy-guard\` (and `SKILL.md` into `%USERPROFILE%\.gemini\config\skills\privacy-guard\`), and copy `workflows/privacy-guard.md` into `%USERPROFILE%\.gemini\workflows\`.
- **OpenCode**: Copy `skills/privacy-guard/*` into `%USERPROFILE%\.config\opencode\skills\privacy-guard\`.
- **Codex**: Copy `skills/privacy-guard/*` into `%USERPROFILE%\.codex\skills\privacy-guard\`.

### 🧹 Uninstall
Double-click **`uninstall.bat`** to remove the installed skill files, workflow, and `PrivacyGuardOpenChrome` scheduled task. Your existing config files and backups are preserved safely.

---

<a id="繁體中文"></a>
## 繁體中文

**Agent Privacy Guard** 是一個零外部套件依賴（僅使用 Python 內建標準函式庫與純原生 HTML/CSS/JS）的本機視覺化控制台，用來統一管理 **Antigravity**、**OpenCode** 與 **OpenAI Codex CLI** 的敏感資料夾屏蔽、關鍵字遮罩與 AI 工具執行權限。

### ✨ 功能特色
- **多設定檔（Multi-Profile）與三工具獨立綁定（`profiles.json`）**：
  - 支援新增、複製、重命名與刪除多組規則設定檔。
  - **匯出 / 匯入（`.json`）**：一鍵將所有設定檔與三工具綁定匯出為 `.json`，或匯入驗證後的設定檔（匯入前具確認提示）。
  - 可分別為 **Antigravity**、**OpenCode**、**Codex** 開關同步並指定綁定的設定檔，或一鍵「三個軟體全部套用目前設定檔」。
- **跨工具設定同步與自動備份**：
  - **Antigravity**：同步寫入 `~/.gemini/.geminiignore` 與 `~/.gemini/GEMINI.md`（完整保留使用者原有的自訂規則）。
  - **OpenCode**：同步更新 `~/.config/opencode/opencode.json`（保留既有 `provider`、`plugin`、`mcp` 等欄位）。
  - **Codex**：同步寫入 `~/.codex/AGENTS.md`（使用標記區塊保留既有內容）與 `~/.codex/config.toml`（設定 `approval_policy`、`sandbox_mode` 與 `network_access`，寫入前以 `tomllib` 驗證語法合法性）。
  - 每次儲存皆自動備份至 `~/.gemini/privacy-guard-backups/<timestamp>/`。
- **高質感離線可用介面**：
  - **三語即時切換**：English / 繁體中文 / 简体中文（支援自動偵測並透過 `localStorage` 記憶）。
  - **4 套質感主題**：Linear 質感黑、Notion 極簡白、霧面毛玻璃、終端機風格。
  - **版面切換**：支援雙欄儀表板與經典單欄排版。
  - **關鍵字標籤雲**：以橫向流動 Badge 顯示關鍵字與自動大小寫變體數量。
- **Windows 原生體驗最佳化**：
  - 使用獨立短命 Python 子程序執行 `tkinter` 原生資料夾選擇視窗，避免 HTTP 執行緒卡死。
  - 透過 Windows 互動式排程任務 `PrivacyGuardOpenChrome` 啟動無黑框伺服器（固定綁定 `http://127.0.0.1:18888/`）並將瀏覽器拉到最前景。
- **安全展示模式（Demo Mode）**：執行 `python skills/privacy-guard/ui.py --demo` 即可載入展示假資料預覽介面，不會讀取或修改本機真實設定檔。

### 🚀 一鍵安裝（Windows）
1. 下載或克隆本專案。
2. 雙擊 **`install.bat`** 並選擇安裝目標：
   - `[1]` Antigravity（`~/.gemini/skills/` 與 `~/.gemini/workflows/`）
   - `[2]` OpenCode（`~/.config/opencode/skills/`）
   - `[3]` Codex（`~/.codex/skills/`）
   - `[4]` 全部安裝（預設）
3. 安裝程式會自動註冊互動式排程任務 `PrivacyGuardOpenChrome`。
4. 在 Antigravity 輸入 `/privacy-guard`，或雙擊 `launch.bat` 即可開啟 `http://127.0.0.1:18888/`。

### 🛠️ 手動安裝
- **Antigravity**：將 `skills/privacy-guard/*` 複製到 `%USERPROFILE%\.gemini\skills\privacy-guard\`（並將 `SKILL.md` 複製到 `%USERPROFILE%\.gemini\config\skills\privacy-guard\`），再將 `workflows/privacy-guard.md` 複製到 `%USERPROFILE%\.gemini\workflows\`。
- **OpenCode**：將 `skills/privacy-guard/*` 複製到 `%USERPROFILE%\.config\opencode\skills\privacy-guard\`。
- **Codex**：將 `skills/privacy-guard/*` 複製到 `%USERPROFILE%\.codex\skills\privacy-guard\`。

### 🧹 移除安裝
雙擊 **`uninstall.bat`** 即可一鍵移除已安裝的 Skill、Workflow 與 `PrivacyGuardOpenChrome` 排程任務（會安全保留您既有的設定檔與備份紀錄）。

---

<a id="简体中文"></a>
## 简体中文

**Agent Privacy Guard** 是一个零外部依赖（仅使用 Python 内置标准库与纯原生 HTML/CSS/JS）的本地可视化控制台，用于统一管理 **Antigravity**、**OpenCode** 与 **OpenAI Codex CLI** 的敏感文件夹屏蔽、关键字遮罩与 AI 工具执行权限。

### ✨ 功能特性
- **多配置文件（Multi-Profile）与三工具独立绑定（`profiles.json`）**：
  - 支持新建、复制、重命名与删除多组规则配置文件。
  - **导出 / 导入（`.json`）**：一键将所有配置文件与三工具绑定导出为 `.json`，或导入校验后的配置文件（导入前带确认提示）。
  - 可分别为 **Antigravity**、**OpenCode**、**Codex** 开关同步并指定绑定的配置文件，或一键全部应用当前配置。
- **跨工具配置同步与自动备份**：
  - **Antigravity**：同步写入 `~/.gemini/.geminiignore` 与 `~/.gemini/GEMINI.md`（完整保留用户原有自定义规则）。
  - **OpenCode**：同步更新 `~/.config/opencode/opencode.json`（保留既有 `provider`、`plugin`、`mcp` 等字段）。
  - **Codex**：同步写入 `~/.codex/AGENTS.md`（通过标记区块保留既有内容）与 `~/.codex/config.toml`（设置 `approval_policy`、`sandbox_mode` 与 `network_access`，写入前使用 `tomllib` 校验语法）。
  - 每次保存前自动备份至 `~/.gemini/privacy-guard-backups/<timestamp>/`。
- **离线可用高质感界面**：
  - **三语即时切换**：English / 繁體中文 / 简体中文（支持自动检测并使用 `localStorage` 记住选择）。
  - **4 套主题**：Linear 质感黑、Notion 极简白、磨砂毛玻璃、终端风格。
  - **布局切换**：支持双栏仪表板与经典单栏视图。
  - **关键字标签云**：横向流动 Badge 展示关键字与自动大小写变体数量。
- **Windows 原生体验优化**：
  - 通过独立短命 Python 子进程调用 `tkinter` 原生文件夹选择窗口，避免 HTTP 线程阻塞。
  - 通过 Windows 交互式计划任务 `PrivacyGuardOpenChrome` 启动无黑框后台服务器（固定端口 `http://127.0.0.1:18888/`）并将浏览器拉至最前景。
- **安全演示模式（Demo Mode）**：运行 `python skills/privacy-guard/ui.py --demo` 即可使用演示数据预览界面，不会读取或改动真实配置文件。

### 🚀 一键安装（Windows）
1. 下载或克隆本仓库。
2. 双击 **`install.bat`** 并选择安装目标：
   - `[1]` Antigravity（`~/.gemini/skills/` 与 `~/.gemini/workflows/`）
   - `[2]` OpenCode（`~/.config/opencode/skills/`）
   - `[3]` Codex（`~/.codex/skills/`）
   - `[4]` 全部安装（默认）
3. 安装程序会自动注册交互式计划任务 `PrivacyGuardOpenChrome`。
4. 在 Antigravity 中输入 `/privacy-guard`，或双击 `launch.bat` 即可打开 `http://127.0.0.1:18888/`。

### 🛠️ 手动安装
- **Antigravity**：将 `skills/privacy-guard/*` 复制到 `%USERPROFILE%\.gemini\skills\privacy-guard\`（并将 `SKILL.md` 复制到 `%USERPROFILE%\.gemini\config\skills\privacy-guard\`），再将 `workflows/privacy-guard.md` 复制到 `%USERPROFILE%\.gemini\workflows\`。
- **OpenCode**：将 `skills/privacy-guard/*` 复制到 `%USERPROFILE%\.config\opencode\skills\privacy-guard\`。
- **Codex**：将 `skills/privacy-guard/*` 复制到 `%USERPROFILE%\.codex\skills\privacy-guard\`。

### 🧹 卸载
双击 **`uninstall.bat`** 即可一键移除已安装的 Skill、Workflow 与 `PrivacyGuardOpenChrome` 计划任务（会安全保留您的现有配置文件与备份）。

---

## License
[MIT](./LICENSE)
