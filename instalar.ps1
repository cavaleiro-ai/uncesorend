# Instalador do projeto: o chat no navegador e o servidor (API), com UM motor e UM modelo, usados pelos dois.
#
#   instalar.bat                    dois cliques: instala tudo. Rodar de novo continua de onde parou.
#   instalar.bat --modelo Q4_K_M    baixa e passa a usar outra versão do modelo: Q4_K_M, Q5_K_M, Q6_K ou Q8_0
#                                   (ou o nome exato de um .gguf; com --repo dono/repositorio, de outro repositório)
#   instalar.bat --so-chat          só o chat, para usar o modelo de OUTRO PC da rede (não baixa motor nem modelo)
#   instalar.bat --sem-abrir        não pergunta o que abrir no fim
#   instalar.bat --aceito-termos    aceita os Termos de Uso e a Licença sem perguntar (para instalação automática)
#
# As mesmas opções valem por variável de ambiente (útil com o comando da internet, instalar-web.ps1):
#   UNCESOREND_MODELO, UNCESOREND_REPO, UNCESOREND_SO_CHAT=1, UNCESOREND_SEM_ABRIR=1, UNCESOREND_ACEITO_TERMOS=1
#
# Na primeira vez, antes de mexer em qualquer coisa, ele mostra o resumo dos Termos de Uso (TERMOS_DE_USO.md) e da
# Licença (LICENSE) e só continua com o aceite (S). O aceite fica em local_data\termos_aceitos.txt.
#
# Tudo fica dentro desta pasta: .venv\ (chat), firebase-worker\.venv\ (servidor), llama.cpp\ (motor) e models\
# (modelo). Fora dela só vai o Python 3.12, se faltar: instalado para o seu usuário, sem senha de administrador.

$ErrorActionPreference = 'Continue'      # erros de programas externos são conferidos um a um ($LASTEXITCODE)
$ProgressPreference = 'SilentlyContinue'
$Raiz = $PSScriptRoot
Set-Location -LiteralPath $Raiz
$Inicio = Get-Date
$Utf8 = New-Object System.Text.UTF8Encoding($false)

# ------------------------------------------------------------------------------------------------ opções
$Opcoes = @($args)
function Tem([string]$nome) { foreach ($o in $Opcoes) { if ("$o" -ieq $nome) { return $true } }; return $false }
function Depois([string]$nome) {
    for ($i = 0; $i -lt $Opcoes.Count - 1; $i++) { if ("$($Opcoes[$i])" -ieq $nome) { return [string]$Opcoes[$i + 1] } }
    return ''
}
$SoChat = (Tem '--so-chat') -or (Tem '-SoChat') -or ($env:UNCESOREND_SO_CHAT -eq '1')
$SemAbrir = (Tem '--sem-abrir') -or ($env:UNCESOREND_SEM_ABRIR -eq '1')
$AceitoTermos = (Tem '--aceito-termos') -or ($env:UNCESOREND_ACEITO_TERMOS -eq '1')
$ModeloPedido = Depois '--modelo'
if (-not $ModeloPedido) { $ModeloPedido = [string]$env:UNCESOREND_MODELO }
$RepoPedido = Depois '--repo'
if (-not $RepoPedido) { $RepoPedido = [string]$env:UNCESOREND_REPO }

# ------------------------------------------------------------------------------------------------ mensagens
function Etapa([string]$t) { Write-Host ''; Write-Host $t -ForegroundColor Cyan }
function Ok([string]$t) { Write-Host "      $t" -ForegroundColor Green }
function Info([string]$t) { Write-Host "      $t" }
function Aviso([string]$t) { Write-Host "      ATENÇÃO: $t" -ForegroundColor Yellow }
function Falhar([string]$t) {
    Write-Host ''
    Write-Host "[erro] $t" -ForegroundColor Red
    exit 1
}

# ------------------------------------------------------------------------------------------------ caminhos e configurações
$WorkerDir = Join-Path $Raiz 'firebase-worker'
$EnvPath = Join-Path $WorkerDir 'worker.env'
$CfgPath = Join-Path $Raiz 'config.json'
if (-not (Test-Path -LiteralPath $CfgPath)) { Falhar "config.json não encontrado em $Raiz. Rode o instalar.bat de dentro da pasta do projeto." }
$Cfg = [IO.File]::ReadAllText($CfgPath) | ConvertFrom-Json

