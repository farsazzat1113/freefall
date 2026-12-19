<#
.SYNOPSIS
  Install the built Freefall MSI, check what a user sees, then remove it.

.DESCRIPTION
  For a throwaway Windows machine (the msi CI job), run as administrator. It
  installs the MSI silently and checks:
  - Apps and features lists Freefall (an uninstall entry named Freefall, with
    its version and the uninstall command);
  - the Start menu entry "Freefall" and the startup entry both start the agent
    (the bundled pythonw.exe running the floating icon), the console entry
    starts freefall.cmd, and the installer itself starts the agent when it
    finishes: the icon is on screen with nothing else run, and a screenshot
    taken right then shows it;
  - the installed files are there, and the installed brain imports, with the
    parts of pywin32 that mcp uses;
  - bin\ is on the machine PATH, and freefall-brain.cmd and freefall-windows.exe
    found by name there are the installed ones;
  - removing it takes away the entry, the Start menu entry, the folder and the
    PATH entry.
  Both msiexec logs are written next to the MSI.

.EXAMPLE
  pwsh clients/windows/packaging/check-msi.ps1 -Msi clients/windows/packaging/out/Freefall-0.3.0-x64.msi
#>
param(
  [Parameter(Mandatory = $true)] [string] $Msi,
  # Default: the version in the file name build-msi.ps1 gives it.
  [string] $Version = ""
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Msi = (Resolve-Path -LiteralPath $Msi).Path
if (-not $Version) {
  if ((Split-Path -Leaf $Msi) -notmatch '^Freefall-(\d+\.\d+\.\d+)-x64\.msi$') { throw "pass -Version: no version in the file name $Msi" }
  $Version = $Matches[1]
}
$Logs = Split-Path -Parent $Msi
$InstallDir = Join-Path $env:ProgramFiles "Freefall"
$Programs = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs"
$Shortcut = Join-Path $Programs "Freefall.lnk"
$ConsoleShortcut = Join-Path $Programs "Freefall (console).lnk"
$StartupShortcut = Join-Path $Programs "StartUp\Freefall.lnk"
$Pythonw = Join-Path $InstallDir "brain\python\pythonw.exe"
$OrbRecord = Join-Path $env:LOCALAPPDATA "freefall\orb.json"
$Evidence = Join-Path (Get-Location) "out"
$UninstallKeys = @(
  "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
)

function Get-AppsEntry {
  @(Get-ItemProperty -Path $UninstallKeys -ErrorAction SilentlyContinue |
    Where-Object { $_.PSObject.Properties["DisplayName"] -and $_.DisplayName -ceq "Freefall" })
}

function Invoke-Msiexec([string[]] $Arguments) {
  $p = Start-Process -FilePath "msiexec.exe" -ArgumentList $Arguments -Wait -PassThru
  # 3010: done, a restart is needed to finish; 1641: done, a restart was started.
  if ($p.ExitCode -notin @(0, 3010, 1641)) { throw "msiexec $($Arguments -join ' ') exited with $($p.ExitCode)" }
}

if (Get-AppsEntry) { throw "Freefall is already installed on this machine; this check needs a clean one" }

Write-Host "install"
Invoke-Msiexec @("/i", "`"$Msi`"", "/qn", "/norestart", "/l*v", "`"$(Join-Path $Logs 'install.log')`"")

$Entry = @(Get-AppsEntry)
if ($Entry.Count -ne 1) { throw "Apps and features: expected one Freefall entry, found $($Entry.Count)" }
$Entry = $Entry[0]
if ($Entry.DisplayVersion -ne $Version) { throw "Apps and features: version $($Entry.DisplayVersion), expected $Version" }
if ($Entry.Publisher -ne "Freefall") { throw "Apps and features: publisher '$($Entry.Publisher)'" }
if (-not ($Entry.UninstallString -match "MsiExec\.exe")) { throw "Apps and features: no uninstall command ($($Entry.UninstallString))" }
Write-Host "Apps and features: $($Entry.DisplayName) $($Entry.DisplayVersion)"

# The installer starts the agent itself when it finishes (the LaunchAgent
# custom action). Nothing here starts it: this waits for what the installer
# did on its own, then takes the screenshot a user would see.
Write-Host "waiting for the icon the installer starts"
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null
$Verdict = Join-Path $Evidence "msi-orb-verdict.txt"
"install check: the icon the installer starts by itself" | Out-File -Encoding utf8 -FilePath $Verdict
$Record = $null
for ($i = 0; $i -lt 40; $i++) {
  if (Test-Path -LiteralPath $OrbRecord) {
    try { $Record = Get-Content -LiteralPath $OrbRecord -Raw | ConvertFrom-Json } catch { $Record = $null }
    if ($Record -and [int]$Record.hwnd -ne 0) { break }
    $Record = $null
  }
  Start-Sleep -Milliseconds 1500
}
if (-not $Record) {
  "no icon: the installer started no agent, or the agent started no icon" | Tee-Object -FilePath $Verdict -Append
  throw "the installer started no floating icon (no record at $OrbRecord)"
}
"the icon: hwnd $($Record.hwnd) at $($Record.rect -join ',') state $($Record.state)" | Tee-Object -FilePath $Verdict -Append
$Centre = [int]$Record.rect[0] + [int]($Record.size / 2)
"the icon's centre: $Centre on a $($Record.screen_width) wide screen, top edge $([int]$Record.rect[1])" | Tee-Object -FilePath $Verdict -Append
if ([math]::Abs($Centre - [int]($Record.screen_width / 2)) -gt 4) { throw "the icon is not centred at the top (centre $Centre of $($Record.screen_width))" }
if ([int]$Record.rect[1] -lt 0 -or [int]$Record.rect[1] -gt 60) { throw "the icon is not near the top edge (top $([int]$Record.rect[1]))" }

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$Vs = [System.Windows.Forms.SystemInformation]::VirtualScreen
$Bmp = New-Object System.Drawing.Bitmap $Vs.Width, $Vs.Height
$G = [System.Drawing.Graphics]::FromImage($Bmp)
$G.CopyFromScreen($Vs.Left, $Vs.Top, 0, 0, $Bmp.Size)
$Shot = Join-Path $Evidence "orb-after-install.png"
$Bmp.Save($Shot, [System.Drawing.Imaging.ImageFormat]::Png)
$G.Dispose(); $Bmp.Dispose()
"screenshot taken after the installer exited, with nothing else run: $((Get-Item $Shot).Length) bytes" | Tee-Object -FilePath $Verdict -Append
"RESULT: the installer put the floating icon on screen by itself." | Tee-Object -FilePath $Verdict -Append

foreach ($f in @("freefall.cmd", "freefall-brain.cmd", "bin\freefall-brain.cmd", "bin\freefall-windows.exe", "brain\python\python.exe", "LICENSE.txt")) {
  if (-not (Test-Path -LiteralPath (Join-Path $InstallDir $f))) { throw "missing after install: $f" }
}

# What a user types in a new CMD window finds both commands on PATH (public
# #1105: freefall-brain.cmd was only in the install folder, not on PATH). A new
# terminal reads PATH from the registry; this process still has the old one.
# The installer adds bin\ to the machine PATH (System="yes"), and the
# uninstall takes it away again (public #1131).
function Get-MachinePathEntries {
  @(([Environment]::GetEnvironmentVariable("Path", "Machine") + "") -split ";" |
    Where-Object { $_ } | ForEach-Object { $_.TrimEnd("\") })
}
$BinDir = Join-Path $InstallDir "bin"
if ((Get-MachinePathEntries) -notcontains $BinDir) { throw "machine PATH is missing $BinDir" }
# cmd.exe and where.exe look in the current folder before PATH: run from one
# with no launcher in it, so only the installed copy can answer (public #1131).
Push-Location -LiteralPath $env:TEMP
$OldPath = $env:Path
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
try {
  foreach ($Name in @("freefall-brain.cmd", "freefall-windows.exe")) {
    $Found = @(& where.exe $Name 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $Found) { throw "$Name is not on PATH after install" }
    $Want = Join-Path $BinDir $Name
    if ($Found[0].Trim() -ne $Want) { throw "$Name resolves to '$($Found[0])', expected '$Want'" }
    Write-Host "on PATH: $Name -> $($Found[0])"
  }
  # By name, through the bin\ launcher, to the brain: it answers --help.
  $Help = & cmd.exe /d /c "freefall-brain.cmd --help" | Out-String
  if ($LASTEXITCODE -ne 0 -or $Help -notmatch "usage") { throw "freefall-brain.cmd --help by name failed: $Help" }
  Write-Host "freefall-brain.cmd by name: starts the brain"
} finally {
  $env:Path = $OldPath
  Pop-Location
}
# The launchers keep CRLF line ends (cmd can miss a goto label in LF-only files).
$Launcher = [IO.File]::ReadAllText((Join-Path $InstallDir "freefall.cmd"))
if ($Launcher -match "[^\r]`n") { throw "freefall.cmd was installed with LF-only line ends" }

# Both entries a user starts Freefall from run the agent, which is the icon:
# the bundled pythonw.exe (no console window) running `-m freefall agent`.
foreach ($Pair in @(@($Shortcut, "Start menu entry"), @($StartupShortcut, "startup entry"))) {
  $Path = $Pair[0]; $What = $Pair[1]
  if (-not (Test-Path -LiteralPath $Path)) { throw "no $What at $Path" }
  $Link = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
  if ($Link.TargetPath -ne $Pythonw) { throw "the $What points at '$($Link.TargetPath)', expected the bundled pythonw.exe '$Pythonw'" }
  if ($Link.Arguments -notmatch 'freefall\s+agent') { throw "the $What runs with '$($Link.Arguments)', expected the agent (-m freefall agent)" }
  Write-Host "${What}: $($Link.TargetPath) $($Link.Arguments)"
}
if (-not (Test-Path -LiteralPath $ConsoleShortcut)) { throw "no console entry at $ConsoleShortcut" }
$Console = (New-Object -ComObject WScript.Shell).CreateShortcut($ConsoleShortcut)
$Want = Join-Path $InstallDir "freefall.cmd"
if ($Console.TargetPath -ne $Want) { throw "the console entry points at '$($Console.TargetPath)', expected '$Want'" }
Write-Host "console entry: $($Console.TargetPath)"

$Python = Join-Path $InstallDir "brain\python\python.exe"
& $Python -I -B -c "import freefall.cli, pywintypes, win32api, win32con, win32job, mcp.os.win32.utilities; print('installed brain imports')"
if ($LASTEXITCODE -ne 0) { throw "the installed brain does not import" }

# The agent is running from the folder about to be removed. The installer
# stops it too (its StopAgent action); this does it first so the check is not
# racing the files, and so a leftover process shows up as a failure.
Get-CimInstance Win32_Process |
  Where-Object { $_.ExecutablePath -like "*\Freefall\brain\python\*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

Write-Host "uninstall"
Invoke-Msiexec @("/x", "`"$Msi`"", "/qn", "/norestart", "/l*v", "`"$(Join-Path $Logs 'uninstall.log')`"")
if (Get-AppsEntry) { throw "Apps and features still lists Freefall after uninstall" }
if (Test-Path -LiteralPath $Shortcut) { throw "the Start menu entry is still there after uninstall" }
if (Test-Path -LiteralPath $ConsoleShortcut) { throw "the console entry is still there after uninstall" }
if (Test-Path -LiteralPath $StartupShortcut) { throw "the startup entry is still there after uninstall" }
$Left = @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "*\Freefall\brain\python\*" })
if ($Left.Count -gt 0) { throw "$($Left.Count) Freefall process(es) still running after uninstall" }
if (Test-Path -LiteralPath $InstallDir) { throw "$InstallDir is still there after uninstall" }
if ((Get-MachinePathEntries) -contains $BinDir) { throw "machine PATH still has $BinDir after uninstall" }
Write-Host "install check: PASS"
