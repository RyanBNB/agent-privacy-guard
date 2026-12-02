---
name: privacy-guard
description: 打開 Privacy Guard 本機視覺化互動設定面板，透過多設定檔（Multi-Profile）獨立綁定並同步管理 Antigravity（.geminiignore、GEMINI.md）、OpenCode（opencode.json）與 Codex（AGENTS.md、config.toml）的屏蔽資料夾、關鍵字與功能權限開關。當使用者輸入 /privacy-guard 或要求「打開屏蔽設定面板」、「管理屏蔽資料夾與功能」時觸發。
---

# Privacy Guard 隱私與權限設定面板

當使用者輸入 `/privacy-guard` 或要求「打開屏蔽設定面板」、「管理屏蔽資料夾與功能」時，請直接執行互動式排程任務 `PrivacyGuardOpenChrome`（該排程會在 Windows 互動式桌面中啟動 `ui.py` 背景伺服器、開啟 `http://127.0.0.1:18888/` 並將 Chrome 拉到最前景），接著確認 `18888` 連接埠就緒並將網址印在對話框中作為備援：

```powershell
$port = 18888
$url = "http://127.0.0.1:$port/"
function Test-LocalPort($p) {
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $c.Connect("127.0.0.1", $p)
        $c.Close()
        return $true
    } catch {
        return $false
    }
}
schtasks /run /tn "PrivacyGuardOpenChrome"
for ($i = 0; $i -lt 15; $i++) {
    Start-Sleep -Milliseconds 300
    if (Test-LocalPort $port) { break }
}
Write-Output $url
```

任何伺服器日誌與錯誤訊息會記錄於 `~/.gemini/skills/privacy-guard/server.log`。

## 注意事項

- `ui.py` 由互動式排程任務 `PrivacyGuardOpenChrome`（`open_chrome.ps1`）在實體桌面工作階段啟動，固定綁定 `http://127.0.0.1:18888/`（若已在執行則直接沿用）。
- 點擊「選擇資料夾」會呼叫 `/api/browse`，透過獨立短命 Python 子程序在主執行緒開啟置頂且強制聚焦的 Windows 原生資料夾選擇視窗（`tkinter.filedialog.askdirectory`）。
- 使用者在網頁面板點擊「儲存並套用設定」後，腳本會自動備份並依各工具綁定的設定檔同步更新：
  - Antigravity：`~/.gemini/.geminiignore`、`~/.gemini/GEMINI.md`
  - OpenCode：`~/.config/opencode/opencode.json`（完整保留既有 `provider`、`plugin`、`mcp` 等設定）
  - Codex：`~/.codex/AGENTS.md`、`~/.codex/config.toml`（保留既有使用者規則與 TOML 設定）
- 儲存完成後，本機伺服器會自動安全關閉。