function Caminho([string]$p, [string]$base) {
    if (-not $base) { $base = $Raiz }
    if (-not $p) { return '' }
    if ([IO.Path]::IsPathRooted($p)) { return $p }
    return (Join-Path $base $p)
}
function Relativo([string]$p) {
    $r = $Raiz.TrimEnd('\') + '\'
    if ($p.StartsWith($r, [StringComparison]::OrdinalIgnoreCase)) { return $p.Substring($r.Length).Replace('\', '/') }
    return $p.Replace('\', '/')
}

# worker.env: lê e troca uma linha CHAVE=valor, mantendo o resto do arquivo como está
function Ler-Env([string]$chave) {
    if (-not (Test-Path -LiteralPath $EnvPath)) { return '' }
    foreach ($linha in [IO.File]::ReadAllLines($EnvPath)) {
        $t = $linha.Trim()
        if ($t.StartsWith('#') -or -not $t.Contains('=')) { continue }
        $par = $t.Split('=', 2)
        if ($par[0].Trim() -eq $chave) { return $par[1].Trim() }
    }
    return ''
}
function Gravar-Env([string]$chave, [string]$valor) {
    $texto = [IO.File]::ReadAllText($EnvPath)
    $nl = "`n"
    if ($texto.Contains("`r`n")) { $nl = "`r`n" }
    $linha = "$chave=$valor"
    $rx = New-Object Text.RegularExpressions.Regex(('^[ \t]*' + [regex]::Escape($chave) + '[ \t]*=[^\r\n]*'), 'Multiline')
    if ($rx.IsMatch($texto)) {
        $texto = $rx.Replace($texto, ([Text.RegularExpressions.MatchEvaluator]{ param($m) $linha }.GetNewClosure()), 1)
    } else {
        if ($texto.Length -and -not $texto.EndsWith("`n")) { $texto += $nl }
        $texto += $linha + $nl
    }
    [IO.File]::WriteAllText($EnvPath, $texto, $Utf8)
}
# config.json do chat: troca só o valor de um campo de texto, sem reformatar o arquivo
function Gravar-Config([string]$chave, [string]$valor) {
    $texto = [IO.File]::ReadAllText($CfgPath)
    $json = '"' + $valor.Replace('\', '\\').Replace('"', '\"') + '"'
    $rx = New-Object Text.RegularExpressions.Regex(('("' + [regex]::Escape($chave) + '"\s*:\s*)"(?:[^"\\]|\\.)*"'))
    if (-not $rx.IsMatch($texto)) { Aviso "o config.json não tem o campo $chave"; return }
    $texto = $rx.Replace($texto, ([Text.RegularExpressions.MatchEvaluator]{ param($m) $m.Groups[1].Value + $json }.GetNewClosure()), 1)
    [IO.File]::WriteAllText($CfgPath, $texto, $Utf8)
}

# ------------------------------------------------------------------------------------------------ download
# usa o curl e o tar que vêm no Windows: os do Git (ou MSYS) no PATH entendem C:\ como o nome de outro computador
$SisCurl = Join-Path $env:SystemRoot 'System32\curl.exe'
$SisTar = Join-Path $env:SystemRoot 'System32\tar.exe'
function Baixar([string]$url, [string]$destino, [switch]$Silencioso) {
    if (Test-Path -LiteralPath $SisCurl) {
        $a = @('-fL', '-C', '-', '--retry', '5', '--retry-delay', '5', '-o', $destino, $url)
        if ($Silencioso) { $a = @('-sS') + $a } else { $a = @('-#') + $a }
        & $SisCurl @a
        return ($LASTEXITCODE -eq 0)
    }
    try { Invoke-WebRequest -Uri $url -OutFile $destino -UseBasicParsing -ErrorAction Stop; return $true } catch { return $false }
}
function Extrair([string]$zip, [string]$pasta) {
    New-Item -ItemType Directory -Force -Path $pasta | Out-Null
    if (Test-Path -LiteralPath $SisTar) {
        & $SisTar -xf $zip -C $pasta
        return ($LASTEXITCODE -eq 0)
    }
    try { Expand-Archive -LiteralPath $zip -DestinationPath $pasta -Force -ErrorAction Stop; return $true } catch { return $false }
}

# ------------------------------------------------------------------------------------------------ placa de vídeo
function Ler-Placa {
    $r = @{ nome = ''; mb = 0; driver = '' }
    $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $smi) { return $r }
    $linhas = & $smi.Source --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits 2>$null
    foreach ($l in @($linhas)) {
        $p = @("$l".Split(',') | ForEach-Object { $_.Trim() })
        $mb = 0
        if ($p.Count -ge 3 -and [int]::TryParse($p[1], [ref]$mb) -and $mb -gt $r.mb) { $r.nome = $p[0]; $r.mb = $mb; $r.driver = $p[2] }
    }
    return $r
}
function Livre-GB([string]$pasta) {
    try { return [math]::Round((New-Object IO.DriveInfo((Split-Path -Qualifier $pasta))).AvailableFreeSpace / 1GB, 1) } catch { return -1 }
}

# ------------------------------------------------------------------------------------------------ modelo
$Prefixo = 'cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-'
$TamanhoGB = @{ 'Q4_K_M' = 13.4; 'Q5_K_M' = 15.6; 'Q6_K' = 18.0; 'Q8_0' = 23.3 }   # como o Windows mostra
function Arquivo-Do-Modelo([string]$m) { if ($m -match '\.gguf$') { return $m }; return $Prefixo + $m.ToUpper() + '.gguf' }
function Quant([string]$arquivo) { if ($arquivo -match '-(I?Q\d\w*?)\.gguf$') { return $Matches[1].ToUpper() }; return $arquivo }
# onde procurar um .gguf: a pasta do chat (config.json), models\ da pasta principal, a models\ antiga do servidor e as
# pastas de MODELS_DIR do worker.env
function Pastas-De-Modelos {
    $l = New-Object System.Collections.Generic.List[string]
    foreach ($p in @((Caminho ([string]$Cfg.models_dir)), (Join-Path $Raiz 'models'), (Join-Path $WorkerDir 'models'))) {
        if ($p -and -not $l.Contains($p)) { $l.Add($p) }
    }
    foreach ($p in (Ler-Env 'MODELS_DIR').Split(';')) {
        $p = $p.Trim()
        if ($p) { $p = Caminho $p $WorkerDir; if (-not $l.Contains($p)) { $l.Add($p) } }
    }
    return $l
}
function Achar-Modelo([string]$arquivo) {
    if (-not $arquivo) { return $null }
    foreach ($d in (Pastas-De-Modelos)) {
        $f = Join-Path $d $arquivo
        if (Test-Path -LiteralPath $f) { return (Get-Item -LiteralPath $f) }
    }
    return $null
}

# ------------------------------------------------------------------------------------------------ Python 3.12
function Achar-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $exe = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe) { return ("$(@($exe)[-1])").Trim() }
    }
    foreach ($p in @((Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'), (Join-Path $env:ProgramFiles 'Python312\python.exe'))) {
        if (Test-Path -LiteralPath $p) { return $p }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notmatch 'WindowsApps') {
        $v = & $cmd.Source -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ("$v".Trim() -eq '3.12') { return $cmd.Source }
    }
    return ''
}
function Instalar-Python {
    $versao = '3.12.10'
    $exe = Join-Path $env:TEMP "python-$versao-amd64.exe"
    Info "baixando o Python $versao (27 MB) ..."
    if (-not (Baixar "https://www.python.org/ftp/python/$versao/python-$versao-amd64.exe" $exe -Silencioso)) {
        Falhar 'não consegui baixar o Python. Confira a internet e rode o instalar.bat de novo.'
    }
    Info 'instalando o Python só para o seu usuário (não pede senha de administrador) ...'
    $p = Start-Process -FilePath $exe -Wait -PassThru -ArgumentList @('/quiet', 'InstallAllUsers=0', 'PrependPath=1',
        'Include_launcher=1', 'InstallLauncherAllUsers=0', 'Include_test=0', 'Include_doc=0', 'Shortcuts=0')
    Remove-Item -LiteralPath $exe -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) {
        Falhar ("o instalador do Python terminou com o código $($p.ExitCode). Instale à mão: python.org, Python 3.12.10, " +
            "Windows installer (64-bit), marcando 'Add python.exe to PATH'. Depois rode o instalar.bat de novo.")
    }
}
# cria (ou conserta) o ambiente .venv de uma pasta e instala as bibliotecas dela
function Preparar-Venv([string]$pasta, [string]$nome) {
    $venv = Join-Path $pasta '.venv'
    $vpy = Join-Path $venv 'Scripts\python.exe'
    if (Test-Path -LiteralPath $vpy) {
        & $vpy -c "import sys" 2>$null
        if ($LASTEXITCODE -ne 0) {
            Info 'ambiente copiado de outro PC: recriando ...'
            Remove-Item -LiteralPath $venv -Recurse -Force
        }
    }
    if (-not (Test-Path -LiteralPath $vpy)) {
        Info "criando o ambiente do $nome ..."
        & $Python -m venv $venv | Out-Host
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $vpy)) { Falhar "não consegui criar o ambiente Python em $venv" }
    }
    Info 'instalando as bibliotecas ...'
    & $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $pasta 'requirements.txt') | Out-Host
    if ($LASTEXITCODE -ne 0) { Falhar 'a instalação das bibliotecas falhou (internet instável?). Rode o instalar.bat de novo.' }
    Ok "$nome pronto"
    return $vpy
}

