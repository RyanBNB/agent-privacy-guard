param(
    [switch]$Check,
    [switch]$Stop,
    [switch]$Register,
    [switch]$Unregister
)

$ErrorActionPreference = 'Stop'

try {
    if ($Unregister) {
        $task = Get-ScheduledTask -TaskName 'PrivacyGuardOpenChrome' -TaskPath '\' -ErrorAction SilentlyContinue
        if ($task) {
            Unregister-ScheduledTask -InputObject $task -Confirm:$false
        }
        exit 0
    }
    if ($Register) {
        $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        $principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive
        $arguments = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $PSCommandPath
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances Parallel -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName 'PrivacyGuardOpenChrome' -TaskPath '\' -Action $action -Principal $principal -Settings $settings -Force | Out-Null
        exit 0
    }
    if ($Stop -and $env:LOCALAPPDATA -and -not (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'AgentPrivacyGuard\session.json'))) {
        exit 0
    }

    $scriptPath = Join-Path $PSScriptRoot 'ui.py'
    $probe = 'import tkinter, tomllib; from tkinter import filedialog'
    foreach ($candidate in @('python.exe', 'py.exe')) {
        $command = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\Microsoft\WindowsApps\*' } |
            Select-Object -First 1
        if (-not $command) { continue }
        $pythonArgs = @()
        if ($candidate -eq 'py.exe') { $pythonArgs = @('-3') }
        & $command.Source @pythonArgs -c $probe
        if ($LASTEXITCODE -ne 0) { continue }
        if ($Check) { exit 0 }
        if ($Stop) {
            & $command.Source @pythonArgs $scriptPath --stop
        } else {
            & $command.Source @pythonArgs $scriptPath --open
        }
        exit $LASTEXITCODE
    }
    throw 'Python 3.11 or newer with tkinter is required.'
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
