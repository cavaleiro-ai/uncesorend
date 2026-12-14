# Relatório de custos, capacidade e lucro por configuração de máquina

Data: 14/09/2026. Modelo: Dolphin Mistral 24B Venice Edition (GGUF Q6_K/Q4_K_M via llama.cpp,
ou FP8 via vLLM). Preços de máquina informados por você (Vast.ai, US$/hora). Números de velocidade
da RTX 3090 foram **medidos** nesta sua placa com o benchmark do projeto; os da 2× 3090 e da 4090
são **estimativas** derivadas dessas medições e de benchmarks públicos, marcadas como tal.
Para refazer as contas com outros preços ou perfis: `python scripts/cost_model.py --help`.

## 1. Resposta curta

| Configuração | US$/h | US$/mês | Tokens em 1 h (perfil chat: 1.500 entrada + 300 saída) | Custo por 1M tokens | Equilíbrio (preço OpenRouter) |
|---|---:|---:|---|---:|---:|
| **1× RTX 3090**, 64 GB, Xeon E5-2693 v3 | 0,177 | 129 | **1,10 M entrada + 220 mil saída** (734 respostas) com Q6_K; 1,51 M + 301 mil com Q4_K_M | US$ 0,13 (Q6_K) / 0,10 (Q4_K_M) | 42% / 31% de ocupação |
| **2× RTX 3090**, 129 GB, Xeon E5-2696 v3 | 0,317 | 231 | 1,61 M + 321 mil (Q6_K, llama.cpp) · **3,36 M + 672 mil com vLLM FP8** | US$ 0,17 / **0,08** | 52% / **25%** |
| **1× RTX 4090**, 64 GB | 0,451 | 329 | 1,61 M + 321 mil (Q6_K) · 2,43 M + 485 mil (Q4_K_M) | US$ 0,23 / 0,16 | 74% / 49% |

Leitura: com o preço de referência do próprio modelo na OpenRouter (US$ 0,20 por milhão de tokens de
entrada e US$ 0,90 por milhão de saída), a **1× 3090 é a opção mais barata para começar** e dá lucro a
partir de ~40% de ocupação; a **2× 3090 rodando vLLM é a que tem o menor custo por token** e a maior
margem; a **4090, ao preço de US$ 0,451/h, é a pior relação custo/benefício** dos três (custa 2,5× a
3090 e rende ~1,5×). Se você cobrar preços "de atacado" (US$ 0,10/0,30), só a 2× 3090 com vLLM em
ocupação alta fecha no positivo: **o preço de venda pesa mais que o hardware**.

## 2. Como os números foram obtidos

Benchmark real nesta RTX 3090 (GPU livre, 41/41 camadas na placa, Flash Attention, KV cache q8_0),
`scripts/bench_engine.py` em 14/09/2026:

| Quantização | Conversas simultâneas | Geração por conversa | Geração agregada | Leitura de prompt agregada |
|---|---:|---:|---:|---:|
| Q6_K (4 slots) | 1 | 36,7 tok/s | 36,4 tok/s | 552 tok/s (prompt de 1.505 tokens) |
| Q6_K | 2 | 36,4 | 71,5 | |
| Q6_K | 4 | 25,5 | **99,4** | **795 tok/s** (4 prompts de ~1.100) |
| Q4_K_M (8 slots) | 1 | 49,5 | 49,1 | |
| Q4_K_M | 4 | 31,7 | 122,5 | |
| Q4_K_M | 8 | 21,4 | **164,9** | (estimado 850) |

O que isso significa: a GPU gera mais tokens por segundo no total quanto mais conversas atende ao
mesmo tempo (o custo de ler os pesos é dividido entre elas), enquanto cada usuário individual fica um
pouco mais lento. Ler o prompt (entrada) é ~8× mais rápido que gerar (saída), por isso o custo real
de um pedido é dominado pelos tokens de saída.

Cálculo da capacidade com "perfil misto": tempo de GPU por requisição = entrada ÷ leitura agregada +
saída ÷ geração agregada, com a máquina saturada. Para 1.500 + 300 tokens na 1× 3090 Q6_K:
1500/795 + 300/99,4 = 4,9 s → 734 requisições/hora → 1,10 M tokens de entrada e 220 mil de saída.

Estimativas para as outras máquinas:

- **2× 3090 com llama.cpp** (split de camadas): a velocidade por conversa é a de uma 3090 (os tokens
  passam pelas duas placas em sequência); o ganho é poder atender 8 conversas de 16k em vez de 4, o
  que pela curva medida acima (1→4 conversas = 2,7×; 4→8 na Q4_K_M = 1,35×) dá ~150 tok/s agregados.
- **2× 3090 com vLLM FP8** (tensor parallel): as duas placas trabalham no mesmo token, somando banda
  de memória; com 16 sequências em lote a literatura e a experiência com vLLM apontam 2,5 a 4× o
  agregado de uma 3090 em llama.cpp. Usei 350 tok/s de geração e 2.000 de prompt (conservador).
- **4090**: 8% mais banda de memória que a 3090 (geração de uma conversa ~1,25×) e ~2× de poder de
  cálculo (prompt e lotes grandes ~1,5 a 2×). Usei 1,5× da 3090 para geração agregada e 1,4× para
  prompt. Mesma VRAM de 24 GB: a mesma capacidade de conversas simultâneas.

Fontes de preço: o modelo na OpenRouter custa US$ 0,20/M entrada e US$ 0,90/M saída
(https://www.getmaxim.ai/bifrost/llm-cost-calculator/provider/openrouter/model/dolphin-mistral-24b-venice-edition,
atualizado em 14/09/2026; página do modelo: https://openrouter.ai/cognitivecomputations/dolphin-mistral-24b-venice-edition).
Existe também uma variante gratuita servida pela Venice (contexto 33k), o que pressiona o preço para
baixo. O Mistral Small 3.1/3.2 24B, base deste modelo, é vendido entre US$ 0,10–0,35 (entrada) e
0,30–0,56 (saída) na OpenRouter (https://openrouter.ai/mistralai/mistral-small-3.1-24b-instruct). Por
isso o relatório usa dois cenários de preço: **referência** (0,20 / 0,90) e **conservador** (0,10 / 0,30).

## 3. Capacidade por hora (máquina 100% ocupada)

| Configuração | Motor | Base | Só saída (tok/h) | Só entrada (tok/h) | Perfil misto: req/h | entrada/h | saída/h |
|---|---|---|---:|---:|---:|---:|---:|
| 1× RTX 3090 · 64 GB · Xeon E5-2693 v3 | llama.cpp Q6_K (4 slots) | medido | 358 mil | 2,86 M | 734 | 1,10 M | 220 mil |
| 1× RTX 3090 · 64 GB · Xeon E5-2693 v3 | llama.cpp Q4_K_M (8 slots) | medido* | 594 mil | 3,06 M | 1.004 | 1,51 M | 301 mil |
| 2× RTX 3090 · 129 GB · Xeon E5-2696 v3 | llama.cpp Q6_K (8 slots, split) | estimado | 540 mil | 3,96 M | 1.070 | 1,61 M | 321 mil |
| 2× RTX 3090 · 129 GB · Xeon E5-2696 v3 | vLLM FP8 (16 seqs, TP=2) | estimado | 1,26 M | 7,20 M | 2.240 | 3,36 M | 672 mil |
| 1× RTX 4090 · 64 GB | llama.cpp Q6_K (4 slots) | estimado | 540 mil | 3,96 M | 1.070 | 1,61 M | 321 mil |
| 1× RTX 4090 · 64 GB | llama.cpp Q4_K_M (8 slots) | estimado | 1,01 M | 4,68 M | 1.618 | 2,43 M | 485 mil |

\* geração medida; leitura de prompt da Q4_K_M estimada em 850 tok/s (não medida com prompt longo).

"Só saída" e "só entrada" são os tetos teóricos se a GPU fizesse apenas uma das tarefas; o perfil
misto é o que acontece num chat real. Com mensagens curtas (500 entrada + 200 saída) a 1× 3090 Q6_K
atende 1.363 respostas/hora (682 mil + 273 mil tokens).

## 4. Custo por token (perfil misto, 100% ocupada)

| Configuração | Motor | US$/h | US$/mês | Custo por resposta | US$ por 1M tokens (entrada+saída) | US$ por 1M só saída |
|---|---|---:|---:|---:|---:|---:|
| 1× RTX 3090 | llama.cpp Q6_K (4 slots) | 0,177 | 129 | 0,024 ¢ | 0,134 | 0,49 |
| 1× RTX 3090 | llama.cpp Q4_K_M (8 slots) | 0,177 | 129 | 0,018 ¢ | 0,098 | 0,30 |
| 2× RTX 3090 | llama.cpp Q6_K (8 slots) | 0,317 | 231 | 0,030 ¢ | 0,165 | 0,59 |
| 2× RTX 3090 | vLLM FP8 (16 seqs) | 0,317 | 231 | 0,014 ¢ | 0,079 | 0,25 |
| 1× RTX 4090 | llama.cpp Q6_K (4 slots) | 0,451 | 329 | 0,042 ¢ | 0,234 | 0,84 |
| 1× RTX 4090 | llama.cpp Q4_K_M (8 slots) | 0,451 | 329 | 0,028 ¢ | 0,155 | 0,45 |

Uma resposta de 300 tokens custa entre 0,014 e 0,042 centavo de dólar. Comparando com a OpenRouter
(US$ 0,90 por milhão de saída), o seu custo de geração fica entre 28% e 93% do preço de mercado,
dependendo da máquina.

## 5. Receita e lucro por mês

Receita = tokens vendidos × preço. Ocupação = fração das horas do mês em que a máquina está
saturada; na prática ninguém tem 100% (madrugadas, picos). O ponto de equilíbrio é a ocupação
mínima para a receita igualar o aluguel.

### Cenário A: preço de referência (US$ 0,20/M entrada, 0,90/M saída)

| Configuração | Motor | Receita/h a 100% | Margem a 100% | Equilíbrio | Lucro/mês a 25% | a 50% | a 100% |
|---|---|---:|---:|---:|---:|---:|---:|
| 1× RTX 3090 | Q6_K | 0,418 | 58% | 42% | −53 | 23 | 176 |
| 1× RTX 3090 | Q4_K_M | 0,573 | 69% | 31% | −25 | 80 | 289 |
| 2× RTX 3090 | llama.cpp Q6_K | 0,610 | 48% | 52% | −120 | −9 | 214 |
| 2× RTX 3090 | vLLM FP8 | 1,277 | 75% | 25% | 2 | 235 | 701 |
| 1× RTX 4090 | Q6_K | 0,610 | 26% | 74% | −218 | −107 | 116 |
| 1× RTX 4090 | Q4_K_M | 0,922 | 51% | 49% | −161 | 7 | 344 |

### Cenário B: preço conservador (US$ 0,10/M entrada, 0,30/M saída)

| Configuração | Motor | Receita/h a 100% | Margem a 100% | Equilíbrio | Lucro/mês a 25% | a 50% | a 100% |
|---|---|---:|---:|---:|---:|---:|---:|
| 1× RTX 3090 | Q6_K | 0,176 | 0% | 100% | −97 | −65 | −1 |
| 1× RTX 3090 | Q4_K_M | 0,241 | 27% | 73% | −85 | −41 | 47 |
| 2× RTX 3090 | llama.cpp Q6_K | 0,257 | −23% | >100% | −185 | −138 | −44 |
| 2× RTX 3090 | vLLM FP8 | 0,538 | 41% | 59% | −133 | −35 | 161 |
| 1× RTX 4090 | Q6_K | 0,257 | −76% | >100% | −282 | −235 | −142 |
| 1× RTX 4090 | Q4_K_M | 0,388 | −16% | >100% | −258 | −188 | −46 |

Valores em US$. Lucro negativo = prejuízo (a máquina fica ligada sem demanda suficiente).

### Modelo por assinatura (alternativa ao preço por token)

Se cobrar mensalidade em vez de tokens, o que importa é quantos usuários ativos cabem. Um usuário
de chat típico envia 20 a 40 mensagens por dia e só 3 a 5% dos usuários estão online no mesmo
minuto. Com a 1× 3090 Q6_K (4 conversas simultâneas, 734 respostas/hora no pico), dá para servir
com conforto **100 a 150 assinantes ativos** (pico de 5 a 8 conversas simultâneas, alguma espera na
fila nos horários cheios). A US$ 5/mês por assinante são US$ 500–750 de receita contra US$ 129 de
custo. A 2× 3090 com vLLM atende 3 a 4× isso. O gargalo por assinatura é a concorrência de pico, não
o total de tokens.

## 6. Recomendação

1. **Começar com a 1× RTX 3090 a US$ 0,177/h**, Q6_K (qualidade) ou Q4_K_M (se a demanda simultânea
   passar de 4 conversas). É a menor aposta (US$ 129/mês) e cobre bem os primeiros 100–150 usuários.
2. **Ao crescer, ir para a 2× RTX 3090 com o perfil `vllm`** (FP8): melhor custo por token do estudo
   (US$ 0,08 por milhão) e margem de 75% no preço de referência. Vale mais que duas máquinas de 1× 3090
   (mesmo preço total, mas o vLLM em tensor parallel rende mais que dois llama.cpp separados).
3. **Não alugar a 4090 a US$ 0,451/h** para este modelo: a limitação é a VRAM de 24 GB (mesma da 3090),
   e o ganho de velocidade não paga a diferença de preço. Só faria sentido a ≤ US$ 0,28/h.
4. **Precificar acima de US$ 0,30/M de saída**, ou vender por assinatura. Abaixo disso, nenhuma
   máquina dá lucro sem ocupação quase total.
5. Manter a ocupação alta é o que decide o resultado: use o servidor 1 para desligar nós ociosos em
   horários vazios (na Vast paga-se por hora) e ligar quando a fila cresce.

## 7. O que não está nas contas

- **Custos extras da Vast.ai**: armazenamento (~US$ 0,10 por GB/mês → ~US$ 13/mês para 130 GB) e
  tráfego de rede (tokens são leves; irrelevante). Some ~US$ 10–15/mês por máquina.
- **Servidor 1** (seu backend, banco, frontend): não incluído.
- **Taxas de pagamento, impostos e inadimplência** sobre a receita.
- **CPU antigo** (Xeon E5 v3, 2014): irrelevante enquanto o modelo inteiro está na GPU; se faltar
  VRAM e camadas caírem para a CPU, a queda de velocidade nesses Xeons é maior que a medida no seu
  Ryzen.
- **Tempo de máquina parada** (carga do modelo, atualizações, instâncias interrompíveis).
- **Cache de prompt**: o llama.cpp reaproveita o contexto de uma conversa que volta ao mesmo slot;
  o modelo acima assume que não há reaproveitamento (conservador). Com muitos usuários fixos por nó,
  a capacidade de entrada real é maior.
