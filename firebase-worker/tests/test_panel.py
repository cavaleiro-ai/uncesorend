"""Testes do painel: gravação do worker.env preservando comentários e API HTTP com worker simulado."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker import panel as panel_mod  # noqa: E402
from worker.envfile import SCHEMA_KEYS, read_env, write_env  # noqa: E402
from worker.panel import Panel, free_port, serve  # noqa: E402


def test_write_env_preserves_comments_and_order(tmp_path):
    p = tmp_path / "worker.env"
    p.write_text("# cabeçalho\nA=1\n\n# comentário do B\nB=dois\nC=3\n", encoding="utf-8")
    saved = write_env(p, {"B": "novo", "D": "quatro", "E": "linha1\nlinha2"})
    text = p.read_text(encoding="utf-8")
    assert saved == ["B", "D", "E"]
    assert text.startswith("# cabeçalho\nA=1\n\n# comentário do B\nB=novo\nC=3\n")
    assert "gravado pelo painel" in text and "D=quatro" in text and "E=linha1\\nlinha2" in text
    assert read_env(p) == {"A": "1", "B": "novo", "C": "3", "D": "quatro", "E": "linha1\\nlinha2"}


@pytest.fixture
def running_panel(tmp_path, monkeypatch):
    env = tmp_path / "worker.env"
    models = tmp_path / "models"; models.mkdir()
    (models / "a-Q4_K_M.gguf").write_bytes(b"x" * 1000)
    (models / "b-Q6_K.gguf").write_bytes(b"x" * 2000)
    env.write_text(f"# teste\nBACKEND=local\nMODELS_DIR={models}\nGGUF_FILE=b-Q6_K.gguf\nWORKER_ID_FILE={tmp_path / 'id.txt'}\nTEMPERATURE=0.3\n", encoding="utf-8")
    # sem chamadas pesadas ao sistema durante os testes
    monkeypatch.setattr(panel_mod, "gpu_info", lambda: {"name": "GPU teste", "used_mb": 1000, "total_mb": 24576, "free_mb": 23576, "util": 0})
    monkeypatch.setattr(panel_mod, "list_processes", lambda patterns, full=False: [])
    monkeypatch.setattr(panel_mod, "gpu_free_gib", lambda: 20.0)
    monkeypatch.setattr(panel_mod, "LOG_DIR", tmp_path / "logs")
    p = Panel(env_file=env)
    # worker simulado: processo que dorme (nao carrega LLM nem toca no Firebase)
    p.ctl.worker_cmd = [sys.executable, "-c", "import time; time.sleep(60)"]
    port = free_port(18900)
    server = serve(p, port, open_browser=False)
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10)
    yield p, client, env
    if p.ctl.running():
        p.ctl.stop()
    client.close()
    server.shutdown()


def test_panel_pages_and_status(running_panel):
    p, c, env = running_panel
    r = c.get("/"); assert r.status_code == 200 and "Worker LLM" in r.text
    s = c.get("/api/status").json()
    assert s["worker"]["running"] is False
    assert s["effective"]["model"] == "b-Q6_K.gguf" and s["gpu"]["total_mb"] == 24576
    assert len(str(s["worker_id"])) == 18
    m = c.get("/api/models").json()
    assert [x["name"] for x in m["models"]] == ["a-Q4_K_M.gguf", "b-Q6_K.gguf"]
    assert m["default"] == "b-Q6_K.gguf" and all(x["fits"] for x in m["models"])
    assert c.get("/api/nada").status_code == 404


def test_panel_config_roundtrip_and_default_model(running_panel):
    p, c, env = running_panel
    cfg = c.get("/api/config").json()
    assert set(cfg["values"]) == set(SCHEMA_KEYS) and cfg["values"]["TEMPERATURE"] == "0.3"
    assert cfg["values"]["LLAMACPP_PARALLEL"] == "2"          # padrão preenchido mesmo sem estar no arquivo
    r = c.post("/api/config", json={"values": {"TEMPERATURE": "0.5", "SYSTEM_PROMPT": "linha1\nlinha2", "CHAVE_INVALIDA": "x"}}).json()
    assert r["ok"] and sorted(r["saved"]) == ["SYSTEM_PROMPT", "TEMPERATURE"]
    text = env.read_text(encoding="utf-8")
    assert text.startswith("# teste\n") and "TEMPERATURE=0.5" in text and "SYSTEM_PROMPT=linha1\\nlinha2" in text
    assert p.settings().temperature == 0.5
    r = c.post("/api/models/default", json={"name": "a-Q4_K_M.gguf"}).json()
    assert r["ok"] and read_env(env)["GGUF_FILE"] == "a-Q4_K_M.gguf"
    assert c.get("/api/models").json()["default"] == "a-Q4_K_M.gguf"
    assert c.post("/api/models/default", json={"name": "nao-existe.gguf"}).json()["ok"] is False


def test_panel_start_stop_and_clear(running_panel):
    p, c, env = running_panel
    r = c.post("/api/worker/start", json={"model": "a-Q4_K_M.gguf"}).json()
    assert r["ok"] and r["pid"]
    time.sleep(0.5)
    st = c.get("/api/status").json()
    assert st["worker"]["running"] is True and st["worker"]["model"] == "a-Q4_K_M.gguf"
    assert c.post("/api/worker/start", json={}).json()["ok"] is False      # já em execução
    r = c.post("/api/vram/clear", json={"comfy": False}).json()
    assert r["ok"] and "worker encerrado" in r["actions"] and r["after"]["used_mb"] == 1000
    assert c.get("/api/status").json()["worker"]["running"] is False
    assert c.post("/api/worker/stop", json={}).json()["ok"] is True          # parar sem worker é inofensivo
    logs = c.get("/api/log?lines=5").json()
    assert "iniciando" in logs["console"]


def test_schema_docs_and_presets_are_complete():
    from worker.envfile import PRESETS, SCHEMA, SCHEMA_KEYS
    assert len(SCHEMA_KEYS) == len(set(SCHEMA_KEYS)), "chave duplicada no esquema"
    for g in SCHEMA:
        assert g.get("desc") and g.get("icon")
        for f in g["fields"]:
            assert f.get("label") and f.get("type") in ("text", "number", "bool", "select", "textarea", "password", "model"), f["key"]
            doc = f.get("doc") or {}
            assert len(doc.get("what", "")) >= 40, f"documentacao curta em {f['key']}"
            for item in doc.get("ideal", []):
                assert item.get("task") and item.get("value"), f"item ideal incompleto em {f['key']}"
            if f["type"] == "select":
                assert f.get("options")
    assert len(PRESETS) >= 5
    for p in PRESETS:
        assert p["id"] and p["name"] and p["desc"] and p["values"]
        for k in p["values"]:
            assert k in SCHEMA_KEYS, f"perfil {p['id']} usa chave desconhecida {k}"


def test_config_endpoint_includes_presets_and_defaults(running_panel):
    p, c, env = running_panel
    cfg = c.get("/api/config").json()
    assert [x["id"] for x in cfg["presets"]][:2] == ["atendimento", "criativo"]
    assert cfg["defaults"]["LLAMACPP_PARALLEL"] == "2" and "TEMPERATURE" in cfg["defaults"]
    html = c.get("/").text
    assert "data-tab=\"config\"" in html and "drawer" in html and "Documentação" in html


def test_panel_access_tab_and_tunnel(running_panel, monkeypatch):
    p, c, env = running_panel
    monkeypatch.setattr(panel_mod, "ngrok_tunnels", lambda: ["https://teste.ngrok-free.dev"])
    a = c.get("/api/access").json()
    assert a["public_url"] == "" and a["public_base"] == "" and a["model"]
    assert c.post("/api/tunnel/start", json={}).json()["ok"] is False          # sem TUNNEL_COMMAND
    assert c.post("/api/access/test", json={"which": "public"}).json()["ok"] is False
    cmd = f'"{sys.executable}" -c "import time; time.sleep(60)" fim'   # não pode começar E terminar com aspas
    write_env(env, {"PUBLIC_URL": "https://teste.ngrok-free.dev/", "TUNNEL_COMMAND": cmd, "API_KEY": "k" * 20})
    a = c.get("/api/access").json()
    assert a["public_base"] == "https://teste.ngrok-free.dev/v1" and a["tunnel_online"] is True
    assert a["api_key"] == "k" * 20 and a["tunnel_command"] == cmd
    assert c.get("/api/status").json()["access"]["tunnel_online"] is True
    r = c.post("/api/tunnel/start", json={}).json()
    assert r["ok"] and r["pid"]
    assert c.get("/api/access").json()["tunnel_own"] is True
    assert c.post("/api/tunnel/start", json={}).json()["info"] == "o túnel já está rodando"
    assert c.post("/api/tunnel/stop", json={}).json()["ok"] is True
    assert c.get("/api/access").json()["tunnel_own"] is False


def test_kill_orphans_spares_own_chain_and_non_python(monkeypatch, tmp_path):
    motor = str(panel_mod.PROJECT_DIR / "llama.cpp" / "llama-server.exe")
    outro = tmp_path / "motor-proprio"                                                    # LLAMACPP_DIR fora do projeto
    cmd_longo = f'"{motor}" -m "{panel_mod.PROJECT_DIR / "models" / "x.gguf"}" --port 8080 ' + "-x " * 80
    procs = [{"pid": 10, "name": "cmd.exe", "cmd": "cmd /c python -m worker.panel"},          # cmd que abriu: nunca
             {"pid": 11, "name": "python.exe", "cmd": "python -m worker.panel"},               # ancestral (lançador)
             {"pid": 20, "name": "python.exe", "cmd": "python -X utf8 -m worker.main --no-menu"},  # sobra: encerra
             {"pid": 21, "name": "llama-server.exe", "cmd": cmd_longo[:160], "full": cmd_longo},  # motor do projeto: encerra
             {"pid": 22, "name": "python.exe", "cmd": "python -m worker.panel --no-browser"},  # painel antigo: encerra
             {"pid": 23, "name": "llama-server.exe", "cmd": r'"C:\Jan\engines\llama-server.exe" -m y.gguf'},  # outro programa: fica
             {"pid": 24, "name": "llama-server.exe", "cmd": f"{outro.as_posix()}/llama-server.exe -m z.gguf"}]  # LLAMACPP_DIR: encerra
    killed = []
    monkeypatch.setattr(panel_mod, "list_processes", lambda patterns, full=False: procs)
    monkeypatch.setattr(panel_mod, "load_env_file", lambda path: {"LLAMACPP_DIR": str(outro)})
    monkeypatch.setattr(panel_mod, "ancestors", lambda: {11, 99})
    monkeypatch.setattr(panel_mod, "kill_pid", killed.append)
    out = panel_mod.kill_orphans()
    assert killed == [20, 21, 22, 24]
    assert out == ["worker PID 20 encerrado", "llama-server PID 21 encerrado", "painel PID 22 encerrado",
                   "llama-server PID 24 encerrado"]
