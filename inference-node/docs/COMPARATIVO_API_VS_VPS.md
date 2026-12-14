# API paga (US$ 0,20 / 0,90 por milhão) × rodar o modelo em VPS alugado

Data: 14/09/2026. Modelo Q6_K nos preços de máquina que você cotou (Vast.ai) e API a
**US$ 0,200 por milhão de tokens de entrada e US$ 0,900 por milhão de saída**. Velocidade da 3090
medida na sua placa; 2× 3090 e 4090 estimadas. Perfil de chat: 1.500 tokens de entrada + 300 de saída
por resposta (na API isso custa US$ 0,00057 por resposta, ou US$ 0,317 por milhão de tokens misturados).

## 1. Resposta curta

- **Até ~8.000 respostas por dia (~450 milhões de tokens por mês) a API é mais barata** que alugar a
  1× RTX 3090. Abaixo de 2.000 respostas/dia a diferença é grande: a API custa US$ 30/mês contra
  US$ 142 fixos do VPS.
- **Acima disso o VPS vence**, e a vantagem cresce com o volume: com a máquina cheia (18 mil
  respostas/dia) o VPS custa US$ 142 contra US$ 305 na API, 53% mais barato. Cada 1× 3090 extra
  adiciona a mesma capacidade pelos mesmos US$ 142.
- A **2× 3090 com vLLM** é o melhor custo por token do estudo, mas só compensa a partir de ~14 mil
  respostas/dia; a **4090** só compensa acima de 20 mil/dia.
- **Seu PC em casa** (só energia, ~US$ 0,09/h a plena carga) empata com a API já em ~3.800
  respostas/dia, mas depende de o PC ficar ligado e da sua internet.
- Além do dinheiro, o VPS dá controle (o modelo é seu, sem risco de o provedor mudar/remover a
  versão, sem limites de taxa, privacidade dos chats); a API dá zero manutenção e escala
  instantânea. A estratégia mais segura é **começar na API, migrar para 1× 3090 quando passar de
  ~5 mil respostas/dia e manter a API como transbordo**.

## 2. Estrutura de custo

| | API | VPS alugado |
|---|---|---|
| Como cobra | por token consumido | por hora ligada, ocupada ou não |
| Custo com uso zero | US$ 0 | US$ 142/mês (1× 3090 + 130 GB de disco) |
| Custo por resposta (1.500 + 300) | US$ 0,00057 sempre | de US$ 0,00027 (máquina cheia) a infinito (ociosa) |
| Custo por 1M tokens (mistura) | US$ 0,317 | US$ 0,147 com a 1× 3090 cheia |
| Capacidade | "ilimitada" (limites de taxa do provedor) | 734 respostas/hora por 1× 3090; para crescer, mais máquinas |
| Latência | rede + fila do provedor | local, previsível; fila própria nos picos |

## 3. Ponto de equilíbrio por máquina

Ocupação e volume a partir dos quais a máquina fica mais barata que a API:

| Máquina | Custo fixo/mês | Capacidade/mês | Custo por resposta (cheia) | Equilíbrio: ocupação | respostas/dia | tokens/mês |
|---|---:|---:|---:|---:|---:|---:|
| **1× RTX 3090 Q6_K** (medido) | US$ 142 | 536 mil respostas (964 M tokens) | US$ 0,00027 | **47%** | **8.300** | **449 M** |
| 2× RTX 3090 Q6_K llama.cpp (estimado) | US$ 244 | 781 mil (1,4 B) | US$ 0,00031 | 55% | 14.300 | 772 M |
| 2× RTX 3090 vLLM FP8 (estimado) | US$ 244 | 1,64 M (2,9 B) | US$ 0,00015 | 26% | 14.300 | 772 M |
| 1× RTX 4090 Q6_K (estimado) | US$ 342 | 781 mil (1,4 B) | US$ 0,00044 | 77% | 20.000 | 1,08 B |
| PC em casa, 1× 3090 Q6_K (energia) | ~US$ 66 | 536 mil (964 M) | US$ 0,00012 | 22% | 3.800 | 207 M |

