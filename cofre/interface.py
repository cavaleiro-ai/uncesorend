"""Janela do cofre (Tk): conversa e notas que existem só na memória RAM.

O que a janela faz pela segurança:
- bloqueia captura de tela logo que é criada, antes de ter conteúdo (tela.py);
- não tem salvar, exportar nem abrir arquivo; o editor não guarda histórico de desfazer (undo=False);
- copiar (Ctrl+C, Ctrl+X e o botão) passa pela área de transferência protegida (some em 30 s);
- avisa em destaque que tudo se perde ao fechar e mostra as proteções ativas e os avisos do sistema;
- o texto só sai do buffer travado para aparecer na tela; ao trocar de nota a tela é limpa;
- "Apagar tudo agora" e todos os encerramentos limpam a tela e zeram a memória (protecao.Encerramento);
- erros nunca mostram o conteúdo: só mensagens fixas.
"""
from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from . import memoria, protecao, tela, verificacoes
from .area_transferencia import AreaTransferencia, ErroAreaTransferencia
from .conversa import Conversa, ErroDoModelo, carregar_destinos, sondar
from .imagem import ImagemInvalida, dib_para_ppm, foto_tk, info_dib
from .memoria import TravamentoFalhou, de_texto
from .notas import Notas
from .rede import ErroDeRede

TITULO = "Cofre — só na RAM"
F = "Segoe UI" if sys.platform == "win32" else "TkDefaultFont"
COR = {"fundo": "#0e0f11", "painel": "#151619", "campo": "#1c1d21", "borda": "#2c2d33", "texto": "#ececf1",
       "fraco": "#9a9aa4", "aviso_fundo": "#29230f", "aviso_borda": "#4d4113", "aviso_texto": "#f0cb5a",
       "perigo": "#c93d3d", "perigo_hover": "#dc5050", "botao": "#26272c", "botao_hover": "#32333a",
       "sel": "#3b3c44", "ok": "#d9d9de", "erro": "#ff8a8a"}
AVISO_PRINCIPAL = ("Tudo aqui existe só na memória RAM deste programa. Ao fechar a janela, reiniciar ou desligar o "
                   "computador, as notas e a conversa são perdidas para sempre. Não existe salvar, exportar nem "
                   "recuperar.")


