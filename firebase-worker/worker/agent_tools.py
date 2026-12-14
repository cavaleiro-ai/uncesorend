"""Ferramentas do agente. Rodam NO PC DO WORKER, com os mesmos poderes do usuário do Windows que iniciou o worker.

Cada ferramenta recebe `arguments` (dict vindo do modelo) e um `ToolContext` (pasta de trabalho, limites) e devolve
um `ToolResult(ok, output)`; o `output` é o texto que volta para o modelo (já truncado). Ferramentas de arquivo ficam
presas à pasta de trabalho (`AGENT_WORKSPACE`) a menos que `AGENT_ALLOW_ANY_PATH=true`; `shell` e `python` não têm
como ser presos (podem fazer tudo o que o usuário pode): proteja a API com chave, lista de IPs e, se precisar,
desligue-as em `AGENT_TOOLS`.
"""
from __future__ import annotations

import html
import json
import os
import platform
import re
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) uncesorend-agent/1.0"


class ToolError(Exception):
    """Erro de uso da ferramenta (argumento inválido, caminho proibido…); volta para o modelo como texto."""


@dataclass
class ToolResult:
    ok: bool
    output: str
    data: dict | None = None


@dataclass
class ToolContext:
    workspace: Path
    allow_any_path: bool = False
    timeout_s: float = 120.0
    output_chars: int = 8000
    http_allowed_hosts: tuple[str, ...] = ()
    python_exe: str = sys.executable
    blocked_patterns: tuple = ()          # regex compiladas (AGENT_BLOCKED_COMMANDS) que a ferramenta shell recusa


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict                      # JSON Schema (type: object)
    fn: Callable[[dict, ToolContext], ToolResult] | None = None
    client: bool = False                  # definida pelo cliente: o worker pausa e espera o resultado
    internal: bool = False                # executada pelo próprio agente (ex.: remember), não por fn

    def describe(self) -> str:
        props = self.parameters.get("properties", {}) if isinstance(self.parameters, dict) else {}
        required = set(self.parameters.get("required", [])) if isinstance(self.parameters, dict) else set()
        params = []
        for k, v in props.items():
            typ = v.get("type", "any") if isinstance(v, dict) else "any"
            desc = v.get("description", "") if isinstance(v, dict) else ""
            params.append(f"    - {k} ({typ}{', obrigatório' if k in required else ''}): {desc}")
        return f"- {self.name}: {self.description}\n" + ("\n".join(params) if params else "    (sem parâmetros)")

    def public(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters, "client": self.client}


# --------------------------------------------------------------------------- utilidades
def truncate(text: str, limit: int) -> str:
    """Mantém início e fim quando o texto passa do limite (o fim costuma ter o erro ou o resultado)."""
    if len(text) <= limit:
        return text
    head = int(limit * 0.7)
    tail = limit - head
    return text[:head] + f"\n\n[... {len(text) - limit} caracteres omitidos ...]\n\n" + text[-tail:]