# ------------------------------------------------------------------------------------------------ termos de uso
# Mostra o resumo dos Termos de Uso e da Licença e só segue com o aceite. Fica registrado em
# local_data\termos_aceitos.txt: rodar de novo não pergunta outra vez, até mudar a versão dos termos.
$TermosVersao = '1.0'
$TermosMarca = Join-Path $Raiz 'local_data\termos_aceitos.txt'
function Termos-Aceitos {
    if (-not (Test-Path -LiteralPath $TermosMarca)) { return $false }
    try { $t = [IO.File]::ReadAllText($TermosMarca) } catch { return $false }
    return ($t -match ('(?m)^versao=' + [regex]::Escape($TermosVersao) + '\s*$'))
}
function Gravar-Aceite([string]$como) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $TermosMarca) | Out-Null
    $linhas = @("versao=$TermosVersao", "aceito_em=$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))", "como=$como",
        'textos=TERMOS_DE_USO.md e LICENSE, na pasta do projeto')
    [IO.File]::WriteAllText($TermosMarca, (($linhas -join "`r`n") + "`r`n"), $Utf8)
}
function Abrir-Termos {
    $abriu = $false
    foreach ($f in @('TERMOS_DE_USO.md', 'LICENSE')) {
        $p = Join-Path $Raiz $f
        if (Test-Path -LiteralPath $p) { Start-Process -FilePath 'notepad.exe' -ArgumentList ('"' + $p + '"'); $abriu = $true }
    }
    if ($abriu) { Write-Host ' Abri o texto completo no Bloco de Notas. Depois de ler, responda aqui.' }
    else { Write-Host ' Não achei os textos nesta pasta. Leia em https://github.com/cavaleiro-ai/uncesorend/blob/main/TERMOS_DE_USO.md' }
}
function Pedir-Aceite {
    if (Termos-Aceitos) { return }
    if ($AceitoTermos) {
        Gravar-Aceite 'opção --aceito-termos ou variável UNCESOREND_ACEITO_TERMOS=1'
        Write-Host ''
        Write-Host " Termos de Uso e Licença (versão $TermosVersao) aceitos pela opção de instalação automática." -ForegroundColor DarkGray
        return
    }
    Write-Host ''
    Write-Host ' TERMOS DE USO E LICENÇA: leia antes de instalar' -ForegroundColor Yellow
    Write-Host ' ----------------------------------------------------------------------' -ForegroundColor Yellow
    Write-Host ' - Feito para fins acadêmicos (estudo, ensino e pesquisa). É gratuito e vem SEM GARANTIA:'
    Write-Host '   você instala e usa por sua conta e risco.'
    Write-Host ' - O modelo de IA não tem censura: pode errar, inventar e gerar conteúdo ofensivo ou ilegal.'
    Write-Host '   O que você pede e o que faz com as respostas é responsabilidade só sua.'
    Write-Host ' - O autor não responde por nenhum dano (perda de dados, problema no PC ou na placa, invasão,'
    Write-Host '   uso indevido por você ou por quem você der acesso), na máxima extensão permitida pela lei.'
    Write-Host ' - Proibido para menores de 18 anos e para qualquer uso ilegal.'
    Write-Host ' - Pode usar, copiar, modificar e compartilhar de graça, sem vender, mantendo visível o'
    Write-Host '   crédito "Siga @cavaleiro.ai no Instagram".'
    Write-Host ''
    Write-Host ' Texto completo, nesta pasta: TERMOS_DE_USO.md (Termos de Uso) e LICENSE (Licença).'
    $invalidas = 0
    while ($true) {
        Write-Host ''
        try { $r = Read-Host ' Você aceita os Termos de Uso e a Licença? S = aceito, N = cancelar, L = ler o texto completo' }
        catch { $r = $null }
        if ($null -eq $r) { break }                       # sem teclado (entrada redirecionada ou fechada): não aceita
        $r = $r.Trim().ToUpperInvariant()
        if ($r -in @('S', 'SIM', 'ACEITO')) {
            Gravar-Aceite 'digitou S no instalador'
            Ok "Termos de Uso e Licença (versão $TermosVersao) aceitos. Registro: local_data\termos_aceitos.txt"
            return
        }
        if ($r -in @('N', 'NAO', 'NÃO')) { break }
        if ($r -in @('L', 'LER')) { Abrir-Termos; $invalidas = 0; continue }
        $invalidas++
        if ($invalidas -ge 5) { break }
        Write-Host ' Digite S e aperte Enter para aceitar, N para cancelar ou L para ler o texto completo.' -ForegroundColor Yellow
    }
    Write-Host ''
    Write-Host ' Instalação cancelada: sem aceitar os Termos de Uso e a Licença não dá para instalar.' -ForegroundColor Yellow
    Write-Host ' O instalador parou sem mudar nada no PC. Mudou de ideia? Rode o instalador de novo.'
    Write-Host " Se não for usar o projeto, pode apagar a pasta $Raiz."
    Write-Host ' Instalação automática (sem teclado): rode antes  $env:UNCESOREND_ACEITO_TERMOS = ''1''  ou use --aceito-termos.'
    exit 1
}

