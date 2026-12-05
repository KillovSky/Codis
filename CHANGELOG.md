# Changelog - Codis

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/),
seguindo o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [1.1.1]

Correções do Zen Player, do assistente inicial e da tela de boas-vindas, ajustes de segurança em duas expressões regulares e reorganização dos workflows do GitHub.

### Corrigido

- **Idiomas**: reajustes, correções e sincronização dos idiomas.
- **Tela de boas-vindas**: a opção *Mostrar tela de boas-vindas ao iniciar* (e `show_welcome` em Configurações) não tinha efeito, porque a tela era criada e exibida sempre na construção da janela e a opção só era consultada para exibi-la de novo. Com a opção desligada e nada a restaurar, a tela agora é escondida e abre uma aba em branco. A caixa de seleção passou a gravar a configuração na hora.
- **Zen Player não mostrava vídeo**: arquivos de vídeo e links do YouTube abriam só como áudio, porque nenhuma interface chegava a registrar uma superfície de vídeo no `ZenMediaPlayer`. Agora o vídeo toca dentro do player: no lugar da capa na janela flutuante e numa área acima da barra no dock. Encaixar, destacar ou ocultar o player reabre a faixa na mesma posição (só com o áudio enquanto o player estiver oculto). Exige python-mpv ou python-vlc; no macOS e em Wayland puro só o áudio toca.
- **Assistente inicial** podia ser redimensionado, maximizado e minimizado. Como a janela principal fica oculta nessa etapa, um assistente minimizado ficava sem acesso. Agora ele tem tamanho fixo, volta sozinho se for minimizado e, no Windows, perde os botões de minimizar e maximizar até a configuração terminar.
- **Executável Linux**: a tela inicial falhava com `No module named 'PIL._tkinter_finder'` (o Pillow carrega esse módulo por nome e o PyInstaller não o incluía), o que derrubava o smoke test do CI. `PIL.ImageTk` e `PIL._tkinter_finder` entraram nos imports ocultos do empacotamento.
- **Queda do Zen Player no Windows** (`access violation` em `libvlc_media_player_stop`, seguida de `Segmentation fault`): o ciclo de vida do backend de mídia tinha quatro falhas. A janela de vídeo era destruída ao encaixar, destacar ou ocultar o player enquanto o mpv/VLC ainda desenhava nela; agora a view só é destruída depois que o motor largar a superfície (`release_video_surface(wid, on_released)`). O VLC era parado ainda abrindo a mídia, o que o autoplay provocava ao chamar `play()` antes de mostrar o player; agora o `stop()` espera a abertura terminar e o autoplay mostra o player primeiro. Dois workers podiam criar e parar players ao mesmo tempo, e um atrasado podia sobrescrever o player da faixa seguinte; agora uma operação de backend roda por vez e a troca de geração é atômica. Cada faixa criava uma instância do libvlc que nunca era liberada, e a thread de polling consultava o player durante o `stop()`; o player e a instância passaram a ser liberados depois que o polling termina. O app também passou a encerrar o player (`ZenMediaPlayer.shutdown()`) antes de o Tk destruir as janelas, inclusive no `--player`.
- **Queda do Zen Player ao trocar de faixa depois de buscar no vídeo** (`access violation` em `libvlc_media_player_stop`, que derrubava o Codis inteiro): avançar ou voltar a posição e logo em seguida pular ou retroceder a faixa parava o VLC com a busca ainda em andamento. O `stop()` agora espera a mídia sair de abertura/buffer e um intervalo mínimo de 0,8 s desde a última busca (limite de 4 s, com aviso no log se estourar), e buscas feitas enquanto a mídia ainda abre são descartadas.
- **Zen Player isolado do resto do Codis**: o mpv/VLC passaram a rodar num processo filho (`src/ui/zen_media_host.py`), que recebe os comandos por linhas JSON e executa um por vez. Uma falha nativa do libvlc/libmpv, que o Python não consegue capturar, agora mata só esse processo: o Codis registra o código de saída e a saída do `faulthandler` no log, para a reprodução e sobe um novo processo na próxima faixa. Um filho que fica mais de 20 s sem responder, ou que não confirma um `stop` em 10 s, é encerrado à força. `CODIS_MEDIA_INPROC=1` volta a rodar o motor dentro do próprio processo (usado nos testes).

### Segurança

- Duas expressões regulares com retrocesso excessivo (alertas 14 e 15 do CodeQL): o leitor de `highlights.scm` do Tree-sitter (`src/extcompat/readers.py`) e a detecção de palavras do `.nanorc` (`src/extcompat/formats/nano.py`). Ambas foram reescritas sem ambiguidade e reconhecem os mesmos textos.

### Modificado

- **Subtítulo da tela de boas-vindas**: "Editor de código moderno" em todos os 14 idiomas, no lugar de "de próxima geração".
- **Workflows do GitHub**: de 10 para 3 (`ci.yml`, `docs.yml`, `repositorio.yml`). O `ci.yml` reúne o antigo pipeline e os dois workflows reutilizáveis; verificações e testes passaram a rodar uma vez em vez de em 6 combinações de sistema e versão do Python, o Pylint informativo saiu e pull requests compilam só no Linux x64. Rotulagem, itens parados, limpeza de artifacts e sync de locales ficam em `repositorio.yml`; o CodeQL usa a configuração padrão do GitHub e a revisão de dependências virou um job do CI. O Dependabot passou a rodar uma vez por mês, com um PR por ecossistema.
- **Dependências**: `mutagen>=1.48.1` e `markdown-it-py>=4.3.0` (docs); `actions/github-script` 9, `actions/stale` 11 e `github-wiki-action` 5.
- **Site**: a página inicial foi atualizada com os números atuais e as novidades da 1.1; o Zen Player, a tela inicial, as extensões de outros editores e a recuperação ganharam cards. Wiki e testes.md com os números atuais.

### Testes

- `tests_gui/test_zen_player.py`: vídeo dentro da superfície do player, áudio sem vídeo, reabertura na mesma posição ao encaixar ou ocultar e retorno da capa ao parar (com um `mpv` simulado). Também cobre a destruição da janela só depois de o backend parar, o `shutdown`, a troca de faixa com o worker ocupado, um VLC simulado (espera da abertura antes do `stop`, ordem de liberação do player e da instância, flags sem vídeo) e a ordem do autoplay. `tests_gui/test_wizard_window.py`: assistente com tamanho fixo e que não permanece minimizado. `tests_gui/test_welcome_startup.py`: efeito da opção `show_welcome` na inicialização.

## [1.1.0]

Revisão do sistema de plugins (recursos da API que ainda não estavam ligados ao app foram concluídos, o carregamento ficou mais seguro e a desativação passou a desfazer tudo), extensões de outros editores, tela inicial com novas ferramentas, recuperação de alterações não salvas, ambiente virtual como ambiente do Codis, atualizador com download verificado por SHA-256 e uma revisão geral de duplicações, código morto e tratamento de erros.

