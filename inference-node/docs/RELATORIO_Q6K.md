# Custos e lucros com o modelo Q6_K (`cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf`)

Data: 14/09/2026. Todas as contas abaixo usam somente a quantização **Q6_K** servida pelo
`llama-server` (llama.cpp), com Flash Attention e KV cache q8_0, que é a configuração padrão do
nó. Preços de máquina são os informados por você (Vast.ai, US$/hora). Refazer com outros valores:
`python scripts/cost_model.py --engine Q6_K [--in 1500 --out 300 --price-in 0.20 --price-out 0.90]`.

## 1. Velocidade medida e estimada

| Máquina | Base | Conversas simultâneas (slots) | Geração de 1 conversa | Geração agregada | Leitura de prompt agregada |
|---|---|---:|---:|---:|---:|
| **1× RTX 3090** · 64 GB · Xeon E5-2693 v3 · US$ 0,177/h | **medido nesta 3090** | 4 × 4k (16k total)* | 36,4 tok/s | **99,4 tok/s** | **795 tok/s** |
| **2× RTX 3090** · 129 GB · Xeon E5-2696 v3 · US$ 0,317/h | estimado | 8 × 16k (131k total) | 36 tok/s | 150 tok/s | 1.100 tok/s |
| **1× RTX 4090** · 64 GB · US$ 0,451/h | estimado | 4 × 8k (32k total) | 46 tok/s | 150 tok/s | 1.100 tok/s |

\* Medição feita com 4 slots de 4k; o preset de 1 GPU do projeto usa 4 × 8k (32k total, cabe nos
24 GB): a velocidade é a mesma, só muda o tamanho máximo de cada conversa.

Como foi medido (GPU livre, 41/41 camadas na placa, `scripts/bench_engine.py`):

| Conversas simultâneas | Geração por conversa | Geração agregada | Latência de 256 tokens |
|---:|---:|---:|---:|
| 1 | 36,7 tok/s | 36,4 tok/s | 7,0 s |
| 2 | 36,4 | 71,5 | 7,2 s |
| 4 | 25,5 | 99,4 | 10,3 s |
| Prompt de 1.505 tokens, 1 conversa | | leitura 552 tok/s | 2,7 s até o 1º token |
| 4 prompts de ~1.100 tokens | | leitura 795 tok/s | 5,4 s |

Estimativas: na 2× 3090 em split de camadas, cada token passa pelas duas placas em sequência, então
uma conversa isolada fica nos mesmos ~36 tok/s; o ganho é caber 8 conversas de 16k em vez de 4, e
pela curva medida (2,7× de 1 para 4 conversas; +35% de 4 para 8 na Q4_K_M) isso rende ~150 tok/s
agregados. A 4090 tem 8% mais banda de memória (≈1,25× em uma conversa) e ~2× de cálculo (prompt e
lotes): usei 1,5× da 3090 na geração agregada e 1,4× na leitura; a VRAM é a mesma, 24 GB, então cabe
o mesmo número de conversas.

## 2. Tokens por hora (máquina 100% ocupada)

Perfil de chat com histórico: **1.500 tokens de entrada + 300 de saída por resposta**.

| Máquina | Respostas/h | Entrada/h | Saída/h | Total/h | Teto só saída | Teto só entrada |
|---|---:|---:|---:|---:|---:|---:|
| 1× RTX 3090 | **734** | **1,10 M** | **220 mil** | **1,32 M** | 358 mil | 2,86 M |
| 2× RTX 3090 | 1.070 | 1,61 M | 321 mil | 1,93 M | 540 mil | 3,96 M |
| 1× RTX 4090 | 1.070 | 1,61 M | 321 mil | 1,93 M | 540 mil | 3,96 M |

Perfil de chat curto: **500 entrada + 200 saída**.

| Máquina | Respostas/h | Entrada/h | Saída/h | Total/h |
|---|---:|---:|---:|---:|
| 1× RTX 3090 | 1.363 | 682 mil | 273 mil | 955 mil |
| 2× RTX 3090 | 2.014 | 1,01 M | 403 mil | 1,41 M |
| 1× RTX 4090 | 2.014 | 1,01 M | 403 mil | 1,41 M |

Conta usada: tempo de GPU por resposta = entrada ÷ leitura agregada + saída ÷ geração agregada.
Exemplo na 1× 3090: 1500/795 + 300/99,4 = 4,9 s → 734 respostas por hora. Os "tetos" são o que a
placa faria se só lesse ou só gerasse; servem para dimensionar cargas atípicas (resumos longos =
muita entrada; geração de textos = muita saída).

## 3. Custo por token (perfil 1.500 + 300, 100% ocupada)