class JanelaCofre:
    def __init__(self, raiz_projeto: Path, enc: protecao.Encerramento, estado: dict,
                 pc_inicial: str | None = None, llama_url: str | None = None):
        self.raiz, self.enc, self.estado = raiz_projeto, enc, estado
        self.fila: queue.Queue = queue.Queue()
        self.notas = Notas()
        self.conversa = Conversa()
        self.nota_atual = None
        self.foto_atual = None
        self.destinos = carregar_destinos(raiz_projeto, llama_url)
        self.destino = None
        self.parar: threading.Event | None = None
        self.thread_modelo: threading.Thread | None = None
        self._apagar_ao_suspender = True
        self._pedido_apagar = threading.Event()
        self._motivo_pedido = ""
        self._apagado = threading.Event()
        self.area: AreaTransferencia | None = None
        self.monitor: protecao.MonitorDeEnergia | None = None
        self.avisos_sistema: list[dict] | None = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(TITULO)
        self.root.configure(bg=COR["fundo"])
        self.root.geometry("1120x800")
        self.root.minsize(880, 620)
        self.root.report_callback_exception = lambda tipo, _v, _tb: self.enc.excecao(tipo)
        self.root.protocol("WM_DELETE_WINDOW", self.fechar)
        self.root.protocol("WM_SAVE_YOURSELF", lambda: self.enc.apagar_e_sair(0, "fim da sessão"))
        self.root.deiconify()
        self.root.update()
        self.captura = tela.bloquear_captura(self.root)               # antes de existir qualquer conteúdo
        self.travamento_ok, self.travamento_detalhe = memoria.teste_de_travamento()

        self._estilos()
        self._montar()
        self.enc.antes.append(self._limpar_tudo_na_tela)
        self.enc.pode_liberar = lambda: not (self.thread_modelo and self.thread_modelo.is_alive())
        self.area = AreaTransferencia(self.root)
        self.monitor = protecao.MonitorDeEnergia(self._ao_suspender, self._ao_encerrar_sessao)
        self.monitor.iniciar()
        self._atualizar_protecoes()
        threading.Thread(target=self._verificar_sistema, daemon=True, name="cofre-verificacoes").start()
        inicial = next((d for d in self.destinos if d.id == pc_inicial), self.destinos[0])
        self.cb_destino.current(self.destinos.index(inicial))
        self._escolher_destino()
        if not self.travamento_ok:
            self._bloquear_uso()
        self.root.after(40, self._tique)
        self.root.after(1500, self._atualizar_memoria)

    def rodar(self) -> None:
        self.root.mainloop()

    # ------------------------------------------------------------------------------------- aparência
    def _estilos(self) -> None:
        st = ttk.Style(self.root)
        st.theme_use("clam")
        st.configure("TNotebook", background=COR["fundo"], borderwidth=0)
        st.configure("TNotebook.Tab", background=COR["botao"], foreground=COR["fraco"], padding=(18, 8),
                     borderwidth=0, font=(F, 10))
        st.map("TNotebook.Tab", background=[("selected", COR["painel"])], foreground=[("selected", COR["texto"])])
        st.configure("TCombobox", fieldbackground=COR["campo"], background=COR["botao"], foreground=COR["texto"],
                     arrowcolor=COR["texto"], bordercolor=COR["borda"], lightcolor=COR["campo"], darkcolor=COR["campo"])
        st.map("TCombobox", fieldbackground=[("readonly", COR["campo"])], foreground=[("readonly", COR["texto"])],
               selectbackground=[("readonly", COR["campo"])], selectforeground=[("readonly", COR["texto"])])
        st.configure("Vertical.TScrollbar", background=COR["botao"], troughcolor=COR["campo"], bordercolor=COR["campo"],
                     arrowcolor=COR["fraco"], lightcolor=COR["botao"], darkcolor=COR["botao"])
        self.root.option_add("*TCombobox*Listbox.background", COR["campo"])
        self.root.option_add("*TCombobox*Listbox.foreground", COR["texto"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", COR["sel"])

    def _botao(self, pai, texto: str, comando, tipo: str = "normal") -> tk.Button:
        cores = {"normal": (COR["botao"], COR["botao_hover"], COR["texto"]),
                 "perigo": (COR["perigo"], COR["perigo_hover"], "#ffffff")}[tipo]
        b = tk.Button(pai, text=texto, command=comando, bg=cores[0], fg=cores[2], activebackground=cores[1],
                      activeforeground=cores[2], relief="flat", bd=0, padx=14, pady=7, cursor="hand2",
                      font=(F, 10, "bold" if tipo == "perigo" else "normal"), disabledforeground="#5c5c64")
        b.bind("<Enter>", lambda _e: b.configure(bg=cores[1]) if str(b["state"]) != "disabled" else None)
        b.bind("<Leave>", lambda _e: b.configure(bg=cores[0]))
        return b

    def _texto(self, pai, **kw) -> tk.Text:
        t = tk.Text(pai, wrap="word", undo=False, exportselection=False, relief="flat", bd=0,
                    bg=COR["campo"], fg=COR["texto"], insertbackground=COR["texto"], selectbackground=COR["sel"],
                    selectforeground=COR["texto"], font=(F, 11), padx=14, pady=12, **kw)
        t.bind("<<Copy>>", lambda e: self._copiar_selecao(e.widget, False))
        t.bind("<<Cut>>", lambda e: self._copiar_selecao(e.widget, True))
        return t

    # ------------------------------------------------------------------------------------- montagem
    def _montar(self) -> None:
        r = self.root
        topo = tk.Frame(r, bg=COR["fundo"])
        topo.pack(fill="x", padx=18, pady=(14, 8))
        tk.Label(topo, text="Cofre só na RAM", font=(F, 16, "bold"), bg=COR["fundo"], fg=COR["texto"]).pack(side="left")
        self.bt_apagar_tudo = self._botao(topo, "Apagar tudo agora", lambda: self.apagar_tudo("botão Apagar tudo agora"),
                                          "perigo")
        self.bt_apagar_tudo.pack(side="right")

        aviso = tk.Frame(r, bg=COR["aviso_fundo"], highlightthickness=1, highlightbackground=COR["aviso_borda"])
        aviso.pack(fill="x", padx=18)
        tk.Label(aviso, text="⚠", font=(F, 15), bg=COR["aviso_fundo"], fg=COR["aviso_texto"]).pack(side="left", padx=(12, 6))
        self.lb_aviso = tk.Label(aviso, text=AVISO_PRINCIPAL, bg=COR["aviso_fundo"], fg=COR["aviso_texto"],
                                 font=(F, 10, "bold"), justify="left", anchor="w", wraplength=980)
        self.lb_aviso.pack(side="left", fill="x", expand=True, pady=9, padx=(0, 12))

        self.fr_protecoes = tk.Frame(r, bg=COR["fundo"])
        self.fr_protecoes.pack(fill="x", padx=18, pady=(8, 0))
        self.fr_sistema = tk.Frame(r, bg=COR["fundo"])
        self.fr_sistema.pack(fill="x", padx=18, pady=(4, 0))

        self.nb = ttk.Notebook(r)
        self.nb.pack(fill="both", expand=True, padx=18, pady=(10, 6))
        self.aba_conversa = tk.Frame(self.nb, bg=COR["painel"])
        self.aba_notas = tk.Frame(self.nb, bg=COR["painel"])
        self.nb.add(self.aba_conversa, text="Conversa")
        self.nb.add(self.aba_notas, text="Notas")
        self._montar_conversa()
        self._montar_notas()

        rodape = tk.Frame(r, bg=COR["fundo"])
        rodape.pack(fill="x", padx=18, pady=(0, 10))
        self.lb_status = tk.Label(rodape, text="", bg=COR["fundo"], fg=COR["fraco"], font=(F, 9), anchor="w")
        self.lb_status.pack(side="left", fill="x", expand=True)
        self.lb_memoria = tk.Label(rodape, text="", bg=COR["fundo"], fg=COR["fraco"], font=(F, 9))
        self.lb_memoria.pack(side="right")

    def _montar_conversa(self) -> None:
        f = self.aba_conversa
        linha = tk.Frame(f, bg=COR["painel"])
        linha.pack(fill="x", padx=14, pady=(14, 4))
        tk.Label(linha, text="Modelo:", bg=COR["painel"], fg=COR["texto"], font=(F, 10)).pack(side="left")
        self.cb_destino = ttk.Combobox(linha, state="readonly", width=30, font=(F, 10),
                                       values=[d.nome for d in self.destinos])
        self.cb_destino.pack(side="left", padx=(8, 12))
        self.cb_destino.bind("<<ComboboxSelected>>", lambda _e: self._escolher_destino())
        self.lb_destino = tk.Label(linha, text="", bg=COR["painel"], fg=COR["fraco"], font=(F, 9), anchor="w",
                                   justify="left", wraplength=720)
        self.lb_destino.pack(side="left", fill="x", expand=True)
        self.lb_destino_avisos = tk.Label(f, text="", bg=COR["painel"], fg=COR["aviso_texto"], font=(F, 9),
                                          anchor="w", justify="left", wraplength=1000)
        self.lb_destino_avisos.pack(fill="x", padx=14)

        caixa = tk.Frame(f, bg=COR["campo"], highlightthickness=1, highlightbackground=COR["borda"])
        caixa.pack(fill="both", expand=True, padx=14, pady=(6, 8))
        # height=1: a caixa cresce só com o espaço que sobra (sem isso ela pede 24 linhas e empurra a caixa de digitar
        # e os botões para fora da janela quando os avisos do sistema estão abertos)
        self.tx_conversa = self._texto(caixa, state="disabled", cursor="arrow", height=1)
        sb = ttk.Scrollbar(caixa, command=self.tx_conversa.yview)
        self.tx_conversa["yscrollcommand"] = sb.set
        sb.pack(side="right", fill="y")
        self.tx_conversa.pack(fill="both", expand=True)
        self.tx_conversa.tag_configure("quem", font=(F, 10, "bold"), foreground=COR["fraco"], spacing1=10)
        self.tx_conversa.tag_configure("erro", foreground=COR["erro"])
        self.tx_conversa.tag_configure("vazio", foreground=COR["fraco"])
        self._dica_conversa()

        entrada = tk.Frame(f, bg=COR["painel"])
        entrada.pack(fill="x", padx=14, pady=(0, 6))
        borda = tk.Frame(entrada, bg=COR["campo"], highlightthickness=1, highlightbackground=COR["borda"])
        borda.pack(side="left", fill="both", expand=True)
        self.tx_entrada = self._texto(borda, height=3)
        self.tx_entrada.pack(fill="both", expand=True)
        self.tx_entrada.bind("<Return>", self._enter)
        botoes = tk.Frame(entrada, bg=COR["painel"])
        botoes.pack(side="left", fill="y", padx=(8, 0))
        self.bt_enviar = self._botao(botoes, "Enviar", self.enviar)
        self.bt_enviar.pack(fill="x")
        self.bt_parar = self._botao(botoes, "Parar", self.parar_resposta)
        self.bt_parar.pack(fill="x", pady=4)
        self.bt_parar.configure(state="disabled")
        self.bt_nova = self._botao(botoes, "Nova conversa", self.nova_conversa)
        self.bt_nova.pack(fill="x")
        tk.Label(f, text="Enter envia · Shift+Enter quebra a linha · a conversa vai só para o PC escolhido, pela "
                         "rede local, e não é gravada nem aqui nem lá.",
                 bg=COR["painel"], fg=COR["fraco"], font=(F, 9), anchor="w").pack(fill="x", padx=14, pady=(0, 10))

    def _montar_notas(self) -> None:
        f = self.aba_notas
        esq = tk.Frame(f, bg=COR["painel"], width=270)
        esq.pack(side="left", fill="y", padx=(14, 6), pady=14)
        esq.pack_propagate(False)
        bts = tk.Frame(esq, bg=COR["painel"])
        bts.pack(fill="x")
        self.bt_nova_nota = self._botao(bts, "Nova nota", self.nova_nota)
        self.bt_nova_nota.pack(side="left", fill="x", expand=True)
        self.bt_colar_imagem = self._botao(bts, "Colar imagem", self.colar_imagem)
        self.bt_colar_imagem.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.lb_notas = tk.Listbox(esq, activestyle="none", exportselection=False, relief="flat", bd=0,
                                   bg=COR["campo"], fg=COR["texto"], selectbackground=COR["sel"],
                                   selectforeground=COR["texto"], highlightthickness=1,
                                   highlightbackground=COR["borda"], highlightcolor=COR["borda"], font=(F, 10))
        self.lb_notas.pack(fill="both", expand=True, pady=(8, 0))
        self.lb_notas.bind("<<ListboxSelect>>", lambda _e: self._selecionar_nota())
        self.lb_notas.bind("<<Paste>>", self._colar)

        dir_ = tk.Frame(f, bg=COR["painel"])
        dir_.pack(side="left", fill="both", expand=True, padx=(6, 14), pady=14)
        barra = tk.Frame(dir_, bg=COR["painel"])
        barra.pack(fill="x")
        self.lb_nota_titulo = tk.Label(barra, text="", bg=COR["painel"], fg=COR["fraco"], font=(F, 10), anchor="w")
        self.lb_nota_titulo.pack(side="left", fill="x", expand=True)
        self.bt_copiar = self._botao(barra, "Copiar (some em 30 s)", self.copiar_nota)
        self.bt_copiar.pack(side="right")
        self.bt_apagar_nota = self._botao(barra, "Apagar nota", self.apagar_nota)
        self.bt_apagar_nota.pack(side="right", padx=(0, 6))
        self.area_nota = tk.Frame(dir_, bg=COR["campo"], highlightthickness=1, highlightbackground=COR["borda"])
        self.area_nota.pack(fill="both", expand=True, pady=(8, 0))
        self.tx_nota = self._texto(self.area_nota, height=1)
        self.tx_nota.bind("<FocusOut>", lambda _e: self._salvar_nota_atual())
        self.tx_nota.bind("<<Paste>>", self._colar)
        self.lb_imagem = tk.Label(self.area_nota, bg=COR["campo"])
        self.lb_vazio = tk.Label(self.area_nota, bg=COR["campo"], fg=COR["fraco"], font=(F, 10),
                                 text="Crie uma nota de texto ou cole uma imagem (Ctrl+V).\n\n"
                                      "As notas não podem ser salvas, exportadas nem abertas de arquivos.")
        self._mostrar_vazio()

    # ------------------------------------------------------------------------------------- proteções e avisos
    def _atualizar_protecoes(self) -> None:
        for w in self.fr_protecoes.winfo_children():
            w.destroy()
        processo = self.estado.get("processo") or {}
        itens = [
            (self.travamento_ok, "Memória travada na RAM", self.travamento_detalhe + (
                f"; {processo.get('detalhe')}" if processo.get("detalhe") else "")),
            (self.captura.get("ok"), "Captura de tela bloqueada", self.captura.get("detalhe", "")),
            ((self.estado.get("dumps") or {}).get("ok"), "Sem dumps de falha", (self.estado.get("dumps") or {}).get("detalhe", "")),
            (sys.platform == "win32", "Copiar: fora do histórico e da nuvem, some em 30 s",
             "formatos ExcludeClipboardContentFromMonitorProcessing e CanIncludeInClipboardHistory=0"),
            (True, "Notas sem rede", "a rede só é usada pela conversa e só na rede local"),
        ]
        self.fr_itens = tk.Frame(self.fr_protecoes, bg=COR["fundo"])
        self.fr_itens.pack(fill="x")
        for ok, titulo, detalhe in itens:
            lb = tk.Label(self.fr_itens, text=("✓ " if ok else "✕ ") + titulo, bg=COR["fundo"],
                          fg=COR["ok"] if ok else COR["erro"], font=(F, 9))
            lb.pack(side="left", padx=(0, 16))
            _dica(lb, detalhe)
        self.var_suspender = tk.BooleanVar(value=self._apagar_ao_suspender)
        # numa linha própria: na mesma linha dos itens ela não cabia na largura padrão e cobria "Notas sem rede"
        self.cb_suspender = tk.Checkbutton(self.fr_protecoes, text="Apagar tudo se o PC suspender ou hibernar",
                                           variable=self.var_suspender, command=self._mudou_suspender, bg=COR["fundo"],
                                           fg=COR["ok"], selectcolor=COR["campo"], activebackground=COR["fundo"],
                                           activeforeground=COR["texto"], font=(F, 9), bd=0, highlightthickness=0)
        self.cb_suspender.pack(anchor="w", pady=(3, 0))

    def _mudou_suspender(self) -> None:
        self._apagar_ao_suspender = bool(self.var_suspender.get())

    def _verificar_sistema(self) -> None:                         # thread
        avisos = verificacoes.verificar()
        self.fila.put(("sistema", avisos))

    def _mostrar_sistema(self, avisos: list[dict]) -> None:
        self.avisos_sistema = avisos
        for w in self.fr_sistema.winfo_children():
            w.destroy()
        if not avisos:
            tk.Label(self.fr_sistema, text="Sistema verificado: sem avisos (paginação, hibernação, máquina virtual).",
                     bg=COR["fundo"], fg=COR["fraco"], font=(F, 9)).pack(anchor="w")
            return
        self._sistema_aberto = getattr(self, "_sistema_aberto", True)
        cab = tk.Label(self.fr_sistema, text=("▾ " if self._sistema_aberto else "▸ ")
                       + f"Avisos do sistema ({len(avisos)}): o cofre continua funcionando, mas o sistema pode "
                         "guardar cópias fora dele", bg=COR["fundo"], fg=COR["aviso_texto"], font=(F, 9, "bold"),
                       cursor="hand2", anchor="w")
        cab.pack(fill="x")
        cab.bind("<Button-1>", lambda _e: self._alternar_sistema())
        if self._sistema_aberto:
            for a in avisos:
                tk.Label(self.fr_sistema, text=f"•  {a['titulo']}: {a['detalhe']}  Recomendado: {a['recomendacao']}",
                         bg=COR["fundo"], fg=COR["fraco"], font=(F, 9), anchor="w", justify="left",
                         wraplength=1060).pack(fill="x", padx=(14, 0), pady=1)

    def _alternar_sistema(self) -> None:
        self._sistema_aberto = not self._sistema_aberto
        self._mostrar_sistema(self.avisos_sistema or [])

    def _bloquear_uso(self) -> None:
        """Requisito 2: se a memória não trava, avisa e não deixa guardar nada (nada de continuar em silêncio)."""
        self.lb_aviso.configure(text="A MEMÓRIA NÃO PÔDE SER TRAVADA NA RAM: o conteúdo poderia ser gravado no "
                                     f"arquivo de paginação. Por segurança o cofre não vai guardar nada. ({self.travamento_detalhe})",
                                fg=COR["erro"])
        for b in (self.bt_enviar, self.bt_nova_nota, self.bt_colar_imagem, self.bt_copiar):
            b.configure(state="disabled")
        self.tx_entrada.configure(state="disabled")
        self.tx_nota.configure(state="disabled")

    def _atualizar_memoria(self) -> None:
        r = memoria.resumo()
        kb = r["bytes_travados"] // 1024
        if r["buffers"] and not r["todos_travados"]:
            self.lb_memoria.configure(text=f"✕ {r['buffers']} áreas de memória NÃO estão travadas", fg=COR["erro"])
        else:
            self.lb_memoria.configure(text=f"{r['buffers']} áreas de memória · {kb:,} KB travados na RAM".replace(",", "."),
                                      fg=COR["fraco"])
        self.root.after(2000, self._atualizar_memoria)

    def status(self, texto: str) -> None:
        self.lb_status.configure(text=texto)

    # ------------------------------------------------------------------------------------- laço
    def _tique(self) -> None:
        """Roda a cada 40 ms: entrega o que as threads mandaram e deixa os tratadores de sinal rodarem."""
        if self._pedido_apagar.is_set():
            self._pedido_apagar.clear()
            self.apagar_tudo(self._motivo_pedido or "pedido do sistema")
            self._apagado.set()
        try:
            while True:
                tipo, valor = self.fila.get_nowait()
                if tipo == "trecho":
                    self._anexar_conversa(valor)
                elif tipo == "fim":
                    self._fim_resposta(valor)
                elif tipo == "destino":
                    self._mostrar_destino(valor)
                elif tipo == "sistema":
                    self._mostrar_sistema(valor)
        except queue.Empty:
            pass
        self.root.after(40, self._tique)

    # ------------------------------------------------------------------------------------- conversa
    def _dica_conversa(self) -> None:
        t = self.tx_conversa
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", "Conversa só na RAM. Ela não aparece no histórico do chat, não é gravada em disco e some "
                        "ao fechar a janela, ao clicar em Nova conversa ou em Apagar tudo agora.", "vazio")
        t.configure(state="disabled")
        self._conversa_vazia = True

    def _anexar_conversa(self, texto: str, *tags: str) -> None:
        t = self.tx_conversa
        t.configure(state="normal")
        if getattr(self, "_conversa_vazia", False):
            t.delete("1.0", "end")
            self._conversa_vazia = False
        t.insert("end", texto, tags)
        t.configure(state="disabled")
        t.see("end")

    def _escolher_destino(self) -> None:
        d = self.destinos[self.cb_destino.current()]
        self.destino = d
        self.lb_destino.configure(text="verificando esse PC…", fg=COR["fraco"])
        self.lb_destino_avisos.configure(text="")
        self._atualizar_botoes()

        def rodar():
            try:
                sondar(d)
            except Exception as exc:  # noqa: BLE001
                d.pronto, d.erro = False, f"falha ao verificar ({type(exc).__name__})"
            self.fila.put(("destino", d))
        threading.Thread(target=rodar, daemon=True, name="cofre-sondar").start()

    def _mostrar_destino(self, d) -> None:
        if d is not self.destino:
            return
        if d.pronto:
            self.lb_destino.configure(text="pronto · " + "; ".join(d.garantias), fg=COR["ok"])
        else:
            self.lb_destino.configure(text=d.erro or "indisponível", fg=COR["erro"])
        self.lb_destino_avisos.configure(text="\n".join("⚠ " + a for a in d.avisos))
        self._atualizar_botoes()

    def _atualizar_botoes(self) -> None:
        gerando = bool(self.thread_modelo and self.thread_modelo.is_alive())
        pode = self.travamento_ok and not gerando and bool(self.destino and self.destino.pronto)
        self.bt_enviar.configure(state="normal" if pode else "disabled")
        self.bt_parar.configure(state="normal" if gerando else "disabled")

    def _enter(self, ev) -> str | None:
        if ev.state & 0x1:                                         # Shift+Enter: quebra a linha
            return None
        self.enviar()
        return "break"

    def enviar(self) -> None:
        if str(self.bt_enviar["state"]) == "disabled":
            return
        texto = self.tx_entrada.get("1.0", "end-1c").strip()
        if not texto:
            return
        try:
            self.conversa.adicionar_usuario(texto)
        except TravamentoFalhou as exc:
            messagebox.showerror(TITULO, f"A memória não pôde ser travada: a mensagem NÃO foi guardada.\n\n{exc}",
                                 parent=self.root)
            return
        finally:
            del texto
        self.tx_entrada.delete("1.0", "end")
        ultima = self.conversa.mensagens[-1].buf
        self._anexar_conversa("Você\n", "quem")
        self._anexar_conversa(ultima.texto() + "\n")
        self._anexar_conversa(f"Modelo ({self.destino.nome})\n", "quem")
        self.parar = threading.Event()
        d, parar = self.destino, self.parar

        def rodar():
            erro = None
            try:
                self.conversa.responder(d, lambda s: self.fila.put(("trecho", s)), parar)
            except ErroDoModelo as exc:
                erro = str(exc)
            except (ErroDeRede, OSError) as exc:
                erro = "a conexão com o PC caiu" if not parar.is_set() else None
                if erro and isinstance(exc, ErroDeRede):
                    erro = f"falha de rede: {exc}"
            except TravamentoFalhou:
                erro = "a memória não pôde ser travada: a resposta foi descartada"
            self.fila.put(("fim", erro))
        self.thread_modelo = threading.Thread(target=rodar, daemon=True, name="cofre-modelo")
        self.thread_modelo.start()
        self._atualizar_botoes()
        self.status("O modelo está respondendo…")

    def _fim_resposta(self, erro: str | None) -> None:
        if erro:
            self._anexar_conversa(f"[{erro}]", "erro")
        self._anexar_conversa("\n")
        if self.thread_modelo is not None:
            self.thread_modelo.join(timeout=1)
        self._atualizar_botoes()
        self.status("Resposta interrompida." if self.parar and self.parar.is_set() else "")

    def parar_resposta(self) -> None:
        if self.parar is not None:
            self.parar.set()

    def _parar_e_esperar(self, segundos: float = 3.0) -> None:
        if self.thread_modelo and self.thread_modelo.is_alive():
            if self.parar is not None:
                self.parar.set()
            self.thread_modelo.join(timeout=segundos)

    def nova_conversa(self) -> None:
        self._parar_e_esperar()
        self.conversa.apagar()
        self._dica_conversa()
        self._atualizar_botoes()
        self.status("Conversa apagada da memória.")

    # ------------------------------------------------------------------------------------- notas
    def _mostrar_vazio(self) -> None:
        self.tx_nota.pack_forget()
        self.lb_imagem.pack_forget()
        self.lb_vazio.pack(fill="both", expand=True)
        self.lb_nota_titulo.configure(text=f"{len(self.notas)} nota(s) na memória")
        for b in (self.bt_copiar, self.bt_apagar_nota):
            b.configure(state="disabled")

    def _recarregar_lista(self) -> None:
        self.lb_notas.delete(0, "end")
        for n in self.notas.listar():
            self.lb_notas.insert("end", ("▣  " if n.tipo == "imagem" else "▤  ") + n.titulo())
        if self.nota_atual is not None and self.nota_atual in self.notas.listar():
            i = self.notas.listar().index(self.nota_atual)
            self.lb_notas.selection_clear(0, "end")
            self.lb_notas.selection_set(i)

    def _limpar_editor(self) -> None:
        self.tx_nota.delete("1.0", "end")
        self.tx_nota.edit_modified(False)
        if self.foto_atual is not None:
            try:
                self.foto_atual.blank()                              # zera os pixels guardados pelo Tk
            except tk.TclError:
                pass
            self.lb_imagem.configure(image="")
            self.foto_atual = None

    def _salvar_nota_atual(self) -> None:
        n = self.nota_atual
        if n is None or n.tipo != "texto" or not self.tx_nota.edit_modified():
            return
        texto = self.tx_nota.get("1.0", "end-1c")
        try:
            self.notas.atualizar_texto(n, texto)
        except TravamentoFalhou as exc:
            messagebox.showerror(TITULO, f"A memória não pôde ser travada: a alteração NÃO foi guardada.\n\n{exc}",
                                 parent=self.root)
            return
        finally:
            del texto
        self.tx_nota.edit_modified(False)
        self._recarregar_lista()

    def _mostrar_nota(self, n) -> None:
        self._limpar_editor()
        self.nota_atual = n
        self.lb_vazio.pack_forget()
        for b in (self.bt_copiar, self.bt_apagar_nota):
            b.configure(state="normal" if self.travamento_ok else "disabled")
        if n.tipo == "texto":
            self.lb_imagem.pack_forget()
            self.tx_nota.pack(fill="both", expand=True)
            if n.buf is not None and n.buf.tamanho:
                self.tx_nota.insert("1.0", n.buf.texto())
            self.tx_nota.edit_modified(False)
            self.lb_nota_titulo.configure(text="Nota de texto · editar aqui mesmo (não há salvar: fica só na RAM)")
            self.tx_nota.focus_set()
        else:
            self.tx_nota.pack_forget()
            self.lb_imagem.pack(fill="both", expand=True)
            try:
                ppm, larg, alt = dib_para_ppm(n.buf, lado_max=900)
                try:
                    self.foto_atual = foto_tk(self.root, ppm, larg, alt)
                finally:
                    ppm.apagar()
                self.lb_imagem.configure(image=self.foto_atual)
            except (ImagemInvalida, TravamentoFalhou, tk.TclError) as exc:
                self.lb_imagem.configure(image="", text=f"Não deu para mostrar a imagem ({type(exc).__name__}).",
                                         fg=COR["erro"])
            self.lb_nota_titulo.configure(text=f"Imagem {n.largura}×{n.altura} · copiar devolve a imagem original")

    def _selecionar_nota(self) -> None:
        sel = self.lb_notas.curselection()
        if not sel:
            return
        n = self.notas.listar()[sel[0]]
        if n is self.nota_atual:
            return
        self._salvar_nota_atual()
        self._mostrar_nota(n)
        self._recarregar_lista()

    def nova_nota(self) -> None:
        self._salvar_nota_atual()
        n = self.notas.criar_texto("")
        self.nb.select(self.aba_notas)
        self._mostrar_nota(n)
        self._recarregar_lista()
        self.status("Nota criada (só na RAM).")

    def _colar(self, _ev=None) -> str | None:
        """Ctrl+V: se a área de transferência tem só imagem, vira nota de imagem; texto cola normalmente."""
        if self.area is not None and self.area.tem_imagem() and not self.area.tem_texto():
            self.colar_imagem()
            return "break"
        return None

    def colar_imagem(self) -> None:
        if not self.travamento_ok:
            return
        try:
            dib = self.area.ler_imagem() if self.area else None
        except (ErroAreaTransferencia, TravamentoFalhou) as exc:
            messagebox.showerror(TITULO, f"Não deu para colar a imagem.\n\n{exc}", parent=self.root)
            return
        if dib is None:
            self.status("Não há imagem na área de transferência. Copie uma imagem (ou tire um print) e tente de novo.")
            return
        try:
            info = info_dib(dib)
        except ImagemInvalida as exc:
            dib.apagar()
            messagebox.showerror(TITULO, str(exc), parent=self.root)
            return
        self._salvar_nota_atual()
        n = self.notas.criar_imagem(dib, info["largura"], info["altura"])
        self.nb.select(self.aba_notas)
        self._mostrar_nota(n)
        self._recarregar_lista()
        self.status("Imagem colada no cofre (só na RAM). A cópia na área de transferência continua com o programa de origem.")

    def copiar_nota(self) -> None:
        n = self.nota_atual
        if n is None or self.area is None:
            return
        try:
            if n.tipo == "texto":
                self._salvar_nota_atual()
                if n.buf is None or not n.buf.tamanho:
                    return
                self.area.copiar_texto(n.buf)
            else:
                self.area.copiar_imagem(n.buf)
        except ErroAreaTransferencia as exc:
            messagebox.showerror(TITULO, str(exc), parent=self.root)
            return
        self.status("Copiado sem ir para o histórico nem para a nuvem. A área de transferência será limpa em 30 s.")

    def _copiar_selecao(self, widget: tk.Text, cortar: bool) -> str:
        """Ctrl+C / Ctrl+X dentro do cofre: mesma proteção do botão Copiar."""
        try:
            sel = widget.get("sel.first", "sel.last")
        except tk.TclError:
            return "break"
        if not sel or self.area is None:
            return "break"
        try:
            buf = de_texto(sel)
            try:
                self.area.copiar_texto(buf)
            finally:
                buf.apagar()
        except (ErroAreaTransferencia, TravamentoFalhou) as exc:
            messagebox.showerror(TITULO, str(exc), parent=self.root)
            return "break"
        finally:
            del sel
        if cortar and str(widget["state"]) == "normal":
            widget.delete("sel.first", "sel.last")
        self.status("Copiado sem ir para o histórico nem para a nuvem. A área de transferência será limpa em 30 s.")
        return "break"

    def apagar_nota(self) -> None:
        n = self.nota_atual
        if n is None:
            return
        self._limpar_editor()
        self.nota_atual = None
        self.notas.apagar(n)
        self._recarregar_lista()
        self._mostrar_vazio()
        self.status("Nota apagada: a memória dela foi zerada e devolvida ao sistema.")

    # ------------------------------------------------------------------------------------- apagar tudo
    def _limpar_tudo_na_tela(self) -> None:
        """Chamado antes de zerar a memória em qualquer encerramento (e pelo botão)."""
        self._parar_e_esperar()
        if self.area is not None:
            try:
                self.area.limpar_se_nossa()
            except Exception:  # noqa: BLE001
                pass
        try:
            self._limpar_editor()
            self.tx_entrada.delete("1.0", "end")
            self.lb_notas.delete(0, "end")
            self._dica_conversa()
        except tk.TclError:
            pass
        self.nota_atual = None
        self.notas.apagar_todas()
        if not (self.thread_modelo and self.thread_modelo.is_alive()):
            self.conversa.apagar()

    def apagar_tudo(self, motivo: str) -> None:
        total, zerados = self.enc.apagar(motivo)
        self._mostrar_vazio()
        self._atualizar_botoes()
        self.status(f"Tudo apagado ({motivo}): notas, conversa e área de transferência. "
                    f"{zerados} de {total} áreas de memória restantes conferidas zeradas.")

    def _ao_suspender(self) -> None:                                   # thread do monitor
        if not self._apagar_ao_suspender:
            return
        memoria.zerar_todos(liberar=False)                             # já zera; a principal termina o serviço
        self._motivo_pedido = "o PC vai suspender"
        self._apagado.clear()
        self._pedido_apagar.set()
        self._apagado.wait(1.5)

    def _ao_encerrar_sessao(self) -> None:                             # thread do monitor
        memoria.zerar_todos(liberar=False)
        self._motivo_pedido = "fim da sessão do Windows"
        self._apagado.clear()
        self._pedido_apagar.set()
        self._apagado.wait(1.5)

    def _tem_conteudo(self) -> bool:
        return bool(len(self.notas) or self.conversa.mensagens or self.tx_entrada.get("1.0", "end-1c").strip())

    def fechar(self) -> None:
        if self._tem_conteudo() and not messagebox.askyesno(
                TITULO, "Fechar apaga tudo (notas e conversa) para sempre.\n\nFechar agora?", icon="warning",
                parent=self.root):
            return
        if self.monitor is not None:
            self.monitor.parar()
        self.enc.apagar_e_sair(0, "janela fechada")


def _dica(widget, texto: str) -> None:
    """Dica ao passar o mouse (só textos fixos, nunca conteúdo)."""
    if not texto:
        return
    estado = {"janela": None}

    def mostrar(_e):
        if estado["janela"] is not None:
            return
        tw = tk.Toplevel(widget)
        tw.wm_overrideredirect(True)
        tw.configure(bg=COR["borda"])
        tk.Label(tw, text=texto, bg=COR["campo"], fg=COR["texto"], font=(F, 9), justify="left", wraplength=420,
                 padx=8, pady=5).pack(padx=1, pady=1)
        tw.wm_geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
        estado["janela"] = tw

    def esconder(_e):
        if estado["janela"] is not None:
            estado["janela"].destroy()
            estado["janela"] = None

    widget.bind("<Enter>", mostrar)
    widget.bind("<Leave>", esconder)
