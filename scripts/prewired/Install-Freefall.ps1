# Install-Freefall.ps1
#
# Sets Freefall up so it works the moment it is installed: the MSI, the config,
# the Gemini key as a user environment variable, the on-device speech model, and
# one real call to prove the key and the model answer. Then it deletes itself.
#
# The key is never in this file. It comes from gemini-key.txt next to the script
# (one line, nothing else); if that file is missing, the script asks for it once.
#
# Run it from a normal PowerShell window:  powershell -ExecutionPolicy Bypass -File .\Install-Freefall.ps1
#
param(
    [string]$KeyFile = (Join-Path $PSScriptRoot 'gemini-key.txt'),
    [string]$MsiPath = (Join-Path $PSScriptRoot 'Freefall-windows-x64.msi'),
    [string]$Provider = 'gemini:gemini-3.1-flash-lite',
    [string]$SpeechModel = 'whisper:small',
    [string]$SttLanguage = 'ar',
    [switch]$KeepScript
)

$ErrorActionPreference = 'Stop'
function Say($m) { Write-Host "== $m" }
function Die($m) { Write-Host "!! $m" -ForegroundColor Red; exit 1 }

# ---------------------------------------------------------------- 1. the key
Say 'reading the key'
if (Test-Path -LiteralPath $KeyFile) {
    $key = (Get-Content -LiteralPath $KeyFile -Raw).Trim()
} else {
    Write-Host 'No gemini-key.txt next to this script, so it asks once (nothing is echoed).'
    $secure = Read-Host -Prompt 'Paste your Gemini API key' -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    $key = $key.Trim()
}
if ([string]::IsNullOrWhiteSpace($key)) { Die 'no key was given' }
Say "key read ($($key.Length) characters, never printed)"

# The key is checked before anything is installed: a wrong key should not leave
# half an installation behind.
Say 'checking the key against Google'
try {
    $models = Invoke-RestMethod -UseBasicParsing -TimeoutSec 30 `
        -Uri "https://generativelanguage.googleapis.com/v1beta/models?key=$key"
} catch {
    Die "the key did not work: $($_.Exception.Message)"
}
Say "the key works: $($models.models.Count) models listed"

# ---------------------------------------------------------------- 2. the app
if (-not (Test-Path -LiteralPath $MsiPath)) { Die "the installer is not next to this script: $MsiPath" }
Say "installing $MsiPath"
$msi = (Resolve-Path -LiteralPath $MsiPath).Path
$log = Join-Path $env:TEMP 'freefall-install.log'
$p = Start-Process msiexec -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart', '/l*v', "`"$log`"" -Wait -PassThru
if ($p.ExitCode -ne 0) { Die "msiexec exited $($p.ExitCode); the log is $log" }
Say 'installed'

$root = Join-Path $env:ProgramFiles 'Freefall'
$bin = Join-Path $root 'bin'
$exe = Join-Path $bin 'freefall-windows.exe'
$py = Join-Path $root 'brain\python\python.exe'
if (-not (Test-Path -LiteralPath $exe)) { Die "the client is missing at $exe" }
if (-not (Test-Path -LiteralPath $py)) { Die "the bundled brain is missing at $py" }
$env:PATH = "$bin;$env:PATH"

# ---------------------------------------------------------------- 3. the config
Say 'writing the config'
$cfgDir = Join-Path $env:USERPROFILE '.config\freefall'
New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
$cfgPath = Join-Path $cfgDir 'config.toml'
# Speed first, on purpose:
#  - whisper:small is the only on-device model that knows Arabic. The faster
#    on-device models (parakeet:v3, canary:180m-flash) are English/European
#    only, so with Arabic they would be fast and wrong.
#  - stt_early starts transcribing while the person is still finishing the
#    sentence, so most of the wait is gone by the time they stop.
#  - stt_language is fixed to Arabic: no language detection pass.
#  - gemini-3.1-flash-lite is the fastest Gemini planner; gemini-decision is a
#    small model that answers the yes/no "was that for me" question.
@(
    "provider = `"$Provider`"",
    "decider = `"gemini-decision`"",
    "stt = `"$SpeechModel`"",
    "stt_language = `"$SttLanguage`"",
    "stt_early = `"on`""
) | Set-Content -LiteralPath $cfgPath -Encoding utf8
Say "config written to $cfgPath"

# ---------------------------------------------------------------- 4. the key, where the app looks
Say 'saving the key as a user environment variable'
[Environment]::SetEnvironmentVariable('GEMINI_API_KEY', $key, 'User')
$env:GEMINI_API_KEY = $key
$check = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User')
if ($check -ne $key) { Die 'the user environment variable did not stick' }
Say 'the key is in HKCU\Environment (GEMINI_API_KEY), readable only by this account'

# ---------------------------------------------------------------- 5. the speech model
Say "installing the on-device speech model ($SpeechModel, this downloads about half a gigabyte once)"
# The MSI ships the brain as a bundled python; there is no `freefall` on PATH.
& $py -I -B -m freefall.cli speech-model install $SpeechModel 2>&1 | ForEach-Object { Write-Host "   $_" }
if ($LASTEXITCODE -ne 0) { Die "the speech model install failed ($LASTEXITCODE). If it says the local speech extra is missing, this build of the brain does not include on-device speech; voice would then need a hosted speech-to-text key." }
$status = (& $py -I -B -m freefall.cli speech-model status 2>&1) -join ' '
if ($status -notmatch [regex]::Escape($SpeechModel)) { Die "the speech model does not report as installed: $status" }
Say 'the speech model is installed'

# ---------------------------------------------------------------- 6. one real call
Say 'one real call to the model'
$body = @{ contents = @(@{ parts = @(@{ text = 'Reply with the single word: ready' }) }) } | ConvertTo-Json -Depth 6
try {
    $answer = Invoke-RestMethod -UseBasicParsing -TimeoutSec 60 -Method Post `
        -Uri "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent?key=$key" `
        -ContentType 'application/json' -Body $body
} catch {
    Die "the model call failed: $($_.Exception.Message)"
}
$text = $answer.candidates[0].content.parts[0].text
if ([string]::IsNullOrWhiteSpace($text)) { Die 'the model answered with nothing' }
Say "the model answered: $($text.Trim())"

Say 'one real agent turn through the app itself'
$turn = & $exe --text 'say ready' --mode dry-run --yes 2>&1
$code = $LASTEXITCODE
$turn | Select-Object -Last 8 | ForEach-Object { Write-Host "   $_" }
if ($code -ne 0) { Die "the app could not run a turn (exit $code)" }
Say 'the app ran a turn with no further setup'

# ---------------------------------------------------------------- 7. clean up
if (Test-Path -LiteralPath $KeyFile) {
    Remove-Item -LiteralPath $KeyFile -Force
    Say 'deleted gemini-key.txt (the key now lives only in the environment variable)'
}
if (-not $KeepScript) {
    Say 'deleting this script'
    $self = $MyInvocation.MyCommand.Path
    Start-Process -WindowStyle Hidden -FilePath 'cmd.exe' -ArgumentList '/c', "timeout /t 2 >nul & del /f /q `"$self`""
}
Say 'done: Freefall is installed, configured and proven with a real call'
