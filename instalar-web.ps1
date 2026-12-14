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
# Termos de Uso: ANTES de baixar, mostra o resumo dos Termos de Uso (TERMOS_DE_USO.md) e da Licenca (LICENSE) e so
# continua com o aceite (S). O aceite fica em local_data\termos_aceitos.txt, e o instalar.ps1 nao pergunta de novo.
# Instalacao automatica, sem perguntas: rode antes   $env:UNCESOREND_ACEITO_TERMOS = '1'
#
# Este arquivo so tem letras sem acento de proposito: o "irm | iex" nao aceita a marca BOM que o UTF-8 com acentos usa.
# Os textos com acento da tela vem escritos com codigos \uXXXX (o do c cedilha e 00e7) e a funcao U os converte na hora.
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
    $atualizando = $false
    if (Test-Path -LiteralPath $destino) {
        $itens = @(Get-ChildItem -LiteralPath $destino -Force -ErrorAction SilentlyContinue)
        $nossa = (Test-Path -LiteralPath (Join-Path $destino 'instalar.ps1')) -or (Test-Path -LiteralPath (Join-Path $destino 'start.bat'))
        if ($itens.Count -gt 0 -and -not $nossa) {
            Write-Host " [erro] A pasta $destino ja existe e nao e deste projeto. Apague ou renomeie a pasta," -ForegroundColor Red
            Write-Host "        ou escolha outra:  `$env:UNCESOREND_PASTA = 'D:\IA\uncesorend'  e rode o comando de novo." -ForegroundColor Red
            return
        }
        $atualizando = ($itens.Count -gt 0)
    }

    # Termos de Uso: o aceite (S) vem ANTES de baixar qualquer coisa. Pasta que ja tem aceite registrado nao pergunta
    # aqui: o instalar.ps1 confere a versao dos termos e pergunta de novo so se ela mudou.
    function U([string]$t) { [regex]::Unescape($t) }
    $marca = Join-Path $destino 'local_data\termos_aceitos.txt'
    $aceitouAgora = $false
    if ($env:UNCESOREND_ACEITO_TERMOS -ne '1' -and -not (Test-Path -LiteralPath $marca)) {
        $site = "https://github.com/$repo/blob/$ramo"
        Write-Host (U ' TERMOS DE USO E LICEN\u00c7A: leia antes de baixar') -ForegroundColor Yellow
        Write-Host ' ----------------------------------------------------------------------' -ForegroundColor Yellow
        Write-Host (U ' - Feito para fins acad\u00eamicos (estudo, ensino e pesquisa). \u00c9 gratuito e vem SEM GARANTIA:')
        Write-Host (U '   voc\u00ea instala e usa por sua conta e risco.')
        Write-Host (U ' - O modelo de IA n\u00e3o tem censura: pode errar, inventar e gerar conte\u00fado ofensivo ou ilegal.')
        Write-Host (U '   O que voc\u00ea pede e o que faz com as respostas \u00e9 responsabilidade s\u00f3 sua.')
        Write-Host (U ' - O autor n\u00e3o responde por nenhum dano (perda de dados, problema no PC ou na placa, invas\u00e3o,')
        Write-Host (U '   uso indevido por voc\u00ea ou por quem voc\u00ea der acesso), na m\u00e1xima extens\u00e3o permitida pela lei.')
        Write-Host ' - Proibido para menores de 18 anos e para qualquer uso ilegal.'
        Write-Host (U ' - Pode usar, copiar, modificar e compartilhar de gra\u00e7a, sem vender, mantendo vis\u00edvel o')
        Write-Host (U '   cr\u00e9dito "Siga @cavaleiro.ai no Instagram".')
        Write-Host ''
        Write-Host " Texto completo: $site/TERMOS_DE_USO.md"
        Write-Host "                 $site/LICENSE"
        $invalidas = 0
        while ($true) {
            Write-Host ''
            try { $r = Read-Host (U ' Voc\u00ea aceita os Termos de Uso e a Licen\u00e7a? S = aceito, N = cancelar, L = ler o texto completo') }
            catch { $r = $null }
            if ($null -eq $r) { break }                       # sem teclado (entrada redirecionada ou fechada): nao aceita
            $r = $r.Trim().ToUpperInvariant()
            if ($r -in @('S', 'SIM', 'ACEITO')) { $aceitouAgora = $true; break }
            if ($r -in @('N', 'NAO', (U 'N\u00c3O'))) { break }
            if ($r -in @('L', 'LER')) {
                Start-Process "$site/TERMOS_DE_USO.md"
                Start-Process "$site/LICENSE"
                Write-Host ' Abri o texto completo no navegador. Depois de ler, responda aqui.'
                $invalidas = 0
                continue
            }
            $invalidas++
            if ($invalidas -ge 5) { break }
            Write-Host ' Digite S e aperte Enter para aceitar, N para cancelar ou L para ler o texto completo.' -ForegroundColor Yellow
        }
        if (-not $aceitouAgora) {
            Write-Host ''
            Write-Host (U ' Instala\u00e7\u00e3o cancelada: sem aceitar os Termos de Uso e a Licen\u00e7a n\u00e3o d\u00e1 para instalar.') -ForegroundColor Yellow
            Write-Host (U ' Nada foi baixado nem instalado. Mudou de ideia? Rode o comando de novo.')
            Write-Host (U ' Instala\u00e7\u00e3o autom\u00e1tica (sem teclado): rode antes  ') -NoNewline
            Write-Host "`$env:UNCESOREND_ACEITO_TERMOS = '1'"
            return
        }
        Write-Host (U ' Termos de Uso e Licen\u00e7a aceitos.') -ForegroundColor Green
        Write-Host ''
    }

    Write-Host " Baixando o projeto para $destino ..." -ForegroundColor Cyan
    if ($atualizando) { Write-Host ' Instalacao anterior encontrada: atualizando os arquivos (configuracoes, modelos e conversas ficam).' }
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
    if ($aceitouAgora) {
        # registra o aceite igual ao instalar.ps1, com a versao dos termos do projeto baixado: ele nao pergunta de novo.
        # Sem achar a versao, nao registra, e o instalar.ps1 pergunta (pergunta duas vezes, mas nunca aceita sozinho).
        $versao = [regex]::Match([IO.File]::ReadAllText((Join-Path $destino 'instalar.ps1')), "(?m)^\`$TermosVersao = '([^']+)'").Groups[1].Value
        if ($versao) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $marca) | Out-Null
            $linhas = @("versao=$versao", "aceito_em=$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))",
                'como=digitou S no comando de instalacao (instalar-web.ps1), antes de baixar',
                'textos=TERMOS_DE_USO.md e LICENSE, na pasta do projeto')
            [IO.File]::WriteAllText($marca, (($linhas -join "`r`n") + "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
        }
    }
    Write-Host ' Projeto baixado. Abrindo o instalador ...' -ForegroundColor Cyan
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino 'instalar.ps1')
}