# ================================================================================================ instalação
Write-Host ''
Write-Host '======================================================================' -ForegroundColor Cyan
Write-Host ' Instalador: Dolphin Mistral 24B no seu PC (chat no navegador + servidor)' -ForegroundColor Cyan
Write-Host " Pasta: $Raiz" -ForegroundColor Cyan
Write-Host '======================================================================' -ForegroundColor Cyan

# antes de qualquer mudança no PC: aceite dos Termos de Uso e da Licença (sai aqui se não aceitar)
Pedir-Aceite

# arquivos de um ZIP baixado pelo navegador vêm marcados como "da internet": tira a marca, para o Windows não
# perguntar de novo a cada .bat
foreach ($d in @($Raiz, $WorkerDir)) {
    Get-ChildItem -LiteralPath $d -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Extension -in '.bat', '.ps1', '.cmd' } | Unblock-File -ErrorAction SilentlyContinue
}

# ------------------------------------------------------------------------------------------------ 1. este PC
Etapa '[1/6] Conferindo este PC'
if (-not [Environment]::Is64BitOperatingSystem) { Falhar 'este projeto precisa do Windows de 64 bits.' }
$Placa = Ler-Placa
if ($env:UNCESOREND_VRAM_MB) { $Placa.mb = [int]$env:UNCESOREND_VRAM_MB; if (-not $Placa.nome) { $Placa.nome = 'placa simulada' } }   # testes
if ($SoChat) {
    Ok 'só o chat: o modelo vai rodar em outro PC da rede'
} elseif (-not $Placa.nome) {
    Aviso 'não achei placa de vídeo NVIDIA, ou o driver dela não está instalado.'
    Info 'Sem ela o modelo não roda neste PC. Vou instalar só o chat, para usar o modelo de outro PC da rede.'
    Info 'Este PC tem placa NVIDIA? Instale o driver (nvidia.com/drivers), reinicie e rode o instalar.bat de novo.'
    $SoChat = $true
} else {
    $VramGB = [math]::Round($Placa.mb / 1024)
    Ok "placa de vídeo: $($Placa.nome), $VramGB GB"
    $maior = 0
    [void][int]::TryParse(("$($Placa.driver)".Split('.')[0]), [ref]$maior)
    if ($maior -gt 0 -and $maior -lt 550) {
        Aviso "o driver da NVIDIA ($($Placa.driver)) é antigo: o motor precisa do 550 ou mais novo. Atualize em nvidia.com/drivers e reinicie o PC."
    } elseif ($Placa.driver) {
        Ok "driver da NVIDIA: $($Placa.driver)"
    }
    if ($Placa.mb -lt 15000) {
        Aviso "a placa tem $VramGB GB e o recomendado é 16 GB ou mais: o modelo roda, mas parte dele fica na RAM e as respostas ficam lentas."
    }
}

