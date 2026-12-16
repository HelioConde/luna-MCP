param(
    [Parameter(Mandatory=$true)][string]$ServerExe
)
$ErrorActionPreference = 'Stop'
$server = Get-Item -LiteralPath $ServerExe
if ($server.PSIsContainer -or $server.Name -ne 'Sbroenne.WindowsMcp.exe') {
    throw 'Selecione o executavel standalone oficial do Windows MCP.'
}
if (-not (Get-Command openclaw -ErrorAction SilentlyContinue)) {
    throw 'Instale e configure o OpenClaw CLI antes.'
}
Write-Host 'O Windows MCP pode operar janelas, teclado e mouse. Use apenas em uma sessao local confiavel.'
if ((Read-Host 'Registrar o servidor local no OpenClaw? Digite SIM') -cne 'SIM') { exit 1 }
& openclaw mcp add windows --command $server.FullName
if ($LASTEXITCODE -ne 0) { throw 'Falha no registro. Consulte openclaw mcp add --help.' }
# Force approval posture; do not silently continue if the setting fails.
& openclaw mcp configure windows --approval prompt
if ($LASTEXITCODE -ne 0) {
    Write-Warning 'Nao foi possivel configurar aprovacao. Desabilite o servidor na UI ate revisar as permissoes.'
    exit 1
}
& openclaw mcp doctor windows --probe
if ($LASTEXITCODE -ne 0) { throw 'Servidor registrado, mas teste de conexao falhou.' }
Write-Host 'Revise tambem a politica de ferramentas do agente e o sandbox. Nao habilite acesso irrestrito.'
