# Política de Segurança - Codis

Este documento descreve como reportar vulnerabilidades de segurança e como o projeto as trata.

---

## Versões Suportadas

| Versão | Suporte de Segurança |
|---|---|
| Versão estável mais recente | Ativa - patches enviados assim que possível |
| Versões anteriores | Atualize para a mais recente (as correções de segurança só entram nela) |
| Forks, distribuições não oficiais, versões modificadas | Fora do escopo deste repositório |

---

## Como Reportar uma Vulnerabilidade

> **Não abra issues públicas para vulnerabilidades de segurança.**  
> Issues públicas expõem usuários antes que haja uma correção disponível.

### Canal preferencial

Use o **GitHub Private Security Advisories**:

1. Acesse [Security → Advisories](https://github.com/KillovSky/Codis/security/advisories)
2. Clique em **"Report a vulnerability"**
3. Preencha o formulário - a conversa fica privada entre você e o maintainer

### Alternativa

Contato direto pelos links no perfil [@KillovSky](https://github.com/KillovSky).

---

## O que Incluir no Relatório

| Campo | Descrição |
|---|---|
| **Descrição** | Qual é a vulnerabilidade e como ela funciona |
| **Impacto** | O que um atacante pode fazer com ela |
| **Passos de reprodução** | Sequência mínima e reproduzível |
| **Versão afetada** | Versão do Codis e do Python |
| **Prova de conceito** | Código, script ou screenshot (se possível) |
| **Correção sugerida** | Opcional, mas muito bem-vinda |

---

## Escopo

### Em escopo

- Execução de código arbitrário via plugins sem confirmação do usuário
- Exfiltração de dados - credentials, tokens, chaves de API armazenadas
- Corrupção de arquivos do usuário causada por bug no editor
- Path traversal / directory traversal em operações de arquivo
- Bypass do sistema de confiança de plugins (`trusted_plugins.json`)
- Injeção de comandos via inputs do usuário que chegam a `subprocess`
- Credenciais Git expostas em logs, estado compartilhado ou transmissões inseguras
- XSS ou injeção no render de Markdown/HTML interno
- Credenciais de banco de dados expostas via SQL Studio
- Código executado no terminal Python interno sem ação deliberada do usuário (por plugin, ferramenta de IA ou conteúdo aberto no editor)
- Execução de código, escrita fora da pasta de destino ou travamento da interface a partir de uma extensão importada de outro editor

### Fora do escopo

- Bugs funcionais sem impacto de segurança → [Issue normal](https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml)
- Vulnerabilidades em dependências externas → reporte diretamente a elas
- Problemas em forks e distribuições de terceiros
- Vulnerabilidades que exigem acesso físico ao dispositivo do usuário
- Ataques de engenharia social fora do código

---

## Processo de Resposta

| Etapa | Prazo estimado |
|---|---|
| Confirmação de recebimento | ~1 semana |
| Avaliação inicial de severidade | ~5 dias após confirmação |
| Desenvolvimento de correção | Depende da complexidade |
| Lançamento do patch | Após validação |
| Publicação do advisory | Após o patch estar disponível |

> O projeto é mantido por uma única pessoa no tempo livre disponível. Os prazos são estimativas de boa-fé.

---

## Modelo de Segurança do Sistema de Plugins

O Codis executa código Python de plugins instalados pelo usuário. Isso é **intencional** - plugins são extensões Python nativas com acesso ao processo.

### Mitigações implementadas

- **Análise estática na instalação** - o `PluginLoader` executa análise AST de importações e chamadas suspeitas antes de ativar um plugin novo
- **Sistema de confiança** - `trusted_plugins.json` registra plugins verificados; plugins não listados passam por confirmação do usuário antes de carregar
- **Sandboxing de API** - a `PluginAPI` expõe apenas as interfaces necessárias; plugins não têm acesso direto a `ConfigManager`, credenciais Git ou providers de IA por padrão
- **Escrita atômica** - saves usam `tmp + rename`; plugins não podem corromper arquivos via race condition na API exposta

### Modelo de segurança do SQL Studio

- Senhas de conexão são armazenadas com codificação base64 em `~/.codis/sql_connections.json` - proteção básica contra exposição acidental em logs, não criptografia robusta
- Conexões SQLite usam `check_same_thread=False` com lock explícito para serialização de acesso concorrente
- Credenciais nunca aparecem em logs ou na interface

### Modelo de segurança das extensões de outros editores

A importação de extensões de outros editores (`src/extcompat/`: VS Code, Zed, Vim/Neovim, Sublime Text, JetBrains, Eclipse, Emacs, Pulsar/Atom, Brackets, IDLE e Thonny) **só lê dados** declarativos: temas, snippets, linguagens e gramáticas. Por padrão, nenhum JavaScript, Python, Elisp, Java, WASM, Lua ou Vimscript da extensão é executado; a exceção opcional está na seção seguinte.

- **Extração segura** - `.vsix`, `.zip`, `.jar`, `.sublime-package` e `.tar` são extraídos recusando caminhos que escapam da pasta de destino e ignorando links simbólicos (em `.tar`, qualquer coisa que não seja arquivo ou pasta); há limite de quantidade de arquivos e de tamanho descompactado (medido durante a gravação, não pelo tamanho declarado)
- **Gramáticas de terceiros** - o realce roda na thread da interface, então padrões com risco de backtracking explosivo (quantificador sobre grupo já quantificado), longos demais ou que o Python não compila são descartados, e trechos `begin`/`end` têm tamanho máximo
- **Rede só sob demanda** - a busca e o download em catálogos (Open VSX, JetBrains, Pulsar, MELPA, GitHub) só acontecem quando o usuário pede. Só HTTPS, só os hosts de cada catálogo (também nos redirecionamentos; o Open VSX, por exemplo, serve os arquivos de `openvsx.eclipsecontent.org`), limite de tamanho e prazo total; identificadores de repositório, pacote e ramo são validados antes de montar a URL. A verificação de certificado nunca é desligada: se o Python falha, tenta-se `certifi` e o `curl` do sistema
- **Leitores sem avaliação** - os formatos com linguagem própria (YAML do Sublime, CSON e LESS do Pulsar, Elisp do Emacs) passam por analisadores mínimos, com limite de profundidade, que só produzem dados. O tema do Thonny vem da árvore sintática (`ast`), sem importar o arquivo. XML que declara entidades é recusado (exceto as sintaxes do Kate e do GtkSourceView, cujas entidades simples são expandidas pelo próprio Codis, sem aninhamento e com limite de tamanho), e `.jar` é lido como zip, sem carregar classes. A leitura heurística de formatos desconhecidos só procura cores em texto
- **Efeito limitado** - uma extensão só registra temas, snippets e linguagens, tudo desfeito ao desativar; ela não recebe a `PluginAPI` nem acesso a configurações
- **Sem confiança no conteúdo** - mesmo sem executar código, instale extensões apenas de fontes que você conhece; um tema ou snippet é dado, mas um snippet pode inserir texto indesejado no seu código

### Execução opcional de código

Desligada por padrão, só para extensões do VS Code (Node) e plugins do Sublime Text (Python), e **fora do modelo acima**: com ela, o código da extensão roda de fato, em outro processo.

- **Duas confirmações expressas.** A geral (três declarações e a frase `ASSUMO O RISCO`) e uma por extensão (declarações e uma frase que cresce com o risco das permissões marcadas), esta atrelada ao SHA-256 do conteúdo. O Codis refaz o hash antes de cada início de processo; arquivo alterado invalida a confirmação.
- **Nada na abertura.** O Codis só recoloca os comandos na paleta; o processo sobe quando o usuário usa um comando.
- **Runtime externo.** `node` ou `python` do sistema (ou o escolhido pelo usuário), sem shell, com ambiente reduzido (sem credenciais, `HOME` na pasta de dados da extensão).
- **Isolamento básico.** Sem permissões extras, o Node roda com o modelo de permissões (leitura na pasta da extensão, gravação só na pasta de dados, sem `child_process`) e o Python em modo isolado com gancho de auditoria (sem subprocessos, `ctypes` ou arquivos fora das pastas permitidas). Isso **reduz acidentes e não impede código malicioso**: a rede não é restringida e há formas de contornar ganchos em processo.
- **Permissões por extensão.** O bloqueio não é mais tudo ou nada: cada extensão pode receber, só para ela, **Processos**, **Arquivos**, **Módulos nativos**, **Variáveis de ambiente** e **Sem isolamento** (tudo isso e sem o modelo de permissões nem o gancho). A escolha é do usuário, caixa por caixa, no diálogo de confirmação, que mostra o que cada uma libera, o que pode dar errado e os arquivos onde o código parece usar a API correspondente. A frase de confirmação acompanha o maior risco marcado (`EXECUTAR`, `ASSUMO O RISCO` ou `SEM ISOLAMENTO`) e as declarações extras só aparecem nos níveis alto e crítico. As permissões ficam presas ao SHA-256 da confirmação: código alterado volta ao zero, e mudar as permissões reinicia o processo. Se o Node instalado não consegue liberar só aquela permissão (versões antigas do modelo de permissões), o diálogo avisa que ela vai rodar sem isolamento de arquivos.
- **Limites.** Mensagens de até 4 MiB, corte de enxurrada, tempo máximo sem sinal e kill do grupo de processos ao parar.
- **Ponte restrita.** O código só enxerga o documento ativo e pode pedir ao Codis: aplicar edições nele, mostrar mensagens, pedir texto ou escolha, ler e escrever a área de transferência e mudar a barra de status.

Relate vulnerabilidades neste recurso como qualquer outra (veja o início deste documento).

## Créditos

Pesquisadores que reportarem vulnerabilidades válidas de forma responsável serão creditados nas notas de release (com permissão) como **Security Researchers**.

---

## Referências

- [OWASP - Secure Coding Practices](https://owasp.org/www-project-secure-coding-practices-quick-reference-guide/)
- [Python Security - subprocess](https://docs.python.org/3/library/subprocess.html#security-considerations)
- [GitHub - Private Security Advisories](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/creating-a-repository-security-advisory)

### Modelo de segurança do terminal Python interno

A opção **Python interno (Codis)** do terminal executa o que o usuário digita **dentro do próprio processo do Codis**, com os mesmos privilégios dele e acesso direto aos objetos em uso (`app`, `root`, `cfg` ...). Isso é **intencional**: é uma ferramenta para inspecionar e alterar o programa em tempo real.

- **Só por ação do usuário** - o REPL aceita apenas o que é digitado na aba (ou enviado pelos comandos *Executar arquivo* e *Executar seleção*). A `PluginAPI` não expõe o terminal e a ferramenta de IA que abre abas de terminal não está ligada ao app, então nenhum deles consegue digitar nele
- **Aviso antes de abrir** - um diálogo explica o risco e exige confirmação; o usuário pode desligar avisos futuros (`terminal_internal_python_warning`)
- **Sem acesso pela rede** - não há porta, socket nem servidor; o único ponto de acesso é a aba do terminal
- **Sem isolamento** - não é sandbox. Quem digita ali pode ler credenciais da configuração, alterar o Codis ou executar qualquer coisa que o Python permita. Não cole nele código de origem desconhecida

### Limitação conhecida (por design)

O sistema de confiança de plugins **não é uma sandbox completa**. Um plugin Python malicioso com permissão do usuário pode fazer qualquer coisa que Python pode fazer. **Instale apenas plugins de fontes confiáveis.**

Veja [wiki/plugins.md](wiki/plugins.md) para detalhes sobre o modelo de segurança e as APIs disponíveis.

---
