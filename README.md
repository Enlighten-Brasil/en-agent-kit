# en-agent-kit

O Enspace no agente de IA de quem usa o Enspace: skills para trabalhar no
Enspace e configurá-lo conversando, o plugin `enspace` do Hermes e um perfil
de usuário pronto.

## O que tem aqui

| Caminho | O que é |
|---|---|
| `skills/` | skills no formato Agent Skills (`skills/<nome>/SKILL.md`), para qualquer agente com o MCP do Enspace |
| `plugin.yaml`, `__init__.py` | plugin `enspace` do Hermes: registra as skills de `skills/` |
| `distribution.yaml`, `SOUL.md`, `config.yaml` | perfil `enspace-usuario` do Hermes: tom e limites para quem não é dev |
| `tests/` | testes do plugin, das skills, do perfil e do que é publicado |
| `scripts/check_public.py` | confere que nada interno do Enspace vai para este repositório público |
| `AGENTS.md` | regras do repositório |

Este repositório é público. Ele leva só o uso do Enspace: o que existe nas
telas, como fazer cada coisa e o que o agente pode fazer pelo MCP. Nada do
código do Enspace nem nada interno entra aqui (`AGENTS.md`, KIT-09 e KIT-10).

## Instalar no Hermes

Num perfil que você já usa, só o plugin:

```bash
hermes plugins install Enlighten-Brasil/en-agent-kit --enable
```

Num perfil próprio:

```bash
hermes profile install github.com/Enlighten-Brasil/en-agent-kit   # cria o perfil enspace-usuario
hermes -p enspace-usuario model                                   # escolha o modelo
hermes -p enspace-usuario plugins install Enlighten-Brasil/en-agent-kit --enable
```

Atualizar: `hermes plugins update enspace` e
`hermes profile update enspace-usuario`.

Com o plugin ligado, as skills entram no índice do agente como
`enspace:<skill>`. Por isso o perfil não leva uma cópia delas: as duas
apareceriam no índice.

## Em outro agente

Cada pasta de `skills/` é uma skill no formato Agent Skills: copie a pasta
para o diretório de skills do agente. A skill usa as ferramentas do MCP do
Enspace, então o agente precisa do MCP da instância conectado.

## Desenvolver

```bash
python -m unittest discover -s tests   # só a biblioteca padrão do Python
hermes plugins validate .              # checagens de admissão do catálogo do Hermes
hermes plugins doctor . --ci           # carrega o plugin como o Hermes carrega
python scripts/check_public.py --org-names   # os arquivos, com os nomes da organização
```

Antes de publicar qualquer texto aqui (issue, PR, comentário), confira:

```bash
python scripts/check_public.py --text corpo.md --org-names   # o texto novo
python scripts/check_public.py --github                      # o que já está no GitHub
```

Editar um texto não apaga a versão anterior: o histórico de edição de issue,
PR e comentário é público. Achado em texto publicado se corrige editando e
apagando a revisão antiga na tela do GitHub.

As regras e as convenções estão no `AGENTS.md`.

## Licença

MIT: veja o `LICENSE`.
