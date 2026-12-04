# Roadmap - Codis

Este documento descreve a direção de desenvolvimento do Codis. As prioridades são orientativas e podem mudar conforme o feedback da comunidade.

> **Nota:** Este projeto é mantido por uma pessoa em tempo livre. Não há datas fixas de entrega.

---

## Filosofia

O Codis segue alguns princípios que guiam o que entra no roadmap:

- **Python puro** - nenhuma dependência de Electron, Node.js ou runtimes externos
- **"Leve" por padrão** - recursos pesados são opcionais e não consomem recursos até serem ativados
- **Extensível** - qualquer funcionalidade que puder ser feita como plugin, deve ser feita como plugin primeiro
- **Acessível** - suporte a leitores de tela, navegação por teclado e modos de alto contraste são requisitos, não extras

---

## Estado Atual - v<!--v-->1.1.0<!--/v-->

A versão <!--v-->1.1.0<!--/v--> representa o editor completo como base sólida:

- Editor com 48 linguagens reconhecidas (25 com highlight de sintaxe), LSP, Git, Vim Mode, minimap, multi-cursor
- Assistente de IA multi-provedor (Anthropic, OpenAI, OpenAI-compatível, Gemini, Ollama, GGUF)
- SQL Studio integrado (SQLite, PostgreSQL, MySQL, DuckDB)
- K-UI holográfico com nebulosas, auroras e sistema solar de arquivos
- Sistema de plugins com sandbox estática e API de eventos
- KDocs - documentação nativa para 27 linguagens
- Terminal integrado com Python interno (REPL dentro do próprio processo do Codis)
- Importação de temas, snippets e linguagens de extensões do VS Code, Sublime, JetBrains, Emacs, Eclipse, Pulsar, Notepad++, Geany, Kate, gedit, Helix e outros (o código só roda se você liberar, com confirmação expressa e permissões por extensão: processos, arquivos, módulos nativos, ambiente ou sem isolamento)
- Plugins com loja integrada ao painel, Git com rebase interativo, arquivos muito grandes com buffer virtual
- 21 temas built-in, 14 idiomas de interface, 41 modos standalone
- Suíte de testes automatizada (headless e com display) e CI/CD completo

---

## Próximas Direções

As áreas abaixo estão no radar para versões futuras. A ordem não implica prioridade absoluta.
Muitas das funções abaixo já existem e funcionam no Codis, \
sendo sua inserção aqui um planejamento para adicionar ainda mais suporte a recursos e não uma nova feature.

### Editor e LSP

- Suporte a múltiplos language servers simultâneos por arquivo
- Semantic tokens para highlighting baseado em semântica real
- Bracket pair colorização por profundidade de escopo

### Interface e UX

- Layouts salvos de painéis (workspaces de layout personalizados)
- Modo de foco por arquivo com ocultação automática de painéis
- Drag-and-drop de arquivos da árvore para o editor
- Pré-visualização de imagem inline no explorador de arquivos

### IA

- Histórico de conversas persistido por projeto
- Modo agente com planejamento de várias etapas (hoje as ferramentas já pedem aprovação antes de agir)
- Embeddings locais para contexto semântico do projeto
- Provedores dedicados para Mistral, Cohere e DeepSeek (hoje já funcionam pelo provedor OpenAI-compatível)

### Git e Colaboração

- Git log visual com grafo de branches
- Cherry-pick via interface gráfica (o rebase interativo já existe)
- Suporte a submódulos Git

### Plugins e Extensibilidade

- API de language server customizado via plugin
- Sistema de temas com herança e variáveis CSS-style
- Arquivos gigantes: busca e substituição sobre o mmap (hoje só a janela exibida é pesquisada) e realce de sintaxe só na janela visível
- Extensões que rodam código: ampliar o subconjunto da API `vscode` e `sublime` e refinar as permissões por extensão (acesso a arquivos por pasta e permissão de rede, que hoje não é restringida)
- Importação de extensões: realce com gramáticas Tree-sitter, temas de ícones e esquemas Neovim montados por paleta

### Performance e Estabilidade

- Edição de arquivos binários (o visualizador hex já existe, somente leitura)
- Perfil de inicialização com carregamento lazy de painéis

Já entregues e retiradas desta lista: Code Actions via LSP, loja de plugins no painel de Plugins, agente de IA com ferramentas supervisionadas por aprovação e suporte a arquivos muito grandes. O histórico está no [CHANGELOG](CHANGELOG.md).

---

## Como Influenciar o Roadmap

A melhor forma de influenciar o que entra no Codis é:

1. **Abrir uma Feature Request** - [→ Nova issue de feature](https://github.com/KillovSky/Codis/issues/new?template=feature_request.yml)
2. **Participar das Discussões** - [→ Discussions](https://github.com/KillovSky/Codis/discussions)
3. **Enviar um Pull Request** - veja o [Guia de Contribuição](CONTRIBUTING.md)
4. **Criar um plugin** - se a funcionalidade couber num plugin, é a via mais rápida

Features implementadas como plugins pela comunidade podem eventualmente ser promovidas ao núcleo do editor.

---

*Última atualização: v<!--v-->1.1.0<!--/v-->*