$Alvo = ''; $Motivo = ''; $Achado = $null; $Q = ''
if (-not $SoChat) {
    $Repo = $RepoPedido
    if (-not $Repo) { $Repo = [string]$Cfg.model_repo }
    $GgufServidor = Ler-Env 'GGUF_FILE'
    if ($ModeloPedido) {
        $Alvo = Arquivo-Do-Modelo $ModeloPedido; $Motivo = 'o que você pediu'
    } elseif ($GgufServidor -and (Achar-Modelo $GgufServidor)) {
        $Alvo = $GgufServidor; $Motivo = 'já estava baixado'
    } elseif ([string]$Cfg.model_file -and (Achar-Modelo ([string]$Cfg.model_file))) {
        $Alvo = [string]$Cfg.model_file; $Motivo = 'já estava baixado'
    } elseif ($Placa.mb -ge 23000) {
        $Alvo = Arquivo-Do-Modelo 'Q6_K'; $Motivo = 'a melhor versão que cabe na sua placa'
    } else {
        $Alvo = Arquivo-Do-Modelo 'Q4_K_M'; $Motivo = 'a versão que cabe na sua placa'
    }
    $Q = Quant $Alvo
    $Achado = Achar-Modelo $Alvo
    $tam = $TamanhoGB[$Q]
    $txt = $Q
    if ($tam) { $txt = "$Q, $tam GB" }
    Ok "modelo: $txt ($Motivo)"
    if (-not $Achado -and $tam) {
        $livre = Livre-GB $Raiz
        $precisa = [math]::Ceiling($tam + 2)
        if ($livre -ge 0 -and $livre -lt $precisa) {
            Falhar "o disco tem $livre GB livres e a instalação precisa de uns $precisa GB. Libere espaço e rode o instalar.bat de novo."
        }
        if ($livre -ge 0) { Ok "espaço livre no disco: $livre GB" }
    }
}