def _decode(b: bytes | None) -> str:
    if not b:
        return ""
    for enc in ("utf-8", "cp1252", "cp850"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


def resolve_path(ctx: ToolContext, raw: str | None) -> Path:
    p = Path(str(raw or ".")).expanduser()
    if not p.is_absolute():
        p = ctx.workspace / p
    p = p.resolve()
    if not ctx.allow_any_path:
        ws = ctx.workspace.resolve()
        if p != ws and ws not in p.parents:
            raise ToolError(f"caminho fora da pasta de trabalho ({ws}). Use caminhos relativos à pasta de trabalho "
                            f"(ou peça para ativar AGENT_ALLOW_ANY_PATH no worker).")
    return p


def _rel(ctx: ToolContext, p: Path) -> str:
    try:
        return str(p.relative_to(ctx.workspace.resolve())) or "."
    except ValueError:
        return str(p)


def _int(args: dict, key: str, default: int, lo: int = 1, hi: int = 10 ** 9) -> int:
    v = args.get(key)
    if v is None or v == "":
        return default
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        raise ToolError(f"'{key}' deve ser um número inteiro") from None


def _timeout(args: dict, ctx: ToolContext) -> float:
    v = args.get("timeout_s")
    if v in (None, ""):
        return ctx.timeout_s
    try:
        return max(1.0, min(float(v), ctx.timeout_s))
    except (TypeError, ValueError):
        raise ToolError("'timeout_s' deve ser um número") from None


def _run(argv: list[str], ctx: ToolContext, timeout: float, env: dict | None = None) -> ToolResult:
    t0 = time.perf_counter()
    try:
        p = subprocess.run(argv, cwd=str(ctx.workspace), capture_output=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, env=env)
    except subprocess.TimeoutExpired as exc:
        out = (_decode(exc.stdout) + "\n" + _decode(exc.stderr)).strip()
        return ToolResult(False, f"[tempo esgotado após {timeout:.0f} s; processo encerrado]\n{truncate(out, ctx.output_chars)}",
                          {"timeout": True})
    except FileNotFoundError as exc:
        return ToolResult(False, f"[não foi possível iniciar o processo: {exc}]")
    out, err = _decode(p.stdout), _decode(p.stderr)
    text = out.rstrip()
    if err.strip():
        text += ("\n" if text else "") + "[stderr]\n" + err.rstrip()
    text = text.strip() or "(sem saída)"
    ms = int((time.perf_counter() - t0) * 1000)
    return ToolResult(p.returncode == 0, f"[exit code {p.returncode}, {ms} ms]\n{truncate(text, ctx.output_chars)}",
                      {"exit_code": p.returncode})


def _check_host(ctx: ToolContext, url: str) -> None:
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ToolError("url deve começar com http:// ou https://")
    if ctx.http_allowed_hosts:
        host = u.hostname.lower()
        ok = any(host == h or host.endswith("." + h) for h in ctx.http_allowed_hosts)
        if not ok:
            raise ToolError(f"host '{host}' fora da lista permitida (AGENT_HTTP_ALLOWED_HOSTS: {', '.join(ctx.http_allowed_hosts)})")


_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"</?(p|div|br|li|ul|ol|tr|h[1-6]|table|section|article|header|footer|blockquote|pre)\b[^>]*>", re.I)


