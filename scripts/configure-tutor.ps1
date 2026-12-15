param(
    [string]$Model,
    [switch]$FromClipboard,
    [ValidateSet('OpenAI', 'Gemini', 'Groq')][string]$Provider = 'OpenAI',
    [switch]$AsBackup
)
. "$PSScriptRoot\common.ps1"

if (-not (Test-Path -LiteralPath $EnvFile)) {
    throw 'Run setup-windows.ps1 -PrepareOnly to create the project .env first.'
}
if ($Provider -eq 'Gemini') {
    $providerName = 'openai-compatible'
    $defaultModel = 'gemini-3.5-flash-lite'
    $baseUrl = 'https://generativelanguage.googleapis.com/v1beta/openai'
    $keyPattern = '^(?!sk-)[A-Za-z0-9_.-]{20,}$'
    $keysPage = 'aistudio.google.com/apikey'
} elseif ($Provider -eq 'Groq') {
    $providerName = 'openai-compatible'
    $defaultModel = 'openai/gpt-oss-20b'
    $baseUrl = 'https://api.groq.com/openai/v1'
    $keyPattern = '^gsk_[A-Za-z0-9_-]{20,}$'
    $keysPage = 'console.groq.com/keys'
} else {
    $providerName = 'openai'
    $defaultModel = 'gpt-5.4-mini'
    $baseUrl = ''
    $keyPattern = '^sk-[A-Za-z0-9_-]{12,}$'
    $keysPage = 'platform.openai.com/api-keys'
}
if (-not $Model) { $Model = $defaultModel }
if ($Model -notmatch '^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$' -or $Model.Length -gt 120) { throw "Enter a valid $Provider model ID." }

$secret = $null
$pointer = [IntPtr]::Zero
try {
    if ($FromClipboard) {
        $key = ([string](Get-Clipboard -Raw)).Trim()
        if ($key -notmatch $keyPattern) {
            Write-Host "The clipboard does not contain a complete $Provider API key."
            Write-Host "Open https://$keysPage and click Copy beside the full key."
            $confirmation = Read-Host -Prompt 'Return here and press Enter without pasting' -AsSecureString
            if ($null -ne $confirmation) { $confirmation.Dispose() }
            $key = ([string](Get-Clipboard -Raw)).Trim()
        }
    } else {
        $secret = Read-Host -Prompt "Paste your $Provider API key" -AsSecureString
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
        $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim()
    }
    if ($key -notmatch $keyPattern) {
        Write-Warning "No valid $Provider key was entered. Your existing settings were kept. Copy the full key from https://$keysPage and run setup again."
        return
    }

    $settings = [IO.File]::ReadAllText($EnvFile)
    $eol = if ($settings.Contains("`r`n")) { "`r`n" } else { "`n" }
    $prefix = if ($AsBackup) { 'LLM_BACKUP' } else { 'LLM' }
    $entries = @("${prefix}_PROVIDER=$providerName", "${prefix}_MODEL=$Model", "${prefix}_BASE_URL=$baseUrl", "${prefix}_API_KEY=$key")
    if (-not $AsBackup) { $entries += 'LLM_JSON_MODE=true' }
    foreach ($entry in $entries) {
        $name = $entry.Split('=')[0]
        $pattern = "(?m)^[ `t]*(?:export[ `t]+)?$name[ `t]*=[^`r`n]*"
        if ([regex]::IsMatch($settings, $pattern)) {
            $settings = [regex]::Replace($settings, $pattern, $entry)
        } else {
            $settings = $settings.TrimEnd("`r", "`n") + $eol + $entry + $eol
        }
    }
    [IO.File]::WriteAllText($EnvFile, $settings)
} finally {
    if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
    if ($null -ne $secret) { $secret.Dispose() }
    $key = $null
}

$role = if ($AsBackup) { "backup" } else { "primary" }
Write-Host "$Provider $role settings saved. Restart the app with .\scripts\run-dev.ps1."
