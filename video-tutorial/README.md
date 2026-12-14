# Vídeo tutorial (Remotion)

Vídeo animado e narrado que ensina a instalar e usar o projeto do zero (~10 min, 1920×1080), mais uma amostra de 30 s.

| Arquivo | Para quê |
|---|---|
| `scripts/roteiro.mjs` | o texto da narração, cena por cena. `{legenda|fala}` = mostra uma coisa e a voz diz outra (pronúncia) |
| `scripts/narrar.mjs` | gera a narração na ElevenLabs com o tempo de cada palavra → `public/audio/*.mp3` e `src/narracao.json` |
| `src/full/*.tsx` | as 25 cenas. `at("palavra")` = quadro em que a palavra é dita (sincroniza animação e voz) |
| `src/lib/narr.tsx` | legenda palavra a palavra, áudio e duração de cada cena |
| `public/img/` | prints do painel e da extensão (com chave, domínio e ID trocados por exemplos) |

## Comandos

```bash
npm i
npm run dev                                            # abre o Remotion Studio para ver e ajustar
EL_KEY=<sua chave ElevenLabs> node scripts/narrar.mjs   # (re)gera só as cenas cujo texto mudou
node scripts/check.mjs s05 s08                         # fotos de conferência das cenas em out/check-full
npx remotion render TutorialCompleto out/tutorial-completo.mp4
npx remotion render TutorialAmostra out/tutorial-amostra-30s.mp4
```

A chave da ElevenLabs só é lida da variável `EL_KEY`; nunca é gravada em arquivo. Voz padrão: Adonis
(`EL_VOICE` troca). Mudou o texto de uma cena? Rode `narrar.mjs` de novo: as outras cenas vêm do cache, sem gastar créditos.
Cena renomeada ou removida do roteiro: o `narrar.mjs` apaga o áudio antigo dela.
Se uma cena usa `at("palavra")` e a palavra saiu do roteiro, o `check.mjs` avisa qual.