def html_to_text(doc: str, max_chars: int | None = None) -> str:
    """HTML → texto legível (sem dependências): remove script/style, mantém quebras de bloco, decodifica entidades."""
    title = re.search(r"<title[^>]*>(.*?)</title>", doc, re.I | re.S)
    body = re.sub(r"<(script|style|noscript|svg|head|template)\b.*?</\1\s*>", " ", doc, flags=re.I | re.S)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    body = _BLOCK.sub("\n", body)
    body = _TAG.sub(" ", body)
    body = html.unescape(body)
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    body = re.sub(r" *\n *", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if title:
        body = f"# {html.unescape(_TAG.sub('', title.group(1))).strip()}\n\n{body}"
    return truncate(body, max_chars) if max_chars else body


# --------------------------------------------------------------------------- ferramentas
def tool_shell(args: dict, ctx: ToolContext) -> ToolResult:
    cmd = str(args.get("command") or "").strip()
    if not cmd:
        raise ToolError("informe 'command'")
    for pat in ctx.blocked_patterns:
        if pat.search(cmd):
            return ToolResult(False, f"comando bloqueado pela política do worker (AGENT_BLOCKED_COMMANDS: /{pat.pattern}/). "
                                     "Não tente contornar; se for realmente necessário, peça ao usuário para executar manualmente.")
    if os.name == "nt":
        prelude = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='Continue'; "
        argv = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", prelude + cmd]
    else:
        argv = ["bash", "-lc", cmd]
    return _run(argv, ctx, _timeout(args, ctx))


def tool_python(args: dict, ctx: ToolContext) -> ToolResult:
    code = args.get("code")
    if not isinstance(code, str) or not code.strip():
        raise ToolError("informe 'code' (código Python completo)")
    tmp = ctx.workspace / ".agent_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    f = tmp / f"run_{int(time.time() * 1000)}_{os.getpid()}.py"
    f.write_text(code, encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(ctx.workspace) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        return _run([ctx.python_exe, "-X", "utf8", str(f)], ctx, _timeout(args, ctx), env=env)
    finally:
        try:
            f.unlink()
        except OSError:
            pass


def tool_read_file(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(ctx, args.get("path"))
    if not p.is_file():
        raise ToolError(f"arquivo não existe: {_rel(ctx, p)}")
    data = p.read_bytes()
    if b"\x00" in data[:4096]:
        return ToolResult(True, f"[{_rel(ctx, p)}: arquivo binário de {len(data)} bytes; não há texto para mostrar]")
    text = _decode(data)
    offset = _int(args, "offset", 0, lo=0)
    max_chars = _int(args, "max_chars", ctx.output_chars, hi=ctx.output_chars * 4)
    chunk = text[offset:offset + max_chars]
    header = f"[{_rel(ctx, p)}: {len(text)} caracteres, {text.count(chr(10)) + 1} linhas; mostrando {offset}-{offset + len(chunk)}]"
    return ToolResult(True, header + "\n" + chunk, {"size": len(text)})


def tool_write_file(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(ctx, args.get("path"))
    if not args.get("path"):
        raise ToolError("informe 'path'")
    content = args.get("content")
    if content is None:
        raise ToolError("informe 'content'")
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    p.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if str(args.get("append", "")).lower() in ("1", "true", "sim", "yes") else "w"
    with p.open(mode, encoding="utf-8", newline="") as fh:
        fh.write(content)
    return ToolResult(True, f"{'acrescentados' if mode == 'a' else 'gravados'} {len(content.encode('utf-8'))} bytes em {_rel(ctx, p)}")


def tool_list_dir(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(ctx, args.get("path"))
    if not p.exists():
        raise ToolError(f"pasta não existe: {_rel(ctx, p)}")
    if p.is_file():
        return ToolResult(True, f"{_rel(ctx, p)} é um arquivo de {p.stat().st_size} bytes")
    pattern = str(args.get("pattern") or "*")
    recursive = str(args.get("recursive", "")).lower() in ("1", "true", "sim", "yes")
    entries = sorted(p.rglob(pattern) if recursive else p.glob(pattern), key=lambda e: (e.is_file(), e.name.lower()))
    lines = []
    for e in entries[:200]:
        if ".agent_tmp" in e.parts:
            continue
        try:
            lines.append(f"[DIR]  {_rel(ctx, e)}/" if e.is_dir() else f"{e.stat().st_size:>10}  {_rel(ctx, e)}")
        except OSError:
            continue
    more = f"\n[... mais {len(entries) - 200} entradas]" if len(entries) > 200 else ""
    return ToolResult(True, f"[{_rel(ctx, p)}: {len(entries)} entradas]\n" + ("\n".join(lines) or "(vazia)") + more)


def tool_http_request(args: dict, ctx: ToolContext) -> ToolResult:
    url = str(args.get("url") or "").strip()
    _check_host(ctx, url)
    method = str(args.get("method") or "GET").upper()
    headers = {"User-Agent": USER_AGENT}
    if isinstance(args.get("headers"), dict):
        headers.update({str(k): str(v) for k, v in args["headers"].items()})
    kwargs: dict = {}
    if args.get("json") is not None:
        kwargs["json"] = args["json"]
    elif args.get("body") is not None:
        kwargs["content"] = args["body"] if isinstance(args["body"], (str, bytes)) else json.dumps(args["body"])
    try:
        r = httpx.request(method, url, headers=headers, timeout=_timeout(args, ctx), follow_redirects=True, **kwargs)
    except httpx.HTTPError as exc:
        return ToolResult(False, f"falha na requisição: {exc!r}")
    ctype = r.headers.get("content-type", "")
    body = r.text
    if "json" in ctype:
        try:
            body = json.dumps(r.json(), ensure_ascii=False, indent=2)
        except ValueError:
            pass
    elif "html" in ctype and str(args.get("as_text", "true")).lower() not in ("0", "false", "nao", "não"):
        body = html_to_text(body)
    head = f"HTTP {r.status_code} {r.reason_phrase}\ncontent-type: {ctype or '?'}\nurl final: {r.url}\n\n"
    return ToolResult(r.status_code < 400, head + truncate(body, ctx.output_chars), {"status": r.status_code})


def parse_ddg_html(doc: str) -> list[dict]:
    """Extrai resultados da versão HTML do DuckDuckGo (html.duckduckgo.com e lite.duckduckgo.com)."""
    results: list[dict] = []
    for m in re.finditer(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', doc, re.S | re.I):
        results.append({"url": _ddg_url(m.group(1)), "title": html.unescape(_TAG.sub("", m.group(2))).strip(), "snippet": ""})
    snippets = [html.unescape(_TAG.sub("", s)).strip()
                for s in re.findall(r'<(?:a|div)[^>]*class="result__snippet"[^>]*>(.*?)</(?:a|div)>', doc, re.S | re.I)]
    for r, s in zip(results, snippets):
        r["snippet"] = s
    if not results:   # versão "lite"
        for m in re.finditer(r'<a[^>]*rel="nofollow"[^>]*href="([^"]+)"[^>]*class="result-link"[^>]*>(.*?)</a>', doc, re.S | re.I):
            results.append({"url": _ddg_url(m.group(1)), "title": html.unescape(_TAG.sub("", m.group(2))).strip(), "snippet": ""})
        snippets = [html.unescape(_TAG.sub("", s)).strip() for s in re.findall(r'<td[^>]*class="result-snippet"[^>]*>(.*?)</td>', doc, re.S | re.I)]
        for r, s in zip(results, snippets):
            r["snippet"] = s
    return [r for r in results if r["url"].startswith("http")]


def _ddg_url(href: str) -> str:
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    q = urllib.parse.urlparse(href)
    if "duckduckgo.com" in (q.hostname or "") and q.path.startswith("/l/"):
        target = urllib.parse.parse_qs(q.query).get("uddg", [""])[0]
        return urllib.parse.unquote(target) if target else href
    return href


def tool_web_search(args: dict, ctx: ToolContext) -> ToolResult:
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolError("informe 'query'")
    n = _int(args, "max_results", 5, hi=10)
    errors = []
    for url, data in (("https://html.duckduckgo.com/html/", {"q": query}), ("https://lite.duckduckgo.com/lite/", {"q": query})):
        try:
            r = httpx.post(url, data=data, headers={"User-Agent": USER_AGENT}, timeout=25, follow_redirects=True)
            if r.status_code != 200:
                errors.append(f"{url}: HTTP {r.status_code}")
                continue
            results = parse_ddg_html(r.text)[:n]
            if results:
                lines = [f"{i}. {x['title']}\n   {x['url']}" + (f"\n   {x['snippet']}" if x["snippet"] else "") for i, x in enumerate(results, 1)]
                return ToolResult(True, f"Resultados para \"{query}\":\n" + "\n".join(lines) +
                                  "\n\nUse fetch_page na URL que parecer mais útil para ler o conteúdo.", {"results": results})
            errors.append(f"{url}: nenhum resultado reconhecido")
        except httpx.HTTPError as exc:
            errors.append(f"{url}: {exc!r}")
    return ToolResult(False, "busca falhou: " + "; ".join(errors))


def tool_fetch_page(args: dict, ctx: ToolContext) -> ToolResult:
    url = str(args.get("url") or "").strip()
    _check_host(ctx, url)
    max_chars = _int(args, "max_chars", ctx.output_chars, hi=ctx.output_chars * 4)
    try:
        r = httpx.get(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json,text/plain,*/*"},
                      timeout=_timeout(args, ctx), follow_redirects=True)
    except httpx.HTTPError as exc:
        return ToolResult(False, f"falha ao baixar: {exc!r}")
    ctype = r.headers.get("content-type", "")
    if "html" in ctype or (not ctype and "<html" in r.text[:2000].lower()):
        text = html_to_text(r.text)
    elif "json" in ctype:
        try:
            text = json.dumps(r.json(), ensure_ascii=False, indent=2)
        except ValueError:
            text = r.text
    elif ctype.startswith("text/") or not ctype:
        text = r.text
    else:
        return ToolResult(False, f"HTTP {r.status_code}: conteúdo {ctype} ({len(r.content)} bytes) não é texto")
    return ToolResult(r.status_code < 400, f"[{r.url} · HTTP {r.status_code} · {len(text)} caracteres]\n{truncate(text, max_chars)}",
                      {"status": r.status_code})


def tool_edit_file(args: dict, ctx: ToolContext) -> ToolResult:
    """Substituição exata de um trecho: mais barato e seguro que reescrever o arquivo inteiro com write_file."""
    if not args.get("path"):
        raise ToolError("informe 'path'")
    p = resolve_path(ctx, args.get("path"))
    if not p.is_file():
        raise ToolError(f"arquivo não existe: {_rel(ctx, p)}")
    find = args.get("find")
    if not isinstance(find, str) or not find:
        raise ToolError("informe 'find' (texto exato a substituir, com os mesmos espaços e quebras de linha)")
    replace = args.get("replace")
    if replace is None:
        raise ToolError("informe 'replace' (string vazia apaga o trecho)")
    if not isinstance(replace, str):
        replace = json.dumps(replace, ensure_ascii=False)
    text = _decode(p.read_bytes())
    n = text.count(find)
    if n == 0:
        raise ToolError("texto de 'find' não encontrado no arquivo (use read_file para copiar o trecho exato, inclusive espaços)")
    everywhere = str(args.get("all", "")).lower() in ("1", "true", "sim", "yes")
    if n > 1 and not everywhere:
        raise ToolError(f"'find' aparece {n} ocorrências; inclua mais contexto para ficar único ou passe all=true")
    new = text.replace(find, replace) if everywhere else text.replace(find, replace, 1)
    p.write_text(new, encoding="utf-8", newline="")
    i = new.find(replace) if replace else max(0, text.find(find) - 1)
    snippet = new[max(0, i - 80): i + len(replace) + 80]
    plural = "s" if n > 1 else ""
    return ToolResult(True, f"substituída{plural} {n} ocorrência{plural} em {_rel(ctx, p)}\n--- trecho ---\n{snippet}", {"count": n})


_SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".agent_tmp"}


def tool_search_files(args: dict, ctx: ToolContext) -> ToolResult:
    """Procura texto (ou regex) nos arquivos da pasta de trabalho e devolve arquivo:linha: trecho."""
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        raise ToolError("informe 'pattern' (texto ou regex)")
    base = resolve_path(ctx, args.get("path"))
    if not base.exists():
        raise ToolError(f"pasta não existe: {_rel(ctx, base)}")
    glob = str(args.get("glob") or "*")
    use_regex = str(args.get("regex", "")).lower() in ("1", "true", "sim", "yes")
    max_results = _int(args, "max_results", 50, hi=500)
    try:
        rx = re.compile(pattern if use_regex else re.escape(pattern), re.I)
    except re.error as exc:
        raise ToolError(f"regex inválida: {exc}") from None
    hits: list[str] = []
    files_seen = 0
    candidates = [base] if base.is_file() else sorted(base.rglob(glob))
    for f in candidates:
        if not f.is_file() or _SKIP_DIRS.intersection(f.parts):
            continue
        try:
            if f.stat().st_size > 2_000_000:
                continue
            data = f.read_bytes()
        except OSError:
            continue
        if b"\x00" in data[:4096]:
            continue
        files_seen += 1
        for ln, line in enumerate(_decode(data).splitlines(), 1):
            if rx.search(line):
                hits.append(f"{_rel(ctx, f)}:{ln}: {line.strip()[:200]}")
                if len(hits) >= max_results:
                    break
        if len(hits) >= max_results:
            break
    if not hits:
        return ToolResult(True, f"nenhuma ocorrência de {pattern!r} em {files_seen} arquivo(s) de {_rel(ctx, base)} (glob {glob})")
    more = f"\n[... limite de {max_results} resultados atingido]" if len(hits) >= max_results else ""
    return ToolResult(True, f"{len(hits)} ocorrência(s) em {files_seen} arquivo(s) pesquisados:\n" + "\n".join(hits) + more)


def builtin_tools() -> dict[str, ToolSpec]:
    shell_name = "PowerShell" if os.name == "nt" else "bash"
    specs = [
        ToolSpec("shell", f"Executa um comando de {shell_name} no PC do worker ({platform.system()}) e devolve a saída. "
                          "Use para listar processos, mover arquivos, chamar programas, git, etc.",
                 {"type": "object", "properties": {
                     "command": {"type": "string", "description": f"comando {shell_name} completo"},
                     "timeout_s": {"type": "number", "description": "limite em segundos (opcional)"}},
                  "required": ["command"]}, tool_shell),
        ToolSpec("python", "Executa um script Python completo (stdout/stderr voltam). Ideal para cálculos, processar "
                           "arquivos, JSON, datas, automações. Use print() para mostrar resultados.",
                 {"type": "object", "properties": {
                     "code": {"type": "string", "description": "código Python completo"},
                     "timeout_s": {"type": "number", "description": "limite em segundos (opcional)"}},
                  "required": ["code"]}, tool_python),
        ToolSpec("read_file", "Lê um arquivo de texto da pasta de trabalho (use offset/max_chars para arquivos grandes).",
                 {"type": "object", "properties": {
                     "path": {"type": "string", "description": "caminho relativo à pasta de trabalho"},
                     "offset": {"type": "integer", "description": "pular N caracteres (opcional)"},
                     "max_chars": {"type": "integer", "description": "máximo de caracteres (opcional)"}},
                  "required": ["path"]}, tool_read_file),
        ToolSpec("write_file", "Cria ou sobrescreve um arquivo de texto (append=true acrescenta no fim). Cria as pastas necessárias.",
                 {"type": "object", "properties": {
                     "path": {"type": "string", "description": "caminho relativo à pasta de trabalho"},
                     "content": {"type": "string", "description": "conteúdo completo"},
                     "append": {"type": "boolean", "description": "acrescentar em vez de sobrescrever (opcional)"}},
                  "required": ["path", "content"]}, tool_write_file),
        ToolSpec("edit_file", "Substitui um trecho exato de um arquivo por outro (para corrigir código/config sem reescrever tudo). "
                              "find precisa aparecer uma vez só, ou passe all=true.",
                 {"type": "object", "properties": {
                     "path": {"type": "string", "description": "caminho relativo à pasta de trabalho"},
                     "find": {"type": "string", "description": "texto exato a localizar"},
                     "replace": {"type": "string", "description": "texto que entra no lugar (vazio apaga)"},
                     "all": {"type": "boolean", "description": "substituir todas as ocorrências (opcional)"}},
                  "required": ["path", "find", "replace"]}, tool_edit_file),
        ToolSpec("list_dir", "Lista arquivos e pastas (com tamanhos). pattern aceita curingas, ex.: *.py; recursive=true desce nas subpastas.",
                 {"type": "object", "properties": {
                     "path": {"type": "string", "description": "pasta (padrão: pasta de trabalho)"},
                     "pattern": {"type": "string", "description": "filtro, ex.: *.txt (opcional)"},
                     "recursive": {"type": "boolean", "description": "incluir subpastas (opcional)"}},
                  "required": []}, tool_list_dir),
        ToolSpec("search_files", "Procura um texto (ou regex) dentro dos arquivos da pasta de trabalho; devolve arquivo:linha: trecho.",
                 {"type": "object", "properties": {
                     "pattern": {"type": "string", "description": "texto a procurar (sem distinção de maiúsculas)"},
                     "path": {"type": "string", "description": "pasta ou arquivo onde procurar (padrão: pasta de trabalho)"},
                     "glob": {"type": "string", "description": "filtro de arquivos, ex.: *.py (opcional)"},
                     "regex": {"type": "boolean", "description": "tratar pattern como expressão regular (opcional)"},
                     "max_results": {"type": "integer", "description": "máximo de linhas (padrão 50)"}},
                  "required": ["pattern"]}, tool_search_files),
        ToolSpec("http_request", "Faz uma requisição HTTP (GET/POST/PUT/DELETE…) a uma API ou site e devolve status e corpo "
                                 "(JSON formatado; HTML convertido em texto).",
                 {"type": "object", "properties": {
                     "url": {"type": "string", "description": "URL completa"},
                     "method": {"type": "string", "description": "GET (padrão), POST, PUT, PATCH, DELETE"},
                     "headers": {"type": "object", "description": "cabeçalhos extras (opcional)"},
                     "json": {"type": "object", "description": "corpo JSON (opcional)"},
                     "body": {"type": "string", "description": "corpo em texto (opcional, se não usar json)"},
                     "timeout_s": {"type": "number", "description": "limite em segundos (opcional)"}},
                  "required": ["url"]}, tool_http_request),
        ToolSpec("web_search", "Pesquisa na web (DuckDuckGo) e devolve títulos, URLs e resumos. Depois use fetch_page para ler uma página.",
                 {"type": "object", "properties": {
                     "query": {"type": "string", "description": "termos da busca"},
                     "max_results": {"type": "integer", "description": "1 a 10 (padrão 5)"}},
                  "required": ["query"]}, tool_web_search),
        ToolSpec("fetch_page", "Baixa uma página ou documento da web e devolve o texto limpo (sem HTML).",
                 {"type": "object", "properties": {
                     "url": {"type": "string", "description": "URL completa"},
                     "max_chars": {"type": "integer", "description": "máximo de caracteres (opcional)"}},
                  "required": ["url"]}, tool_fetch_page),
    ]
    return {t.name: t for t in specs}


def run_tool(spec: ToolSpec, args: dict, ctx: ToolContext) -> ToolResult:
    """Executa com proteção: qualquer exceção vira um ToolResult(ok=False) legível para o modelo."""
    if not isinstance(args, dict):
        return ToolResult(False, "arguments deve ser um objeto JSON {\"param\": valor}")
    try:
        return spec.fn(args, ctx)  # type: ignore[misc]
    except ToolError as exc:
        return ToolResult(False, f"erro de uso: {exc}")
    except Exception as exc:  # noqa: BLE001
        return ToolResult(False, f"erro interno da ferramenta: {type(exc).__name__}: {exc}")