# ------------------------------------------------------------------------------------------------ 2. Python
Etapa '[2/6] Python 3.12'
$Python = Achar-Python
if (-not $Python) {
    Instalar-Python
    $Python = Achar-Python
    if (-not $Python) { Falhar 'o Python foi instalado, mas não o encontrei. Feche esta janela e rode o instalar.bat de novo.' }
}
Ok "Python: $Python"

# ------------------------------------------------------------------------------------------------ 3. chat
Etapa '[3/6] Chat no navegador'
$ChatPy = Preparar-Venv $Raiz 'chat'

# ------------------------------------------------------------------------------------------------ 4. servidor
Etapa '[4/6] Servidor (API)'
if ($SoChat) { Info 'pulado: só o chat' } else { $WorkerPy = Preparar-Venv $WorkerDir 'servidor' }

# ------------------------------------------------------------------------------------------------ 5. motor
Etapa '[5/6] Motor llama.cpp (CUDA)'
$Motor = ''
if ($SoChat) {
    Info 'pulado: só o chat'
} else {
    $cands = @((Caminho ([string]$Cfg.llama_cpp_dir)), (Join-Path $Raiz 'llama.cpp'), (Join-Path $WorkerDir 'llama.cpp'))
    $ld = Ler-Env 'LLAMACPP_DIR'
    if ($ld) { $cands = @((Caminho $ld $WorkerDir)) + $cands }
    foreach ($d in $cands) { if ($d -and (Test-Path -LiteralPath (Join-Path $d 'llama-server.exe'))) { $Motor = $d; break } }
    if ($Motor) {
        Ok "já instalado em $Motor"
    } else {
        $Motor = Join-Path $Raiz 'llama.cpp'
        $rel = [string]$Cfg.llama_cpp_release
        $base = "https://github.com/ggml-org/llama.cpp/releases/download/$rel"
        $tmp = Join-Path $env:TEMP "uncesorend_llamacpp_$rel"
        New-Item -ItemType Directory -Force -Path $tmp | Out-Null
        Info "baixando o llama.cpp $rel com CUDA (uns 0,6 GB) ..."
        foreach ($f in @("llama-$rel-bin-win-cuda-12.4-x64.zip", 'cudart-llama-bin-win-cuda-12.4-x64.zip')) {
            $zip = Join-Path $tmp $f
            if (-not (Test-Path -LiteralPath $zip)) {
                Info $f
                if (-not (Baixar "$base/$f" "$zip.part")) { Falhar 'o download do motor parou. Rode o instalar.bat de novo: ele continua de onde parou.' }
                Move-Item -LiteralPath "$zip.part" -Destination $zip -Force
            }
            if (-not (Extrair $zip $Motor)) {
                Remove-Item -LiteralPath $zip -ErrorAction SilentlyContinue
                Falhar "o arquivo $f veio corrompido. Rode o instalar.bat de novo."
            }
        }
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path -LiteralPath (Join-Path $Motor 'llama-server.exe'))) { Falhar "llama-server.exe não apareceu em $Motor depois de extrair." }
        Ok "motor instalado em $Motor"
    }
}

