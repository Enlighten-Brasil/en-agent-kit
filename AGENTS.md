# en-agent-kit

O Enspace no agente de IA de quem usa o Enspace: skills portáveis, o plugin
`enspace` do Hermes e o perfil `enspace-usuario`. O mapa do repositório está
no `README.md`.

Este repositório é público e leva só o uso do Enspace. O código do Enspace e
o que é interno da empresa ficam fora daqui.

## Convenções

- pt-BR nas skills, na documentação, nos commits, nas issues e nos PRs.
  Código e identificadores em inglês; comentários em pt-BR, só com o porquê.
- Branch a partir da `main`: `<type>/<TICKET>` ou `<type>/<titulo>`. O
  ticket é o código da story no Enspace (`USE…`), o mesmo da linha
  `> **REF:**` da issue.
- Commit e título do PR: `<type>(<escopo>): <TICKET> <descrição>` quando há
  ticket (o código pode vir abreviado: o prefixo e os primeiros caracteres);
  sem ticket, `<type>(<escopo>): <descrição>`. O PR cita a issue com
  `Refs #N`. Merge por merge commit, com o título do PR como assunto
  (`gh pr merge <n> --merge --match-head-commit <sha>`; a configuração do
  repositório monta o assunto `<título do PR> (#<n>)` e usa a descrição do
  PR como corpo); squash e
  rebase não são usados, para os commits da branch entrarem na `main` com o
  autor e a data de cada um.
- A versão do `plugin.yaml` e a do `distribution.yaml` andam juntas (o teste
  confere).
- Licença MIT (`LICENSE` e `plugin.yaml`): o que é público tem licença
  aberta (o teste confere).
- Antes do PR: `python -m unittest discover -s tests`,
  `python scripts/check_public.py --org-names`, `hermes plugins validate .`
  e `hermes plugins doctor . --ci`.

## Regras obrigatórias

- **KIT-01** Skill fica em `skills/<nome>/SKILL.md`, no formato Agent
  Skills: `name` igual ao nome da pasta, com o prefixo `enspace-`;
  `description` entre aspas duplas, como string JSON válida, começa com
  "Use when" e tem até 60 caracteres. O Hermes lê o cabeçalho como YAML, e
  um cabeçalho que ele recusa derruba o plugin inteiro
  (`tests/test_repo.py` confere).
- **KIT-02** Skill é portável: o corpo não manda usar ferramenta, comando
  (também em bloco de código) nem diretiva do Hermes, nem cita tool com o
  prefixo de um cliente
  (`mcp__…`). O que só vale no Hermes fica numa seção cujo título cita o
  Hermes ("No Hermes") (`tests/test_repo.py` confere).
- **KIT-03** Credencial (API key, token, senha) não entra no repositório
  nem passa pelo chat: fica no `.env` do perfil, e a configuração guarda só
  `${VAR}`.
- **KIT-04** Com mais de uma instância do Enspace conectada, a skill e a
  tela nomeiam a instância em cada leitura e em cada escrita.
- **KIT-05** Escrita no Enspace só depois de mostrar o que muda e de o
  usuário confirmar. Categoria e campo, que não se apagam, só depois da
  prévia da estrutura inteira. Em instância de produção, a confirmação cita
  o nome dela.
- **KIT-06** O plugin lê e escreve no Enspace só pelas tools do MCP da
  instância (`ctx.dispatch_tool`). Ele não guarda credencial nem chama a API
  do Enspace direto.
- **KIT-07** `desktop/plugin.js` importa só `@hermes/plugin-sdk`, `react` e
  `react/jsx-runtime`, sem sintaxe JSX, e usa só variável de tema para cor.
- **KIT-08** O perfil não leva `skills/` no `distribution_owned`: as skills
  chegam pelo plugin, e as duas cópias apareceriam no índice
  (`tests/test_repo.py` confere).
- **KIT-09** Skill ensina a usar o Enspace com as palavras da tela. As
  fontes são a documentação de usuário (o `en-docs`, que tem site público) e
  as ferramentas que o MCP oferece; o código do Enspace não é fonte. A skill
  não cita código, caminho de arquivo, variável de ambiente (a exceção são
  as `ENSPACE_*` que o usuário guarda no perfil, como a chave do MCP), nome
  interno de tipo ou de permissão, issue, PR nem plano de desenvolvimento,
  nem promete
  o que ainda não existe. Os nomes internos que o MCP devolve (os tipos de
  campo) aparecem só na tabela `references/nomes-da-tela.md` da skill, ao
  lado do nome da tela (`tests/test_repo.py` confere).
- **KIT-10** Nada interno do Enspace entra neste repositório: nem em
  arquivo, nem em issue, PR, comentário, mensagem de commit ou revisão
  antiga de um texto editado. Fica de fora: endereço de instância e link de
  workspace, nome de cliente e de pessoa, e-mail, endereço IP, segredo,
  código e caminho de arquivo de repositório privado, nome e issue de outro
  repositório da organização, identificador interno, variável de ambiente
  do servidor e plano interno. Do ticket fica só o código, na linha
  `> **REF:**`, sem link; dependência de trabalho interno vai descrita, sem
  o nome do repositório nem o número da issue.
  - Arquivos: `tests/test_public.py` confere.
  - Texto novo, antes de publicar:
    `python scripts/check_public.py --text <arquivo> --org-names`.
  - O que já está no GitHub: `python scripts/check_public.py --github`.
  - Nome de cliente, de pessoa e plano interno nenhum padrão pega: quem
    publica lê o texto antes.
  - Editar não apaga a versão anterior: o histórico de edição é público.
    Achado num texto publicado se corrige editando e apagando a revisão
    antiga na tela do GitHub; depois, o `--github` confere.
  - O merge commit grava como autor quem faz o merge, com o e-mail
    principal da conta. A conta que abre PR ou faz o merge aqui
    usa o e-mail privado do GitHub (Settings > Emails > "Keep my email
    addresses private"), e o commit local usa o endereço `noreply` dela; o
    `--github` confere a autoria dos commits da `main`.
