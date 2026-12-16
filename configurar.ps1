$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Instale Python 3.11+ para Windows, com o launcher py.' }
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Instale GitHub CLI: https://cli.github.com/' }
& gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) { throw 'Execute gh auth login --hostname github.com e tente novamente.' }
$owner = (& gh api --hostname github.com user --jq .login).Trim()
if ($LASTEXITCODE -ne 0 -or -not $owner) { throw 'Nao foi possivel validar usuario GitHub.' }
$repo = Read-Host "Nome da fila PRIVADA existente (ex.: $owner/luna-control)"
if ($repo -notmatch '^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$') { throw 'Nome de repositorio invalido.' }
$info = & gh api --hostname github.com "repos/$repo" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $info.private -ne $true -or $info.visibility -ne 'private') { throw 'A fila precisa ser privada.' }
if ($repo.ToLowerInvariant() -eq 'helioconde/luna-mcp') { throw 'Use uma fila separada do repositorio de codigo.' }
$folder = Join-Path $env:LOCALAPPDATA 'LunaMCP'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$target = Join-Path $folder 'config.json'
if (Test-Path $target) { throw "Configuracao existente preservada: $target" }
$config = Get-Content (Join-Path $PSScriptRoot 'config.example.json') -Raw | ConvertFrom-Json
$config.repository = $repo
$config.allowed_author = $owner
$id = & gh api --hostname github.com user --jq .id
if ($LASTEXITCODE -ne 0 -or -not $id) { throw 'Nao foi possivel validar ID GitHub.' }
$config | Add-Member -NotePropertyName allowed_author_id -NotePropertyValue ([long]$id) -Force
$config.apps.notepad = Join-Path $env:WINDIR 'System32\notepad.exe'
$config | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 $target
Write-Host "Configuracao criada em $target"
Write-Host 'Execute iniciar.bat. Depois envie uma issue LUNA com o JSON de status.'