# ------------------------------------------------------------------------------------------------ 6. modelo
Etapa '[6/6] Modelo'
if ($SoChat) {
    Info 'pulado: só o chat'
} elseif ($Achado) {
    Ok "já baixado: $($Achado.FullName)"
} else {
    $pastaModelos = Join-Path $Raiz 'models'
    Info "baixando $Alvo"
    $quanto = 'é a parte demorada'
    if ($tam) { $quanto = "é a parte demorada ($tam GB)" }
    Info "$quanto. Se a internet cair, rode o instalar.bat de novo e o download continua."
    $env:HF_XET_HIGH_PERFORMANCE = '1'     # baixa em várias partes ao mesmo tempo
    & $ChatPy -X utf8 (Join-Path $Raiz 'app\download_model.py') --repo $Repo --file $Alvo --dir $pastaModelos
    if ($LASTEXITCODE -ne 0) { Falhar 'o download do modelo parou. Rode o instalar.bat de novo: ele continua de onde parou.' }
    $Achado = Achar-Modelo $Alvo
    if (-not $Achado) { Falhar "o modelo não apareceu em $pastaModelos depois do download." }
    Ok "modelo salvo em $($Achado.FullName)"
}

# ------------------------------------------------------------------------------------------------ configurações
if (-not $SoChat) {
    Etapa 'Ajustando as configurações'
    # servidor: worker.env (a chave da API é criada na primeira vez que ele liga)
    $envNovo = $false
    if (-not (Test-Path -LiteralPath $EnvPath)) {
        Copy-Item -LiteralPath (Join-Path $WorkerDir 'worker.env.example') -Destination $EnvPath
        $envNovo = $true
        Ok 'servidor: worker.env criado'
    }
    if ($envNovo -or $ModeloPedido -or -not (Achar-Modelo (Ler-Env 'GGUF_FILE'))) {
        Gravar-Env 'GGUF_FILE' $Alvo
        Ok "servidor: modelo padrão $Q"
    }
    if ($envNovo -and $Placa.mb -gt 0 -and $Placa.mb -lt 23000) {
        # o mesmo que o perfil "Placa de 16 GB" do painel: 2 conversas de 8 mil tokens cabem junto com o Q4_K_M
        $p16 = [ordered]@{ LLAMACPP_PARALLEL = '2'; LLAMACPP_CTX_TOTAL = '16384'; LLAMACPP_KV_TYPE = 'q8_0'
                           MAX_TOKENS = '1024'; RECENT_TURNS = '6'; MAX_CONTEXT_CHARS = '16000' }
        foreach ($k in @($p16.Keys)) { Gravar-Env $k $p16[$k] }
        Ok 'servidor: contexto ajustado para a placa (perfil Placa de 16 GB: 2 conversas de 8 mil tokens)'
    }
    $md = Ler-Env 'MODELS_DIR'       # pastas escolhidas à mão que não têm o modelo: acrescenta a dele
    if ($md) {
        $tem = $false
        foreach ($p in $md.Split(';')) { $p = $p.Trim(); if ($p -and (Test-Path -LiteralPath (Join-Path (Caminho $p $WorkerDir) $Alvo))) { $tem = $true } }
        if (-not $tem) { Gravar-Env 'MODELS_DIR' ($md.TrimEnd(';') + ';' + $Achado.DirectoryName); Ok 'servidor: pasta do modelo incluída em MODELS_DIR' }
    }
    $ld = Ler-Env 'LLAMACPP_DIR'
    if ($ld -and -not (Test-Path -LiteralPath (Join-Path (Caminho $ld $WorkerDir) 'llama-server.exe'))) {
        Gravar-Env 'LLAMACPP_DIR' $Motor
        Ok "servidor: LLAMACPP_DIR = $Motor"
    }
    # chat: config.json aponta para o mesmo motor e o mesmo modelo
    $dirChat = Caminho ([string]$Cfg.models_dir)
    $temNoChat = $dirChat -and [string]$Cfg.model_file -and (Test-Path -LiteralPath (Join-Path $dirChat ([string]$Cfg.model_file)))
    if ($ModeloPedido -or -not $temNoChat) {
        Gravar-Config 'model_file' $Alvo
        Gravar-Config 'models_dir' (Relativo $Achado.DirectoryName)
        Ok "chat: modelo $Q"
    }
    $motorChat = Caminho ([string]$Cfg.llama_cpp_dir)
    if (-not $motorChat -or -not (Test-Path -LiteralPath (Join-Path $motorChat 'llama-server.exe'))) {
        Gravar-Config 'llama_cpp_dir' (Relativo $Motor)
        Ok 'chat: usa o mesmo motor do servidor'
    }
    Ok 'chat e servidor usam o mesmo motor e o mesmo modelo'
}

