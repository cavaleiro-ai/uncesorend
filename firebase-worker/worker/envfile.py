"""Leitura/escrita do worker.env preservando comentários e ordem, esquema dos campos (com documentação
completa de cada um) e perfis de configuração recomendados por tipo de tarefa. Tudo isso alimenta o painel."""
from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------- #
# Esquema. Cada campo: key, label, type (text|number|bool|select|textarea|password|model),
# help (uma linha), doc = {"what": explicação completa, "ideal": [{"task", "value", "why"}], "notes": str}
# --------------------------------------------------------------------------- #
SCHEMA: list[dict] = [
    {"group": "Motor", "icon": "⚙", "desc": "Qual modelo carregar e como o llama-server usa a GPU.", "fields": [
        {"key": "GGUF_FILE", "label": "Modelo padrão (.gguf)", "type": "model",
         "help": "Arquivo carregado ao iniciar. A lista vem das pastas em MODELS_DIR.",
         "doc": {"what": "Arquivo GGUF do modelo que o worker carrega ao iniciar (quando você não escolhe outro na aba Modelo). "
                         "O sufixo indica a quantização: quanto mais bits por peso (Q8 > Q6 > Q5 > Q4), maior a fidelidade ao modelo "
                         "original e maior o uso de VRAM. Os pesos precisam caber inteiros na GPU para a velocidade normal; se parte for "
                         "para a CPU a geração cai de ~35 para 1-5 tokens/s.",
                 "ideal": [{"task": "Chat geral em RTX 3090 (24 GB)", "value": "Q6_K", "why": "quase sem perda de qualidade, 18 GiB, sobra VRAM para 2-4 conversas"},
                           {"task": "Máxima qualidade", "value": "Q8_0", "why": "23 GiB: só cabe inteiro em placas de 32 GB+; em 24 GB parte vai para a CPU"},
                           {"task": "Muitos usuários ao mesmo tempo", "value": "Q4_K_M", "why": "13 GiB de pesos liberam ~9 GiB para KV cache: 8 conversas de 8k"},
                           {"task": "Placa de 16 GB", "value": "Q4_K_M ou IQ4_XS", "why": "Q6_K não cabe em 16 GB"}],
                 "notes": "Medido na 3090: Q4_K_M 49 tok/s, Q6_K 36 tok/s por conversa. O instalar.bat escolhe pela placa (24 GB: Q6_K; 16 GB: Q4_K_M) "
                          "e baixa outra versão com instalar.bat --modelo Q4_K_M. Coloque outros .gguf nas pastas de MODELS_DIR "
                          "para aparecerem na lista."}},
        {"key": "MODELS_DIR", "label": "Pastas de modelos", "type": "text",
         "help": "Uma ou mais pastas separadas por ';'. Vazio = models\\ da pasta principal (a mesma do chat).",
         "doc": {"what": "Onde o painel procura arquivos .gguf. Aceita várias pastas separadas por ';'; todas aparecem na lista de modelos e, "
                         "quando o mesmo nome existe em duas, vale a primeira. O instalar.bat baixa o modelo em models\\ da pasta principal, "
                         "que o chat também usa.",
                 "ideal": [{"task": "Instalação padrão", "value": "(vazio)", "why": "usa models\\ da pasta principal (e a models\\ antiga desta pasta, se existir)"},
                           {"task": "Reaproveitar modelos já baixados em outro lugar", "value": "models;C:/outra/pasta", "why": "evita duplicar arquivos de 13-25 GB"},
                           {"task": "Modelos em HD externo", "value": "evite", "why": "a carga de 18 GB leva 3-4 min em HD USB contra ~10 s em SSD"}],
                 "notes": "Use barras normais (C:/...) ou invertidas; caminhos com espaço funcionam sem aspas."}},
        {"key": "LLAMACPP_DIR", "label": "Pasta dos binários llama.cpp", "type": "text",
         "help": "Vazio = llama.cpp\\ da pasta principal (o mesmo motor do chat).",
         "doc": {"what": "Pasta com llama-server.exe e as DLLs CUDA (baixadas pelo instalar.bat). Só mude se quiser usar outra build do llama.cpp.",
                 "ideal": [{"task": "Instalação padrão", "value": "(vazio)", "why": "usa llama.cpp\\ da pasta principal (ou o antigo desta pasta, se existir)"}],
                 "notes": "Para atualizar o llama.cpp, apague a pasta llama.cpp e rode o instalar.bat (a versão fica em "
                          "llama_cpp_release, no config.json da pasta principal)."}},
        {"key": "LLAMACPP_PARALLEL", "label": "Conversas simultâneas (slots)", "type": "number",
         "help": "Quantos documentos o motor atende ao mesmo tempo.",
         "doc": {"what": "Número de slots do llama-server: quantas gerações acontecem em paralelo dentro da GPU (batching). Mais slots = mais "
                         "throughput total, mas cada resposta individual fica mais lenta e o contexto total (LLAMACPP_CTX_TOTAL) é dividido entre eles. "
                         "Cada slot precisa de KV cache: contexto por slot × 80 KiB (q8_0).",
                 "ideal": [{"task": "Uso pessoal / poucos usuários", "value": "1-2", "why": "resposta mais rápida por conversa (36 tok/s na Q6_K)"},
                           {"task": "API com vários usuários, Q6_K em 24 GB", "value": "2-4", "why": "99 tok/s agregados com 4 conversas medidos na 3090"},
                           {"task": "Q4_K_M em 24 GB", "value": "4-8", "why": "165 tok/s agregados com 8 conversas"},
                           {"task": "Placa de 16 GB", "value": "2", "why": "pouca VRAM sobrando para KV cache"}],
                 "notes": "WORKER_CONCURRENCY normalmente acompanha este valor. Documentos do mesmo chat nunca rodam em paralelo (trava por chat)."}},
        {"key": "WORKER_CONCURRENCY", "label": "Documentos em paralelo no worker", "type": "number",
         "help": "0 = igual aos slots.",
         "doc": {"what": "Quantos documentos o worker pega e envia ao motor ao mesmo tempo (um por thread). Não adianta ser maior que os slots: "
                         "os pedidos extras ficam esperando no motor.",
                 "ideal": [{"task": "Normal", "value": "0", "why": "igual a LLAMACPP_PARALLEL"},
                           {"task": "Reservar um slot para outro cliente do motor", "value": "slots − 1", "why": "ex.: o chat local usando o mesmo servidor"}],
                 "notes": ""}},
        {"key": "LLAMACPP_CTX_TOTAL", "label": "Contexto total (tokens)", "type": "number",
         "help": "Dividido entre os slots. 2 slots × 16k = 32768.",
         "doc": {"what": "Tamanho total do KV cache em tokens; cada slot recebe LLAMACPP_CTX_TOTAL ÷ LLAMACPP_PARALLEL. O contexto por slot é o máximo "
                         "de tokens de uma requisição (system prompt + memória + pergunta + resposta). Custo de VRAM: 80 KiB por token com KV q8_0 "
                         "(160 KiB em f16). O modelo foi treinado com 32.768 tokens; acima disso a qualidade cai.",
                 "ideal": [{"task": "Chats curtos, muitos usuários", "value": "4.096 por slot", "why": "ex.: 8 slots × 4k = 32768"},
                           {"task": "Conversas longas com memória", "value": "16.384 por slot", "why": "ex.: 2 slots × 16k = 32768 (padrão)"},
                           {"task": "Resumo de textos grandes", "value": "32.768 por slot", "why": "1 slot × 32k; 2,5 GiB de KV q8_0"}],
                 "notes": "Ajuste MAX_CONTEXT_CHARS junto: ele deve ficar abaixo de (contexto por slot − MAX_TOKENS) × ~4 caracteres."}},
        {"key": "LLAMACPP_KV_TYPE", "label": "Tipo do KV cache", "type": "select", "options": ["q8_0", "f16", "q4_0"],
         "help": "q8_0 usa metade da VRAM do f16 com perda desprezível.",
         "doc": {"what": "Precisão numérica do cache de atenção (KV). f16 é a referência (160 KiB/token); q8_0 ocupa metade com perda imperceptível; "
                         "q4_0 ocupa um quarto, com perda pequena mas mensurável em contextos longos.",
                 "ideal": [{"task": "Padrão", "value": "q8_0", "why": "melhor equilíbrio"},
                           {"task": "Sobra de VRAM e máxima fidelidade", "value": "f16", "why": "ex.: Q4_K_M com poucos slots"},
                           {"task": "Espremer contexto em placa pequena", "value": "q4_0", "why": "aceite leve perda em conversas muito longas"}],
                 "notes": "Requer Flash Attention (já ligado pelo worker)."}},
        {"key": "LLAMACPP_THREADS", "label": "Threads de CPU", "type": "number",
         "help": "Núcleos físicos do processador.",
         "doc": {"what": "Threads usadas nas partes que rodam na CPU (tokenização, amostragem e camadas que não couberem na GPU). Com o modelo inteiro na GPU, influencia pouco.",
                 "ideal": [{"task": "Regra geral", "value": "número de núcleos físicos", "why": "ex.: 8 num Ryzen 7 5700X"},
                           {"task": "PC compartilhado com outros programas", "value": "metade dos núcleos", "why": "deixa CPU para o resto"}],
                 "notes": ""}},
        {"key": "GPU_OVERFLOW", "label": "Modelo maior que a VRAM: excedente vai para", "type": "select", "options": ["cpu", "ram"],
         "help": "cpu = camadas excedentes na RAM calculadas pela CPU (padrão). ram = tudo na GPU, driver pagina para a RAM (mais lento).",
         "doc": {"what": "Define o que acontece com as camadas do modelo que não cabem na VRAM. 'cpu' (padrão): o llama.cpp coloca na GPU as "
                         "camadas que cabem (-ngl automático) e mantém o resto na RAM, calculado pela CPU; a velocidade cai proporcionalmente "
                         "ao número de camadas fora da GPU (~10 ms por camada por token). 'ram': força todas as camadas para a GPU (-ngl 999) "
                         "e deixa o driver NVIDIA usar a RAM do sistema como extensão da VRAM, lida pela PCIe (sysmem fallback / memória "
                         "unificada). Parece o que se quer, mas a PCIe (~25 GB/s) é mais lenta que a memória da CPU e o driver pagina em blocos "
                         "grandes: medido na RTX 3090 com a Q8_0, ~1 tok/s no modo 'ram' contra 4,5 tok/s no modo 'cpu'.",
                 "ideal": [{"task": "Sempre que possível", "value": "cpu (e um modelo que caiba)", "why": "só o que cabe inteiro na VRAM roda a 30-50 tok/s"},
                           {"task": "Testar um modelo um pouco maior que a VRAM", "value": "cpu", "why": "degradação previsível; veja 'offloaded N/41' no log"},
                           {"task": "Experimentar paginação pelo driver", "value": "ram", "why": "requer 'CUDA - Sysmem Fallback Policy: Prefer Sysmem Fallback' no Painel de Controle NVIDIA; se a política for 'No Fallback', a carga falha por falta de memória"}],
                 "notes": "Nos dois modos a RAM precisa comportar o arquivo inteiro do modelo. Em Linux, 'ram' ativa GGML_CUDA_ENABLE_UNIFIED_MEMORY=1."}},
        {"key": "LLAMACPP_EXTRA_ARGS", "label": "Flags extras do llama-server", "type": "text",
         "help": "Ex.: --no-mmap --mlock",
         "doc": {"what": "Argumentos adicionais passados ao llama-server, separados por espaço. Úteis para ajustes avançados sem editar código.",
                 "ideal": [{"task": "Modelo em disco lento", "value": "--no-mmap", "why": "lê o arquivo de uma vez em vez de mapear (às vezes mais rápido em HD)"},
                           {"task": "Evitar que o Windows tire o modelo da RAM", "value": "--mlock", "why": "mantém as páginas fixas (precisa de RAM sobrando)"},
                           {"task": "Depurar problemas", "value": "-lv 4", "why": "log mais detalhado em logs\\llama-server.log. Atenção: nesse nível o log grava os pedidos (o texto das conversas) e o modo volátil do cofre fica recusado; tire depois de depurar"}],
                 "notes": "Veja a lista completa com llama.cpp\\llama-server.exe --help. Sem --cache-ram aqui, o worker liga --cache-ram 0 (o motor não guarda cópias das conversas num cache de prompts na RAM); para religar, ponha --cache-ram 8192."}},
        {"key": "ENGINE_PORT", "label": "Porta do motor", "type": "number",
         "help": "Só 127.0.0.1. Se ocupada, o worker escolhe a próxima livre.",
         "doc": {"what": "Porta local em que o llama-server escuta (apenas neste PC). Se estiver ocupada por outro programa, o worker usa automaticamente a próxima livre.",
                 "ideal": [{"task": "Padrão", "value": "8182", "why": "não conflita com o chat local (8080) nem com servidores de desenvolvimento (8081...)"}],
                 "notes": ""}},
        {"key": "START_ENGINE", "label": "Subir o llama-server junto com o worker", "type": "bool",
         "help": "Desligue para usar uma LLM já em execução (ENGINE_URL).",
         "doc": {"what": "Ligado: o worker carrega o modelo e cuida do llama-server (encerra junto). Desligado: o worker não carrega nada e envia os pedidos para ENGINE_URL.",
                 "ideal": [{"task": "PC dedicado ao worker", "value": "ligado", "why": "tudo em um clique"},
                           {"task": "Já existe uma LLM rodando (outro programa ou servidor)", "value": "desligado + ENGINE_URL", "why": "evita carregar o modelo duas vezes"}],
                 "notes": "Com o START_ENGINE desligado, a lista de modelos do painel só afeta o campo GGUF_FILE; quem define o modelo é o servidor externo."}},
        {"key": "ENGINE_URL", "label": "URL de uma LLM externa", "type": "text",
         "help": "Usada só com START_ENGINE desligado. Ex.: http://127.0.0.1:8080/v1",
         "doc": {"what": "Endereço de uma API compatível com OpenAI (/v1/chat/completions): outro llama-server, vLLM, ou qualquer serviço equivalente.",
                 "ideal": [{"task": "Chat local deste PC", "value": "http://127.0.0.1:8080/v1", "why": ""},
                           {"task": "Servidor na rede/VPS", "value": "http://IP:porta/v1", "why": "use ENGINE_API_KEY se ele exigir chave"}],
                 "notes": ""}},
        {"key": "ENGINE_API_KEY", "label": "Chave da LLM externa", "type": "password", "help": "Se a API exigir.",
         "doc": {"what": "Enviada como Authorization: Bearer nas chamadas à LLM externa. Deixe vazio para o llama-server local.", "ideal": [], "notes": ""}},
        {"key": "ENGINE_MODEL", "label": "Nome do modelo na API", "type": "text", "help": "Alias usado nas requisições.",
         "doc": {"what": "Valor do campo model nas requisições. No llama-server local é o alias 'dolphin' (definido pelo worker); numa API externa deve ser o nome que ela espera.",
                 "ideal": [{"task": "llama-server local", "value": "dolphin", "why": ""}], "notes": ""}},
        {"key": "ENGINE_TIMEOUT_S", "label": "Tempo máximo por resposta (s)", "type": "number",
         "help": "Aguardar a LLM até este limite.",
         "doc": {"what": "Quanto tempo o worker espera uma resposta antes de considerar falha (e devolver o documento à fila).",
                 "ideal": [{"task": "Respostas de até 1024 tokens a 35 tok/s", "value": "600", "why": "folga para filas cheias e GPU disputada"},
                           {"task": "Textos longos (4096 tokens) ou GPU compartilhada", "value": "1200-1800", "why": ""}],
                 "notes": "Mantenha STALE_MINUTES maior que este valor em minutos."}},
    ]},
    {"group": "Geração", "icon": "✨", "desc": "Como o modelo escolhe as palavras: criatividade, tamanho e anti-repetição.", "fields": [
        {"key": "TEMPERATURE", "label": "Temperature", "type": "number", "step": "0.05",
         "help": "Baixa = previsível; alta = criativa.",
         "doc": {"what": "Controla o quanto o modelo arrisca: 0 escolhe sempre o token mais provável (respostas iguais para o mesmo prompt); valores altos "
                         "espalham a escolha entre mais candidatos, dando variedade e criatividade, mas também mais erros e invenções.",
                 "ideal": [{"task": "Atendimento, respostas factuais", "value": "0,15-0,3", "why": "o autor do modelo recomenda 0,15; 0,3 com repeat penalty evita loops"},
                           {"task": "Código, extração de dados, classificação", "value": "0,0-0,2", "why": "precisão acima de variedade"},
                           {"task": "Escrita criativa, roleplay, brainstorm", "value": "0,7-0,9", "why": "variedade e surpresa"},
                           {"task": "Acima de 1,0", "value": "evite", "why": "texto incoerente"}],
                 "notes": "Se o modelo repetir frases em loop, aumente REPEAT_PENALTY em vez de subir muito a temperatura."}},
        {"key": "TOP_P", "label": "Top-p", "type": "number", "step": "0.05",
         "help": "Corta a cauda de tokens improváveis.",
         "doc": {"what": "Amostragem por núcleo: só considera os tokens mais prováveis cuja probabilidade acumulada chega a p. Trabalha junto com a temperatura: "
                         "temperatura define a forma da distribuição, top-p corta a cauda.",
                 "ideal": [{"task": "Padrão", "value": "0,9-0,95", "why": "elimina disparates mantendo variedade"},
                           {"task": "Máxima precisão", "value": "0,8-0,9 com temperatura baixa", "why": ""},
                           {"task": "Criativo", "value": "0,95-1,0", "why": ""}],
                 "notes": "Não reduza temperatura e top-p ao mesmo tempo a valores muito baixos: fica repetitivo."}},
        {"key": "MAX_TOKENS", "label": "Máx. de tokens por resposta", "type": "number",
         "help": "Limite da resposta (não do contexto).",
         "doc": {"what": "Quantidade máxima de tokens que o modelo pode gerar em uma resposta (~4 caracteres ou 0,75 palavra por token). Ao atingir o limite a "
                         "resposta é cortada. Impacta o tempo: a 35 tok/s, 1024 tokens levam até 30 s.",
                 "ideal": [{"task": "Chat de atendimento", "value": "512-1024", "why": "respostas objetivas, tempo previsível"},
                           {"task": "Explicações longas, textos, código", "value": "2048-4096", "why": "aumente também ENGINE_TIMEOUT_S"},
                           {"task": "Muitos usuários simultâneos", "value": "512-768", "why": "libera slots mais rápido"}],
                 "notes": "Precisa caber no contexto por slot junto com o prompt e a memória."}},
        {"key": "REPEAT_PENALTY", "label": "Repeat penalty (llama.cpp)", "type": "number", "step": "0.05",
         "help": "1,0 = desligado; 1,1-1,3 evita loops; 0 = não enviar.",
         "doc": {"what": "Penaliza tokens já usados recentemente (parâmetro específico do llama.cpp). Evita o modelo entrar em loop repetindo frases, comum com "
                         "temperatura muito baixa. Valores altos empobrecem o vocabulário e podem impedir repetições necessárias (nomes, código).",
                 "ideal": [{"task": "Chat geral", "value": "1,1-1,2", "why": "corrige loops sem afetar o estilo"},
                           {"task": "Código e dados estruturados", "value": "1,0-1,1", "why": "repetição é legítima (mesmos identificadores)"},
                           {"task": "Loops persistentes", "value": "1,3", "why": "acima de 1,4 degrada o texto"},
                           {"task": "API OpenAI estrita (rejeita o campo)", "value": "0", "why": "o worker deixa de enviar o parâmetro"}],
                 "notes": ""}},
        {"key": "FREQUENCY_PENALTY", "label": "Frequency penalty", "type": "number", "step": "0.1",
         "help": "Penaliza tokens proporcionalmente à frequência.",
         "doc": {"what": "Padrão OpenAI/vLLM: reduz a probabilidade de um token na medida em que ele já apareceu na resposta. Combate repetição de palavras e muletas.",
                 "ideal": [{"task": "Chat", "value": "0,3-0,5", "why": ""}, {"task": "Código/dados", "value": "0-0,2", "why": ""}, {"task": "Criativo", "value": "0,3-0,7", "why": "mais variedade lexical"}],
                 "notes": "Faixa -2 a 2; negativos incentivam repetição (raro)."}},
        {"key": "PRESENCE_PENALTY", "label": "Presence penalty", "type": "number", "step": "0.1",
         "help": "Penaliza tokens já presentes (incentiva novos assuntos).",
         "doc": {"what": "Padrão OpenAI/vLLM: penalidade fixa para qualquer token que já apareceu, independentemente de quantas vezes. Incentiva o modelo a trazer ideias novas.",
                 "ideal": [{"task": "Chat", "value": "0,2-0,3", "why": ""}, {"task": "Brainstorm / criativo", "value": "0,5-0,8", "why": "força novidade"}, {"task": "Código/factual", "value": "0", "why": ""}],
                 "notes": ""}},
        {"key": "SYSTEM_PROMPT", "label": "System prompt", "type": "textarea",
         "help": "Personalidade e regras do assistente.",
         "doc": {"what": "Instrução inicial enviada em toda requisição. Define quem o assistente é, o tom, o idioma, o que pode e não pode fazer e o formato das respostas. "
                         "O autor do Dolphin diz que o comportamento do modelo é definido por este prompt: sem ele, age de forma genérica.",
                 "ideal": [{"task": "Atendimento", "value": "\"Você é o assistente da empresa X. Responda em português, de forma cordial e objetiva, em até 3 parágrafos. Se não souber, diga que vai verificar.\"", "why": ""},
                           {"task": "Personagem / roleplay", "value": "descreva nome, personalidade, estilo de fala e limites", "why": "quanto mais concreto, mais consistente"},
                           {"task": "Técnico", "value": "\"Responda com precisão, cite passos numerados, use blocos de código quando houver código.\"", "why": ""}],
                 "notes": "O worker acrescenta automaticamente o resumo e o histórico do chat depois do system prompt."}},
    ]},
    {"group": "Memória (RAG)", "icon": "🧠", "desc": "Como o worker lembra cada conversa: trocas recentes, trechos antigos e resumo.", "fields": [
        {"key": "RAG_PREFIX", "label": "Prefixo no Storage", "type": "text", "help": "Arquivo por chat em <prefixo><codigo_chat>.json",
         "doc": {"what": "Pasta virtual no Firebase Storage onde fica o arquivo de memória de cada chat (rag/1001.json). Mudar o prefixo faz o worker \"esquecer\" as memórias antigas (elas continuam lá, em outro caminho).",
                 "ideal": [{"task": "Padrão", "value": "rag/", "why": ""}, {"task": "Ambiente de testes separado", "value": "rag-teste/", "why": "não mistura com produção"}], "notes": ""}},
        {"key": "RECENT_TURNS", "label": "Trocas recentes enviadas inteiras", "type": "number", "help": "Últimas perguntas/respostas incluídas por completo.",
         "doc": {"what": "Quantas trocas (pergunta + resposta) mais recentes vão inteiras para o modelo. É a memória de curto prazo. Cada troca custa tokens do contexto.",
                 "ideal": [{"task": "Chat de atendimento", "value": "6-8", "why": "contexto suficiente sem encher o slot"},
                           {"task": "Conversas longas / roleplay", "value": "10-12", "why": "exige contexto por slot de 16k+"},
                           {"task": "Muitos usuários, slots pequenos (4k)", "value": "3-4", "why": ""}],
                 "notes": "As trocas anteriores a estas entram só via resumo e recuperação de trechos."}},
        {"key": "RETRIEVE_TOP_K", "label": "Trechos antigos recuperados", "type": "number", "help": "Quantas trocas antigas relevantes entram como contexto.",
         "doc": {"what": "Das trocas antigas (fora da janela recente), quantas o worker seleciona por semelhança de palavras com a pergunta atual e inclui como \"trechos relevantes\". É o que dá memória de longo prazo a fatos específicos (nome, preferências).",
                 "ideal": [{"task": "Padrão", "value": "3", "why": ""}, {"task": "Conversas com muitos fatos (suporte, projetos)", "value": "5", "why": ""}, {"task": "Slots pequenos", "value": "1-2 ou 0", "why": "0 desliga a recuperação"}],
                 "notes": "A busca é por sobreposição de palavras (sem embeddings): funciona bem para nomes, números e termos específicos."}},
        {"key": "SUMMARY_TRIGGER_TURNS", "label": "Resumir a cada N trocas antigas", "type": "number", "help": "Acúmulo que dispara a atualização do resumo.",
         "doc": {"what": "Quando este número de trocas sai da janela recente sem estar no resumo, o worker pede à própria LLM para atualizar o resumo da conversa (custa uma geração extra de ~300 palavras).",
                 "ideal": [{"task": "Padrão", "value": "6", "why": "equilíbrio entre custo e atualidade"}, {"task": "Memória muito fiel", "value": "3-4", "why": "resumos mais frequentes, mais custo"}, {"task": "Economizar GPU", "value": "10", "why": ""}],
                 "notes": ""}},
        {"key": "MAX_CONTEXT_CHARS", "label": "Limite do contexto (caracteres)", "type": "number", "help": "~4 caracteres por token.",
         "doc": {"what": "Teto de caracteres de tudo o que é enviado ao modelo (system prompt + resumo + trechos + trocas recentes + pergunta). Se estourar, o worker corta as trocas recentes mais antigas. Deve caber no contexto por slot com folga para a resposta.",
                 "ideal": [{"task": "Slot de 16k tokens, resposta de 1024", "value": "24.000-48.000", "why": "(16384 − 1024) × 4 ≈ 61.000 é o teto absoluto"},
                           {"task": "Slot de 8k", "value": "16.000-24.000", "why": ""}, {"task": "Slot de 4k", "value": "8.000-10.000", "why": ""}],
                 "notes": "Português usa ~3,5-4 caracteres por token neste tokenizer."}},
        {"key": "MAX_TURNS_STORED", "label": "Máx. de trocas guardadas por chat", "type": "number", "help": "Acima disso as mais antigas são descartadas.",
         "doc": {"what": "Tamanho máximo do histórico bruto no arquivo de memória. As trocas descartadas continuam representadas no resumo.",
                 "ideal": [{"task": "Padrão", "value": "300", "why": "~1 MB por chat"}, {"task": "Chats muito longos", "value": "1000", "why": "recuperação de trechos mais abrangente"}], "notes": ""}},
    ]},
    {"group": "Firebase e fila", "icon": "🔥", "desc": "Conexão com o projeto, coleção vigiada, estados e ritmo da fila.", "fields": [
        {"key": "BACKEND", "label": "Modo de comunicação", "type": "select", "options": ["api", "firebase", "local"],
         "help": "api = o cliente chama este worker por HTTP (sem Firebase) · firebase = fila no Firestore · local = testes.",
         "doc": {"what": "Como as perguntas chegam ao worker. 'api': o worker abre uma API HTTP (aba API direta) e o cliente envia "
                         "POST /v1/chat com codigo_chat e prompt, recebendo a resposta na mesma chamada (ou em streaming); a memória "
                         "por chat fica em disco local e nada passa pelo Firebase. 'firebase': o outro servidor cria documentos na "
                         "coleção do Firestore e o worker os consome, gravando a resposta e a memória no Storage. 'local': fila em "
                         "arquivos para testes.",
                 "ideal": [{"task": "Cliente/servidor seu chamando direto, sem custo de Firestore", "value": "api", "why": "menor latência, sem leituras/escritas no Firebase; precisa de rota de rede até este PC"},
                           {"task": "Vários PCs dividindo uma fila sem expor portas", "value": "firebase", "why": "o Firestore faz a fila e a distribuição; os PCs só precisam de internet de saída"},
                           {"task": "Testes automatizados", "value": "local", "why": "sem rede"}],
                 "notes": "Os dois modos usam o mesmo RAG; a memória do Firebase (Storage) e a da API (disco) são separadas."}},
        {"key": "FIREBASE_CREDENTIALS", "label": "Credencial (JSON da conta de serviço)", "type": "text", "help": "Caminho do arquivo.",
         "doc": {"what": "JSON gerado no console do Firebase (Configurações do projeto → Contas de serviço → Gerar nova chave privada). Dá acesso total ao projeto: guarde fora de repositórios.",
                 "ideal": [{"task": "Padrão", "value": "serviceAccount.json nesta pasta", "why": ""}], "notes": "Caminho relativo à pasta do worker ou absoluto."}},
        {"key": "FIREBASE_STORAGE_BUCKET", "label": "Bucket do Storage", "type": "text", "help": "Ex.: projeto.firebasestorage.app",
         "doc": {"what": "Nome do bucket onde ficam as memórias dos chats. Aparece na aba Storage do console (projetos novos usam .firebasestorage.app; antigos, .appspot.com).",
                 "ideal": [], "notes": "O worker testa o bucket ao iniciar; erro aqui aparece no log."}},
        {"key": "FIREBASE_PROJECT_ID", "label": "Project ID (opcional)", "type": "text", "help": "Normalmente vem da credencial.",
         "doc": {"what": "Só é necessário se a credencial não trouxer o project_id.", "ideal": [], "notes": ""}},
        {"key": "COLLECTION", "label": "Coleção vigiada", "type": "text", "help": "Onde o outro servidor cria os documentos.",
         "doc": {"what": "Coleção do Firestore com os documentos de tarefa (status, id_worker, codigo_chat, prompt, resposta, rag_storage_link).",
                 "ideal": [{"task": "Produção", "value": "uncesorend", "why": ""}, {"task": "Testes", "value": "uncesorend_teste", "why": "crie documentos de teste sem afetar usuários"}], "notes": ""}},
        {"key": "LOCKS_COLLECTION", "label": "Coleção de travas por chat", "type": "text", "help": "Criada pelo worker.",
         "doc": {"what": "Coleção auxiliar com um documento por codigo_chat enquanto ele está sendo atendido; impede dois workers de responderem o mesmo chat ao mesmo tempo.",
                 "ideal": [{"task": "Padrão", "value": "uncesorend_locks", "why": ""}], "notes": "Travas expiram sozinhas após STALE_MINUTES."}},
        {"key": "STATUS_PENDING", "label": "Status: pendente", "type": "text", "help": "Valor gravado pelo servidor ao criar.",
         "doc": {"what": "Texto exato do campo status que o worker procura. Deve bater com o que o servidor grava, inclusive maiúsculas.", "ideal": [{"task": "Padrão", "value": "pending", "why": ""}], "notes": ""}},
        {"key": "STATUS_PROCESSING", "label": "Status: processando", "type": "text", "help": "Gravado pelo worker ao assumir.",
         "doc": {"what": "Valor gravado quando um worker assume o documento. O servidor pode mostrar \"digitando…\" ao ver este estado.", "ideal": [{"task": "Padrão", "value": "processing", "why": ""}], "notes": ""}},
        {"key": "STATUS_DONE", "label": "Status: concluído", "type": "text", "help": "Gravado ao terminar com sucesso.",
         "doc": {"what": "Valor final de sucesso; junto dele o worker grava resposta e rag_storage_link.", "ideal": [{"task": "Padrão", "value": "completed", "why": ""}], "notes": ""}},
        {"key": "STATUS_ERROR", "label": "Status: erro", "type": "text", "help": "Gravado após esgotar as tentativas.",
         "doc": {"what": "Valor final de falha; o motivo fica no campo erro do documento.", "ideal": [{"task": "Padrão", "value": "error", "why": ""}], "notes": ""}},
        {"key": "POLL_INTERVAL_S", "label": "Intervalo de busca (s)", "type": "number", "step": "0.5", "help": "Com fila vazia, cresce até o máximo.",
         "doc": {"what": "De quanto em quanto tempo o worker consulta a coleção quando não há trabalho. Menor = resposta começa mais rápido, mais leituras no Firestore (que são cobradas).",
                 "ideal": [{"task": "Padrão", "value": "2", "why": "latência de até 2 s, ~1.500 leituras/hora por worker ocioso"}, {"task": "Muitos workers ociosos", "value": "5", "why": "economiza leituras"}], "notes": ""}},
        {"key": "POLL_INTERVAL_MAX_S", "label": "Intervalo máximo ocioso (s)", "type": "number", "help": "Teto do intervalo quando não há tarefas.",
         "doc": {"what": "Quando não encontra nada, o intervalo cresce 50% por vez até este teto; volta ao mínimo assim que aparece tarefa.",
                 "ideal": [{"task": "Padrão", "value": "10", "why": ""}, {"task": "Fila quase sempre vazia", "value": "30", "why": "menos leituras"}], "notes": ""}},
        {"key": "CLAIM_BATCH", "label": "Documentos lidos por busca", "type": "number", "help": "Candidatos avaliados a cada consulta.",
         "doc": {"what": "Quantos documentos pendentes o worker lê por consulta para tentar assumir. Com vários workers, um lote maior reduz colisões.",
                 "ideal": [{"task": "Padrão", "value": "5", "why": ""}, {"task": "Muitos workers e fila grande", "value": "10-20", "why": ""}], "notes": ""}},
        {"key": "STALE_MINUTES", "label": "Minutos sem sinal para devolver à fila", "type": "number", "help": "Recupera tarefas de workers que caíram.",
         "doc": {"what": "Se um documento fica em processing sem o worker renovar o sinal (heartbeat a cada 60 s) por este tempo, outro worker o devolve à fila. Também é a validade da trava por chat.",
                 "ideal": [{"task": "Padrão", "value": "15", "why": "maior que a geração mais longa esperada"}, {"task": "Respostas de 4096 tokens em GPU lenta", "value": "30", "why": ""}], "notes": "Muito baixo causa processamento duplicado; muito alto atrasa a recuperação."}},
        {"key": "MAX_ATTEMPTS", "label": "Tentativas por documento", "type": "number", "help": "Depois disso o status vira erro.",
         "doc": {"what": "Quantas vezes um documento pode falhar (LLM indisponível, worker caiu) e voltar à fila antes de ser marcado com STATUS_ERROR.",
                 "ideal": [{"task": "Padrão", "value": "3", "why": ""}], "notes": "Falhas definitivas (prompt inválido) vão direto para erro."}},
    ]},
    {"group": "API direta", "icon": "🔌", "desc": "BACKEND=api: o cliente envia o prompt por HTTP a este worker e recebe a resposta na hora, sem Firebase.", "fields": [
        {"key": "API_HOST", "label": "Endereço em que a API escuta", "type": "text",
         "help": "0.0.0.0 = aceita outras máquinas; 127.0.0.1 = só este PC.",
         "doc": {"what": "Interface de rede em que a API HTTP fica escutando. Com 0.0.0.0 qualquer máquina que alcance este PC "
                         "(rede local, Tailscale, port-forward) pode chamar, sempre com a chave. Com 127.0.0.1 só programas rodando "
                         "neste PC conseguem (use com Cloudflare Tunnel ou proxy local).",
                 "ideal": [{"task": "Servidor em outra máquina/VPS", "value": "0.0.0.0", "why": "o cliente precisa alcançar a porta; combine com API_ALLOWED_IPS"},
                           {"task": "Cloudflare Tunnel ou cliente no mesmo PC", "value": "127.0.0.1", "why": "nada exposto na rede"}],
                 "notes": "Libere a porta no Firewall do Windows com firewall_api.bat (como administrador)."}},
        {"key": "API_PORT", "label": "Porta da API", "type": "number", "help": "Padrão 8790. Se estiver em uso o worker não sobe (avisa).",
         "doc": {"what": "Porta TCP da API direta. O cliente chama http://<ip-deste-pc>:<porta>/v1/chat. Diferente da porta do motor "
                         "(ENGINE_PORT, só local) e da do painel (PANEL_PORT).",
                 "ideal": [{"task": "Padrão", "value": "8790", "why": "não conflita com o chat local (8080), o motor (8182) nem o painel (8765)"}],
                 "notes": "Se mudar, atualize a regra do firewall e a URL no cliente."}},
        {"key": "API_KEY", "label": "Chave da API", "type": "password",
         "help": "O cliente envia Authorization: Bearer <chave>. Vazio = o worker gera uma e grava aqui.",
         "doc": {"what": "Segredo compartilhado entre o cliente e este worker. Toda chamada a /v1/* precisa do header "
                         "Authorization: Bearer <chave> (ou X-API-Key). Se estiver vazio quando o worker iniciar em modo api, ele "
                         "gera 64 caracteres hexadecimais aleatórios, grava neste arquivo e mostra no log.",
                 "ideal": [{"task": "Produção", "value": "64 hex aleatórios (gerado)", "why": "difícil de adivinhar; troque se vazar"},
                           {"task": "Vários workers atrás de um balanceador", "value": "a mesma chave em todos", "why": "o cliente usa uma só"}],
                 "notes": "Trate como senha: não coloque no frontend do site; só no seu servidor."}},
        {"key": "API_ALLOWED_IPS", "label": "IPs permitidos (CSV)", "type": "text", "help": "Vazio = qualquer IP com a chave. Ex.: 203.0.113.10,100.64.0.0/10",
         "doc": {"what": "Lista de IPs ou faixas CIDR, separados por vírgula, que podem chamar a API. Quem estiver fora recebe HTTP 403 "
                         "mesmo com a chave certa. Segunda camada de proteção quando a porta fica exposta à internet.",
                 "ideal": [{"task": "Servidor fixo (VPS)", "value": "IP público do VPS", "why": "só ele chama"},
                           {"task": "Tailscale", "value": "100.64.0.0/10", "why": "faixa da rede privada do Tailscale"},
                           {"task": "Cloudflare Tunnel", "value": "(vazio)", "why": "o IP visto é o do túnel local; a proteção fica na chave"}],
                 "notes": ""}},
        {"key": "API_MAX_QUEUE", "label": "Pedidos em espera (fila)", "type": "number", "help": "Além dos slots ativos. Acima disso responde 503 busy.",
         "doc": {"what": "Quantos pedidos podem ficar aguardando um slot do motor (ou a vez do seu chat) além dos que já estão em "
                         "geração. Quando todos os slots estão ocupados e a fila atinge este número, o worker responde HTTP 503 com "
                         "Retry-After: 5 e o cliente deve tentar de novo (ou mandar para outro worker).",
                 "ideal": [{"task": "Um worker, picos moderados", "value": "16", "why": "absorve rajadas sem segurar o cliente por minutos"},
                           {"task": "Vários workers com balanceador", "value": "2 a 4", "why": "o 503 rápido faz o balanceador escolher outro"},
                           {"task": "Recusar na hora quando lotado", "value": "0", "why": "sem fila: 503 imediato"}],
                 "notes": "Cada pedido em espera mantém uma conexão HTTP aberta."}},
        {"key": "API_QUEUE_TIMEOUT_S", "label": "Espera máxima na fila (s)", "type": "number", "help": "Passou disso, o pedido recebe 503.",
         "doc": {"what": "Tempo máximo que um pedido espera por um slot livre (ou pela mensagem anterior do mesmo chat terminar) "
                         "antes de ser recusado com 503. Deve ser menor que o timeout HTTP do seu cliente.",
                 "ideal": [{"task": "Chat interativo", "value": "120", "why": "ninguém espera mais de 2 min por uma resposta"},
                           {"task": "Processamento em lote", "value": "600", "why": "pode esperar"}],
                 "notes": "A geração em si é limitada por ENGINE_TIMEOUT_S."}},
        {"key": "OPENAI_ENABLED", "label": "Rotas compatíveis com a OpenAI", "type": "bool", "help": "GET /v1/models e POST /v1/chat/completions (Cursor, SDK openai...).",
         "doc": {"what": "Liga as rotas no formato da OpenAI: qualquer programa que aceite 'base URL' e 'API key' de um provedor "
                         "compatível com a OpenAI usa o worker como modelo (Cursor, Continue, Open WebUI, SDK openai, LangChain, n8n). "
                         "Aceita streaming e chamadas de ferramentas (tools). Chave: a mesma API_KEY.",
                 "ideal": [{"task": "Uso geral", "value": "true", "why": "é o formato que todo cliente entende"}],
                 "notes": "Guia: docs/GUIA_API_OPENAI.md."}},
        {"key": "OPENAI_MODEL_NAME", "label": "Nome do modelo nas rotas OpenAI", "type": "text", "help": "Vazio = ENGINE_MODEL (dolphin).",
         "doc": {"what": "Nome que aparece em /v1/models. O cliente pode mandar qualquer nome em 'model': o worker usa o modelo carregado.",
                 "ideal": [{"task": "Padrão", "value": "(vazio)", "why": "fica 'dolphin'"}],
                 "notes": "No Cursor, cadastre exatamente este nome como modelo personalizado."}},
        {"key": "OPENAI_MAX_TOKENS", "label": "max_tokens padrão (OpenAI)", "type": "number", "help": "Quando o cliente não informa.",
         "doc": {"what": "Limite de tokens da resposta nas rotas OpenAI quando o pedido não traz max_tokens.",
                 "ideal": [{"task": "Código", "value": "4096", "why": "arquivos inteiros cabem"}],
                 "notes": "Prompt + resposta precisam caber no contexto de um slot (LLAMACPP_CTX_TOTAL / LLAMACPP_PARALLEL)."}},
        {"key": "OPENAI_REPEAT_PENALTY", "label": "Penalidade de repetição (OpenAI)", "type": "number", "help": "1.0 = desligada; padrão 1.05.",
         "doc": {"what": "repeat_penalty do llama.cpp nas rotas OpenAI. Código repete muitos tokens (chaves, nomes), então o valor é bem "
                         "menor que o REPEAT_PENALTY do chat. frequency/presence penalty ficam 0 salvo se o cliente mandar.",
                 "ideal": [{"task": "Código", "value": "1.0 a 1.05", "why": "não distorce identificadores"},
                           {"task": "Texto livre", "value": "1.1", "why": "evita voltas"}],
                 "notes": ""}},
        {"key": "API_PUBLIC_AGENT", "label": "Agente e MCP pela internet", "type": "bool", "help": "false = só a rede local usa /v1/agent e /mcp.",
         "doc": {"what": "Pedidos que chegam por túnel ou proxy (Cloudflare, ngrok, Tailscale Funnel: cabeçalhos Cf-Connecting-Ip, "
                         "X-Forwarded-For...) são recusados com 403 em /v1/agent e /mcp, porque o agente executa comandos neste PC. "
                         "As rotas OpenAI e /v1/chat continuam liberadas com a chave.",
                 "ideal": [{"task": "API exposta na internet", "value": "false", "why": "chave vazada não vira acesso ao PC"}],
                 "notes": "Só ligue se precisar do agente de fora de casa e a chave estiver bem guardada."}},
        {"key": "API_TLS", "label": "HTTPS na rede local", "type": "bool", "help": "true = a mesma porta aceita http:// e https:// (certificado próprio).",
         "doc": {"what": "Liga o HTTPS na mesma porta da API: o worker olha o primeiro byte de cada conexão e, se for o começo de um "
                         "handshake TLS, responde cifrado. http:// continua funcionando (ngrok, Cline, Continue). Na primeira vez o "
                         "worker cria um certificado próprio (chave EC P-256, 10 anos) em <LOCAL_DATA_DIR>/tls; a impressão digital "
                         "aparece na aba 🌐 Acesso. O chat e o cofre de outro PC fixam esse certificado (pinning) e passam a usar "
                         "https:// sozinhos; outros programas precisam aceitar certificado próprio.",
                 "ideal": [{"task": "Padrão", "value": "true", "why": "a conversa pela rede de casa vai cifrada (TLS 1.2/1.3)"},
                           {"task": "Só este PC usa a API", "value": "true", "why": "não atrapalha nada"}],
                 "notes": "Apagar a pasta tls gera outro certificado: os PCs com o antigo fixado recusam a conexão até você "
                          "clicar em Criptografar de novo no chat. Precisa do pacote cryptography (o instalar.bat instala)."}},
        {"key": "API_LAN_REQUIRE_TLS", "label": "Exigir HTTPS da rede local", "type": "bool", "help": "true = http:// de outro PC recebe 403 (este PC e o túnel continuam).",
         "doc": {"what": "Com true, pedidos de outros computadores por http:// são recusados com 403 tls_required: só https:// entra. "
                         "Chamadas deste PC (127.0.0.1) e do túnel (ngrok fala com 127.0.0.1; o trecho da internet já é https) não "
                         "mudam.",
                 "ideal": [{"task": "Todos os clientes da rede são o chat/cofre deste projeto", "value": "true", "why": "nenhuma conversa atravessa a rede aberta"},
                           {"task": "Algum programa da rede não aceita certificado próprio", "value": "false", "why": "ele continua por http://"}],
                 "notes": "Exige API_TLS=true. A chave de quem tentar por http:// já terá passado aberta pela rede: troque-a se isso "
                          "acontecer numa rede que não é sua."}},
        {"key": "LOCAL_DATA_DIR", "label": "Pasta da memória em disco", "type": "text", "help": "Memória por chat em <pasta>/storage/<RAG_PREFIX><codigo_chat>.json",
         "doc": {"what": "Pasta onde o modo api (e o modo local de testes) guarda a memória de cada chat: um arquivo JSON por "
                         "codigo_chat com as trocas e o resumo. Vazio = pasta local_data dentro do worker. Faça backup dela se as "
                         "conversas importam; apagar um arquivo zera a memória daquele chat (ou use DELETE /v1/memory/<chat>).",
                 "ideal": [{"task": "Padrão", "value": "local_data (dentro do worker)", "why": "fica junto com o programa; já está no .gitignore"},
                           {"task": "Vários workers compartilhando memória", "value": "pasta de rede comum", "why": "o mesmo chat pode cair em qualquer worker"}],
                 "notes": "Caminho absoluto ou relativo à pasta do worker."}},
    ]},
    {"group": "Agente", "icon": "🤖", "desc": "POST /v1/agent: o modelo planeja e executa tarefas com ferramentas (shell, Python, arquivos, HTTP, web) NESTE PC.", "fields": [
        {"key": "AGENT_ENABLED", "label": "Agente ligado", "type": "bool", "help": "Desligado: POST /v1/agent responde 404; só o chat funciona.",
         "doc": {"what": "Liga a rota POST /v1/agent, em que o modelo recebe uma tarefa e a executa em passos, chamando ferramentas que rodam "
                         "neste PC (com os poderes do usuário do Windows que iniciou o worker). O chat simples (/v1/chat) não depende disto.",
                 "ideal": [{"task": "Executar tarefas pelo cliente", "value": "ligado", "why": "é o propósito do agente"},
                           {"task": "Só chat, sem nenhuma execução neste PC", "value": "desligado", "why": "superfície mínima"}],
                 "notes": "A API continua protegida pela chave e por API_ALLOWED_IPS."}},
        {"key": "AGENT_TOOLS", "label": "Ferramentas ativas (CSV)", "type": "text",
         "help": "shell, python, read_file, write_file, edit_file, list_dir, search_files, http_request, web_search, fetch_page, remember. Remova as que não quiser.",
         "doc": {"what": "Quais ferramentas o agente pode usar. shell e python executam QUALQUER coisa que o usuário do Windows possa "
                         "executar (shell recusa os comandos de AGENT_BLOCKED_COMMANDS); read_file/write_file/edit_file/list_dir/"
                         "search_files ficam presas à pasta de trabalho (salvo AGENT_ALLOW_ANY_PATH); http_request/web_search/"
                         "fetch_page acessam a rede a partir deste PC; remember guarda anotações duráveis na memória do chat.",
                 "ideal": [{"task": "Agente completo (padrão)", "value": "shell,python,read_file,write_file,edit_file,list_dir,search_files,http_request,web_search,fetch_page,remember", "why": "máxima capacidade"},
                           {"task": "Pesquisa e leitura sem executar nada", "value": "web_search,fetch_page,http_request,read_file,list_dir", "why": "não altera o PC"},
                           {"task": "Só arquivos da pasta de trabalho", "value": "read_file,write_file,list_dir,python", "why": "automação local contida"}],
                 "notes": "O cliente pode restringir mais por pedido com allowed_tools e pode acrescentar ferramentas dele (tools)."}},
        {"key": "AGENT_WORKSPACE", "label": "Pasta de trabalho", "type": "text", "help": "Onde o agente lê/grava arquivos. Vazio = agent_workspace\\ do worker.",
         "doc": {"what": "Pasta em que o agente trabalha: comandos rodam com ela como diretório atual e as ferramentas de arquivo só a "
                         "enxergam (a não ser que AGENT_ALLOW_ANY_PATH esteja ligado). O cliente pode pedir uma subpasta por tarefa "
                         "(campo workspace), útil para isolar projetos ou usuários.",
                 "ideal": [{"task": "Padrão", "value": "agent_workspace (dentro do worker)", "why": "isolado do resto do PC"},
                           {"task": "Trabalhar nos seus projetos", "value": "D:/projetos", "why": "o agente edita arquivos reais; faça backup/git"}],
                 "notes": "Arquivos temporários do python ficam em .agent_tmp dentro dela."}},
        {"key": "AGENT_ALLOW_ANY_PATH", "label": "Arquivos em qualquer pasta do PC", "type": "bool", "help": "Ligado: read/write/list alcançam o disco inteiro.",
         "doc": {"what": "Desligado (padrão), read_file/write_file/list_dir recusam caminhos fora da pasta de trabalho. Ligado, o agente lê e "
                         "grava em qualquer lugar que o usuário do Windows alcance. Observação: shell e python já alcançam tudo de qualquer "
                         "forma; esta opção só muda as ferramentas de arquivo.",
                 "ideal": [{"task": "Padrão", "value": "desligado", "why": "erros do modelo ficam contidos na pasta de trabalho"},
                           {"task": "Organizar arquivos pelo PC todo", "value": "ligado", "why": "precisa alcançar outras pastas"}],
                 "notes": ""}},
        {"key": "AGENT_BLOCKED_COMMANDS", "label": "Comandos que o shell recusa (regex ; separadas)", "type": "textarea",
         "help": "Padrão cobre formatar/apagar disco, desligar, boot e registro. Vazio = sem bloqueio.",
         "doc": {"what": "Lista de expressões regulares separadas por ';' (sem distinção de maiúsculas). Se o comando pedido ao shell "
                         "casar com alguma, a ferramenta recusa e explica ao modelo. É uma rede de proteção contra o catastrófico "
                         "(format, diskpart, shutdown, Remove-Item na raiz de um disco, reg delete HKLM…), não um controle de acesso: "
                         "o python e comandos criativos continuam podendo fazer estrago. A chave da API e a lista de IPs são a "
                         "proteção real.",
                 "ideal": [{"task": "Padrão", "value": "(lista padrão do worker)", "why": "bloqueia só o irreversível óbvio"},
                           {"task": "Agente de leitura/relatórios", "value": "acrescente: \\b(Remove-Item|del|rm)\\b;\\bmove\\b;\\bInstall-", "why": "nada de apagar/mover/instalar"},
                           {"task": "Sem bloqueio nenhum", "value": "(vazio)", "why": "só em PC descartável"}],
                 "notes": "Teste as regex em python (re.search) antes; uma inválida é ignorada com aviso no log."}},
        {"key": "AGENT_MAX_STEPS", "label": "Máximo de passos por tarefa", "type": "number", "help": "Chamadas de ferramenta antes de pedir um resumo. O cliente pode mudar por pedido.",
         "doc": {"what": "Quantas chamadas de ferramenta o agente pode fazer numa tarefa. Ao atingir o limite ele para de usar ferramentas e "
                         "resume o que fez e o que falta (status max_steps). Cada passo custa uma geração do modelo (5 a 20 s) mais o "
                         "tempo da ferramenta.",
                 "ideal": [{"task": "Tarefas comuns", "value": "12", "why": "cobre pesquisas e automações de várias etapas"},
                           {"task": "Perguntas rápidas com 1 ferramenta", "value": "4", "why": "limita o custo"},
                           {"task": "Tarefas longas (muitos arquivos)", "value": "30", "why": "mais autonomia; acompanhe pelo streaming"}],
                 "notes": "O cliente envia max_steps no pedido para sobrescrever."}},
        {"key": "AGENT_VERIFY", "label": "Autoverificação no fim", "type": "bool", "help": "Após usar ferramentas, o modelo revisa se cumpriu a tarefa antes de entregar.",
         "doc": {"what": "Quando a tarefa usou ferramentas, antes de entregar a resposta o worker pede ao modelo que releia a tarefa e confirme "
                         "(OK) ou corrija/continue. Custa uma geração curta (o contexto já está em cache no motor), e pega respostas "
                         "incompletas com frequência.",
                 "ideal": [{"task": "Padrão", "value": "ligado", "why": "mais confiabilidade por pouco custo"},
                           {"task": "Latência mínima", "value": "desligado", "why": "economiza um passo"}],
                 "notes": "O cliente pode desligar por pedido com verify=false."}},
        {"key": "AGENT_TEMPERATURE", "label": "Temperature do agente", "type": "number", "step": "0.05", "help": "Baixa deixa as chamadas de ferramenta mais previsíveis.",
         "doc": {"what": "Temperatura usada nos passos do agente (separada da TEMPERATURE do chat). Valores baixos tornam o JSON das chamadas "
                         "e o raciocínio mais estáveis; altos geram mais criatividade e mais erros de formato.",
                 "ideal": [{"task": "Padrão (ferramentas)", "value": "0.2", "why": "estável sem ficar repetitivo"},
                           {"task": "Tarefas criativas (textos, ideias)", "value": "0.6", "why": "mais variedade na resposta final"}],
                 "notes": ""}},
        {"key": "AGENT_MAX_TOKENS", "label": "Máx. de tokens por passo", "type": "number", "help": "Limite de cada geração do agente (raciocínio + chamada, ou resposta final).",
         "doc": {"what": "Tamanho máximo de cada passo do agente. Chamadas de ferramenta são curtas; a resposta final e scripts Python longos "
                         "precisam de mais. Se a resposta final sair cortada, aumente.",
                 "ideal": [{"task": "Padrão", "value": "1536", "why": "scripts médios e respostas completas"},
                           {"task": "Gerar arquivos/códigos grandes", "value": "4096", "why": "write_file com conteúdo longo"}],
                 "notes": "O cliente pode enviar max_tokens no pedido."}},
        {"key": "AGENT_TOOL_TIMEOUT_S", "label": "Tempo máximo por ferramenta (s)", "type": "number", "help": "shell/python/HTTP são interrompidos ao passar disto.",
         "doc": {"what": "Limite de tempo de cada execução de ferramenta. Um comando que trava ou um download lento é encerrado e o modelo "
                         "recebe um erro de tempo esgotado para decidir o que fazer. O modelo pode pedir menos (timeout_s), nunca mais.",
                 "ideal": [{"task": "Padrão", "value": "120", "why": "scripts e instalações curtas"},
                           {"task": "Builds, downloads grandes", "value": "900", "why": "tarefas longas"}],
                 "notes": "Lembre de ENGINE_TIMEOUT_S e do timeout do cliente para a tarefa inteira."}},
        {"key": "AGENT_TOOL_OUTPUT_CHARS", "label": "Saída de ferramenta enviada ao modelo (caracteres)", "type": "number", "help": "Saídas maiores são cortadas (início + fim).",
         "doc": {"what": "Quanto da saída de cada ferramenta volta para o modelo. Saídas enormes (logs, páginas) estouram o contexto; o corte "
                         "mantém o começo e o fim, onde costumam estar o resultado e o erro. O modelo pode pedir trechos com read_file "
                         "(offset/max_chars).",
                 "ideal": [{"task": "Padrão", "value": "8000", "why": "~2k tokens por resultado"},
                           {"task": "Contexto pequeno (16k por slot)", "value": "4000", "why": "cabe mais passos"}],
                 "notes": ""}},
        {"key": "AGENT_CONTEXT_CHARS", "label": "Limite do transcrito da tarefa (caracteres)", "type": "number", "help": "Acima disso, resultados antigos são encurtados.",
         "doc": {"what": "Tamanho total das mensagens da tarefa que o worker mantém. Quando passa disto, os resultados de ferramenta mais "
                         "antigos são encurtados (mantendo o início) para a tarefa continuar sem estourar o contexto do slot. "
                         "Aproximadamente 4 caracteres por token: 40000 ≈ 10k tokens.",
                 "ideal": [{"task": "Slots de 16k tokens (padrão: 32k ÷ 2)", "value": "40000", "why": "sobra espaço para a geração"},
                           {"task": "Slot de 32k (LLAMACPP_PARALLEL=1)", "value": "90000", "why": "mais histórico por tarefa"}],
                 "notes": ""}},
        {"key": "AGENT_HTTP_ALLOWED_HOSTS", "label": "Hosts permitidos para http_request/fetch_page (CSV)", "type": "text", "help": "Vazio = qualquer host. Ex.: api.meusite.com,github.com",
         "doc": {"what": "Restringe a quais domínios as ferramentas de rede do agente podem acessar (subdomínios incluídos). Vazio libera "
                         "tudo. Útil para um agente que só deve falar com as suas APIs.",
                 "ideal": [{"task": "Agente de uso geral", "value": "(vazio)", "why": "pesquisa e leitura livres"},
                           {"task": "Agente de integração", "value": "api.meusite.com", "why": "só a sua API"}],
                 "notes": "web_search sempre usa duckduckgo.com."}},
        {"key": "AGENT_EXTRA_PROMPT", "label": "Instruções extras do agente", "type": "textarea", "help": "Acrescentadas ao prompt do agente (regras da sua empresa, formato de resposta…).",
         "doc": {"what": "Texto adicionado ao final do prompt de sistema do agente, depois das regras padrão. Use para regras fixas: formato "
                         "da resposta final, pastas preferidas, APIs internas e como chamá-las, idioma, o que nunca fazer.",
                 "ideal": [{"task": "Padrão", "value": "(vazio)", "why": "regras padrão já cobrem o básico"},
                           {"task": "Agente de uma empresa", "value": "Sempre responda em PT-BR; relatórios em Markdown; nunca apague arquivos.", "why": "comportamento consistente"}],
                 "notes": "O SYSTEM_PROMPT (Perfil) continua valendo; isto complementa."}},
        {"key": "AGENT_RUN_TTL_S", "label": "Validade de execução pausada (s)", "type": "number", "help": "Tempo que uma tarefa esperando ferramenta do cliente fica viva.",
         "doc": {"what": "Quando o modelo chama uma ferramenta definida pelo CLIENTE, a execução pausa (status needs_tool) até o cliente "
                         "enviar o resultado em /v1/agent/<run_id>/continue. Passado este tempo sem resposta, a execução é descartada.",
                 "ideal": [{"task": "Padrão", "value": "1800", "why": "30 min cobre interação humana"},
                           {"task": "Ferramentas automáticas rápidas", "value": "300", "why": "libera memória antes"}],
                 "notes": ""}},
    ]},
    {"group": "Painel", "icon": "🖥", "desc": "Comportamento deste painel e do modo console.", "fields": [
        {"key": "AUTO_START_WORKER", "label": "Iniciar o worker ao abrir o painel", "type": "bool", "help": "Ligado: o start já carrega o modelo padrão.",
         "doc": {"what": "Ligado (o padrão numa instalação nova): o start abre o painel e já inicia o worker com o modelo padrão, "
                         "sem clicar. Desligado: o painel abre e espera você clicar em Iniciar.",
                 "ideal": [{"task": "Padrão / iniciar com o Windows", "value": "ligado", "why": "o modelo fica pronto sozinho"},
                           {"task": "Escolher o modelo antes de iniciar", "value": "desligado", "why": "o painel espera o clique em Iniciar"}],
                 "notes": ""}},
        {"key": "PUBLIC_URL", "label": "Endereço público (internet)", "type": "text", "help": "Ex.: https://nome.ngrok-free.dev — sem /v1. Vazio = só rede local.",
         "doc": {"what": "Endereço HTTPS pelo qual a API é acessada de fora de casa (túnel ngrok ou Cloudflare). O painel mostra este endereço "
                         "na aba Acesso, com a Base URL pronta para Cursor, Cline, Continue e SDKs.",
                 "ideal": [{"task": "API usada de qualquer lugar", "value": "https://SEU-DOMINIO.ngrok-free.dev", "why": "domínio fixo grátis do ngrok"}],
                 "notes": "Guia: docs/GUIA_API_OPENAI.md."}},
        {"key": "TUNNEL_COMMAND", "label": "Comando do túnel", "type": "text", "help": "O painel roda isto ao abrir (se o túnel já não estiver rodando).",
         "doc": {"what": "Linha de comando que abre o túnel público. O painel inicia junto com ele e encerra ao fechar. Se o túnel já roda "
                         "como serviço do Windows, deixe vazio.",
                 "ideal": [{"task": "ngrok", "value": "C:\\uncesorend\\ngrok\\ngrok.exe start --all --config C:\\uncesorend\\ngrok\\ngrok.yml --log C:\\uncesorend\\ngrok\\ngrok.log", "why": ""},
                           {"task": "Túnel como serviço", "value": "(vazio)", "why": "o serviço já cuida"}],
                 "notes": "Se o valor inteiro começar e terminar com aspas, o worker.env as remove: deixe o caminho do .exe sem aspas ou acrescente um argumento no fim."}},
        {"key": "PANEL_PORT", "label": "Porta do painel", "type": "number", "help": "Se ocupada, usa a próxima livre.",
         "doc": {"what": "Porta local do painel (http://127.0.0.1:PORTA). Só acessível neste PC.", "ideal": [{"task": "Padrão", "value": "8765", "why": ""}], "notes": ""}},
        {"key": "MODEL_MENU", "label": "Menu de modelo no modo console (--cli)", "type": "bool", "help": "Só afeta start_worker.bat --cli.",
         "doc": {"what": "No modo console, pergunta qual modelo carregar antes de iniciar. Não afeta o painel.", "ideal": [], "notes": ""}},
        {"key": "LOG_LEVEL", "label": "Nível de log", "type": "select", "options": ["DEBUG", "INFO", "WARNING", "ERROR"], "help": "Detalhe do logs\\worker.log.",
         "doc": {"what": "DEBUG mostra cada passo (útil para investigar); INFO é o normal; WARNING/ERROR só problemas.", "ideal": [{"task": "Padrão", "value": "INFO", "why": ""}, {"task": "Investigar problema", "value": "DEBUG", "why": ""}], "notes": ""}},
    ]},
]