### Adicionado

- **Extensões de outros editores** (`src/extcompat/`, menu Plugins → *Extensões de outros editores...*): importa o que extensões declaram (temas de cores, snippets, linguagens e gramáticas TextMate convertidas para o realce do Codis) de **VS Code** (pasta ou `.vsix`), **Zed**, **Vim/Neovim**, **Sublime Text/TextMate** (`.sublime-package`, `.sublime-color-scheme`, `.tmTheme`, `.sublime-syntax`, snippets), **JetBrains** (IntelliJ IDEA, PyCharm e demais: `.jar`, `.icls`, `.theme.json`, live templates), **Eclipse** (Color Theme, templates, TM4E), **Emacs** (`deftheme`, yasnippet, modos simples, `.tar` do MELPA), **Pulsar/Atom** (temas LESS, gramáticas e snippets CSON), **Brackets/CodeMirror**, **IDLE** e **Thonny**. Por padrão o código das extensões **não é executado** (a execução opcional está descrita abaixo); o que depende dele aparece como *Não suportado* no diálogo. Cada formato se registra em `src/extcompat/registry.py` e traduz para o mesmo modelo, então novos formatos entram sem mexer no instalador. Instala de arquivo, de pasta ou de catálogos (rede só sob demanda, restrita aos hosts de cada catálogo), e ativar, desativar e remover desfazem tudo sem reiniciar. A extração (zip, jar e tar) recusa caminhos que escapam da pasta e limita o tamanho; os leitores de YAML, CSON, LESS e Elisp são mínimos e só produzem dados, XML com entidades é recusado e gramáticas com risco de backtracking explosivo são descartadas. Cores aceitam também `rgb()` e `hsl()`. Documentação em `wiki/extensoes-compat.md` e `SECURITY.md`.
- **Execução opcional do código de extensões** (`src/extcompat/code/`): extensões do VS Code (JavaScript) e plugins do Sublime Text (Python) podem ter o código executado em um **runtime externo** (`node` ou `python` do sistema, ou o escolhido pelo usuário), sem embutir interpretador. Desligada por padrão: exige a liberação geral (três declarações e a frase `ASSUMO O RISCO`) e uma confirmação por extensão (declarações, frase proporcional ao risco, lista de comandos e SHA-256 do conteúdo, com botão para abrir a pasta e auditar); alterar qualquer arquivo invalida a confirmação. O Codis só recoloca os comandos na paleta ao abrir; o processo sobe quando o usuário usa um comando. O host Node reproduz um subconjunto da API `vscode` (comandos, editor ativo com `edit()`, mensagens, entrada, canais de saída, barra de status, configuração, `ExtensionContext`) e o host Python, um da API `sublime`/`sublime_plugin` (`TextCommand`, `WindowCommand`, `ApplicationCommand`, `view.sel()`, `replace`, painéis). APIs sem suporte viram *no-op* com aviso. No isolamento básico o processo roda com ambiente sem credenciais, modelo de permissões do Node (leitura na pasta da extensão, gravação só nos dados, sem `child_process`) ou gancho de auditoria no Python, limite de tamanho e de enxurrada de mensagens, tempo máximo sem sinal e kill do grupo de processos; a rede não é restringida. Extensões só de código agora podem ser instaladas. Documentação em `wiki/extensoes-compat.md` e `SECURITY.md`.
- **Permissões por extensão** (`src/extcompat/code/permissions.py`, `sandbox.py`): o bloqueio do código de extensões deixou de ser tudo ou nada. Cada extensão pode receber, só para ela e de forma consciente, **Processos** (`child_process`, `worker_threads` e `cluster` no Node; `subprocess`, `os.system` e `multiprocessing` no Python), **Arquivos** (ler e gravar fora da pasta de dados), **Módulos nativos** (`.node`, DLL, `.so`, `ctypes`, registro do Windows), **Variáveis de ambiente** (o ambiente completo do Codis, em vez do conjunto mínimo sem credenciais) e **Sem isolamento** (tudo isso, sem o modelo de permissões do Node nem o gancho do Python). O diálogo de confirmação ganhou uma caixa por permissão, com o que ela libera, o que pode dar errado, o nível de risco e os arquivos em que o código parece usar a API correspondente, e a frase digitada sobe com o risco (`EXECUTAR`, `ASSUMO O RISCO` ou `SEM ISOLAMENTO`, com declarações extras nos níveis alto e crítico). As permissões ficam presas ao SHA-256 da confirmação, o botão **Permissões...** permite mudá-las depois (o processo reinicia) e confirmações antigas valem como isolamento básico. No Node, cada permissão vira a flag correspondente do modelo de permissões; se a versão instalada não a aceita, o diálogo avisa que a extensão rodará sem esse modelo. Quando uma operação é recusada, o erro diz qual permissão a liberaria.
- **Arquivos grandes e gigantes** (`src/editor/large_file.py`): navegação, edição e salvamento do modo gigante (50 MB ou mais) reescritos. A barra de rolagem, o **Ir para linha** e a numeração do gutter passaram a valer para o arquivo inteiro, e não só para a janela de 2.000 linhas. O índice guarda uma linha a cada 64 (cerca de 0,4 MB para 3,4 milhões de linhas, contra mais de 250 MB antes) e a varredura é vetorizada quando o NumPy está instalado. O texto é uma lista de pedaços, então inserir e apagar linhas desloca as seguintes sem copiar nada, e o salvamento copia do mmap, em blocos e sem decodificar, tudo o que não mudou. Em um arquivo de 268 MB a indexação foi de 0,8 s para 0,2 s e o salvamento de 1,9 s para 0,6 s. A detecção de quebra de linha agora olha o arquivo todo.
- **Marketplace unificado e mais formatos** (`src/extcompat/market/`, `src/extcompat/net.py`): a busca agora consulta em paralelo o Open VSX, o JetBrains Marketplace, o Pulsar Package Registry, o MELPA (Emacs) e o GitHub (por texto, `dono/repositorio` ou URL).
- **Terminal Python interno** (`src/terminal/internal.py`): nova opção **Python interno (Codis)** no seletor do terminal. É um REPL que roda dentro do próprio processo do Codis, com `app`, `root`, `cfg`, `tmgr`, `terminal` e `src` no espaço de nomes, além de `ui()`, `reload()`, `modules()`, `cd()` e `run_file()`, para inspecionar e alterar o programa em tempo real. O código roda em thread própria (a interface não trava e Ctrl+C interrompe laços infinitos) e nada é aberto na rede.
- **Aviso de risco do Python interno** (`src/ui/internal_python_dialog.py`): antes de abrir a aba, um diálogo explica que alterar o Codis em tempo real pode causar bugs complexos e perda de trabalho, e exige confirmação. A caixa **Não mostrar este aviso novamente** desliga os avisos futuros; a opção `terminal_internal_python_warning` (Configurações → Terminal) os religa.
- **Python interno, F5 e Executar seleção:** com a aba do Python interno ativa, **F5** executa o arquivo `.py` no próprio processo (`run_file`) em vez de digitar um comando de shell, e uma seleção de várias linhas recebe a linha em branco que fecha blocos `for`/`def`/`if`.
- **Recuperação de alterações não salvas** (`src/recovery.py`): o histórico de versões só gravava ao salvar, então uma queda, um travamento ou a falta de energia podia perder o que estava pendente. Agora os arquivos modificados (e as abas sem nome) são copiados em segundo plano para `~/.codis/recovery/` a cada 20 s, só quando mudam. Na abertura seguinte a uma saída anormal, um diálogo oferece restaurar, descartar ou deixar para depois. Cada janela usa uma pasta própria (várias instâncias não se atrapalham), arquivos que mudaram no disco ou foram apagados abrem como cópia em vez de sobrescrever, e a saída normal apaga as cópias. Opções `recovery_enabled` e `recovery_interval`.
- **Aba "Codis Deps" do Gerenciador de Pacotes reescrita** (`src/dep_catalog.py`): catálogo único com 33 dependências em 15 grupos, agora incluindo itens que ainda não estavam cobertos: **PyInstaller** (`build`, `twine`) para compilar o Codis, ferramentas de desenvolvimento (pytest, ruff, mypy), linguagens e depuração (python-lsp-server, debugpy), qualidade (black, isort, pyflakes, pycodestyle) e bancos de dados (psycopg2, PyMySQL, DuckDB). Mostra a versão instalada, avisa quando está abaixo do mínimo e oferece **Atualizar**.
- **Conjuntos prontos** na mesma aba (**Recursos comuns**, **Essenciais**, **Compilar o Codis**, **Desenvolver no Codis**), sempre com confirmação listando os pacotes, e **Copiar diagnóstico** (Python, sistema, Tcl/Tk, Git e estado de cada dependência) para relatos de problema.
- A verificação consulta o **ambiente em que o pip instala** (o venv escolhido, por subprocesso) e roda em segundo plano, sem travar a interface.
- **Wizard de primeiro uso com padrões detectados no sistema** (`src/system_profile.py`): idioma, tema claro/escuro ou alto contraste, fonte monoespaçada instalada, tamanho da fonte (pela altura lógica da tela, DPI e aumento de texto do sistema), preferência de menos animações e capacidade da máquina (memória e núcleos) já vêm marcados como valores recomendados. Falhas na detecção caem nos padrões anteriores.
- **Novo passo "Tela e interface"** no wizard: mostra o que foi detectado, escolhe entre escala automática e manual da interface (`ui_scale`) e restaura tudo com **Usar valores recomendados**. O resumo passou a incluir a escala.
- **Tela inicial (`src/ui/launcher.py`):** uma área de trabalho com atalhos para o editor e para as 29 ferramentas, agrupados por categoria, com ícones desenhados no próprio Codis (iguais em qualquer sistema), papel de parede em degradê que acompanha o tema, barra de tarefas com favoritos e relógio, busca instantânea (digite em qualquer lugar ou `Ctrl+F`), menu de contexto para abrir com pasta ou arquivo e rolagem. Abra com `python run.py home` (`--home`) ou por **Arquivo → Abrir Tela Inicial**; cada ferramenta abre em outro processo.
- **Preferência `startup_screen`** (`editor` ou `launcher`): com `launcher`, abrir o Codis sem argumentos mostra a tela inicial. A flag `--editor` abre sempre o editor completo (é o que o atalho "Codis IDE", "Nova Janela" e o reinício usam).
- **Tela inicial, ferramentas e atalhos:**
  - 11 ferramentas novas abrem por ela (e por `python run.py <nome>`): **Codificadores** (Base64, URL, HTML, hex, hashes, JWT), **Geradores** (UUID v4/v7, senhas, lorem ipsum, timestamps), **Visualizador hex**, **Servidor local** (com recarga automática), **Buscar em arquivos**, **Dependências**, **Lixeira**, **Tempo de código**, **Desempenho**, **Configurações** e **Novo projeto**. As quatro primeiras são ferramentas novas; as demais já existiam como painéis do editor e ganharam janela própria.
  - Seção **Recentes** (pastas e arquivos abertos por último) e seção **Atalhos**: abrir pasta ou arquivo no editor, clonar repositório, `startup.py`, pasta de plugins, pasta de configuração e documentação.
  - **Fixar e remover da barra de tarefas** pelo botão direito (`launcher_dock`, até 8) e **navegação por teclado** (setas e `Enter`).
  - `--editor arquivo:linha` abre o arquivo já na linha indicada.
  - Módulos `src/toolbox.py` e `src/launcher_actions.py` com a lógica sem interface, testada.
