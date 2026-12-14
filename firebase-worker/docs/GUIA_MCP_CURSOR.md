# Agente no Cursor via MCP

O worker expõe um servidor **MCP** (Model Context Protocol) na mesma porta e com a mesma chave da API direta:

```
POST http://<ip-do-worker>:8790/mcp      Authorization: Bearer <API_KEY>
```

O Cursor, o Claude Desktop ou qualquer cliente MCP passa a ter ferramentas que usam o agente e o modelo do worker.
O cliente MCP roda no PC onde o Cursor está e conecta direto ao worker pela rede local: não precisa de túnel nem de
expor nada à internet.

## Ferramentas

| Ferramenta | O que faz |
|---|---|
| `agente_executar` | Manda uma tarefa ao agente. Ele executa sozinho com PowerShell, Python, arquivos, busca, HTTP e web **no PC do worker**, confere e devolve a resposta e a lista de ações. Argumentos: `tarefa`, `codigo_chat`, `max_passos`, `subpasta`, `ferramentas`, `verificar`. |
| `dolphin_perguntar` | Pergunta direta ao modelo, sem ferramentas, com a memória do chat. |
| `agente_memoria` | Anotações, resumo e últimas trocas de um chat, com as ações do agente. |
| `agente_esquecer` | Apaga a memória de um chat. |
| `agente_status` | Modelo, fila, ferramentas e pasta de trabalho. |

Sem `codigo_chat`, tudo vai para o chat 9000. Repetir o mesmo número faz o agente lembrar das tarefas anteriores.

Os arquivos que o agente cria ficam na pasta de trabalho **do PC do worker** (`AGENT_WORKSPACE`), não no projeto aberto
no Cursor. Para trazer um conteúdo, peça ao agente que o mostre na resposta.

## Configurar o Cursor

Crie ou edite `%USERPROFILE%\.cursor\mcp.json` (vale para todos os projetos) ou `.cursor\mcp.json` dentro de um projeto:

```json
{
  "mcpServers": {
    "agente-dolphin": {
      "url": "http://IP-DO-SERVIDOR:8790/mcp",
      "headers": { "Authorization": "Bearer COLE_A_API_KEY_AQUI" }
    }
  }
}
```

Depois, no Cursor: **Settings → MCP** (ou Tools & Integrations), confira que `agente-dolphin` aparece verde com 5
ferramentas. No chat do modo Agent, peça por exemplo: *"use o agente-dolphin para baixar a página X e resumir"*. O Cursor
pede confirmação antes de cada chamada; dá para liberar automaticamente nas configurações.

## Detalhes do protocolo

- Transporte Streamable HTTP, versões 2025-06-18, 2025-03-26 e 2024-11-05, sem sessão (cada POST é independente).
- `tools/call` com `Accept: text/event-stream` responde em SSE: uma notificação `notifications/progress` a cada passo
  do agente (se o cliente mandar `progressToken`), um comentário `: ping` a cada 15 s de silêncio e a resposta no fim.
- Erros das ferramentas voltam como resultado com `isError: true`, para o modelo do cliente ler e se ajustar.
- `GET /mcp` responde 405. A proteção é a mesma da API: `API_KEY` e `API_ALLOWED_IPS`.
- Testado com o SDK oficial `mcp` (Python 2.3) contra o worker real: handshake, lista, pergunta e tarefa com progresso.
