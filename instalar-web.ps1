# Instala o projeto pela internet com UM comando. Abra o PowerShell, cole a linha abaixo e aperte Enter:
#
#   irm https://raw.githubusercontent.com/cavaleiro-ai/uncesorend/main/instalar-web.ps1 | iex
#
# Baixa o projeto (ZIP do GitHub) para C:\uncesorend e roda o instalar.ps1 de la (chat + servidor, um modelo so).
# Rodar de novo ATUALIZA os arquivos do projeto e mantem configuracoes, chave, modelos e conversas.
#
# Outra pasta: rode antes   $env:UNCESOREND_PASTA = 'D:\IA\uncesorend'
# Opcoes do instalador (veja o instalar.ps1): $env:UNCESOREND_MODELO = 'Q4_K_M'   $env:UNCESOREND_SO_CHAT = '1'
#
# Ao baixar e instalar, voce aceita os Termos de Uso (TERMOS_DE_USO.md) e a Licenca (LICENSE) do projeto. O instalador
# mostra um resumo e pede o aceite (S). Instalacao automatica, sem perguntas: $env:UNCESOREND_ACEITO_TERMOS = '1'
#
# Este arquivo so tem letras sem acento de proposito: o "irm | iex" nao aceita a marca BOM que o UTF-8 com acentos usa.
& {
    $repo = 'cavaleiro-ai/uncesorend'
    $ramo = 'main'
    $zipUrl = $env:UNCESOREND_ZIP_URL
    if (-not $zipUrl) { $zipUrl = "https://github.com/$repo/archive/refs/heads/$ramo.zip" }
    $destino = $env:UNCESOREND_PASTA
    if (-not $destino) { $destino = 'C:\uncesorend' }
    $ProgressPreference = 'SilentlyContinue'
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

    Write-Host ''
    Write-Host " Baixando o projeto para $destino ..." -ForegroundColor Cyan
    Write-Host ' Ao baixar e instalar, voce aceita os Termos de Uso e a Licenca do projeto (TERMOS_DE_USO.md e LICENSE).'
    if (Test-Path -LiteralPath $destino) {
        $itens = @(Get-ChildItem -LiteralPath $destino -Force -ErrorAction SilentlyContinue)
        $nossa = (Test-Path -LiteralPath (Join-Path $destino 'instalar.ps1')) -or (Test-Path -LiteralPath (Join-Path $destino 'start.bat'))
        if ($itens.Count -gt 0 -and -not $nossa) {
            Write-Host " [erro] A pasta $destino ja existe e nao e deste projeto. Apague ou renomeie a pasta," -ForegroundColor Red
            Write-Host "        ou escolha outra:  `$env:UNCESOREND_PASTA = 'D:\IA\uncesorend'  e rode o comando de novo." -ForegroundColor Red
            return
        }
        if ($itens.Count -gt 0) { Write-Host ' Instalacao anterior encontrada: atualizando os arquivos (configuracoes, modelos e conversas ficam).' }
    }
    $tmp = Join-Path $env:TEMP ('uncesorend_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    try {
        $zip = Join-Path $tmp 'projeto.zip'
        $ok = $false
        $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
        if (Test-Path -LiteralPath $curl) {
            & $curl -fsSL --retry 3 -o $zip $zipUrl
            $ok = ($LASTEXITCODE -eq 0)
        } else {
            try { Invoke-WebRequest -Uri $zipUrl -OutFile $zip -UseBasicParsing -ErrorAction Stop; $ok = $true } catch { $ok = $false }
        }
        if (-not $ok -or -not (Test-Path -LiteralPath $zip)) {
            Write-Host " [erro] Nao consegui baixar $zipUrl . Confira a internet e rode o comando de novo." -ForegroundColor Red
            return
        }
        $x = Join-Path $tmp 'x'
        try { Expand-Archive -LiteralPath $zip -DestinationPath $x -Force -ErrorAction Stop }
        catch { Write-Host ' [erro] O arquivo baixado veio corrompido. Rode o comando de novo.' -ForegroundColor Red; return }
        $pasta = @(Get-ChildItem -LiteralPath $x -Directory) | Select-Object -First 1
        if (-not $pasta -or -not (Test-Path -LiteralPath (Join-Path $pasta.FullName 'instalar.ps1'))) {
            Write-Host ' [erro] O arquivo baixado nao tem o instalar.ps1.' -ForegroundColor Red
            return
        }
        New-Item -ItemType Directory -Force -Path $destino | Out-Null
        & robocopy.exe $pasta.FullName $destino /E /NFL /NDL /NJH /NJS /NP /R:2 /W:2 | Out-Null
        if ($LASTEXITCODE -ge 8) {
            Write-Host " [erro] Nao consegui copiar os arquivos para $destino (algum programa do projeto esta aberto? Feche e tente de novo)." -ForegroundColor Red
            return
        }
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host ' Projeto baixado. Abrindo o instalador ...' -ForegroundColor Cyan
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino 'instalar.ps1')
}