SCHEMA_KEYS = [f["key"] for g in SCHEMA for f in g["fields"]]
FIELD_BY_KEY = {f["key"]: f for g in SCHEMA for f in g["fields"]}

# --------------------------------------------------------------------------- #
# Perfis recomendados por tarefa (aplicados ao formulário; o usuário revisa e salva)
# --------------------------------------------------------------------------- #
PRESETS: list[dict] = [
    {"id": "atendimento", "name": "Atendimento / chat (padrão)", "icon": "💬",
     "desc": "Respostas objetivas e consistentes para vários usuários. Q6_K em 24 GB, 2 conversas de 16k.",
     "values": {"TEMPERATURE": "0.3", "TOP_P": "0.95", "MAX_TOKENS": "1024", "REPEAT_PENALTY": "1.2", "FREQUENCY_PENALTY": "0.5",
                "PRESENCE_PENALTY": "0.3", "LLAMACPP_PARALLEL": "2", "WORKER_CONCURRENCY": "0", "LLAMACPP_CTX_TOTAL": "32768",
                "LLAMACPP_KV_TYPE": "q8_0", "RECENT_TURNS": "8", "RETRIEVE_TOP_K": "3", "SUMMARY_TRIGGER_TURNS": "6", "MAX_CONTEXT_CHARS": "24000"}},
    {"id": "criativo", "name": "Criativo (histórias, roleplay, brainstorm)", "icon": "🎭",
     "desc": "Mais variedade e respostas longas, memória de personagem mais extensa.",
     "values": {"TEMPERATURE": "0.8", "TOP_P": "0.95", "MAX_TOKENS": "2048", "REPEAT_PENALTY": "1.1", "FREQUENCY_PENALTY": "0.3",
                "PRESENCE_PENALTY": "0.5", "RECENT_TURNS": "10", "RETRIEVE_TOP_K": "3", "SUMMARY_TRIGGER_TURNS": "8", "ENGINE_TIMEOUT_S": "900"}},
    {"id": "preciso", "name": "Preciso / técnico (código, fatos, extração)", "icon": "🎯",
     "desc": "Determinístico e literal; permite repetição legítima de identificadores.",
     "values": {"TEMPERATURE": "0.15", "TOP_P": "0.9", "MAX_TOKENS": "2048", "REPEAT_PENALTY": "1.1", "FREQUENCY_PENALTY": "0.2",
                "PRESENCE_PENALTY": "0", "RECENT_TURNS": "6", "RETRIEVE_TOP_K": "3"}},
    {"id": "concorrencia", "name": "Máxima concorrência (Q4_K_M, 24 GB)", "icon": "🚀",
     "desc": "8 conversas de 8k ao mesmo tempo; ~165 tok/s agregados medidos na 3090. Qualidade Q4.",
     "values": {"GGUF_FILE": "cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q4_K_M.gguf", "LLAMACPP_PARALLEL": "8",
                "WORKER_CONCURRENCY": "8", "LLAMACPP_CTX_TOTAL": "65536", "LLAMACPP_KV_TYPE": "q8_0", "MAX_TOKENS": "768",
                "RECENT_TURNS": "6", "MAX_CONTEXT_CHARS": "20000"}},
    {"id": "gpu16", "name": "Placa de 16 GB (RTX 4070 Ti / 4060 Ti 16G)", "icon": "🧩",
     "desc": "Q4_K_M com 2 conversas de 8k cabe em 16 GB com KV q8_0.",
     "values": {"GGUF_FILE": "cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q4_K_M.gguf", "LLAMACPP_PARALLEL": "2",
                "WORKER_CONCURRENCY": "0", "LLAMACPP_CTX_TOTAL": "16384", "LLAMACPP_KV_TYPE": "q8_0", "MAX_TOKENS": "1024",
                "RECENT_TURNS": "6", "MAX_CONTEXT_CHARS": "16000"}},
    {"id": "memoria", "name": "Memória longa (documentos e conversas extensas)", "icon": "📚",
     "desc": "1 conversa por vez com 32k de contexto, mais trocas recentes e mais trechos recuperados.",
     "values": {"LLAMACPP_PARALLEL": "1", "WORKER_CONCURRENCY": "0", "LLAMACPP_CTX_TOTAL": "32768", "LLAMACPP_KV_TYPE": "q8_0",
                "RECENT_TURNS": "12", "RETRIEVE_TOP_K": "5", "SUMMARY_TRIGGER_TURNS": "10", "MAX_CONTEXT_CHARS": "60000",
                "MAX_TOKENS": "1536", "ENGINE_TIMEOUT_S": "1200", "STALE_MINUTES": "30"}},
    {"id": "api", "name": "API direta (sem Firebase)", "icon": "🔌",
     "desc": "O cliente chama POST /v1/chat neste worker e recebe a resposta na hora; memória por chat em disco. Chave gerada no 1º início.",
     "values": {"BACKEND": "api", "API_HOST": "0.0.0.0", "API_PORT": "8790", "API_MAX_QUEUE": "16", "API_QUEUE_TIMEOUT_S": "120"}},
    {"id": "agente", "name": "Agente autônomo (tarefas com ferramentas)", "icon": "🤖",
     "desc": "API direta + agente completo: shell, Python, arquivos, HTTP e web; 1 conversa por vez com 32k de contexto para tarefas longas.",
     "values": {"BACKEND": "api", "AGENT_ENABLED": "true", "AGENT_TOOLS": "shell,python,read_file,write_file,edit_file,list_dir,search_files,http_request,web_search,fetch_page,remember",
                "AGENT_MAX_STEPS": "16", "AGENT_VERIFY": "true", "AGENT_TEMPERATURE": "0.2", "AGENT_MAX_TOKENS": "2048",
                "AGENT_CONTEXT_CHARS": "90000", "LLAMACPP_PARALLEL": "1", "WORKER_CONCURRENCY": "0", "LLAMACPP_CTX_TOTAL": "32768",
                "ENGINE_TIMEOUT_S": "900"}},
]


# --------------------------------------------------------------------------- #
# Arquivo worker.env
# --------------------------------------------------------------------------- #
def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        values[k.strip()] = v
    return values


def _serialize(value: str) -> str:
    return str(value).replace("\r\n", "\n").replace("\n", "\\n")


def write_env(path: Path, updates: dict[str, str]) -> list[str]:
    """Atualiza chaves no arquivo mantendo comentários e ordem; chaves novas vão para o fim. Retorna as chaves gravadas."""
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    pending = dict(updates)
    out: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.partition("=")[0].strip()
            if k in pending:
                out.append(f"{k}={_serialize(pending.pop(k))}")
                continue
        out.append(raw)
    if pending:
        out.append("")
        out.append("# ---------- gravado pelo painel ----------")
        for k, v in pending.items():
            out.append(f"{k}={_serialize(v)}")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(path)
    return list(updates.keys())