# ------------------------------------------------------------------------------------------------ fim
$dur = (Get-Date) - $Inicio
Write-Host ''
Write-Host '======================================================================' -ForegroundColor Green
Write-Host (' Pronto! Instalação concluída em {0} min {1:00} s.' -f [int][math]::Floor($dur.TotalMinutes), $dur.Seconds) -ForegroundColor Green
Write-Host ''
Write-Host " Para abrir depois, na pasta $($Raiz):"
Write-Host '   start_chat.bat   chat no navegador'
if ($SoChat) {
    Write-Host '                    (em Configurações > LLM > Adicionar PC, cole o endereço e a chave do PC'
    Write-Host '                    que roda o modelo: aba Acesso do painel dele)'
} else {
    Write-Host '   start.bat        servidor com painel (Cursor, VS Code, outros PCs, internet)'
}
Write-Host '======================================================================' -ForegroundColor Green
if (-not $SemAbrir) {
    Write-Host ''
    if ($SoChat) {
        Write-Host ' Abrir o chat agora? 1 = sim, 0 = não (em 60 s abre sozinho): ' -NoNewline
        & choice.exe /C 10 /N /T 60 /D 1
        if ($LASTEXITCODE -eq 1) { Start-Process -FilePath (Join-Path $Raiz 'start_chat.bat') -WorkingDirectory $Raiz }
    } else {
        Write-Host ' O que abrir agora? 1 = chat, 2 = servidor, 0 = nada (em 60 s abre o chat): ' -NoNewline
        & choice.exe /C 120 /N /T 60 /D 1
        if ($LASTEXITCODE -eq 1) { Start-Process -FilePath (Join-Path $Raiz 'start_chat.bat') -WorkingDirectory $Raiz }
        elseif ($LASTEXITCODE -eq 2) { Start-Process -FilePath (Join-Path $Raiz 'start.bat') -WorkingDirectory $Raiz }
    }
}
exit 0
