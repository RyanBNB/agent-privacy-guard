---
name: privacy-guard
description: 打開 Privacy Guard 本機視覺化互動設定面板，分別管理 Antigravity 的忽略規則與提示、OpenCode 的工具權限，以及 Codex 的提示規則與沙箱設定。當使用者輸入 /privacy-guard 或要求「打開屏蔽設定面板」、「管理屏蔽資料夾與功能」時觸發。
---

# Privacy Guard 隱私與權限設定面板

當使用者要求開啟 Privacy Guard 時，執行 Windows 互動式排程任務 `PrivacyGuardOpenChrome`：

```powershell
schtasks /run /tn "PrivacyGuardOpenChrome"
if ($LASTEXITCODE -ne 0) {
    throw 'Could not start Privacy Guard. Open launch.bat in its installed skill directory.'
}
```

啟動器會在預設瀏覽器開啟有工作階段驗證的面板。不要將工作階段連結貼到對話中。如果排程未安裝或面板未開啟，請使用已安裝技能目錄內的 `launch.bat`；伺服器日誌位於 `%LOCALAPPDATA%\AgentPrivacyGuard\server.log`。

## 注意事項

- 啟動器只會沿用身分驗證成功的本機 Privacy Guard 執行個體。
- 點擊「選擇資料夾」會呼叫 `/api/browse`，透過獨立短命 Python 子程序在主執行緒開啟置頂且強制聚焦的 Windows 原生資料夾選擇視窗（`tkinter.filedialog.askdirectory`）。
- 使用者在面板預覽並確認後，腳本會備份將變更的檔案並同步更新：
  - **Antigravity**：`~/.gemini/.geminiignore` 是忽略規則；`~/.gemini/GEMINI.md` 是提示規則。終端機、編輯與網路開關僅寫入提示，不能全面封鎖檔案存取。
  - **OpenCode**：`~/.config/opencode/opencode.json` 的權限由工具強制執行。讀取與編輯規則無法涵蓋所有搜尋或終端機操作；`webfetch` 不控制所有網路連線。偵測到 JSONC 或受管權限衝突時停止同步。
  - **Codex**：`~/.codex/AGENTS.md` 中的資料夾、關鍵字與終端機規則僅為提示。禁止編輯會選用唯讀沙箱，禁止網路可收緊 `~/.codex/config.toml` 的工作區沙箱網路設定；不支援以這些開關停用終端機或網頁搜尋。「允許」不會解除既有的沙箱限制。
- 儲存完成後，本機伺服器會自動安全關閉。
