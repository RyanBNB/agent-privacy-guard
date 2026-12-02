---
description: 啟動 Privacy Guard 本機視覺化互動設定面板，管理屏蔽資料夾、關鍵字與功能權限開關。
---

# Privacy Guard 設定面板

當收到此指令時，請直接執行互動式排程任務 `PrivacyGuardOpenChrome`（由排程在實體互動桌面中負責啟動 `ui.py` 背景伺服器、開啟 `http://127.0.0.1:18888/` 並將 Chrome 拉到最前景），接著確認 `18888` 連接埠就緒並將網址印在對話框中作為備援：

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
