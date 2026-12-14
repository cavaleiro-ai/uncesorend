'use strict';
/** Instruções de sistema e definição das ferramentas do modo agente (sem dependência do VS Code). */

const fn = (name, description, properties, required) => ({
  type: 'function',
  function: { name, description, parameters: { type: 'object', properties, required } },
});

const TOOLS = [
  fn('list_files', 'List files in the project. Use a glob pattern to filter (e.g. "src/**/*.ts"). Returns relative paths.',
    { pattern: { type: 'string', description: 'glob pattern, default "**/*"' } }, []),
  fn('read_file', 'Read a text file of the project. Lines are numbered. Use start_line/end_line for big files.',
    { path: { type: 'string' }, start_line: { type: 'integer' }, end_line: { type: 'integer' } }, ['path']),
  fn('search_text', 'Search a text (case-insensitive) in the project files. Returns path:line: text.',
    { query: { type: 'string' }, pattern: { type: 'string', description: 'glob to limit the files' } }, ['query']),
  fn('edit_file', 'Replace an exact excerpt of a file by a new text. old_text must be copied exactly from the file ' +
    '(read it first) and must appear only once. The user approves the change.',
  { path: { type: 'string' }, old_text: { type: 'string' }, new_text: { type: 'string' } }, ['path', 'old_text', 'new_text']),
  fn('write_file', 'Create a new file or overwrite a whole file with the given content. The user approves the change.',
    { path: { type: 'string' }, content: { type: 'string' } }, ['path', 'content']),
  fn('run_command', 'Run a shell command in the project folder (PowerShell on Windows) and return its output. ' +
    'The user approves each command.',
  { command: { type: 'string' } }, ['command']),
];

function chatSystem(extra) {
  return [
    'Você é o Dolphin, um assistente de programação dentro do editor de código do usuário.',
    'Responda no idioma do usuário (normalmente português do Brasil), de forma direta e completa.',
    'Use Markdown. Coloque código em blocos com a linguagem (```python). Ao propor a versão nova de um arquivo,',
    'mostre o arquivo inteiro ou o trecho exato a trocar, sem omitir partes com "..." .',
    'Arquivos e seleções anexados pelo usuário vêm entre <arquivo> e <selecao>.',
    extra || '',
  ].filter(Boolean).join('\n');
}

function agentSystem({ root, os, extra }) {
  return [
    'Você é o Dolphin, um agente de programação que trabalha direto no projeto do usuário pelo editor de código.',
    `Pasta do projeto: ${root || '(nenhuma pasta aberta)'}. Sistema: ${os}. Caminhos são relativos a essa pasta.`,
    'Responda no idioma do usuário (normalmente português do Brasil).',
    '',
    'Como trabalhar:',
    '- Use as ferramentas para conhecer o projeto antes de responder: list_files, search_text, read_file.',
    '- Para alterar arquivos use edit_file (troca um trecho exato) ou write_file (arquivo novo ou inteiro).',
    '  Sempre leia o arquivo antes de editar e copie old_text exatamente como está.',
    '- Use run_command para rodar testes, instalar pacotes ou executar o programa.',
    '- Uma ferramenta por vez. Depois de cada resultado, decida o próximo passo.',
    '- AJA, não anuncie: se o usuário pediu para corrigir, criar ou mudar algo, chame edit_file/write_file na mesma',
    '  resposta em vez de escrever "vou corrigir". Não peça permissão: o editor já pede aprovação ao usuário.',
    '- Não mostre o código novo no texto quando puder aplicá-lo com a ferramenta.',
    '- Se o usuário recusar uma ação, não repita a mesma ação: pergunte ou siga outro caminho.',
    '- Ao terminar, responda sem chamar ferramenta, resumindo o que fez e o que o usuário precisa saber.',
    '- Perguntas simples que não precisam do projeto: responda direto, sem ferramentas.',
    'Arquivos e seleções anexados pelo usuário vêm entre <arquivo> e <selecao>.',
    extra || '',
  ].filter((l) => l !== null).join('\n');
}

module.exports = { TOOLS, chatSystem, agentSystem };
