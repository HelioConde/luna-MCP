param([Parameter(Mandatory=$true)][string]$ServerExe)
$ErrorActionPreference = 'Stop'
$server = Get-Item -LiteralPath $ServerExe
if ($server.PSIsContainer -or $server.Name -ne 'Sbroenne.WindowsMcp.exe') {
    throw 'Selecione o executavel standalone oficial do Windows MCP.'
}
$configPath = Join-Path $env:LOCALAPPDATA 'LunaMCP\config.json'
if (-not (Test-Path -LiteralPath $configPath)) { throw 'Execute configurar.ps1 primeiro.' }
Write-Host 'Antes de continuar, compare o SHA256 do ZIP oficial com SHA256SUMS.txt da release.'
$hash = (Get-FileHash -LiteralPath $server.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host "SHA256 local do executavel: $hash"
if ((Read-Host 'Voce verificou a origem do ZIP, extraiu o executavel e deseja autorizar este binario? Digite SIM') -cne 'SIM') { exit 1 }
$cfg = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
$existing = @{}
if ($cfg.PSObject.Properties.Name -contains 'windows_mcp' -and $cfg.windows_mcp.observed_apps) {
    $cfg.windows_mcp.observed_apps.PSObject.Properties | ForEach-Object { $existing[$_.Name] = $_.Value }
}
$cfg | Add-Member -NotePropertyName windows_mcp -NotePropertyValue @{enabled=$true; server_exe=$server.FullName; sha256=$hash; observed_apps=$existing} -Force
$backup = "$configPath.backup"
if (-not (Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $configPath -Destination $backup }
$cfg | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $configPath -Encoding UTF8
Write-Host 'Windows MCP autorizado. Reinicie a ponte. Cadastre os aliases de observacao no JSON local.'