- **`wrap_command`, `run_command`, `list_commands`, `describe_command`:** plugins podem executar comandos por id e acoplar `before`, `after` ou `around` a eles. A paleta ganhou *Plugins: Descrever comando…*.
- **`register_toggle` / `is_toggle_on`:** recursos que o usuário liga e desliga, com o estado guardado entre sessões.
- **`on_lang` e `on(..., lang=)`:** handlers que só rodam para uma linguagem. `priority` agora define a ordem de execução.
- **Eventos canceláveis:** `before_save` e `before_format` interrompem a ação quando um handler devolve `False`.
- **Eventos novos:** `app_ready`, `app_exit`, `workspace_set`, `workspace_close` e `git_commit` passaram a ser emitidos pelo editor (já estavam previstos na lista de eventos).
- **`~/.codis/startup.py`:** script pessoal executado depois dos plugins, recarregado ao ser salvo no editor. Comandos para abrir e recarregar.
- **Recarregar ao salvar:** salvar um arquivo de `~/.codis/plugins/` recarrega o plugin (`plugin_reload_on_save`).
- **Avaliar expressão:** comando para testar chamadas da `api` (desativado em workspace restrito).
- **`api.require(plugin_id)`**, `get_language_meta`, `Config.off_change`.
- **Loja:** o índice pode trazer `sha256` para `download_url`; o arquivo baixado é conferido antes de instalar. A confirmação mostra também os módulos com aviso.
- **Imports relativos** entre arquivos de um plugin em pasta ou ZIP.
- **Itens de plugin** na barra de status e no menu de contexto do editor e da árvore de arquivos; formatadores de plugin usados por *Formatar documento*.
- **`src/plugins/safety.py` e `src/plugins/registry.py`:** análise estática e tabelas de hooks/comandos, ambas testáveis sem interface.
- **`pyexec.spawn_codis`:** inicia outro processo do Codis sem bloquear quem chamou, em sessão própria e com a contagem de profundidade recomeçada.
- **`tools/check_self_calls.py`:** procura chamadas `self.metodo()` para métodos que não existem (também em `make check-calls` e no CI).
- **`thread_safe_tk.after_alive`:** agenda um callback na thread principal só se o widget ainda existir.
- **Ambiente virtual como ambiente do Codis:** um venv pode ser *adotado*. O `python` dele passa a ser usado pelo pip, pelo `venv`, pelo LSP, pelo executor de código e pelo terminal, e o `site-packages` dele entra no `sys.path` antes dos módulos embutidos no executável (Pillow, markdown, psutil, websockets, `pip`...). Implementado em `src/venv_runtime.py`.
- **Gerenciador Pip:** ao criar um venv, o Codis pergunta se ele deve virar o ambiente do Codis; "▶ Usar" e o seletor "Ambiente" também adotam. A escolha é salva em `~/.codis/runtime_venv.json`, e uma faixa avisa quando é preciso reiniciar para carregar os módulos do venv (com botão **Reiniciar agora**). O estado do ambiente aparece na aba Envs.
- **Linha de comando e variáveis:** `--venv CAMINHO`, `--no-venv` e `CODIS_VENV` (`off`/`none`/vazio desativa). Um venv ativado no shell que lançou o Codis também é adotado.
- **Testes:** `tests/test_venv_runtime.py`, com venv real e módulo concorrente simulando o bundle.
- **Atualizador - integridade (`src/updater/integrity.py`):** todo ZIP e executável baixado só é instalado depois de o SHA-256 conferir com o `SHA256SUMS.txt` da release (cruzado com o `digest` da API do GitHub quando existe) e de o tamanho bater. Sem arquivo de checksums, sem linha para o asset ou com qualquer divergência, a atualização é abortada e nada é alterado. No modo inteligente, cada arquivo é conferido com o hash de blob do Git.
- **Atualizador - assets (`src/updater/assets.py`):** escolha do executável pela plataforma real (`linux-x64`, `windows-arm64`, `macos-arm64`...), extração segura (sem `extractall`, sem seguir caminhos do arquivo) e checagem de que o arquivo extraído é de fato um programa antes de substituir o atual.
- **Atualizador - janela:** botão **Baixar e instalar**, **Reiniciar agora** após instalar, linha informando a verificação SHA-256 e textos traduzíveis (`update.*`).
- **Versão com fonte única:** `APP_VERSION` em `src/constants.py` é o único lugar a editar. `tools/appversion.py` a lê para `setup.py`, `pyproject.toml` (agora `dynamic`), `package_codis.py`, pipeline e gerador de docs; `tools/sync_version.py` propaga para o `CITATION.cff` (versão e data) e para os trechos marcados nos `.md` e em `docs/index.html`. `make version` roda a propagação e o CI roda `sync_version.py --check`. `tests/test_version_sync.py` falha se o repositório ficar fora de sincronia.
- **Utilitários compartilhados:** `src/textfmt.py` (`format_size`) e `src/theme/colors.py` (`hex_to_rgb`, `rgb_to_hex`, `mix`, `lighten`).