Custo fixo inclui ~US$ 13/mês de disco na Vast. Energia do PC: ~0,5 kW a plena carga × US$ 0,18/kWh.

## 4. Custo mensal por volume

| Volume por mês | Respostas por dia | Só API | 1× RTX 3090 | 2× RTX 3090 vLLM |
|---:|---:|---:|---:|---:|
| 10 M tokens | 185 | **US$ 3** | US$ 142 | US$ 244 |
| 50 M | 926 | **US$ 16** | 142 | 244 |
| 100 M | 1.852 | **US$ 32** | 142 | 244 |
| 200 M | 3.704 | **US$ 63** | 142 | 244 |
| 300 M | 5.556 | **US$ 95** | 142 | 244 |
| 450 M | 8.333 | US$ 142 | US$ 142 (empate) | 244 |
| 600 M | 11.111 | 190 | **US$ 142** | 244 |
| 800 M | 14.815 | 253 | **US$ 142** | 244 |
| 964 M (1× 3090 cheia) | 17.852 | 305 | **US$ 142** | 244 |
| 1,5 B | 27.778 | 475 | 284 (2 máquinas) | **US$ 244** |
| 2,9 B (2× 3090 vLLM cheia) | 53.704 | 918 | 568 (4 máquinas) | **US$ 244** |

Híbrido (1× 3090 ligada só 12 h/dia nos horários de pico, US$ 78/mês, e API no resto): fica entre
os dois e só vale a pena numa faixa estreita, entre ~6 mil e 8 mil respostas/dia. Mais simples:
API até cruzar o equilíbrio, depois VPS 24 h com API de transbordo.

## 5. O que o dinheiro não mostra

| Fator | API | VPS próprio |
|---|---|---|
| Controle do modelo | o provedor pode mudar versão, system prompt, filtros ou tirar do ar (a variante gratuita na OpenRouter existe hoje, pode sumir) | o arquivo GGUF é seu; comportamento fixo |
| Privacidade | conversas dos seus usuários passam por terceiros | ficam no seu servidor |
| Limites | rate limits e filas do provedor nos picos | só a sua capacidade, que você conhece e controla |
| Disponibilidade | SLA do provedor; várias rotas | você cuida: monitorar, reiniciar, atualizar (o pacote já reinicia sozinho) |
| Escala súbita | imediata | alugar outra máquina (minutos a horas) |
| Trabalho | zero | instalação (1 h) + acompanhamento |
| Custo de ficar parado | zero | paga a hora igual |

## 6. Recomendação

1. **Hoje, com volume pequeno ou incerto: API.** Custa proporcional ao uso e você valida o produto sem
   US$ 142 fixos. Programe o servidor 1 já com a arquitetura de nós (o guia `GUIA_SERVIDOR1.md`), mas
   apontando para a API compatível com OpenAI; a troca para o VPS depois é só cadastrar o nó.
2. **Quando a média passar de ~5 mil respostas/dia (ou a fatura da API de ~US$ 90/mês) por algumas
   semanas seguidas: alugue a 1× RTX 3090.** A partir de 8.300/dia ela é mais barata em dinheiro; a
   partir de 5 mil já compensa somando controle e a margem para crescer.
3. **Mantenha a API como transbordo**: quando os nós respondem `503 busy`, o servidor 1 manda o pedido
   para a API em vez de deixar o usuário esperando. Assim o VPS trabalha sempre perto de 100% (onde
   ele é 53% mais barato) e os picos não viram fila.
4. **Acima de ~14 mil respostas/dia**, troque a segunda máquina por uma **2× 3090 com vLLM** em vez
   de outra 1× 3090: metade do custo por token.
5. Se quiser usar o **PC de casa** como primeiro nó, ele é o mais barato de todos (só energia), mas
   trate como ambiente de teste ou de baixo volume: um PC caseiro sem energia redundante e sem
   internet dedicada derruba o serviço com mais frequência do que um VPS.

Não incluído: servidor 1, taxas de pagamento, impostos, custo do seu tempo com operação, e
possíveis descontos por volume na API.
