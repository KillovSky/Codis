# Guia de Contribuição - Codis

Obrigado por considerar contribuir com o Codis! Este guia explica tudo que você precisa saber para ter sua contribuição aceita.

---

## Formas de Contribuir

| Forma | Link |
|---|---|
| **Reportar bug** | [Issue (Bug)](https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml) |
| **Sugerir feature** | [Feature Request](https://github.com/KillovSky/Codis/issues/new?template=feature_request.yml) |
| **Screenshots** | Capturas do editor em diferentes SOs, temas e painéis para a wiki |
| **Traduções** | Edite em `src/locales/` ou via plugin |
| **Criar tema** | Veja [Criando um Tema](#criando-um-tema) |
| **Criar plugin** | Veja [wiki/plugins.md](wiki/plugins.md) |
| **Melhorar docs** | Edite os arquivos em `wiki/` |
| **Testes** | Expanda `tests/` para `src/ui/` e integração |
| **Código** | Veja o [Fluxo de Contribuição](#fluxo-de-contribuição) |

---

## Fluxo de Contribuição

### 1. Fork e Clone

```bash
git clone https://github.com/SEU_USUARIO/Codis.git
cd Codis
git remote add upstream https://github.com/KillovSky/Codis.git
```

### 2. Crie uma Branch

```bash
git checkout -b fix/sql-thread-lock          # correções
git checkout -b feature/new-panel            # features
git checkout -b docs/update-plugins-wiki     # documentação
git checkout -b theme/nord-variant-light     # temas
git checkout -b test/ui-editor-coverage      # testes
git checkout -b i18n/update-fr-locale        # traduções
```

### 3. Configure o Ambiente

```bash
pip install -r requirements.txt
make install-dev   # pytest, ruff, pylint, mypy, black, isort e demais ferramentas de desenvolvimento
python doctor.py   # confere Python, Tkinter, dependências e display
```

Linux - instale o Tkinter:

```bash
sudo apt install python3-tk   # Ubuntu/Debian
sudo pacman -S tk              # Arch
sudo dnf install python3-tkinter  # Fedora
```

### 4. Faça as Mudanças

- Siga as [Convenções de Código](#convenções-de-código)
- Commits pequenos e descritivos
- Uma mudança por commit (não misture feature com bugfix)

### 5. Verifique Antes de Submeter

```bash
make test          # testes headless (sem display gráfico)
make lint          # ruff + pylint
make check-calls   # chamadas self.metodo() para métodos que não existem
make docs-check    # docs/ atualizado e números dos .md batendo com o código
make pre-commit    # formato + lint + tipos + testes, de uma vez

pytest tests/test_config.py -v   # um módulo específico
pytest tests/ -x                 # para no primeiro que falhar
```

→ [Documentação completa dos testes](tests/README.md)

### 6. Sincronize com o Upstream

```bash
git fetch upstream
git rebase upstream/main
```

### 7. Submeta o Pull Request

```bash
git push origin sua-branch
```

Abra o PR no GitHub preenchendo o template - especialmente a seção **"Como Testar"**.

---

## Convenções de Código

### Estilo Geral

- **Python 3.12+** - use f-strings, `match`, `dataclass`, type hints
- **Type hints** em todas as assinaturas públicas
- **Docstrings** em funções e classes públicas (Google Style em PT-BR)

### Docstrings

```python
def minha_funcao(param1: str, param2: int = 0) -> bool:
    """Descrição concisa do que a função faz.

    Args:
        param1: Descrição do parâmetro.
        param2: Descrição do parâmetro opcional.

    Returns:
        bool: O que o valor de retorno significa.

    Raises:
        ValueError: Quando acontece X.
    """
```

### Thread Safety - CRÍTICO

O Tkinter **não é thread-safe total**. Toda manipulação de widget deve ocorrer na main thread:

```python
# ERRADO - pode crashar ou corromper o estado da UI
def minha_thread():
    self._label.config(text="novo texto")

# CORRETO - agenda na main thread
def minha_thread():
    self.after(0, lambda: self._label.config(text="novo texto"))

# CORRETO - com dados de retorno
def minha_thread():
    result = calcular_algo()
    self.after(0, lambda r=result: self._apply_result(r))
```

### Internacionalização (i18n)

Toda string visível ao usuário deve usar `_t()`:

```python
from src.i18n import _t

# ERRADO
tk.Label(self, text="Salvar arquivo")

# CORRETO
tk.Label(self, text=_t("ui.save_file", "Salvar arquivo"))
```

**Fluxo para novas strings:**

1. Adicione a chave **apenas em `src/locales/pt-BR.json`** com o valor em português.
2. Execute `python sync_locales.py` - propaga para todos os outros idiomas marcando com `[TODO]` para tradução futura.
3. Nunca edite os outros arquivos de locale manualmente para novas chaves - sempre via sync.

```bash
# Após adicionar chaves em pt-BR.json:
python sync_locales.py

# Automaticamente traduzir em todos os outros idiomas
# Apesar de permitido, evite quando puder; Sempre revise!
python translator.py
```

---

## Criando um Tema

Temas ficam em `src/theme/base.py`, um por função. Para criar um novo, escreva a função e acrescente-a a `_BUILTIN_THEMES` (a ordem dessa tupla é a do menu View -> Theme):

```python
def _theme_meu_tema() -> Theme:
    """Tema ``meu_tema``."""
    return Theme(
        name="meu_tema",
        dark=True,
        bg="#1a1a2e",
        fg="#e0e0ff",
        editor_bg="#12122a",
        cursor="#6c63ff",
        accent="#6c63ff",
        # ... todos os campos obrigatórios
    )
```

Para temas distribuídos como plugins, veja [wiki/plugins.md](wiki/plugins.md#temas-via-plugins).

---

## Criando uma Tradução

Os arquivos de locale ficam em `src/locales/<código>.json`. As chaves de i18n vivem em pt-BR e en (completos); `sync_locales.py` propaga as novas para os demais idiomas:

```bash
# Copiar o template do inglês para um novo idioma
cp src/locales/en.json src/locales/pl.json
# Abra o arquivo e traduza os valores - nunca as chaves!
```

Para adicionar um idioma via plugin (sem PR), veja [wiki/plugins.md](wiki/plugins.md#plugins-de-locale).

---

## Adicionando um Novo Painel

Os painéis do Codis seguem um padrão de integração definido:

1. Crie o módulo em `src/ui/meu_painel.py` com uma classe que estenda `tk.Frame`.
2. Implemente `apply_theme(tmgr)` para recoloração dinâmica de tema.
3. Registre na Activity Bar em `src/_app_build.py` (`_actbar.add_plugin_item(...)`).
4. Adicione ao `panel_map` em `src/_app_editor.py` (`_on_activity`).
5. Se for painel inferior: adicione a aba em `_build_bottom_panel` e ao `panel_map` em `src/_app_lsp.py` (`_show_panel`).
6. Adicione ao bloco `apply_theme` em `src/app.py`.
7. Adicione as chaves i18n em `pt-BR.json` e execute `sync_locales.py`.

---

## Modos Standalone - como testar

Úteis para isolar bugs sem iniciar o editor completo. Há **41 modos** (lista completa em [wiki/recursos-exclusivos.md](wiki/recursos-exclusivos.md#modos-standalone), ou `python run.py --help`):

```bash
python run.py sql             # SQL Studio
python run.py terminal .      # Terminal integrado
python run.py git .           # Painel Git
python run.py diff A.py B.py  # Diff Viewer
python run.py render doc.md   # Preview HTML/Markdown/SVG
python -m src paint           # também funciona via python -m src
```

---

## Documentação

Cada informação fica em um único lugar, para os textos não divergirem entre si.

| Onde | O que contém | Observação |
|---|---|---|
| `README.md` | Vitrine do projeto e início rápido | Só resumo; detalhes ficam na wiki |
| `.github/readmes/README.<idioma>.md` | Versões do README nos idiomas da interface | Geradas a partir do mesmo roteiro do `README.md`; ao mudar um, atualize todas |
| `wiki/*.md` | Guias de usuário e de desenvolvedor | Fonte dos guias. `wiki/Home.md` é o índice (grupos e ordem) e `wiki/_Sidebar.md` é o menu da GitHub Wiki |
| `CHANGELOG.md`, `ROADMAP.md`, `CONTRIBUTING.md`, `SECURITY.md`, `AUTHORS.md` | Documentos do projeto | Ficam na raiz (convenção do GitHub) |
| `docs/` | Site (GitHub Pages) | `index.html` é escrito à mão; as demais páginas são geradas, não edite direto |
| `tools/docs_facts.py` | Extrai números do código e confere os docs | `python tools/docs_facts.py --check` |
| `tools/build_site.py` | Gera `docs/*.html` a partir dos `.md` | `make docs` (precisa de `pip install -r tools/requirements-docs.txt`) |

Ao adicionar uma página na wiki: crie `wiki/<nome-em-minusculas>.md`, liste-a em `wiki/Home.md` e em `wiki/_Sidebar.md`, rode `make docs` e faça commit dos arquivos gerados. O job `check` do `docs.yml` falha no PR se `docs/` estiver desatualizado ou se um número dos docs não bater com o código.

---

## Áreas que Precisam de Contribuição

| Área | O que precisamos |
|---|---|
| **Screenshots** | Capturas do editor em diferentes SOs e temas para a wiki |
| **Traduções** | Todos os idiomas podem ter strings com `[TODO]` |
| **Temas** | Gruvbox Hard, Tokyo Storm, Catppuccin Latte |
| **Testes** | Expandir cobertura para `src/ui/` e testes de integração |
| **Docs** | Exemplos práticos na wiki, especialmente para plugins e IA |
| **Bugs** | [Issues com label `bug`](https://github.com/KillovSky/Codis/issues?q=label%3Abug) |
| **Features** | [Issues com label `help wanted`](https://github.com/KillovSky/Codis/issues?q=label%3A%22help+wanted%22) |

---

## Perguntas?

- [Discussões](https://github.com/KillovSky/Codis/discussions) para dúvidas gerais
- Leia a [Governança](.github/GOVERNANCE.md) para entender o processo de decisão