### Corrigido

- **Memória não voltava ao fechar abas**: o `EditorPane` não parava o `FileWatcher` (o `after` do Tk é global e mantinha o painel inteiro vivo) e o `AutocompletePopup` deixava um handler na janela raiz e um `Toplevel` órfão a cada aba aberta. Ambos são liberados no `destroy`, e o helper de binding passou a `src/ui/tkbind.py`.
- **Limpar cache / liberar memória** só chamava `gc.collect()`. Novo `src/memtrim.py` esvazia caches reconstruíveis, coleta e pede ao sistema que devolva as páginas livres (`malloc_trim`, `EmptyWorkingSet`, `malloc_zone_pressure_relief`); o menu mostra o antes e o depois. O Tcl/Tk guarda parte da memória do texto por conta própria, então o consumo não volta ao valor inicial.
- **Gerenciador de Processos**: novo registro central (`src/proc_registry.py`) de subprocessos e tarefas (Git, IA, terminal, LSP, depuração, pip, extensões, túnel SSH). Encerrar passa a escalonar (`terminate`, espera, `kill`) na árvore inteira, confirma o resultado e roda fora da thread da interface; a aba Codis lista as tarefas e permite encerrá-las. Parar o serviço de IA cancelava um método que não existe (`_cancel_stream`) e destruía o painel; agora cancela a geração. A mensagem de sucesso de encerrar processo usava um placeholder errado (`{pid}` no lugar de `{PID}`).
- **Reinício e atualização** deixavam órfãos os LSPs, terminais e processos de depuração da instância anterior (`os.execv` sem desligar serviços; no Windows, só `root.destroy`). Agora os serviços são desligados e as tarefas registradas encerradas antes; no Windows o processo antigo sai com `os._exit` logo após lançar o novo.
- **Terminal Python interno** não mostrava o que era digitado até o Enter: o eco local não pedia o redesenho da tela.
- **Tela inicial**: o rótulo de versão mostrava a chave `welcome.codename.caelus`; os links de atalhos e comunidade estavam vazios. O link do Discord foi atualizado.
- **`startup.py`**: erros de sintaxe e de execução agora aparecem numa janela ao recarregar; arquivo sem código é ignorado; scripts lentos geram aviso no log. Página nova na Wiki (`wiki/script-de-inicializacao.md`).