| Máquina | US$/h | US$/mês (730 h) | Custo por resposta | US$ por 1M tokens (entrada+saída) | US$ por 1M tokens só de saída |
|---|---:|---:|---:|---:|---:|
| 1× RTX 3090 | 0,177 | 129 | 0,024 ¢ | **0,134** | **0,49** |
| 2× RTX 3090 | 0,317 | 231 | 0,030 ¢ | 0,165 | 0,59 |
| 1× RTX 4090 | 0,451 | 329 | 0,042 ¢ | 0,234 | 0,84 |

Com a Q6_K a **1× 3090 é a máquina de menor custo por token** das três: a 2× 3090 em llama.cpp não
dobra a velocidade (só a capacidade de conversas simultâneas) e custa 79% a mais; a 4090 custa
2,5× e rende 1,5×.

## 4. Receita e lucro por mês

Preço de referência = o deste modelo na OpenRouter (US$ 0,20 por milhão de tokens de entrada,
US$ 0,90 por milhão de saída). Ocupação = fração das horas do mês com a máquina saturada. Valores em US$.

### Preço de referência (0,20 / 0,90), perfil 1.500 + 300

| Máquina | Receita/h a 100% | Margem a 100% | Ocupação de equilíbrio | Lucro/mês a 25% | a 50% | a 75% | a 100% |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1× RTX 3090** | 0,418 | **58%** | **42%** | −53 | **+23** | **+100** | **+176** |
| 2× RTX 3090 | 0,610 | 48% | 52% | −120 | −9 | +103 | +214 |
| 1× RTX 4090 | 0,610 | 26% | 74% | −218 | −107 | +5 | +116 |

### Preço de referência, perfil curto 500 + 200

| Máquina | Receita/h a 100% | Margem a 100% | Equilíbrio | Lucro/mês a 25% | a 50% | a 75% | a 100% |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1× RTX 3090 | 0,382 | 54% | 46% | −60 | +10 | +80 | +149 |
| 2× RTX 3090 | 0,564 | 44% | 56% | −129 | −26 | +77 | +180 |
| 1× RTX 4090 | 0,564 | 20% | 80% | −226 | −123 | −21 | +82 |

### Preço conservador (0,10 / 0,30), perfil 1.500 + 300

| Máquina | Receita/h a 100% | Margem a 100% | Equilíbrio | Lucro/mês a 25% | a 50% | a 75% | a 100% |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1× RTX 3090 | 0,176 | 0% | 100% | −97 | −65 | −33 | −1 |
| 2× RTX 3090 | 0,257 | −23% | acima de 100% | −185 | −138 | −91 | −44 |
| 1× RTX 4090 | 0,257 | −76% | acima de 100% | −282 | −235 | −189 | −142 |

Com a Q6_K e preço de atacado, **nenhuma das três máquinas dá lucro**: o preço mínimo de venda para
a 1× 3090 empatar com 50% de ocupação é cerca de US$ 0,20 de entrada e **US$ 0,65 por milhão de
saída** (ou o equivalente por assinatura).

### Por assinatura

Com 4 conversas simultâneas e 734 respostas por hora no pico, a 1× 3090 com Q6_K serve com conforto
**100 a 150 assinantes ativos** (20 a 40 mensagens por dia cada, 3 a 5% online ao mesmo tempo, alguma
fila nos horários de pico). A US$ 5/mês por assinante: US$ 500 a 750 de receita contra US$ 129 de
máquina. A 2× 3090 atende cerca do dobro de assinantes (8 slots), a 4090 os mesmos 100 a 150 com
respostas ~25% mais rápidas.

## 5. Conclusão para a Q6_K

1. **1× RTX 3090 a US$ 0,177/h** é a escolha: menor custo por token (US$ 0,49 por milhão de saída),
   lucro a partir de 42% de ocupação no preço de referência, US$ 129/mês de risco.
2. **2× RTX 3090** só compensa com a Q6_K quando o gargalo for **conversas simultâneas** (mais de 4 a
   6 usuários gerando ao mesmo tempo com frequência); em custo por token ela perde para a 1× 3090.
   Se quiser a 2× 3090 pelo throughput, o caminho é o perfil `vllm` (FP8), não a Q6_K.
3. **1× RTX 4090 a US$ 0,451/h** não compensa para a Q6_K: mesma VRAM, 1,5× de velocidade por 2,5×
   do preço; equilíbrio só a 74% de ocupação.
4. Preço de venda abaixo de ~US$ 0,65 por milhão de tokens de saída (ou assinatura equivalente)
   inviabiliza qualquer uma das máquinas com a Q6_K.

Não incluído: armazenamento na Vast (~US$ 13/mês por 130 GB), servidor 1, taxas de pagamento e
impostos, horas de máquina parada. O modelo assume que não há reaproveitamento de contexto entre
mensagens (conservador; na prática o llama.cpp reaproveita parte do histórico da mesma conversa).
