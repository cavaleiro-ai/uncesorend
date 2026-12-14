"""Cofre: notas (texto e imagem) e uma conversa com o modelo que existem SÓ na memória RAM deste processo e se
perdem de forma irrecuperável quando o programa fecha ou o computador reinicia.

Isolado do resto do projeto: não importa nada de app/ nem do worker. Só LÊ config.json e
local_data/chat_engine.json para saber onde está o modelo. Não grava nenhum arquivo.

    memoria.py            buffers travados na RAM (VirtualLock/mlock), zerados com função não otimizável
    protecao.py           sem dumps de falha; zera a memória em sinais, exceções, saída, fim de sessão e suspensão
    area_transferencia.py copiar fora do histórico e da nuvem, limpar depois de 30 s
    tela.py               bloqueio de captura de tela (WDA_EXCLUDEFROMCAPTURE)
    verificacoes.py       avisos na abertura: paginação sem criptografia, hibernação, máquina virtual
    notas.py              notas de texto e de imagem (sem rede, sem arquivos)
    imagem.py             DIB -> PPM dentro de buffers travados
    jsonbuf.py            JSON montado e lido dentro dos buffers travados
    rede.py               HTTP mínimo só para PCs da rede local (usado só pela conversa)
    conversa.py           conversa volátil com o modelo deste PC ou de outro PC da rede
    interface.py          janela (Tk)
    testes/               provas: nada vai para o disco, memória zerada, memória travada

Abrir: start_cofre.bat. (O botão "Conversa só na RAM" do chat faz a conversa só na RAM no próprio navegador, sem a
memória travada daqui: app/so_ram.py.) Documentação: docs/COFRE.md.
"""
import sys

sys.dont_write_bytecode = True        # nunca gravar __pycache__/*.pyc (o start_cofre.bat também passa -B)
