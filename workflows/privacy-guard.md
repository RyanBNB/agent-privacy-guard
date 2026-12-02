---
description: 啟動 Privacy Guard 本機視覺化互動設定面板，管理屏蔽資料夾、關鍵字與功能權限開關。
---

# Privacy Guard 設定面板

當收到此指令時，請執行 Windows 互動式排程任務 `PrivacyGuardOpenChrome`。啟動器會在預設瀏覽器開啟有工作階段驗證的面板：

```powershell
schtasks /run /tn "PrivacyGuardOpenChrome"
if ($LASTEXITCODE -ne 0) {
    throw 'Could not start Privacy Guard. Open launch.bat in its installed skill directory.'
}
```

不要將工作階段連結貼到對話中。若排程未安裝，請使用已安裝技能目錄內的 `launch.bat`。