- **Renomear símbolo (F6) não aplicava as alterações:** a aplicação das edições devolvidas pelo servidor estava incompleta e o retorno do servidor (um objeto `WorkspaceEdit`) era tratado como dicionário. Agora o rename, as correções rápidas e as edições pedidas pelo servidor passam por um único caminho (`src/lsp/edits.py`): valem para todos os arquivos citados (os que não estão abertos são abertos em abas, com as alterações pendentes e nada gravado em disco), várias edições na mesma linha são aplicadas de trás para frente sem deslocar colunas, as colunas UTF-16 do protocolo são convertidas para o Tk (que conta emoji de formas diferentes conforme o build), tudo vira um único passo de `Ctrl+Z` e o trabalho com widgets roda na thread da interface (antes chegava da thread do LSP). As correções rápidas também comparavam o caminho com a URI como texto, o que não funcionava com espaços, acentos e no Windows.
- **Codificação ao abrir:** o detector (`charset-normalizer`) rodava antes de tentar UTF-8, e em arquivos UTF-8 curtos ele podia escolher outra codificação (um com emoji foi lido como GB18030), alterando o texto ao salvar. Agora a ordem é BOM, UTF-8 estrito, detectores e, por último, a lista de codificações comuns.
- **Codificação ao salvar:** o salvamento nem sempre respeitava a codificação do arquivo e usava a da configuração, convertendo arquivos Windows-1252 (e outros) para UTF-8 a cada gravação e removendo o BOM; escolher `utf-8-bom` nas Configurações gerava `LookupError` (não é um codec do Python). Agora o arquivo é regravado como foi lido (BOM de UTF-8, UTF-16 e UTF-32 incluídos) e a configuração vale só para arquivos novos. Se o texto passar a ter caracteres que a codificação original não guarda, o Codis pergunta antes de converter para UTF-8, e recusar cancela o salvamento sem um segundo aviso.
- **Seletor de codificação** da barra de status alterava apenas o rótulo; agora também define a codificação da próxima gravação.
- **Substituir em arquivos podia alterar dados:** os arquivos eram lidos com `errors="replace"` e regravados inteiros, então um arquivo que não fosse UTF-8 (Windows-1252, por exemplo) podia ter caracteres trocados por `U+FFFD`; a leitura em modo texto também convertia CRLF em LF no arquivo todo, a gravação perdia as permissões (scripts perdiam o bit de execução) e o desfazer não restaurava os bytes originais. Agora a substituição trabalha em bytes: ignora (com aviso) o que não é UTF-8 válido e os binários, preserva o final de linha, grava de forma atômica mantendo o modo, e o desfazer devolve os bytes exatos.
- **Substituir em arquivos, modo texto simples:** a string de substituição era tratada como modelo de regex, então `C:\temp\novo` virava TAB e quebra de linha, e `\U` gerava `re.error` sem tratamento. No modo simples a substituição é literal; no modo regex um modelo inválido é avisado na barra de status. Arquivos em que nada muda deixam de aparecer na prévia.
- **Perfis `.env`:** o nome do perfil aceitava `../`, importar um perfil sobrescrevia o existente sem perguntar e os arquivos, que guardam segredos, nasciam legíveis por outros usuários. Agora o nome é validado, a substituição pede confirmação e os perfis são criados com `0600` (`write_atomic(..., mode=)`).
- **Fechar aba podia descartar o texto:** ao escolher "Salvar" e cancelar o "Salvar como" (ou se a gravação falhava), a aba fechava mesmo assim. Agora ela continua aberta. **Fechar todas** repetia a pergunta quando o usuário clicava em Cancelar; agora o laço para (o mesmo vale para "Fechar outras" e "Fechar todas" da barra de abas).
- **Saída depois de falha ao salvar:** se o salvamento falha e o usuário escolhe sair mesmo assim, as cópias de recuperação são mantidas (antes eram removidas).
- **Restaurar sessão** reativava a aba pela posição, que desloca quando há abas sem nome ou arquivos que sumiram; agora usa o arquivo que estava ativo (sessões antigas continuam funcionando).
- **Explorador de arquivos:** renomear usava `rename`, que no Linux e no macOS **sobrescreve sem aviso** um arquivo de mesmo nome, e aceitava nomes como `../x` que levavam o arquivo para fora da pasta. Colar (mover ou copiar) também sobrescrevia o destino sem perguntar, um item recortado podia ser colado de novo (e falhava) e copiar para a própria pasta dava erro. Agora o nome é validado, sobrescrever pede confirmação (padrão "Não"), pastas não são mescladas e copiar na mesma pasta cria "nome copy".
- **Renomear um arquivo aberto** deixava a aba com o caminho antigo: o próximo **Salvar** recriava o arquivo velho ao lado do renomeado. As abas (inclusive as de arquivos dentro de uma pasta renomeada) passam a seguir o novo caminho, com linguagem e realce atualizados (`EditorPane.set_path`).
- **Salvar arquivos** (`src/fileio.py`): a troca por arquivo temporário não preservava as permissões do original, então salvar um script executável **removia o bit de execução** (`0755` virava `0644`), e um link simbólico era substituído por um arquivo comum. O conteúdo também não passava por `fsync`, o que podia deixar o arquivo vazio após uma queda de energia, e a gravação em modo texto traduzia `\n` no Windows (arquivos LF viravam CRLF e CRLF virava `\r\r\n`). Agora o salvamento é atômico, em bytes, preserva modo e dono, segue links simbólicos, e cai para a gravação direta se o renomear for impossível. O mesmo vale para arquivos gigantes.
- **`doctor.py`** passou a usar o mesmo catálogo de dependências (incluindo PyInstaller e as bibliotecas de mídia), sem importar pacotes opcionais, e os comandos `pip install` sugeridos agora vêm entre aspas (`pip install pkg>=1.0` sem aspas redireciona a saída no shell). A contagem de idiomas incluía o `.translate_manifest.json` (15 em vez de 14).
- **A aba de dependências do Gerenciador de Pacotes podia travar** quando `python-mpv` ou `python-vlc` estavam instalados sem a biblioteca nativa: a checagem importava o módulo e só tratava `ImportError`, mas o erro real é `OSError`/`NotImplementedError`. A checagem agora não importa nada (`find_spec` e metadados). **"Instalar todas ausentes" não instala mais mpv nem VLC** (eram instalados mesmo sem libmpv/VLC); eles só são instalados individualmente, e só se a biblioteca do sistema existir, com instruções por plataforma quando faltar.
- O PyInstaller passou a constar entre as dependências do Gerenciador de Pacotes; antes a falta só era notada ao rodar o `package_codis.py`.
- `wiki/builds.md`: corrigido o padrão do `package_codis.py` (`--onefile`) e atualizada a lista de extras de desenvolvimento.
- **Wizard de primeiro uso:** em temas claros os cartões e a barra lateral tinham contraste insuficiente (texto escuro sobre a barra de atividades escura); agora usam um fundo com contraste adequado. Trocar o tema agora recolore a janela inteira, a rolagem com o mouse passou a funcionar no Linux, **Enter** e **Alt+setas** navegam entre os passos, a janela respeita o zoom do sistema e o preview da fonte deixou de ficar centralizado.
- **Modos standalone e tela inicial:** o idioma da configuração nem sempre era aplicado (a interface abria em português), e faltavam a proteção de threads do Tk, o ajuste de DPI no Windows e a escala da interface. Agora o `_bootstrap` aplica todos eles; o ajuste de DPI foi para `src/dpi.py`, compartilhado com o editor.
- **`--scratch`** falhava ao abrir (o construtor do painel não recebe a configuração). **`--color-picker`** usava um nome de classe incorreto e podia abrir fora da tela; ele e **`--accessibility`** agora abrem sobre uma janela-pai visível, já que um diálogo filho de uma janela oculta pode não aparecer em alguns sistemas.
- **Abrir ferramentas pela tela inicial a partir do código-fonte** falhava quando o diretório atual não era a raiz do projeto (`python -m src` não achava o pacote); `spawn_codis` agora ajusta o `PYTHONPATH`. Os processos de `xdg-open`/`open` passaram a ser recolhidos.
- **Instalação com `pip`:** o pacote não incluía `run.py` nem `src/locales/*.json`, e o comando `codis` não iniciava. `pyproject.toml` e `setup.py` corrigidos.
- **Executável (PyInstaller):** `src.ui.toolbox_panels` só é citado por nome no modo standalone e ficava fora do binário (Codificadores, Geradores, Visualizador hex e Servidor local). O empacotador agora usa `--collect-submodules src`, e o smoke test do CI abre também `--home`, `--encode` e `--scratch`.
- **Gerenciador de Plugins aberto pela tela inicial** tentava ativar o plugin sem editor; agora o plugin só fica instalado e ativa quando o editor abrir.
- **Terminal pela tela inicial (Windows):** o shell herdava `stdin` em `NUL` e fechava logo após o prompt. O ConPTY agora define os handles padrão e `spawn_codis` só redireciona o `stdin` fora do Windows.
- **Desativar um plugin** agora remove também eventos, comandos, atalhos, menus, painéis, itens de status, temas, linguagens, formatadores, seções de configuração, observadores e canais; antes a desativação limpava apenas timers e storage.
- **ZIP de plugin:** entradas com caminho fora da pasta de destino (`../`) eram extraídas ao carregar um `.zip` já instalado; agora são recusadas, e o tamanho é conferido durante a leitura.
- **Plugin bloqueado** carregava sem confirmação quando não havia callback; `activate()` que falhava deixava registros para trás; um erro em handler de `plugin_loaded` marcava o plugin como falho.
- **Instalação** apagava a versão anterior antes de validar a nova, e ignorava o id informado para arquivos `.py`.
- **Loja de plugins:** o plugin era instalado e ativado numa thread de fundo, o que criava widgets fora da thread da interface e abria diálogos nela. Agora só o download roda em segundo plano.
- **Timers** (`set_timeout`, `set_interval`, `debounce`) chamavam o plugin fora da thread da interface.
- **Eventos:** remover um handler durante o disparo (`once`, `off`) fazia pular o seguinte; um handler com erro interrompia os demais.
- **`watch_config`** não era acionado; **clipboard** e **`get_all_editors`** dependiam de métodos que o editor ainda não tinha; **`OutputChannel`** não aparecia no painel Output.
- **`get_workspace_files(exclude=...)`** não excluía pastas inteiras e percorria `node_modules` e `.git`.
- **`add_settings_section`** duplicava entradas a cada ativação; o storage podia deixar JSON pela metade.
- **Plugins isolados:** o processo era encerrado após 30 s sem mensagens, não recebia eventos, não terminava com o Codis e o plugin chegava a ser executado também no processo principal. O executável congelado agora chama `multiprocessing.freeze_support()`.
- Docstrings e termos revisados em `plugins/api.py`, `theme/manager.py` e outros.
- **LSP, `initialize` com erro:** quando o servidor respondia ao `initialize` com erro, o callback recebia `None` e `_on_initialized` falhava com `AttributeError`. Agora o servidor é encerrado com um aviso no log e o cliente desiste após 3 falhas seguidas, em vez de reiniciar em laço.
- **LSP, reinício de servidor:** depois que um servidor caía, o estado da sessão anterior (`_initialized`, capabilities, fila e documentos abertos) permanecia, e pedidos seguiam ao processo novo antes do `initialize`. O estado agora é zerado a cada partida, e os documentos abertos antes são reabertos com o texto atual na primeira alteração.
- **LSP, durante a inicialização:** o texto digitado enquanto o servidor subia era descartado e o servidor abria o arquivo com o conteúdo antigo; `didClose` nesse intervalo deixava o `didOpen` na fila, e `didSave`/`didClose` podiam ser enviados para arquivos que nunca foram abertos.
- **LSP e DAP, thread leitora:** uma mensagem malformada do servidor encerrava a thread leitora em silêncio e o recurso parava de responder. Mensagens inválidas, `params` nulo, `diagnostics` inválido e falhas dentro de callbacks agora são registrados no log e ignorados.
- **LSP, pedidos do servidor sem resposta:** pedidos que o Codis não implementa (por exemplo `workspace/codeLens/refresh`) agora recebem erro `-32601`, em vez de deixar o servidor esperando.
- **Assistente de IA:** definição duplicada de `_on_enter` removida em `iaspace.py`.
- **Lixeira:** `shutil.rmtree(onerror=)` foi trocado por `onexc=`, já que `onerror` está obsoleto desde o Python 3.12.
- **Testes no Windows:** `test_launcher` exigia `stdin` redirecionado em `spawn_codis` (o código só o faz fora do Windows, de propósito) e dois testes comparavam caminhos com `/` em vez de `str(Path(...))`.
- Código morto removido em `color_preview.py` e `_pane_lsp.py`; anotação de tipo corrigida em `inlay_hints.py`.
- **Abrir o Codis com plugins instalados podia falhar:** `PluginPanel` chamava `_on_cards_configure`, método que mudou em uma refatoração (`AttributeError` ao montar a barra lateral).
- **Painel Git:** `stash` (salvar, aplicar, restaurar, remover) e outras ações chamavam `GitPanel._set_status`, que não estava definido, e levantavam `AttributeError` depois de executar.
- **Loja de plugins:** o plugin baixado era instalado com o nome do arquivo temporário (sufixo aleatório), então não aparecia como instalado e cada instalação criava uma pasta nova; agora usa o id do plugin (validado contra caracteres que escapariam da pasta de plugins).
- **Loja de plugins:** `set_repo` apagava a barra inicial de caminhos absolutos no Linux e no macOS, então um índice local só funcionava com caminho relativo.
- **Loja de plugins:** o README ou a lista chegando depois de o painel ser fechado levantava `TclError: invalid command name`.
- **Plugins:** `clear_timer` chamado de dentro do próprio callback de um `set_interval` não parava o intervalo.
- **Nova Janela:** o item do menu congelava a janela atual até a nova fechar (`with subprocess.Popen(...)` espera o processo terminar).
- **Documentação:** a página inicial (`docs/index.html`) exibia sempre `v1.0.0`, porque o gerador de docs não a regerava; agora a versão dela é atualizada junto com o restante. A tabela de versões suportadas do `SECURITY.md` não exige mais edição a cada release.
- **Streaming dos providers de IA:** os tratadores de linha (Anthropic, OpenAI-compatível e Ollama) eram funções aninhadas em laço, com `pylint: disable` escondendo a captura de variável do laço, e duas cópias idênticas. Viraram fábricas no módulo, com testes.
- **Testes:** quatro asserções com `... or True` viraram verificações reais; uma delas mostrou que a expectativa estava incorreta.
- **Código duplicado:** a classe `_PermissionsPanel` aparecia duas vezes em `approval_gate.py` (cerca de 170 linhas); oito listas de pastas ignoradas divergiam entre busca, estatísticas, TODOs e IA e viraram `SKIP_DIRS` em `constants.py`; as listas de tokens semânticos do LSP e as palavras-chave Python do minimap passaram a reutilizar as definições existentes.
- **Atualizador - assets errados:** o modo ZIP ignorava o `*-source.zip` e podia instalar o zip do executável por cima do código; o modo executável procurava um arquivo `.exe` solto (o pipeline publica `.tar.gz`/`.zip`) e, fora do Windows, aceitava qualquer asset. Agora só o asset da plataforma e o ZIP de código-fonte são usados.
- **Atualizador - janela:** os botões ficavam fora da área visível (janela fixa de 640x520 para um conteúdo de ~800 px) e o diálogo trocava o tema ttk de todo o app para `clam`. A janela agora é redimensionável com tamanho mínimo e os botões ficam sempre visíveis; a barra de progresso é própria.
- **Atualizador - outros:** `1.0` e `1.0.0` eram tratadas como versões diferentes; o tamanho do download aparecia truncado (`1.5 MB` virava `1.0 MB`); o executável reiniciava passando o próprio caminho duas vezes; no executável empacotado eram oferecidos modos que gravariam numa pasta temporária.
- **Código morto removido:** `_oval` (`k_ui`), `_set_bg_recursive` (`settings_editor`) e `_lighten` (`wizard`); o painel de plugins passou a usar `bg_recursive` já existente.
- **Gerenciador Pip:** todos os venvs que compartilhavam o mesmo Python base apareciam como "ativos", porque a comparação seguia o link simbólico do interpretador. Venvs com o mesmo nome em projetos diferentes agora aparecem como `projeto/nome` no seletor.
- **Gerenciador Pip:** pacotes instalados no venv adotado ficam importáveis sem reiniciar (caches de import são invalidados ao fim do pip).
- **Abrir e usar arquivos grandes travava a interface:** o gutter consultava o Tk linha por linha até o fim do arquivo a cada redesenho (900 mil chamadas em um arquivo de 21 MB), o folding relia o documento inteiro a cada pausa na digitação, o complexity lens fazia `ast.parse` do arquivo todo, o sticky scroll continuava atualizando depois de desligado, o autocompletar indexava o arquivo inteiro e as dicas inteligentes rodavam todos os detectores. Um arquivo de 21 MB passou de 3,2 s para 0,12 s para abrir, com a maior pausa do laço de eventos indo de 3,1 s para 44 ms, e digitar em um de 45 MB deixou de pausar a interface por mais de 30 ms. A sanitização de exibição também deixou de reconstruir o texto inteiro quando não há linha longa, e o texto bruto é liberado logo após a decodificação.
- **Modo gigante, edição:** inserir ou apagar uma linha na janela deslocava as linhas seguintes de forma incorreta ao salvar, porque as edições eram guardadas por posição. Linhas exibidas truncadas ou sem caracteres invisíveis eram gravadas assim no arquivo; agora só o que o usuário alterou é gravado. Salvar duas vezes seguidas podia descartar a edição da primeira, e a numeração do gutter e a posição na barra de status mostravam a linha dentro da janela. Em CRLF o arquivo era regravado com LF, porque o tipo de quebra era deduzido só dos primeiros bytes.
- **Modo gigante, salvamento no Windows:** o arquivo mapeado em memória impedia a substituição do original; o mmap agora é solto antes e o arquivo é reaberto e reindexado depois. A thread de indexação também deixou de chamar o Tk diretamente.

### Modificado

- **Documentação:** o `README.md` passou de 364 para cerca de 120 linhas e aponta para a wiki em vez de repetir os guias (o chat, por exemplo, estava defasado em relação ao `wiki/chat.md`); o `ROADMAP.md` deixou de listar o que já existe (Code Actions via LSP, loja de plugins, agente com aprovação, arquivos grandes); o `CONTRIBUTING.md` passou a usar os alvos do `Makefile`; o `SECURITY.md` ganhou o modelo de segurança do terminal Python interno; o `doctor.py` entrou no `wiki/troubleshooting.md`; e números que envelheciam (testes, chaves de tradução) saíram dos textos ou foram refeitos a partir da coleta real do pytest no inventário de `wiki/testes.md`.
- **Verificação de plugins:** além de imports, pega `eval`, `exec`, `__import__` e acesso a atributos internos, em todos os arquivos do plugin, e o hash de confiança cobre o plugin inteiro. Continua sendo um aviso, não uma sandbox.
- **`min_codis`, `api_version` e `dependencies`** passam a ser aplicados no carregamento, com ordem de carga e detecção de ciclo.
- **`get_config`/`set_config`** não expõem credenciais nem chaves `plugin_*` e `updater_url`.
- Atalhos de plugin não substituem mais os do Codis (`add="+"`), e `when` também vale para atalhos com id de comando.
- Plugin isolado que não consegue iniciar é recusado, em vez de carregar no processo principal.
- Títulos da documentação sem emojis; `wiki/plugins.md` reescrito conforme o código.
- **Framing LSP/DAP (`src/lsp/framing.py`):** o parser e o codificador de mensagens `Content-Length` existiam em cópia no cliente LSP e no cliente DAP. Agora ambos usam `FrameDecoder` e `encode_frame`, e o DAP passa a ter o mesmo limite de tamanho de mensagem do LSP.
- **Providers de IA:** o laço de chamadas de ferramenta, idêntico no OpenAI e no OpenAI-compatível, virou `_openai_chat_loop`; o tratador de streaming do Gemini virou fábrica, como os de Anthropic, OpenAI e Ollama; as seis cópias de `threading.Thread(...).start()` viraram `BaseProvider._spawn`.
- **`_get_schema` (settings):** a função de 2240 linhas foi dividida em 24 funções, uma por categoria (`_schema_editor`, `_schema_lint`...), com os mesmos itens na mesma ordem.
- **`_define_themes` (temas):** a função de 920 linhas virou uma função por tema mais a tupla `_BUILTIN_THEMES`, cuja ordem é a do menu de temas. O `CONTRIBUTING.md` descreve o novo formato. O docstring também estava sem a linha de resumo.
- **Tratamento de erro:** 201 blocos `try/except X: pass` viraram `with contextlib.suppress(X):`; os três `except Exception` que apenas ignoravam o erro foram estreitados (`tk.TclError`, erros de rede, erros de laço encerrado); os imports foram reordenados onde o lint pedia.
- **Lint:** `SIM102`, `SIM117`, `B007` e `B008` corrigidos em `src/`.
- **Atualizador:** os modos oferecidos seguem o tipo de instalação (executável: só a troca do executável; código-fonte: inteligente, ZIP, reinstalar e forçar). A troca do executável é feita por renomeação, com retorno ao anterior se falhar, sem script `.bat`; os restos (`.old`) são removidos na próxima partida. Um único `UpdateManager.from_config` respeita `updater_url` e `github_token` na verificação automática e no diálogo.
- **Duplicações removidas:** sete formatadores de tamanho de arquivo viraram `format_size`; cinco conversores `hex -> rgb`, quatro misturas de cor e duas `_lighten` viraram `theme/colors.py`; `same_file` é compartilhado por `pyexec` e `venv_runtime`; sete métodos de pedido por posição do cliente LSP usam um único `_position_request`; `lsp_incoming_calls`/`lsp_outgoing_calls`, `add_recent_file`/`add_recent_folder`, e o `_extract_json` repetido em `lint/manager.py` foram unificados; `_show_local`/`_show_local2` viraram uma função.
- **Código:** docstrings que apenas repetiam o nome da função foram simplificadas; nove usos de `__import__(...)` e doze imports locais repetidos viraram imports normais; diretivas `noqa` sem efeito foram removidas; as mensagens genéricas de log (`Suppressed error`) agora dizem em qual função o erro foi ignorado.
- **Origem do ambiente (maior prioridade primeiro):** `--no-venv`, `--venv`, `CODIS_VENV`, escolha salva no Gerenciador Pip, venv ativado no shell. No executável o shell ativado é detectado pelo `PATH`, porque o PyInstaller remove `VIRTUAL_ENV` na inicialização.
- **Code runner:** o runner de Python resolve o interpretador na hora da execução e segue o venv adotado.
- **LSP:** a busca do Python que tem `pylsp`/`pyright`/`jedi` considera o venv adotado e é refeita quando o ambiente muda.
- **Reiniciar / nova janela:** mantêm o `--venv` passado na linha de comando.

- **Atalhos de teclado:** esquema reorganizado em três famílias (`Ctrl+letra` para edição, `Ctrl+Shift+letra` para painéis, `Ctrl+Alt+letra` para ferramentas). Cada combinação tem uma única ação e todo rótulo exibido em menus, Activity Bar e na Referência de Atalhos tem binding real. Painéis ganharam `Ctrl+Shift+E/G/D/X/B/M/O`; Chat passou a `Ctrl+Alt+L`, Sticky Note a `Ctrl+Alt+S`, Macro Toolbar a `Ctrl+Alt+R`, Gerenciador de Processos a `Ctrl+Alt+X` e Modo Zen a `Ctrl+Alt+Z`; `Ctrl+F12` vai para a implementação e `Ctrl+.` abre as ações de código. Saíram `Ctrl+Shift+A/U/L` do editor (colidiam com atalhos globais) e o atalho do Zen Player (colidia com o Pomodoro). `tests/test_shortcut_scheme.py` impede novas colisões.
- **Documentação:** `wiki/atalhos.md` reescrito e avisos de divergência removidos das demais páginas.
- **README:** reduzido ao essencial (o restante já está na wiki) e disponível nos 14 idiomas da interface em `.github/readmes/`.

### Removido

- Eventos `terminal_line`, `selection_change` e `fold_change`, que o editor não emitia.
- `register_decorator` virou aviso de obsolescência (não tinha efeito prático).

### Segurança

- Nomes da biblioteca padrão e o pacote `src` do Codis nunca são sobrescritos por módulos do venv.
- Se o Python do venv for de outra versão menor que o embutido, os módulos dele **não** são carregados no processo (extensões compiladas incompatíveis); só o ambiente dos subprocessos muda.

### Testes

- `tests/test_lsp_framing.py` (framing em qualquer ponto de corte, cabeçalhos extras, JSON inválido, limite de tamanho) e novos casos em `tests/test_provider_streaming.py` (laço de ferramentas, limite de rodadas, erro de conexão, cancelamento).

### Conhecido

- `add_gutter_icon` e `add_inlay_hint` ainda dependem de suporte do editor.
- Provedores de símbolos e de ações de código são registrados, mas ainda não alimentam o esboço nem o LSP.

## [1.0.1]

Correções de segurança apontadas pelo CodeQL e ajustes de CI.

### Adicionado

- **Documentação:** página [Previews](wiki/previews.md) com um tour visual do editor, painel por painel, e a pasta `docs/img/previews/` para as capturas (com checklist de nomes e o script `tools/check_previews.py` que lista as que faltam).

### Modificado

- **LSP:** o `clientInfo` enviado aos servidores passa a informar a versão real do Codis (`APP_VERSION`) em vez de um valor fixo.

### Corrigido

- **CI:** a análise CodeQL falhava na extração Python (`NotADirectoryError: 'run.py'`) porque `paths` do `codeql.yml` listava um arquivo; agora lista só diretórios (`src`).
- **CI:** a sincronização da wiki deixa de quebrar o workflow de documentação quando a GitHub Wiki ainda não foi inicializada; o passo é ignorado com um aviso explicando como criá-la.

### Segurança

- **Terminal:** expressões regulares das sequências DCS/SOS/PM/APC reescritas em tempo linear, eliminando o backtracking exponencial (ReDoS) com entrada maliciosa.
- **Chat:** conexões IRC, MQTT, XMPP e a sonda de servidor exigem no mínimo TLS 1.2.
- **Preview/Render:** `<script>`, `<style>` e `<head>` agora são removidos mesmo com fechamento do tipo `</script >`; o sticky scroll reconhece tags HTML em maiúsculas.
- **Zen Media:** a detecção de links do YouTube compara o host da URL em vez de uma substring (`evil.com/?youtube.com` não é mais aceito).
- **Navegador Remoto:** o cache local de arquivos remotos usa SHA-256 no lugar de SHA-1.

## [1.0.0]

Primeira versão pública e completamente floss.

### Adicionado

- **Editor:** 25 linguagens com highlight (48 reconhecidas por extensão), autocomplete e sugestões contextuais, snippets, Vim Mode, minimap, multi-cursor, seleção inteligente, code folding, LSP e DAP.
- **Interface:** 21 temas, K-UI (engine cósmica animada), 15+ painéis, Activity Bar responsiva, 14 idiomas.
- **IA:** Anthropic (Claude), OpenAI, OpenAI-compatível, Gemini, Ollama e GGUF local; modos Perguntar, Editar e Agente; skills, checkpoints e diff interativo.
- **SQL Studio:** SQLite, PostgreSQL, MySQL e DuckDB.
- **KDocs:** documentação nativa para 27 linguagens.
- **Git:** stage, commit, push/pull, branches, diff visual, blame inline e autenticação integrada.
- **Colaboração e chat:** edição colaborativa em tempo real; chat com IRC, Matrix, Slack, Discord, Mattermost, Telegram, XMPP, MQTT e WebSocket.
- **Navegador Remoto:** SSH/SFTP, FTP/FTPS e WebDAV.
- **Ferramentas:** terminal integrado, Paint, Preview Web, REST Client, Regex Playground, Gerenciador de Tarefas, lixeira por projeto.
- **Plugins:** API com eventos, sandbox estática e execução isolada em processo separado.
- **Distribuição:** empacotamento com PyInstaller para Linux, Windows e macOS e atualizador integrado.

## [0 -> 0.9]
- Inicio do projeto: 01/2025
- Betas fechados e desenvolvimento privado.