# Nemo Pré-Visualização

Plugin para o gerenciador de arquivos **Nemo** (Linux Mint / Cinnamon) que adiciona ao menu de contexto:

- Um **painel de pré-visualização** de arquivos de texto, com realce de sintaxe e busca.
- A **listagem e extração** (seletiva ou total) de arquivos compactados, em uma tabela ordenável.

![Captura de tela](imgs/tela-01.png)


## Funcionalidades

- Realce de sintaxe.
- Quebra de linha alternável.
- Busca, destaque das ocorrências no texto ou filtro na tabela.
- Tabela de compactados com colunas **Nome / Tamanho / Data**, ordenáveis e com seleção múltipla.
- Extração em memória, sem arquivos temporários, com proteção contra caminhos inseguros.
- Fácil extensão da lista de tipos de arquivo por extensão.


## Requisitos

- Linux com Nemo;
- Python 3;
- Pacotes: `nemo-python` e `gir1.2-gtksource-4` (ou `gir1.2-gtksource-3.0`).


## Instalação

```bash
# 1. Dependências
sudo apt install nemo-python gir1.2-gtksource-4

# 2. Copie o plugin para a pasta de extensões do usuário
mkdir -p ~/.local/share/nemo-python/extensions
cp ver_previas.py ~/.local/share/nemo-python/extensions/

# 3. Reinicie o Nemo
nemo -q
```


## Uso

Clique com o botão direito em um arquivo:

- **Visualizar conteúdo** — arquivos de texto.
- **Visualizar conteúdo compactado** — arquivos compactados.

### Atalhos do painel

| Atalho | Ação |
|---|---|
| `Ctrl+F` | Foca a caixa de busca |
| `Enter` | Pula para a próxima ocorrência (texto) |
| `Alt+Z` | Alterna a quebra de linha |
| `Esc` | Limpa a busca; se vazia, fecha o painel |
| `Ctrl` / `Shift` + clique | Seleção múltipla na tabela |

### Menu de extração (botão direito na tabela)

| Opção | Escopo | Estrutura de pastas | Destino |
|---|---|---|---|
| Extrair aqui | Seleção | Mantém | Pasta atual |
| Extrair para… | Seleção | Mantém | Pasta escolhida |
| Extrair arquivo aqui | Seleção | Ignora (só o arquivo) | Pasta atual |
| Extrair arquivo para… | Seleção | Ignora (só o arquivo) | Pasta escolhida |
| Extrair tudo | Todos | Mantém | Pasta atual |
| Extrair tudo para… | Todos | Mantém | Pasta escolhida |

> Os itens de seleção ficam desabilitados quando nada está selecionado. "Extrair para…" abre um seletor de pasta com opção de criar nova pasta.


## Tipos suportados

**Texto:** qualquer MIME `text/*`, além de `application/json`, `application/xml` e `application/javascript`.

**Extensões liberadas** (independente do MIME): `.sh`, `.obj`, `.mtl`, `.toml`, `.srt`.

**Compactados:** `.zip`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`.

### Adicionar novos tipos

Edite o conjunto `self.extensoes_texto` no `__init__` do plugin:

```python
self.extensoes_texto = {'.sh', '.obj', '.mtl', '.toml', '.srt', '.log', '.conf', '.cfg', '.ini'}
```

Recarregue com `nemo -q`.


## Segurança

- **TAR:** bloqueia caminhos absolutos, componentes `..` e links simbólicos/rígidos.
- **ZIP:** usa a sanitização de caminho do próprio `zipfile`.
- **Modo "sem pastas":** colisões de nome recebem sufixo ` (1)`, ` (2)`, … sem sobrescrever.
- A listagem e a extração ocorrem em memória (`BytesIO`), sem gravação temporária.


## Limitações

- RAR e 7z não são suportados (apenas bibliotecas padrão `zipfile`/`tarfile`).
- Em ZIP, selecionar uma pasta não inclui os filhos automaticamente.
- O realce de sintaxe depende das linguagens disponíveis no GtkSource (`.toml`, `.srt`, `.obj`, `.mtl` abrem como texto puro).


## Solução de problemas

Se o menu não aparecer:

```bash
# Confirme que o suporte a Python está instalado
dpkg -l | grep nemo-python

# Veja erros de carregamento executando o Nemo no terminal
nemo -q && nemo

# Verifique o MIME de um arquivo de teste
file --mime-type arquivo.zip
```

- O arquivo deve ter extensão `.py` e estar em `~/.local/share/nemo-python/extensions/`.
- Teste primeiro com um `.txt` simples.

## Estrutura do projeto

```text
nemo-prever/
├── prever.py
├── README.md
├── LICENSE
└── docs/
    └── screenshot.png
```

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE).