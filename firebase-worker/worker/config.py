"""Configuração do worker: lê worker.env (KEY=VALUE) e variáveis de ambiente (ambiente tem prioridade)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

WORKER_DIR = Path(__file__).resolve().parent.parent          # pasta do worker (worker.env, logs/, local_data/)
PROJECT_DIR = WORKER_DIR.parent                              # pasta principal: o instalar.bat põe llama.cpp/ e models/ aqui
ENV_FILE = WORKER_DIR / "worker.env"


def default_llamacpp_dir() -> str:
    """Motor compartilhado com o chat (llama.cpp/ da pasta principal) ou o antigo, dentro da pasta do worker."""
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    for d in (WORKER_DIR / "llama.cpp", PROJECT_DIR / "llama.cpp"):
        if (d / exe).exists():
            return str(d)
    return str(PROJECT_DIR / "llama.cpp")


def default_models_dir() -> str:
    """models/ da pasta principal (a mesma do chat) e, se existir, a models/ antiga de dentro da pasta do worker."""
    dirs = [WORKER_DIR / "models"] if (WORKER_DIR / "models").is_dir() else []
    return ";".join(str(d) for d in dirs + [PROJECT_DIR / "models"])


def load_env_file(path: Path) -> dict[str, str]:
    cfg: dict[str, str] = {}
    if not path.exists():
        return cfg
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        cfg[key.strip()] = value
    return cfg


def _get(cfg: dict[str, str], key: str, default: str) -> str:
    return os.environ.get(key, cfg.get(key, default))


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "sim", "on")


def _path(cfg: dict[str, str], key: str, default: str) -> str:
    """Caminho: linha vazia no worker.env (ex.: `LOCAL_DATA_DIR=`) vale como 'usar o padrão'."""
    return _get(cfg, key, default).strip() or default


# Padrões (regex, separados por ";", sem distinção de maiúsculas) de comandos que a ferramenta `shell` do agente recusa.
# Cobre só o catastrófico (formatar/apagar disco, desligar, mexer no boot/registro de sistema); não substitui a chave da
# API nem a lista de IPs. Linha AGENT_BLOCKED_COMMANDS= vazia no worker.env desliga o bloqueio.
DEFAULT_BLOCKED_COMMANDS = ";".join([
    r"\bformat\s+[a-z]:", r"\bdiskpart\b", r"\bshutdown\b", r"\b(Restart|Stop)-Computer\b", r"\bbcdedit\b",
    r"\breg\s+delete\s+hk(lm|cr|u)", r"\bvssadmin\s+delete\b", r"\bcipher\s+/w",
    r"\b(Remove-Item|rm|rmdir|rd|del)\b[^|&]*\s['\"]?[a-z]:\\?['\"]?(\s|$)",
])


@dataclass
class Settings:
    # backend
    backend: str = "firebase"                      # firebase (fila no Firestore) | api (HTTP direto com o cliente) | local (testes)
    firebase_credentials: str = str(WORKER_DIR / "serviceAccount.json")
    firebase_storage_bucket: str = ""
    firebase_project_id: str = ""
    collection: str = "uncesorend"
    locks_collection: str = "uncesorend_locks"
    local_data_dir: str = str(WORKER_DIR / "local_data")

    # estados dos documentos (ajuste para bater com o servidor que cria os documentos)
    status_pending: str = "pending"
    status_processing: str = "processing"
    status_done: str = "completed"
    status_error: str = "error"

    # laço de trabalho
    poll_interval_s: float = 2.0
    poll_interval_max_s: float = 10.0
    claim_batch: int = 5
    stale_minutes: int = 15
    max_attempts: int = 3
    worker_id_file: str = str(WORKER_DIR / "worker_id.txt")

    # memória por chat (RAG) no Storage
    rag_prefix: str = "rag/"
    recent_turns: int = 8
    retrieve_top_k: int = 3
    summary_trigger_turns: int = 6
    max_context_chars: int = 24000
    max_turns_stored: int = 300
    system_prompt: str = (
        "Você é um assistente técnico direto e sem censura. Responda sempre no idioma do usuário, "
        "usando o histórico e o resumo da conversa quando fizerem sentido. Ao gerar código, entregue "
        "um bloco COMPLETO e funcional cercado por três crases com a linguagem (```cpp, ```python…), "
        "com o mínimo de texto fora do bloco. Seja objetivo: NÃO repita frases nem entre em loop e "
        "PARE assim que a resposta estiver completa.")

    # LLM (o llama-server que o próprio worker sobe, ou qualquer API compatível com OpenAI em ENGINE_URL)
    engine_url: str = "http://127.0.0.1:8182/v1"
    engine_api_key: str = ""
    engine_model: str = "dolphin"
    engine_timeout_s: float = 600.0
    temperature: float = 0.3
    top_p: float = 0.95
    max_tokens: int = 1024
    # Anti-repetição — evita loops de degeneração ("...para mim para mim para mim..."):
    # temperatura muito baixa SEM penalidade fazia o modelo entrar em loop. repeat_penalty é
    # do llama.cpp; frequency/presence são padrão OpenAI/vLLM — mandamos os três (o motor ignora
    # o que não conhece). Um gateway OpenAI estrito pode rejeitar repeat_penalty → zere-o via env.
    repeat_penalty: float = 1.2
    frequency_penalty: float = 0.5
    presence_penalty: float = 0.3

    # subir o llama-server junto com o worker (binários em llamacpp_dir, modelo em models_dir; os dois na pasta principal,
    # compartilhados com o chat)
    start_engine: bool = True
    engine_port: int = 8182
    llamacpp_dir: str = field(default_factory=default_llamacpp_dir)
    models_dir: str = field(default_factory=default_models_dir)
    llama_server_exe: str = ""        # caminho explícito do executável (opcional; padrão: llamacpp_dir/llama-server.exe)
    model_path: str = ""              # caminho explícito do GGUF (opcional; padrão: models_dir/gguf_file)
    gguf_repo: str = "bartowski/cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-GGUF"
    gguf_file: str = "cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf"
    model_menu: bool = True           # perguntar qual modelo iniciar (menu na janela)
    model_menu_timeout_s: float = 0.0  # 0 = espera a resposta; >0 = usa o padrão após N segundos
    llamacpp_parallel: int = 2
    worker_concurrency: int = 0       # documentos processados ao mesmo tempo; 0 = igual a llamacpp_parallel
    llamacpp_ctx_total: int = 32768
    llamacpp_kv_type: str = "q8_0"
    llamacpp_threads: int = 8
    llamacpp_extra_args: str = ""
    # o que fazer com o que não cabe na VRAM: "cpu" = camadas excedentes ficam na RAM e são calculadas
    # pela CPU (padrão, -ngl automático); "ram" = força todas as camadas na GPU e deixa o driver usar a
    # RAM como extensão da VRAM pela PCIe (-ngl 999 + memória unificada). Medido: "ram" foi mais lento.
    gpu_overflow: str = "cpu"

    # API direta (BACKEND=api): o cliente chama POST /v1/chat neste worker e recebe a resposta na hora, sem Firebase.
    # A memória por chat fica em disco: <LOCAL_DATA_DIR>/storage/<RAG_PREFIX><codigo_chat>.json
    api_host: str = "0.0.0.0"          # 0.0.0.0 = aceita clientes de outras máquinas; 127.0.0.1 = só este PC
    api_port: int = 8790
    api_key: str = ""                  # vazio = o worker gera uma chave na primeira execução e grava no worker.env
    api_allowed_ips: str = ""          # CSV de IPs/CIDRs permitidos; vazio = qualquer IP com a chave
    api_max_queue: int = 16            # pedidos em espera além dos slots ativos; acima disso HTTP 503 busy
    api_queue_timeout_s: float = 120.0 # máximo que um pedido espera na fila antes de receber 503
    api_public_agent: bool = False     # pedidos vindos de túnel/proxy (Cloudflare, ngrok...) podem usar /v1/agent e /mcp?
    api_tls: bool = True               # HTTPS na MESMA porta (certificado próprio em <LOCAL_DATA_DIR>/tls); http segue igual
    api_lan_require_tls: bool = False  # true = quem chama de outro PC só entra por https (http da rede recebe 403)
    openai_enabled: bool = True       # rotas compatíveis com a OpenAI: /v1/models e /v1/chat/completions
    openai_model_name: str = ""        # nome do modelo nessas rotas; vazio = ENGINE_MODEL
    openai_max_tokens: int = 4096      # max_tokens quando o cliente não informa
    openai_repeat_penalty: float = 1.05  # penalidade de repetição nessas rotas (código repete tokens: manter baixa)
    public_url: str = ""               # endereço público (ngrok/Cloudflare) mostrado no painel; vazio = só rede local
    tunnel_command: str = ""           # comando que o painel inicia para abrir o túnel (ex.: ngrok start --all --config ...)

    # Agente (POST /v1/agent): laço de ferramentas que roda NO PC DO WORKER (shell, python, arquivos, HTTP, web)
    agent_enabled: bool = True
    agent_max_steps: int = 12                       # chamadas de ferramenta por tarefa antes de pedir um resumo
    agent_tools: str = "shell,python,read_file,write_file,edit_file,list_dir,search_files,http_request,web_search,fetch_page,remember"
    agent_workspace: str = str(WORKER_DIR / "agent_workspace")
    agent_allow_any_path: bool = False              # false = read/write/edit/list/search presos à pasta de trabalho
    agent_blocked_commands: str = DEFAULT_BLOCKED_COMMANDS   # regex ";"-separadas que o shell recusa (vazio = nada)
    agent_tool_timeout_s: float = 120.0
    agent_tool_output_chars: int = 8000             # saída de ferramenta devolvida ao modelo (início + fim)
    agent_http_allowed_hosts: str = ""              # CSV; vazio = qualquer host
    agent_temperature: float = 0.2                  # baixa: chamadas de ferramenta mais previsíveis
    agent_max_tokens: int = 1536
    agent_context_chars: int = 40000                # acima disso, resultados antigos são encurtados (~10k tokens)
    agent_verify: bool = True                       # passo final de autoverificação quando usou ferramentas
    agent_extra_prompt: str = ""                    # instruções extras acrescentadas ao prompt do agente
    agent_run_ttl_s: int = 1800                     # por quanto tempo uma execução pausada (needs_tool) fica viva

    log_level: str = "INFO"
    raw: dict[str, str] = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, env_file: Path = ENV_FILE) -> "Settings":
        cfg = load_env_file(env_file)
        d = cls()
        s = cls(
            backend=_get(cfg, "BACKEND", d.backend).lower(),
            firebase_credentials=_path(cfg, "FIREBASE_CREDENTIALS", d.firebase_credentials),
            firebase_storage_bucket=_get(cfg, "FIREBASE_STORAGE_BUCKET", d.firebase_storage_bucket),
            firebase_project_id=_get(cfg, "FIREBASE_PROJECT_ID", d.firebase_project_id),
            collection=_get(cfg, "COLLECTION", d.collection),
            locks_collection=_get(cfg, "LOCKS_COLLECTION", d.locks_collection),
            local_data_dir=_path(cfg, "LOCAL_DATA_DIR", d.local_data_dir),
            status_pending=_get(cfg, "STATUS_PENDING", d.status_pending),
            status_processing=_get(cfg, "STATUS_PROCESSING", d.status_processing),
            status_done=_get(cfg, "STATUS_DONE", d.status_done),
            status_error=_get(cfg, "STATUS_ERROR", d.status_error),
            poll_interval_s=float(_get(cfg, "POLL_INTERVAL_S", str(d.poll_interval_s))),
            poll_interval_max_s=float(_get(cfg, "POLL_INTERVAL_MAX_S", str(d.poll_interval_max_s))),
            claim_batch=int(_get(cfg, "CLAIM_BATCH", str(d.claim_batch))),
            stale_minutes=int(_get(cfg, "STALE_MINUTES", str(d.stale_minutes))),
            max_attempts=int(_get(cfg, "MAX_ATTEMPTS", str(d.max_attempts))),
            worker_id_file=_path(cfg, "WORKER_ID_FILE", d.worker_id_file),
            rag_prefix=_get(cfg, "RAG_PREFIX", d.rag_prefix),
            recent_turns=int(_get(cfg, "RECENT_TURNS", str(d.recent_turns))),
            retrieve_top_k=int(_get(cfg, "RETRIEVE_TOP_K", str(d.retrieve_top_k))),
            summary_trigger_turns=int(_get(cfg, "SUMMARY_TRIGGER_TURNS", str(d.summary_trigger_turns))),
            max_context_chars=int(_get(cfg, "MAX_CONTEXT_CHARS", str(d.max_context_chars))),
            max_turns_stored=int(_get(cfg, "MAX_TURNS_STORED", str(d.max_turns_stored))),
            system_prompt=_get(cfg, "SYSTEM_PROMPT", d.system_prompt),
            engine_url=_get(cfg, "ENGINE_URL", d.engine_url).rstrip("/"),
            engine_api_key=_get(cfg, "ENGINE_API_KEY", d.engine_api_key),
            engine_model=_get(cfg, "ENGINE_MODEL", d.engine_model),
            engine_timeout_s=float(_get(cfg, "ENGINE_TIMEOUT_S", str(d.engine_timeout_s))),
            temperature=float(_get(cfg, "TEMPERATURE", str(d.temperature))),
            top_p=float(_get(cfg, "TOP_P", str(d.top_p))),
            max_tokens=int(_get(cfg, "MAX_TOKENS", str(d.max_tokens))),
            repeat_penalty=float(_get(cfg, "REPEAT_PENALTY", str(d.repeat_penalty))),
            frequency_penalty=float(_get(cfg, "FREQUENCY_PENALTY", str(d.frequency_penalty))),
            presence_penalty=float(_get(cfg, "PRESENCE_PENALTY", str(d.presence_penalty))),
            start_engine=_bool(_get(cfg, "START_ENGINE", "true")),
            engine_port=int(_get(cfg, "ENGINE_PORT", str(d.engine_port))),
            llamacpp_dir=_path(cfg, "LLAMACPP_DIR", d.llamacpp_dir),
            models_dir=_path(cfg, "MODELS_DIR", d.models_dir),
            llama_server_exe=_get(cfg, "LLAMA_SERVER_EXE", d.llama_server_exe),
            model_path=_get(cfg, "MODEL_PATH", d.model_path),
            gguf_repo=_get(cfg, "GGUF_REPO", d.gguf_repo),
            gguf_file=_get(cfg, "GGUF_FILE", d.gguf_file),
            model_menu=_bool(_get(cfg, "MODEL_MENU", "true")),
            model_menu_timeout_s=float(_get(cfg, "MODEL_MENU_TIMEOUT_S", "0")),
            llamacpp_parallel=int(_get(cfg, "LLAMACPP_PARALLEL", str(d.llamacpp_parallel))),
            worker_concurrency=int(_get(cfg, "WORKER_CONCURRENCY", "0")),
            llamacpp_ctx_total=int(_get(cfg, "LLAMACPP_CTX_TOTAL", str(d.llamacpp_ctx_total))),
            llamacpp_kv_type=_get(cfg, "LLAMACPP_KV_TYPE", d.llamacpp_kv_type),
            llamacpp_threads=int(_get(cfg, "LLAMACPP_THREADS", str(d.llamacpp_threads))),
            llamacpp_extra_args=_get(cfg, "LLAMACPP_EXTRA_ARGS", d.llamacpp_extra_args),
            gpu_overflow=_get(cfg, "GPU_OVERFLOW", d.gpu_overflow).strip().lower() or "cpu",
            api_host=_get(cfg, "API_HOST", d.api_host).strip() or d.api_host,
            api_port=int(_get(cfg, "API_PORT", str(d.api_port))),
            api_key=_get(cfg, "API_KEY", d.api_key).strip(),
            api_allowed_ips=_get(cfg, "API_ALLOWED_IPS", d.api_allowed_ips),
            api_max_queue=int(_get(cfg, "API_MAX_QUEUE", str(d.api_max_queue))),
            api_queue_timeout_s=float(_get(cfg, "API_QUEUE_TIMEOUT_S", str(d.api_queue_timeout_s))),
            api_public_agent=_bool(_get(cfg, "API_PUBLIC_AGENT", "false")),
            api_tls=_bool(_get(cfg, "API_TLS", "true")),
            api_lan_require_tls=_bool(_get(cfg, "API_LAN_REQUIRE_TLS", "false")),
            openai_enabled=_bool(_get(cfg, "OPENAI_ENABLED", "true")),
            openai_model_name=_get(cfg, "OPENAI_MODEL_NAME", d.openai_model_name).strip(),
            openai_max_tokens=int(_get(cfg, "OPENAI_MAX_TOKENS", str(d.openai_max_tokens))),
            openai_repeat_penalty=float(_get(cfg, "OPENAI_REPEAT_PENALTY", str(d.openai_repeat_penalty))),
            public_url=_get(cfg, "PUBLIC_URL", "").strip().rstrip("/"),
            tunnel_command=_get(cfg, "TUNNEL_COMMAND", "").strip(),
            agent_enabled=_bool(_get(cfg, "AGENT_ENABLED", "true")),
            agent_max_steps=int(_get(cfg, "AGENT_MAX_STEPS", str(d.agent_max_steps))),
            agent_tools=_get(cfg, "AGENT_TOOLS", d.agent_tools).strip() or d.agent_tools,
            agent_workspace=_path(cfg, "AGENT_WORKSPACE", d.agent_workspace),
            agent_allow_any_path=_bool(_get(cfg, "AGENT_ALLOW_ANY_PATH", "false")),
            agent_blocked_commands=_get(cfg, "AGENT_BLOCKED_COMMANDS", d.agent_blocked_commands),
            agent_tool_timeout_s=float(_get(cfg, "AGENT_TOOL_TIMEOUT_S", str(d.agent_tool_timeout_s))),
            agent_tool_output_chars=int(_get(cfg, "AGENT_TOOL_OUTPUT_CHARS", str(d.agent_tool_output_chars))),
            agent_http_allowed_hosts=_get(cfg, "AGENT_HTTP_ALLOWED_HOSTS", d.agent_http_allowed_hosts),
            agent_temperature=float(_get(cfg, "AGENT_TEMPERATURE", str(d.agent_temperature))),
            agent_max_tokens=int(_get(cfg, "AGENT_MAX_TOKENS", str(d.agent_max_tokens))),
            agent_context_chars=int(_get(cfg, "AGENT_CONTEXT_CHARS", str(d.agent_context_chars))),
            agent_verify=_bool(_get(cfg, "AGENT_VERIFY", "true")),
            agent_extra_prompt=_get(cfg, "AGENT_EXTRA_PROMPT", d.agent_extra_prompt).replace("\\n", "\n"),
            agent_run_ttl_s=int(_get(cfg, "AGENT_RUN_TTL_S", str(d.agent_run_ttl_s))),
            log_level=_get(cfg, "LOG_LEVEL", d.log_level),
            raw=cfg,
        )
        if s.start_engine and not os.environ.get("ENGINE_URL") and "ENGINE_URL" not in cfg:
            s.engine_url = f"http://127.0.0.1:{s.engine_port}/v1"
        if s.worker_concurrency <= 0:
            s.worker_concurrency = max(1, s.llamacpp_parallel)
        return s

    @property
    def resolved_server_exe(self) -> Path:
        if self.llama_server_exe:
            return Path(self.llama_server_exe)
        name = "llama-server.exe" if os.name == "nt" else "llama-server"
        return Path(self.llamacpp_dir) / name

    @property
    def models_dirs(self) -> list[Path]:
        """MODELS_DIR aceita várias pastas separadas por ';'; quando o mesmo arquivo está em duas, vale a primeira."""
        dirs = [Path(p.strip()) for p in str(self.models_dir).split(";") if p.strip()]
        return dirs or [Path(p) for p in default_models_dir().split(";")]

    @property
    def resolved_model_path(self) -> Path:
        if self.model_path:
            return Path(self.model_path)
        for d in self.models_dirs:
            if (d / self.gguf_file).exists():
                return d / self.gguf_file
        return self.models_dirs[0] / self.gguf_file
