# 更新日誌 / Changelog

## v3.0.1 — 2026-12-02

- **介面版本標籤**：於 `ui.py` 新增單一版本常數 `APP_VERSION = "v3.0.1"`，並在頂部標題旁顯示相容 4 套主題配色的低調版本膠囊標籤。
- **English:** Added `APP_VERSION = "v3.0.1"` in `ui.py` and displayed a subtle, theme-aware version badge next to the dashboard title.

## v3.0.0 — 2026-12-02

- **自動選埠**：啟動器先試 `127.0.0.1:18888`；若被占用，依序嘗試 `18889` 至 `18899`。整段都無法使用時會顯示錯誤，不會要求關閉其他程式。
- **重開與卸載**：工作階段檔現在會記錄實際埠號。重開面板或執行卸載時，會先驗證該埠上的服務身分，再開啟面板或送出關閉請求。仍可辨識 v2 僅記錄權杖的工作階段。
- **同時啟動**：雙擊啟動器和透過排程開啟面板時，即使同時觸發，也只會建立一個受管理的工作階段。
- **驗證**：在專案根目錄執行 `python -m unittest` 即可跑完整測試。新增測試涵蓋備援埠、並行啟動、重新開啟、卸載後原服務仍可連線，以及整段埠號都不可用的情況。

**升級方式：** 先關閉舊版面板，下載 v3 的 **Source code (zip)**，解壓後執行 `install.bat`，選擇原先安裝的工具。v2 的共用設定檔無須重新匯入。

**English:** The launcher tries loopback ports `18888` through `18899` and remembers the selected port. Concurrent launches share one verified session. Reopening and uninstalling work on a fallback port without stopping the application that owns the original port. Close the old panel and run the v3 installer to upgrade; existing v2 profiles are reused.

## v2.0.0 — 2026-12-02

### 改了什麼

- **本機面板**：API 現在需要工作階段驗證。啟動器只會沿用能驗證身分的 Privacy Guard；卸載也不再強制終止占用 `18888` 的其他程式。
- **預覽、備份與回復**：套用前先驗證所有已啟用的工具設定，並列出將變更的檔案。寫入前建立原檔備份與 `manifest.json`；中途寫入失敗時，會回復尚未被其他程式改動的檔案。
- **Antigravity**：`.geminiignore` 和 `GEMINI.md` 只更新 Privacy Guard 標記的區塊，保留區塊外既有的規則。
- **OpenCode**：合併工具權限並保留未受管的設定。若存在 `opencode.jsonc`，或現有權限和上次由面板套用的權限發生衝突，整批變更會停止。
- **Codex**：不再寫入已不支援的 `approval_policy = "untrusted"`。資料夾、關鍵字和終端機規則是 `AGENTS.md` 提示；禁止編輯或網路可收緊支援的沙箱設定，但不會停用終端機或內建網頁搜尋。
- **Windows**：`launch.bat` 會開啟預設瀏覽器，安裝器會檢查 Python 與 tkinter。不同工具的安裝副本共用 `%LOCALAPPDATA%\AgentPrivacyGuard` 的設定檔和日誌。全新安裝需自行選擇啟用哪些同步目標。

### 升級前先看

1. 準備 **Python 3.11+（含 tkinter）**，並先關閉 v1 面板。
2. 下載本版 **Source code (zip)**，完整解壓後執行 `install.bat`。可使用 Antigravity 的 `/privacy-guard` 或安裝目錄內的 `launch.bat` 開啟面板。
3. 使用 OpenCode JSONC 時，請保留原檔，在面板停用 OpenCode 同步後即可套用其他工具。首次套用前請檢查列出的檔案。

Privacy Guard 管理設定，無法隔離敏感檔案的所有存取途徑。備份位於 `~/.gemini/privacy-guard-backups/`。更多安裝、疑難排解與回復說明請見 [README](https://github.com/RyanBNB/agent-privacy-guard#繁體中文)。

### English summary

v2 adds authenticated local sessions, configuration previews, backups with a restore manifest, and rollback on write failures. It preserves unmanaged Antigravity rules, merges OpenCode permissions, and distinguishes Codex guidance from sandbox restrictions. The Windows launcher opens your default browser, and the uninstaller no longer kills unrelated processes on port `18888`.

**Upgrade:** Close the v1 panel, install Python 3.11+ with tkinter if needed, then extract the release ZIP and run `install.bat`. If you use OpenCode JSONC, leave it in place and disable OpenCode sync. See the [README](https://github.com/RyanBNB/agent-privacy-guard#english) for setup and recovery.
