"""Tela inicial do Codis: uma área de trabalho com atalhos para o editor e as ferramentas.

Cada atalho abre a ferramenta no próprio processo (o ``--modo`` correspondente de
``src.standalone``), então a tela inicial continua aberta enquanto elas são usadas,
como uma área de trabalho. Abra com ``python run.py --home`` ou escolha
``startup_screen = launcher`` nas configurações para começar sempre por ela.

O módulo separa o que não depende do Tk, que é testável sem janela (catálogo,
busca, ``compute_layout`` e ``launch_args``), do painel, que só desenha e liga eventos.
Os ícones são desenhados no canvas com linhas e formas, para que apareçam iguais em
qualquer sistema, sem depender de fonte de emoji.
"""

from __future__ import annotations

import contextlib
import logging
import math
import threading
import time
import tkinter as tk
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from typing import Any, Protocol

from src import launcher_actions as actions
from src.constants import APP_CODENAME, APP_VERSION, FONT_MONO, FONT_UI
from src.i18n import _t
from src.pyexec import spawn_codis
from src.theme.colors import hex_to_rgb, lighten, mix

logger = logging.getLogger("Codis.Launcher")

# Catálogo


@dataclass(frozen=True)
class AppEntry:
    """Um atalho da tela inicial."""

    key: str
    flag: str
    category: str
    title: str
    desc: str
    color: str
    arg: str = ""
    """Argumento opcional: ``dir``, ``file``, ``two`` (dois arquivos) ou ``any`` (pasta ou arquivo)."""
    action: str = ""
    """Ação própria da tela inicial (``clone``, ``open:<caminho>``...), para atalhos que não são ferramentas."""
    icon: str = ""
    """Chave do ícone, quando diferente de ``key``."""


CATEGORIES: tuple[tuple[str, str], ...] = (
    ("recent", "Recentes"),
    ("quick", "Atalhos"),
    ("dev", "Desenvolvimento"),
    ("media", "Mídia e arte"),
    ("tools", "Utilitários"),
    ("prod", "Produtividade"),
    ("system", "Sistema"),
)

APPS: tuple[AppEntry, ...] = (
    AppEntry("ide", "", "dev", "Codis IDE", "Editor completo com abas, LSP, Git e IA", "#5865f2", "any"),
    AppEntry("git", "--git", "dev", "Git", "Painel Git: status, commits e diffs", "#f05133", "dir"),
    AppEntry("sql", "--sql", "dev", "SQL Studio", "SQLite, PostgreSQL, MySQL e DuckDB", "#0f9d8a"),
    AppEntry("terminal", "--terminal", "dev", "Terminal", "Terminal integrado", "#4c566a", "dir"),
    AppEntry("ssh", "--ssh", "dev", "SSH", "Conexão remota e arquivos", "#2e86c1"),
    AppEntry("pip", "--pip", "dev", "Pacotes Pip", "Pacotes Python e ambientes virtuais", "#3776ab"),
    AppEntry("plugins", "--plugins", "dev", "Plugins", "Instalar e gerenciar plugins", "#8e44ad"),
    AppEntry("flowchart", "--flowchart", "dev", "Fluxograma", "Gera fluxogramas a partir de código Python", "#e67e22", "file"),
    AppEntry("stats", "--stats", "dev", "Estatísticas", "Linhas, arquivos e linguagens do projeto", "#27ae60", "dir"),
    AppEntry("diff", "--diff", "dev", "Diff", "Compara dois arquivos lado a lado", "#c0392b", "two"),
    AppEntry("search", "--search", "dev", "Buscar em arquivos", "Texto ou regex em todo o projeto", "#16a085", "dir"),
    AppEntry("deps", "--deps", "dev", "Dependências", "Grafo de imports de um projeto Python", "#6c5ce7", "dir"),
    AppEntry("serve", "--serve", "dev", "Servidor local", "Serve uma pasta com recarga automática", "#00a8ff", "dir"),
    AppEntry("newproject", "--new-project", "dev", "Novo projeto", "Cria um projeto a partir de um template", "#e17055"),
    AppEntry("player", "--player", "media", "Zen Player", "Player de áudio e vídeo com equalizador", "#e84393"),
    AppEntry("paint", "--paint", "media", "Editor de imagens", "Pintura e edição de imagens", "#ff7a18", "file"),
    AppEntry("color", "--color-picker", "media", "Seletor de cores", "Escolha e converta cores", "#a55eea"),
    AppEntry("render", "--render", "media", "Preview", "HTML, Markdown e SVG renderizados", "#2d98da", "file"),
    AppEntry("regex", "--regex", "tools", "Regex", "Playground de expressões regulares", "#20bf6b"),
    AppEntry("rest", "--rest", "tools", "REST Client", "Teste requisições HTTP", "#0fb9b1"),
    AppEntry("formatter", "--formatter", "tools", "Formatador", "Formata JSON, YAML, TOML e XML", "#4b7bec"),
    AppEntry("snippets", "--snippets", "tools", "Snippets", "Trechos de código reutilizáveis", "#eb3b5a"),
    AppEntry("archive", "--archive", "tools", "Arquivos ZIP", "Explora ZIP, TAR e outros pacotes", "#b8860b", "file"),
    AppEntry("env", "--env", "tools", "Variáveis de ambiente", "Veja e edite variáveis", "#778ca3"),
    AppEntry("encode", "--encode", "tools", "Codificadores", "Base64, URL, HTML, hash e JWT", "#00b894"),
    AppEntry("generate", "--generate", "tools", "Geradores", "UUID, senhas, lorem ipsum e timestamps", "#fd79a8"),
    AppEntry("hex", "--hex", "tools", "Visualizador hex", "Abre qualquer arquivo em hexadecimal", "#636e72", "file"),
    AppEntry("tasks", "--tasks", "prod", "Kanban", "Quadro de tarefas", "#fa8231"),
    AppEntry("todo", "--todo", "prod", "Tarefas", "Lista rápida de afazeres", "#20a35e"),
    AppEntry("scratch", "--scratch", "prod", "Bloco de notas", "Notas em várias abas", "#e0a30b"),
    AppEntry("pomodoro", "--pomodoro", "prod", "Pomodoro", "Foco em ciclos de trabalho e pausa", "#eb4d4b"),
    AppEntry("calendar", "--calendar", "prod", "Calendário", "Eventos e lembretes", "#3867d6"),
    AppEntry("clock", "--clock", "prod", "Relógio", "Alarmes e cronômetro", "#8854d0"),
    AppEntry("time", "--time", "prod", "Tempo de código", "Quanto você programou, por dia e projeto", "#0984e3"),
    AppEntry("calculator", "--calculator", "prod", "Calculadora", "Calculadora científica", "#5f6c7b"),
    AppEntry("processes", "--processes", "system", "Processos", "CPU, memória e processos", "#d9822b"),
    AppEntry("output", "--output", "system", "Output", "Painel de saída e logs", "#4b6584"),
    AppEntry("accessibility", "--accessibility", "system", "Acessibilidade", "Contraste, fonte e daltonismo", "#1b9cfc"),
    AppEntry("trash", "--trash", "system", "Lixeira", "Recupera arquivos apagados do projeto", "#b2bec3", "dir"),
    AppEntry("performance", "--performance", "system", "Desempenho", "Ajusta o modo desempenho do editor", "#fdcb6e"),
    AppEntry("settings", "--settings", "system", "Configurações", "Todas as preferências do Codis", "#74b9ff"),
)

QUICK: tuple[AppEntry, ...] = (
    AppEntry("qa_folder", "", "quick", "Abrir pasta", "Abre uma pasta no editor", "#5865f2", action="open_folder", icon="qa_folder"),
    AppEntry("qa_file", "", "quick", "Abrir arquivo", "Abre um arquivo no editor", "#7289da", action="open_file", icon="qa_file"),
    AppEntry("qa_clone", "", "quick", "Clonar repositório", "Baixa um repositório Git e o abre", "#f05133", action="clone", icon="qa_clone"),
    AppEntry("qa_startup", "", "quick", "Script de inicialização", "Seu startup.py, rodado ao abrir o editor", "#8e44ad", action="startup", icon="qa_startup"),
    AppEntry("qa_plugins", "", "quick", "Pasta de plugins", "Abre a pasta de plugins no sistema", "#a55eea", action="plugins_dir", icon="qa_plugins"),
    AppEntry("qa_config", "", "quick", "Pasta de configuração", "Abre ~/.codis no sistema", "#636e72", action="config_dir", icon="qa_config"),
    AppEntry("qa_docs", "", "quick", "Documentação", "Guias e referência do Codis", "#0984e3", action="docs", icon="qa_docs"),
)
"""Atalhos que não abrem uma ferramenta, mas fazem uma ação."""

DOCK = ("ide", "player", "git", "sql", "terminal")
"""Atalhos fixos na barra de tarefas, até o usuário escolher os dele."""

_BY_KEY = {app.key: app for app in (*APPS, *QUICK)}


def app_by_key(key: str) -> AppEntry:
    """Atalho de chave ``key``."""
    return _BY_KEY[key]


def icon_of(app: AppEntry) -> str:
    """Chave do ícone de ``app``."""
    return app.icon or app.key


def title_of(app: AppEntry) -> str:
    """Nome do atalho no idioma atual."""
    return _t(f"launcher.app.{app.key}.title", app.title)


def desc_of(app: AppEntry) -> str:
    """Descrição do atalho no idioma atual."""
    return _t(f"launcher.app.{app.key}.desc", app.desc)


def category_title(key: str) -> str:
    """Título da categoria no idioma atual."""
    default = dict(CATEGORIES)[key]
    return _t(f"launcher.cat.{key}", default)


def fold(text: str) -> str:
    """Texto sem acentos e em minúsculas, para a busca ignorar ``Calculadora`` x ``calculadora`` x ``calculádora``."""
    stripped = unicodedata.normalize("NFKD", text)
    return "".join(c for c in stripped if not unicodedata.combining(c)).casefold()


def matches(app: AppEntry, query: str) -> bool:
    """``True`` se todas as palavras de ``query`` aparecem no nome, descrição ou chave do atalho."""
    haystack = fold(f"{title_of(app)} {desc_of(app)} {app.key} {app.flag}")
    return all(word in haystack for word in fold(query).split())


def grouped(query: str = "", recents: Sequence[AppEntry] = ()) -> list[tuple[str, list[AppEntry]]]:
    """Atalhos que casam com ``query``, agrupados por categoria (categorias vazias somem).

    ``recents`` são os atalhos de pastas e arquivos recentes, montados pelo painel.
    """
    pool = (*recents, *QUICK, *APPS)
    groups = []
    for key, _title in CATEGORIES:
        items = [a for a in pool if a.category == key and matches(a, query)]
        if items:
            groups.append((key, items))
    return groups


def recent_entry(index: int, kind: str, path: Path) -> AppEntry:
    """Atalho para abrir ``path`` (pasta ou arquivo) no editor."""
    is_dir = kind == "dir"
    return AppEntry(
        f"recent{index}", "", "recent", path.name or str(path), str(path),
        "#2f9e8f" if is_dir else "#3d84c6", action=f"open:{path}", icon="recent_dir" if is_dir else "recent_file",
    )


def launch_args(app: AppEntry, paths: Sequence[str] = ()) -> list[str]:
    """Argumentos do processo que abre ``app``, com arquivos ou pasta opcionais.

    O editor completo usa ``--editor``: assim ele abre mesmo quando a preferência
    ``startup_screen`` manda iniciar pela tela inicial.
    """
    return [app.flag or "--editor", *paths]


# Layout

TILE = 84
CELL_W = 128
CELL_H = 140
PAD_X = 36
TITLE_H = 36
GROUP_GAP = 12
HEADER_H = 78
TASKBAR_H = 60


@dataclass(frozen=True)
class Layout:
    """Posições calculadas da grade."""

    titles: tuple[tuple[str, int, int], ...]
    """``(categoria, x, y)`` de cada título de seção."""
    tiles: tuple[tuple[AppEntry, int, int], ...]
    """``(atalho, centro_x, topo_y)`` de cada azulejo."""
    height: int
    """Altura total do conteúdo, a partir de ``top``."""
    columns: int


def compute_layout(groups: Sequence[tuple[str, Sequence[AppEntry]]], width: int, top: int) -> Layout:
    """Distribui as seções em linhas de azulejos que cabem em ``width``.

    A grade fica centralizada e ocupa o máximo de colunas possível, no mínimo uma.
    """
    columns = max(1, (width - 2 * PAD_X) // CELL_W)
    left = max(PAD_X, (width - columns * CELL_W) // 2)
    titles: list[tuple[str, int, int]] = []
    tiles: list[tuple[AppEntry, int, int]] = []
    y = top
    for category, items in groups:
        titles.append((category, left + 6, y))
        y += TITLE_H
        for index, app in enumerate(items):
            col, row = index % columns, index // columns
            tiles.append((app, left + col * CELL_W + CELL_W // 2, y + row * CELL_H))
        y += math.ceil(len(items) / columns) * CELL_H + GROUP_GAP
    return Layout(tuple(titles), tuple(tiles), y - top, columns)


# Ícones


class DrawingCanvas(Protocol):
    """O que os desenhos de ícone precisam do canvas (permite testar sem Tk)."""

    def create_line(self, *args: Any, **kw: Any) -> Any: ...
    def create_polygon(self, *args: Any, **kw: Any) -> Any: ...
    def create_oval(self, *args: Any, **kw: Any) -> Any: ...
    def create_rectangle(self, *args: Any, **kw: Any) -> Any: ...
    def create_arc(self, *args: Any, **kw: Any) -> Any: ...
    def create_text(self, *args: Any, **kw: Any) -> Any: ...


class Pen:
    """Desenha com coordenadas de -1 a 1 dentro de um quadrado de lado ``size`` centrado em ``(cx, cy)``."""

    def __init__(self, canvas: DrawingCanvas, cx: float, cy: float, size: float, color: str, tags: Sequence[str]) -> None:
        self.canvas = canvas
        self.cx, self.cy = cx, cy
        self.half = size / 2
        self.color = color
        self.tags = tuple(tags)
        self.width = max(2, round(size / 16))

    def _flat(self, points: Sequence[tuple[float, float]]) -> list[float]:
        return [v for x, y in points for v in (self.cx + x * self.half, self.cy + y * self.half)]

    def line(self, points: Sequence[tuple[float, float]], **kw: Any) -> None:
        """Poligonal arredondada."""
        self.canvas.create_line(
            *self._flat(points), fill=self.color, width=self.width, capstyle="round",
            joinstyle="round", tags=self.tags, **kw,
        )

    def polygon(self, points: Sequence[tuple[float, float]], filled: bool = False, **kw: Any) -> None:
        """Polígono, só o contorno ou preenchido."""
        self.canvas.create_polygon(
            *self._flat(points), fill=self.color if filled else "", outline=self.color,
            width=self.width, joinstyle="round", tags=self.tags, **kw,
        )

    def oval(self, box: tuple[float, float, float, float], filled: bool = False) -> None:
        """Elipse inscrita em ``box = (x1, y1, x2, y2)``."""
        self.canvas.create_oval(
            *self._flat([(box[0], box[1]), (box[2], box[3])]),
            fill=self.color if filled else "", outline=self.color, width=self.width, tags=self.tags,
        )

    def rect(self, box: tuple[float, float, float, float], filled: bool = False) -> None:
        """Retângulo ``box = (x1, y1, x2, y2)``."""
        self.canvas.create_rectangle(
            *self._flat([(box[0], box[1]), (box[2], box[3])]),
            fill=self.color if filled else "", outline=self.color, width=self.width, tags=self.tags,
        )

    def arc(self, box: tuple[float, float, float, float], start: float, extent: float) -> None:
        """Arco de elipse (só o traço)."""
        self.canvas.create_arc(
            *self._flat([(box[0], box[1]), (box[2], box[3])]), start=start, extent=extent,
            style="arc", outline=self.color, width=self.width, tags=self.tags,
        )

    def text(self, x: float, y: float, text: str, scale: float = 0.95, mono: bool = False) -> None:
        """Texto centrado em ``(x, y)`` cujo corpo acompanha o tamanho do ícone."""
        family = FONT_MONO if mono else FONT_UI
        self.canvas.create_text(
            self.cx + x * self.half, self.cy + y * self.half, text=text, fill=self.color,
            font=(family, max(8, round(self.half * scale)), "bold"), tags=self.tags,
        )


def _ide(p: Pen) -> None:
    p.line([(-0.35, -0.5), (-0.85, 0), (-0.35, 0.5)])
    p.line([(0.35, -0.5), (0.85, 0), (0.35, 0.5)])
    p.line([(0.18, -0.7), (-0.18, 0.7)])


def _player(p: Pen) -> None:
    p.oval((-0.85, -0.85, 0.85, 0.85))
    p.polygon([(-0.25, -0.45), (-0.25, 0.45), (0.5, 0)], filled=True)


def _git(p: Pen) -> None:
    p.line([(-0.4, -0.7), (-0.4, 0.7)])
    p.line([(0.45, -0.05), (0.45, 0.2), (-0.4, 0.5)])
    for x, y in ((-0.4, -0.7), (-0.4, 0.7), (0.45, -0.2)):
        p.oval((x - 0.17, y - 0.17, x + 0.17, y + 0.17), filled=True)


def _sql(p: Pen) -> None:
    p.oval((-0.65, -0.85, 0.65, -0.4))
    p.line([(-0.65, -0.62), (-0.65, 0.6)])
    p.line([(0.65, -0.62), (0.65, 0.6)])
    p.arc((-0.65, -0.2, 0.65, 0.25), 180, 180)
    p.arc((-0.65, 0.35, 0.65, 0.85), 180, 180)


def _paint(p: Pen) -> None:
    p.oval((-0.85, -0.7, 0.85, 0.7))
    for x, y in ((-0.38, -0.2), (0.0, -0.4), (0.4, -0.12)):
        p.oval((x - 0.12, y - 0.12, x + 0.12, y + 0.12), filled=True)


def _terminal(p: Pen) -> None:
    p.rect((-0.85, -0.65, 0.85, 0.65))
    p.line([(-0.5, -0.25), (-0.15, 0.02), (-0.5, 0.3)])
    p.line([(0.05, 0.32), (0.5, 0.32)])


def _calendar(p: Pen) -> None:
    p.rect((-0.7, -0.6, 0.7, 0.75))
    p.line([(-0.7, -0.2), (0.7, -0.2)])
    p.line([(-0.35, -0.82), (-0.35, -0.45)])
    p.line([(0.35, -0.82), (0.35, -0.45)])
    for x in (-0.35, 0.0, 0.35):
        for y in (0.08, 0.45):
            p.rect((x - 0.06, y - 0.06, x + 0.06, y + 0.06), filled=True)


def _clock(p: Pen) -> None:
    p.oval((-0.85, -0.85, 0.85, 0.85))
    p.line([(0, 0), (0, -0.5)])
    p.line([(0, 0), (0.38, 0.18)])


def _calculator(p: Pen) -> None:
    p.rect((-0.6, -0.85, 0.6, 0.85))
    p.rect((-0.4, -0.62, 0.4, -0.3))
    for x in (-0.28, 0.0, 0.28):
        for y in (0.0, 0.3, 0.6):
            p.rect((x - 0.06, y - 0.06, x + 0.06, y + 0.06), filled=True)


def _tasks(p: Pen) -> None:
    p.rect((-0.85, -0.7, -0.35, 0.35))
    p.rect((-0.25, -0.7, 0.25, 0.7))
    p.rect((0.35, -0.7, 0.85, 0.0))


def _todo(p: Pen) -> None:
    for y in (-0.55, 0.0, 0.55):
        p.rect((-0.8, y - 0.15, -0.5, y + 0.15))
        p.line([(-0.3, y), (0.8, y)])
    p.line([(-0.76, -0.55), (-0.66, -0.47), (-0.52, -0.64)])


def _scratch(p: Pen) -> None:
    p.polygon([(-0.6, -0.85), (0.25, -0.85), (0.65, -0.45), (0.65, 0.85), (-0.6, 0.85)])
    for y in (-0.1, 0.2, 0.5):
        p.line([(-0.35, y), (0.4, y)])


def _pomodoro(p: Pen) -> None:
    p.oval((-0.7, -0.5, 0.7, 0.85))
    p.polygon([(-0.3, -0.55), (0, -0.85), (0.3, -0.55), (0.08, -0.45), (0, -0.62), (-0.08, -0.45)], filled=True)


def _regex(p: Pen) -> None:
    p.text(0, 0, ".*", scale=1.5, mono=True)


def _rest(p: Pen) -> None:
    p.line([(-0.8, -0.3), (0.6, -0.3)])
    p.polygon([(0.45, -0.5), (0.85, -0.3), (0.45, -0.1)], filled=True)
    p.line([(0.8, 0.35), (-0.6, 0.35)])
    p.polygon([(-0.45, 0.15), (-0.85, 0.35), (-0.45, 0.55)], filled=True)


def _diff(p: Pen) -> None:
    p.rect((-0.88, -0.75, -0.08, 0.75))
    p.rect((0.08, -0.75, 0.88, 0.75))
    for y in (-0.3, 0.05, 0.4):
        p.line([(-0.68, y), (-0.28, y)])
        p.line([(0.28, y), (0.68, y)])


def _color(p: Pen) -> None:
    for x, y in ((0.0, -0.3), (-0.32, 0.25), (0.32, 0.25)):
        p.oval((x - 0.5, y - 0.5, x + 0.5, y + 0.5))


def _snippets(p: Pen) -> None:
    p.text(0, 0, "{ }", scale=1.4, mono=True)


def _accessibility(p: Pen) -> None:
    p.oval((-0.88, -0.88, 0.88, 0.88))
    p.oval((-0.14, -0.6, 0.14, -0.32), filled=True)
    p.line([(-0.55, -0.12), (0.55, -0.12)])
    p.line([(0, -0.12), (0, 0.25)])
    p.line([(0, 0.25), (-0.3, 0.7)])
    p.line([(0, 0.25), (0.3, 0.7)])


def _pip(p: Pen) -> None:
    p.polygon([(0, -0.85), (0.75, -0.45), (0.75, 0.45), (0, 0.85), (-0.75, 0.45), (-0.75, -0.45)])
    p.line([(-0.75, -0.45), (0, 0), (0.75, -0.45)])
    p.line([(0, 0), (0, 0.85)])


def _formatter(p: Pen) -> None:
    p.line([(-0.75, -0.6), (0.75, -0.6)])
    p.line([(-0.4, -0.2), (0.55, -0.2)])
    p.line([(-0.4, 0.2), (0.2, 0.2)])
    p.line([(-0.75, 0.6), (0.75, 0.6)])


def _env(p: Pen) -> None:
    p.text(0, 0, "$_", scale=1.5, mono=True)


def _flowchart(p: Pen) -> None:
    p.rect((-0.35, -0.85, 0.35, -0.4))
    p.rect((-0.88, 0.35, -0.16, 0.85))
    p.rect((0.16, 0.35, 0.88, 0.85))
    p.line([(0, -0.4), (0, 0), (-0.52, 0), (-0.52, 0.35)])
    p.line([(0, 0), (0.52, 0), (0.52, 0.35)])


def _output(p: Pen) -> None:
    p.rect((-0.85, -0.7, 0.85, 0.7))
    for y, end in ((-0.3, 0.5), (0.0, 0.2), (0.3, 0.6)):
        p.line([(-0.6, y), (end, y)])


def _processes(p: Pen) -> None:
    for x, top in ((-0.75, 0.1), (-0.25, -0.5), (0.25, -0.15), (0.75, -0.75)):
        p.rect((x - 0.14, top, x + 0.14, 0.8), filled=True)


def _render(p: Pen) -> None:
    p.polygon([(-0.88, 0), (-0.4, -0.5), (0.4, -0.5), (0.88, 0), (0.4, 0.5), (-0.4, 0.5)], smooth=True)
    p.oval((-0.22, -0.22, 0.22, 0.22), filled=True)


def _stats(p: Pen) -> None:
    p.line([(-0.8, -0.8), (-0.8, 0.8), (0.85, 0.8)])
    p.line([(-0.55, 0.45), (-0.15, -0.05), (0.2, 0.25), (0.8, -0.55)])


def _plugins(p: Pen) -> None:
    p.rect((-0.55, -0.25, 0.55, 0.55))
    p.line([(-0.22, -0.25), (-0.22, -0.8)])
    p.line([(0.22, -0.25), (0.22, -0.8)])
    p.line([(0, 0.55), (0, 0.9)])


def _ssh(p: Pen) -> None:
    p.oval((-0.85, -0.85, 0.85, 0.85))
    p.oval((-0.35, -0.85, 0.35, 0.85))
    p.line([(-0.85, 0), (0.85, 0)])


def _archive(p: Pen) -> None:
    p.rect((-0.7, -0.85, 0.7, 0.85))
    for y in (-0.7, -0.4, -0.1):
        p.line([(0, y), (0.14, y)])
    p.rect((-0.12, 0.05, 0.12, 0.4), filled=True)


def _search(p: Pen) -> None:
    p.oval((-0.8, -0.8, 0.25, 0.25))
    p.line([(0.0, 0.0), (0.8, 0.8)])


def _deps(p: Pen) -> None:
    for x, y in ((0, -0.7), (-0.6, 0.55), (0.6, 0.55)):
        p.oval((x - 0.2, y - 0.2, x + 0.2, y + 0.2), filled=True)
    p.line([(0, -0.5), (-0.5, 0.38)])
    p.line([(0, -0.5), (0.5, 0.38)])
    p.line([(-0.4, 0.55), (0.4, 0.55)])


def _serve(p: Pen) -> None:
    p.rect((-0.85, -0.7, 0.85, 0.25))
    p.line([(-0.3, 0.25), (-0.3, 0.7)])
    p.line([(0.3, 0.25), (0.3, 0.7)])
    p.line([(-0.55, 0.7), (0.55, 0.7)])
    p.line([(-0.45, -0.2), (-0.15, -0.45), (0.15, -0.2), (0.45, -0.45)])


def _newproject(p: Pen) -> None:
    p.polygon([(-0.8, -0.55), (-0.2, -0.55), (0.0, -0.3), (0.8, -0.3), (0.8, 0.65), (-0.8, 0.65)])
    p.line([(0, 0.0), (0, 0.45)])
    p.line([(-0.22, 0.22), (0.22, 0.22)])


def _encode(p: Pen) -> None:
    p.text(0, -0.05, "64", scale=1.15, mono=True)
    p.line([(-0.8, 0.7), (0.8, 0.7)])


def _generate(p: Pen) -> None:
    p.rect((-0.75, -0.75, 0.75, 0.75))
    for x, y in ((-0.38, -0.38), (0.38, -0.38), (0.0, 0.0), (-0.38, 0.38), (0.38, 0.38)):
        p.oval((x - 0.1, y - 0.1, x + 0.1, y + 0.1), filled=True)


def _hex(p: Pen) -> None:
    p.text(0, 0, "0x", scale=1.25, mono=True)


def _time(p: Pen) -> None:
    p.oval((-0.8, -0.8, 0.8, 0.8))
    p.line([(0, -0.5), (0, 0), (0.4, 0.25)])


def _trash(p: Pen) -> None:
    p.line([(-0.8, -0.55), (0.8, -0.55)])
    p.line([(-0.25, -0.55), (-0.25, -0.8), (0.25, -0.8), (0.25, -0.55)])
    p.polygon([(-0.6, -0.4), (0.6, -0.4), (0.5, 0.85), (-0.5, 0.85)])
    p.line([(-0.18, -0.1), (-0.18, 0.6)])
    p.line([(0.18, -0.1), (0.18, 0.6)])


def _performance(p: Pen) -> None:
    p.arc((-0.85, -0.85, 0.85, 0.85), 0, 180)
    p.line([(-0.85, 0), (0.85, 0)])
    p.line([(0, 0), (0.5, -0.5)])
    p.oval((-0.1, -0.1, 0.1, 0.1), filled=True)


def _settings(p: Pen) -> None:
    for y, x in ((-0.5, -0.3), (0.0, 0.35), (0.5, -0.1)):
        p.line([(-0.8, y), (0.8, y)])
        p.oval((x - 0.17, y - 0.17, x + 0.17, y + 0.17), filled=True)


def _folder(p: Pen) -> None:
    p.polygon([(-0.85, -0.6), (-0.25, -0.6), (-0.05, -0.35), (0.85, -0.35), (0.85, 0.65), (-0.85, 0.65)])


def _file(p: Pen) -> None:
    p.polygon([(-0.6, -0.85), (0.25, -0.85), (0.6, -0.5), (0.6, 0.85), (-0.6, 0.85)])
    p.line([(0.25, -0.85), (0.25, -0.5), (0.6, -0.5)])
    p.line([(-0.3, 0.0), (0.3, 0.0)])
    p.line([(-0.3, 0.35), (0.3, 0.35)])


def _clone(p: Pen) -> None:
    p.line([(0, -0.85), (0, 0.2)])
    p.line([(-0.4, -0.2), (0, 0.25), (0.4, -0.2)])
    p.line([(-0.8, 0.35), (-0.8, 0.8), (0.8, 0.8), (0.8, 0.35)])


def _startup(p: Pen) -> None:
    p.text(0, -0.05, "py", scale=1.15, mono=True)
    p.line([(-0.7, 0.7), (0.7, 0.7)])


def _plugins_dir(p: Pen) -> None:
    _folder(p)
    p.line([(0, -0.05), (0, 0.45)])
    p.line([(-0.25, 0.2), (0.25, 0.2)])


def _config_dir(p: Pen) -> None:
    _folder(p)
    p.oval((-0.2, -0.05, 0.2, 0.35), filled=True)


def _docs(p: Pen) -> None:
    p.rect((-0.75, -0.8, 0.75, 0.8))
    p.line([(0, -0.8), (0, 0.8)])
    for y in (-0.45, -0.1, 0.25):
        p.line([(-0.55, y), (-0.2, y)])
        p.line([(0.2, y), (0.55, y)])


ICONS: dict[str, Callable[[Pen], None]] = {
    "ide": _ide, "git": _git, "sql": _sql, "terminal": _terminal, "ssh": _ssh, "pip": _pip,
    "plugins": _plugins, "flowchart": _flowchart, "stats": _stats, "diff": _diff,
    "player": _player, "paint": _paint, "color": _color, "render": _render,
    "regex": _regex, "rest": _rest, "formatter": _formatter, "snippets": _snippets,
    "archive": _archive, "env": _env,
    "tasks": _tasks, "todo": _todo, "scratch": _scratch, "pomodoro": _pomodoro,
    "calendar": _calendar, "clock": _clock, "calculator": _calculator,
    "processes": _processes, "output": _output, "accessibility": _accessibility,
    "search": _search, "deps": _deps, "serve": _serve, "newproject": _newproject,
    "encode": _encode, "generate": _generate, "hex": _hex, "time": _time,
    "trash": _trash, "performance": _performance, "settings": _settings,
    "qa_folder": _folder, "qa_file": _file, "qa_clone": _clone, "qa_startup": _startup,
    "qa_plugins": _plugins_dir, "qa_config": _config_dir, "qa_docs": _docs,
    "recent_dir": _folder, "recent_file": _file,
}


def draw_icon(canvas: DrawingCanvas, key: str, cx: float, cy: float, size: float, color: str, tags: Sequence[str]) -> None:
    """Desenha o ícone de ``key`` centrado em ``(cx, cy)`` dentro de um quadrado de lado ``size``."""
    ICONS[key](Pen(canvas, cx, cy, size, color, tags))


def rounded_rect(canvas: Any, x1: float, y1: float, x2: float, y2: float, radius: float, **kw: Any) -> int:
    """Retângulo de cantos arredondados."""
    r = min(radius, (x2 - x1) / 2, (y2 - y1) / 2)
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kw)


def neighbor_tile(
    tiles: Sequence[tuple[AppEntry, int, int]], current: str, dx: int, dy: int
) -> str | None:
    """Chave do azulejo vizinho de ``current`` na direção ``(dx, dy)``, ou ``None`` se não houver.

    Esquerda e direita seguem a ordem da grade; cima e baixo vão para a linha mais próxima,
    escolhendo nela o azulejo mais alinhado na horizontal (as seções têm linhas próprias).
    """
    keys = [app.key for app, _cx, _y in tiles]
    if current not in keys:
        return keys[0] if keys else None
    index = keys.index(current)
    if dy == 0:
        target = index + dx
        return keys[target] if 0 <= target < len(keys) else None
    _app, cx, y = tiles[index]
    ahead = [(a.key, tcx, ty) for a, tcx, ty in tiles if (ty - y) * dy > 0]
    if not ahead:
        return None
    row = min(abs(ty - y) for _k, _x, ty in ahead)
    candidates = [(abs(tcx - cx), key) for key, tcx, ty in ahead if abs(ty - y) == row]
    return min(candidates)[1]


# Painel

_DEBOUNCE_S = 0.8
_WHEEL_STEP = 56


class LauncherPanel(tk.Frame):
    """Área de trabalho do Codis: papel de parede, grade de atalhos, busca e barra de tarefas."""

    def __init__(self, parent: tk.Misc, tmgr: Any, cfg: Any) -> None:
        theme = tmgr.theme
        super().__init__(parent, bg=theme.bg)
        self._theme = theme
        self._cfg = cfg
        self._offset = 0
        self._content_height = 0
        self._last_launch: dict[str, float] = {}
        self._hint = ""
        self._hint_item: int | None = None
        self._clock_item: int | None = None
        self._clock_job: str | None = None
        self._resize_job: str | None = None
        self._wallpaper: tuple[tuple, Any] | None = None
        self._placeholder = _t("launcher.search", "Buscar ferramenta…")
        self._search_var = tk.StringVar()
        self._recents: list[AppEntry] = []
        self._tile_pos: tuple[tuple[AppEntry, int, int], ...] = ()
        self._selected = ""
        self._clone_job: str | None = None

        self._canvas = tk.Canvas(self, bg=theme.bg, highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self._search = self._build_search()
        self._search_window = self._canvas.create_window(0, 0, window=self._search, anchor="e", tags=("chrome",))

        window = self.winfo_toplevel()
        window.title(_t("launcher.window_title", "Codis - Tela inicial"))
        window.minsize(640, 480)
        window.geometry(self._initial_geometry(window))

        self._canvas.bind("<Configure>", self._on_configure)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self._canvas.bind(sequence, self._on_wheel)
        self._search.bind("<Return>", lambda _e: self._launch_first_match())
        self._search.bind("<Escape>", lambda _e: self._clear_search())
        self.bind("<Destroy>", self._on_destroy, add="+")
        window.bind("<Key>", self._on_key, add="+")
        window.bind("<Control-f>", lambda _e: self._search.focus_set(), add="+")
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            window.bind(f"<{key}>", lambda e, a=dx, b=dy: self._on_arrow(e, a, b), add="+")
        window.bind("<Return>", self._on_return, add="+")
        self._tick_clock()

    # Montagem

    @staticmethod
    def _initial_geometry(window: tk.Misc) -> str:
        width = min(1180, int(window.winfo_screenwidth() * 0.88))
        height = min(760, int(window.winfo_screenheight() * 0.86))
        x = (window.winfo_screenwidth() - width) // 2
        y = max(0, (window.winfo_screenheight() - height) // 3)
        return f"{width}x{height}+{x}+{y}"

    def _build_search(self) -> tk.Entry:
        t = self._theme
        entry = tk.Entry(
            self._canvas, textvariable=self._search_var, width=26, bg=mix(t.bg, t.fg, 0.08),
            fg=t.fg_muted, insertbackground=t.fg, relief="flat", font=(FONT_UI, 11),
            highlightthickness=1, highlightbackground=t.border, highlightcolor=t.accent,
        )
        entry.insert(0, self._placeholder)
        entry.bind("<FocusIn>", self._on_search_focus_in)
        entry.bind("<FocusOut>", self._on_search_focus_out)
        self._search_var.trace_add("write", lambda *_a: self._on_query_changed())
        return entry

    def _on_key(self, event: tk.Event) -> None:
        """Digitar em qualquer lugar da tela começa uma busca."""
        if event.widget is self._search or event.state & 0x4 or not event.char.isprintable() or not event.char:
            return
        self._search.focus_set()
        self._begin_search()
        self._search.insert("end", event.char)

    def _query(self) -> str:
        text = self._search_var.get()
        return "" if text == self._placeholder else text.strip()

    def _begin_search(self) -> None:
        """Tira o texto de exemplo do campo e passa a usar a cor de texto normal."""
        if self._search_var.get() == self._placeholder:
            self._search.delete(0, "end")
        self._search.config(fg=self._theme.fg)

    def _on_search_focus_in(self, _event: tk.Event) -> None:
        self._begin_search()

    def _on_search_focus_out(self, _event: tk.Event) -> None:
        if not self._search_var.get():
            self._search.insert(0, self._placeholder)
            self._search.config(fg=self._theme.fg_muted)

    def _on_query_changed(self) -> None:
        self._offset = 0
        self._layout()

    def _clear_search(self) -> None:
        self._search.delete(0, "end")
        self._canvas.focus_set()

    def _on_configure(self, _event: tk.Event) -> None:
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(40, self._layout)

    # Desenho

    def _palette(self) -> tuple[str, str]:
        """Cores de cima e de baixo do degradê do papel de parede."""
        t = self._theme
        top = mix(t.bg, "#000000", 0.28) if t.dark else mix(t.bg, "#ffffff", 0.35)
        bottom = mix(t.bg, t.accent, 0.26 if t.dark else 0.16)
        return top, bottom

    def _layout(self) -> None:
        self._resize_job = None
        canvas = self._canvas
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 50 or height < 50:
            return
        canvas.delete("wall", "content", "chrome_item")
        self._draw_wallpaper(width, height)
        self._recents = self._build_recents()
        layout = compute_layout(grouped(self._query(), self._recents), width, HEADER_H + 10)
        self._tile_pos = layout.tiles
        self._content_height = layout.height
        self._draw_content(layout, width)
        self._clamp_offset(height)
        canvas.move("content", 0, self._offset)
        self._draw_chrome(width, height)
        canvas.tag_lower("wall")
        canvas.tag_raise("chrome")
        canvas.tag_raise("chrome_item")

    def _draw_wallpaper(self, width: int, height: int) -> None:
        photo = self._wallpaper_photo(width, height)
        if photo is not None:
            self._canvas.create_image(0, 0, image=photo, anchor="nw", tags="wall")
            return
        top, bottom = self._palette()
        bands = 64
        for i in range(bands):
            y1, y2 = height * i / bands, height * (i + 1) / bands + 1
            self._canvas.create_rectangle(
                0, y1, width, y2, fill=mix(top, bottom, i / (bands - 1)), outline="", tags="wall"
            )

    def _wallpaper_photo(self, width: int, height: int) -> Any | None:
        """Degradê com dois brilhos suaves, gerado pequeno e ampliado (``None`` sem Pillow)."""
        top, bottom = self._palette()
        key = (width, height, top, bottom, self._theme.accent)
        if self._wallpaper is not None and self._wallpaper[0] == key:
            return self._wallpaper[1]
        try:
            from PIL import Image, ImageTk
        except ImportError:
            return None
        scale = 12
        small_w, small_h = max(8, width // scale), max(8, height // scale)
        top_rgb, bottom_rgb, glow = hex_to_rgb(top), hex_to_rgb(bottom), hex_to_rgb(self._theme.accent)
        orbs = ((0.85, 0.95, 0.85, 0.34), (0.08, 0.08, 0.6, 0.18))
        small = Image.new("RGB", (small_w, small_h))
        pixels = small.load()
        for y in range(small_h):
            ty = y / (small_h - 1)
            base = [a + (b - a) * ty for a, b in zip(top_rgb, bottom_rgb, strict=True)]
            for x in range(small_w):
                color = list(base)
                for ox, oy, radius, strength in orbs:
                    distance = math.hypot((x / small_w - ox) * width, (y / small_h - oy) * height) / (radius * height)
                    if distance < 1:
                        weight = strength * (1 - distance) ** 2
                        color = [c + (g - c) * weight for c, g in zip(color, glow, strict=True)]
                pixels[x, y] = tuple(round(c) for c in color)
        photo = ImageTk.PhotoImage(small.resize((width, height), Image.Resampling.BICUBIC))
        self._wallpaper = (key, photo)
        return photo

    def _draw_content(self, layout: Layout, width: int) -> None:
        t = self._theme
        canvas = self._canvas
        for category, x, y in layout.titles:
            canvas.create_rectangle(x, y + 4, x + 4, y + 22, fill=t.accent, outline="", tags="content")
            canvas.create_text(
                x + 14, y + 13, text=category_title(category).upper(), anchor="w", fill=t.fg_muted,
                font=(FONT_UI, 9, "bold"), tags="content",
            )
        for app, cx, y in layout.tiles:
            self._draw_tile(app, cx, y)
        if not layout.tiles:
            canvas.create_text(
                width / 2, HEADER_H + 120, text=_t("launcher.no_results", "Nenhuma ferramenta encontrada."),
                fill=t.fg_muted, font=(FONT_UI, 12), tags="content",
            )

    def _draw_tile(self, app: AppEntry, cx: int, y: int) -> None:
        t = self._theme
        canvas = self._canvas
        tag = f"t:{app.key}"
        tags = ("content", tag)
        half = TILE // 2
        left, top, right, bottom = cx - half, y + 4, cx + half, y + 4 + TILE
        rounded_rect(canvas, left, top + 5, right, bottom + 5, 20, fill=mix(t.bg, "#000000", 0.45), outline="", tags=tags)
        selected = app.key == self._selected
        body = rounded_rect(
            canvas, left, top, right, bottom, 20, fill=app.color,
            outline=t.accent if selected else mix(app.color, "#ffffff", 0.3), width=3 if selected else 1,
            tags=(*tags, "body"),
        )
        rounded_rect(canvas, left + 4, top + 3, right - 4, top + TILE * 0.46, 16, fill=mix(app.color, "#ffffff", 0.14), outline="", tags=tags)
        draw_icon(canvas, icon_of(app), cx, top + TILE / 2, TILE * 0.52, "#ffffff", tags)
        canvas.create_text(
            cx, bottom + 18, text=title_of(app), width=CELL_W - 10, fill=t.fg,
            font=(FONT_UI, 9, "bold"), justify="center", tags=tags,
        )
        canvas.tag_bind(tag, "<Enter>", lambda _e, a=app, b=body: self._hover(a, b, True))
        canvas.tag_bind(tag, "<Leave>", lambda _e, a=app, b=body: self._hover(a, b, False))
        canvas.tag_bind(tag, "<Button-1>", lambda _e, a=app: self._launch(a))
        canvas.tag_bind(tag, "<Button-3>", lambda e, a=app: self._context_menu(e, a))

    def _hover(self, app: AppEntry, body: int, entering: bool) -> None:
        t = self._theme
        if entering:
            self._canvas.itemconfigure(body, fill=lighten(app.color, 22), outline=t.accent, width=2)
            self._canvas.config(cursor="hand2")
            self._set_hint(f"{title_of(app)}  -  {desc_of(app)}")
        else:
            chosen = app.key == self._selected
            self._canvas.itemconfigure(
                body, fill=app.color, outline=t.accent if chosen else mix(app.color, "#ffffff", 0.3), width=3 if chosen else 1
            )
            self._canvas.config(cursor="")
            self._set_hint("")

    def _draw_chrome(self, width: int, height: int) -> None:
        t = self._theme
        canvas = self._canvas
        top, bottom = self._palette()
        canvas.create_rectangle(0, 0, width, HEADER_H, fill=top, outline="", tags=("chrome", "chrome_item"))
        canvas.create_line(0, HEADER_H, width, HEADER_H, fill=t.border, tags=("chrome", "chrome_item"))
        canvas.create_text(
            PAD_X, 30, text="Codis", anchor="w", fill=t.fg, font=(FONT_UI, 24, "bold"), tags=("chrome", "chrome_item")
        )
        canvas.create_text(
            PAD_X + 2, 56, text=f"{APP_CODENAME}  -  v{APP_VERSION}", anchor="w", fill=t.fg_muted,
            font=(FONT_UI, 9), tags=("chrome", "chrome_item"),
        )
        canvas.coords(self._search_window, width - PAD_X, HEADER_H / 2)
        icon_x = width - PAD_X - self._search.winfo_reqwidth() - 16
        canvas.create_oval(icon_x - 7, HEADER_H / 2 - 8, icon_x + 3, HEADER_H / 2 + 2, outline=t.fg_muted, width=2, tags=("chrome", "chrome_item"))
        canvas.create_line(icon_x + 2, HEADER_H / 2 + 1, icon_x + 8, HEADER_H / 2 + 8, fill=t.fg_muted, width=2, capstyle="round", tags=("chrome", "chrome_item"))
        self._draw_taskbar(width, height, bottom)
        self._draw_scroll_thumb(width, height)

    def _draw_scroll_thumb(self, width: int, height: int) -> None:
        """Marca fina à direita que mostra onde a rolagem está (só aparece se houver o que rolar)."""
        self._canvas.delete("thumb")
        visible = height - HEADER_H - TASKBAR_H - 10
        if self._content_height <= visible:
            return
        thumb = max(30.0, visible * visible / self._content_height)
        progress = -self._offset / (self._content_height - visible)
        top = HEADER_H + 5 + progress * (visible - thumb)
        t = self._theme
        self._canvas.create_rectangle(
            width - 9, top, width - 4, top + thumb, fill=mix(t.bg, t.fg, 0.35), outline="",
            tags=("chrome", "chrome_item", "thumb"),
        )

    def _draw_taskbar(self, width: int, height: int, tint: str) -> None:
        t = self._theme
        canvas = self._canvas
        tags = ("chrome", "chrome_item")
        top = height - TASKBAR_H
        canvas.create_rectangle(0, top, width, height, fill=mix(tint, "#000000", 0.35 if t.dark else 0.08), outline="", tags=tags)
        canvas.create_line(0, top, width, top, fill=t.border, tags=tags)
        rounded_rect(canvas, 14, top + 10, 104, top + 50, 12, fill=t.accent, outline="", tags=(*tags, "d:ide"))
        canvas.create_text(59, top + 30, text="Codis", fill="#ffffff", font=(FONT_UI, 11, "bold"), tags=(*tags, "d:ide"))
        x = 124
        dock = self._dock_keys()
        for key in dock:
            app = app_by_key(key)
            tag = f"d:{key}"
            rounded_rect(canvas, x, top + 10, x + 40, top + 50, 10, fill=app.color, outline=mix(app.color, "#ffffff", 0.3), tags=(*tags, tag))
            draw_icon(canvas, icon_of(app), x + 20, top + 30, 22, "#ffffff", (*tags, tag))
            x += 48
        self._hint_item = canvas.create_text(
            x + 18, top + 30, text=self._hint, anchor="w", fill=t.fg_muted, font=(FONT_UI, 9), tags=tags
        )
        self._clock_item = canvas.create_text(
            width - 18, top + 30, text=self._clock_text(), anchor="e", fill=t.fg, font=(FONT_UI, 11, "bold"), justify="right", tags=tags
        )
        for key in ("ide", *dock):
            app = app_by_key(key)
            tag = f"d:{key}"
            canvas.tag_bind(tag, "<Button-3>", lambda e, a=app: self._context_menu(e, a))
            canvas.tag_bind(tag, "<Button-1>", lambda _e, a=app: self._launch(a))
            canvas.tag_bind(tag, "<Enter>", lambda _e, a=app: self._set_hint(f"{title_of(a)}  -  {desc_of(a)}"))
            canvas.tag_bind(tag, "<Leave>", lambda _e: self._set_hint(""))

    def _set_hint(self, text: str) -> None:
        self._hint = text
        if self._hint_item is not None:
            self._canvas.itemconfigure(self._hint_item, text=text)

    # Relógio

    @staticmethod
    def _clock_text() -> str:
        return time.strftime("%H:%M\n%d/%m/%Y")

    def _tick_clock(self) -> None:
        if self._clock_item is not None:
            self._canvas.itemconfigure(self._clock_item, text=self._clock_text())
        self._clock_job = self.after(15000, self._tick_clock)

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is not self:
            return
        for job in (self._clock_job, self._clone_job):
            if job is not None:
                with contextlib.suppress(tk.TclError, ValueError):
                    self.after_cancel(job)
        self._clock_job = self._clone_job = None

    # Rolagem

    def _clamp_offset(self, height: int) -> None:
        visible = height - HEADER_H - TASKBAR_H - 10
        lowest = min(0, visible - self._content_height)
        self._offset = max(lowest, min(0, self._offset))

    def _on_wheel(self, event: tk.Event) -> None:
        step = _WHEEL_STEP if (getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0) else -_WHEEL_STEP
        before = self._offset
        self._offset += step
        self._clamp_offset(self._canvas.winfo_height())
        if self._offset != before:
            self._canvas.move("content", 0, self._offset - before)
            self._draw_scroll_thumb(self._canvas.winfo_width(), self._canvas.winfo_height())

    # Ações

    def _launch(self, app: AppEntry, paths: Sequence[str] = ()) -> None:
        now = time.monotonic()
        if now - self._last_launch.get(app.key, -_DEBOUNCE_S) < _DEBOUNCE_S:
            return
        self._last_launch[app.key] = now
        if app.action:
            self._run_action(app)
            return
        try:
            spawn_codis(launch_args(app, paths))
        except OSError as exc:
            logger.warning("Falha ao abrir %s: %s", app.key, exc)
            messagebox.showerror(
                _t("launcher.error_title", "Não foi possível abrir"), f"{title_of(app)}\n\n{exc}", parent=self
            )
            return
        self._set_hint(_t("launcher.opening", "Abrindo {name}…", name=title_of(app)))

    def _launch_first_match(self) -> None:
        groups = grouped(self._query())
        if groups:
            self._launch(groups[0][1][0])

    def _context_menu(self, event: tk.Event, app: AppEntry) -> None:
        t = self._theme
        menu = tk.Menu(
            self, tearoff=0, bg=t.floating_bg, fg=t.fg, activebackground=t.accent, activeforeground="#ffffff", bd=0
        )
        menu.add_command(label=_t("launcher.menu.open", "Abrir"), command=lambda: self._launch(app))
        if app.arg in ("dir", "any"):
            menu.add_command(label=_t("launcher.menu.open_folder", "Abrir pasta…"), command=lambda: self._open_with(app, "dir"))
        if app.arg in ("file", "any"):
            menu.add_command(label=_t("launcher.menu.open_file", "Abrir arquivo…"), command=lambda: self._open_with(app, "file"))
        if app.arg == "two":
            menu.add_command(label=_t("launcher.menu.compare", "Comparar dois arquivos…"), command=lambda: self._open_with(app, "two"))
        if app.category == "recent":
            menu.add_command(label=_t("launcher.menu.reveal", "Mostrar no gerenciador de arquivos"), command=lambda: self._reveal_recent(app))
            menu.add_command(label=_t("launcher.menu.forget", "Remover dos recentes"), command=lambda: self._forget_recent(app))
        elif not app.action:
            pinned = app.key in self._dock_keys()
            menu.add_separator()
            if pinned or len(self._dock_keys()) < actions.DOCK_LIMIT:
                label = _t("launcher.menu.unpin", "Remover da barra de tarefas") if pinned else _t("launcher.menu.pin", "Fixar na barra de tarefas")
                menu.add_command(label=label, command=lambda: self._toggle_pin(app))
            else:
                menu.add_command(
                    label=_t("launcher.menu.dock_full", "Barra de tarefas cheia (máximo {n})", n=actions.DOCK_LIMIT),
                    state="disabled",
                )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # Barra de tarefas

    def _dock_keys(self) -> list[str]:
        """Atalhos fixados na barra de tarefas (os do usuário, ou os padrão)."""
        known = [a.key for a in APPS]
        return actions.clean_dock(self._cfg.get("launcher_dock", None), known, DOCK)

    def _toggle_pin(self, app: AppEntry) -> None:
        self._cfg.set("launcher_dock", actions.toggle_dock(self._dock_keys(), app.key))
        with contextlib.suppress(OSError):
            self._cfg.save()
        self._layout()

    # Recentes

    def _build_recents(self) -> list[AppEntry]:
        try:
            items = actions.recent_items(self._cfg)
        except (OSError, TypeError, ValueError):
            return []
        return [recent_entry(i, item.kind, item.path) for i, item in enumerate(items)]

    @staticmethod
    def _recent_path(app: AppEntry) -> Path:
        return Path(app.action[len("open:"):])

    def _reveal_recent(self, app: AppEntry) -> None:
        path = self._recent_path(app)
        folder = path if path.is_dir() else path.parent
        try:
            actions.reveal_in_file_manager(folder)
        except OSError as exc:
            messagebox.showerror(_t("launcher.error_title", "Não foi possível abrir"), str(exc), parent=self)

    def _forget_recent(self, app: AppEntry) -> None:
        target = str(self._recent_path(app))
        for key in ("recent_folders", "recent_files"):
            current = [p for p in self._cfg.get(key, []) if str(Path(p)) != target]
            self._cfg.set(key, current)
        with contextlib.suppress(OSError):
            self._cfg.save()
        self._layout()

    # Ações

    def _spawn_editor(self, target: str) -> None:
        spawn_codis(["--editor", target])

    def _run_action(self, app: AppEntry) -> None:
        action = app.action
        try:
            if action.startswith("open:"):
                self._spawn_editor(action[len("open:"):])
            elif action == "open_folder":
                chosen = filedialog.askdirectory(parent=self, title=title_of(app))
                if chosen:
                    self._spawn_editor(chosen)
            elif action == "open_file":
                chosen = filedialog.askopenfilename(parent=self, title=title_of(app))
                if chosen:
                    self._spawn_editor(chosen)
            elif action == "clone":
                self._clone_repository()
                return
            elif action == "startup":
                self._spawn_editor(str(actions.ensure_startup_script()))
            elif action == "plugins_dir":
                actions.reveal_in_file_manager(actions.plugins_dir())
            elif action == "config_dir":
                actions.reveal_in_file_manager(actions.config_dir())
            elif action == "docs":
                actions.open_docs()
        except OSError as exc:
            logger.warning("Falha na ação %s: %s", action, exc)
            messagebox.showerror(
                _t("launcher.error_title", "Não foi possível abrir"), f"{title_of(app)}\n\n{exc}", parent=self
            )
            return
        self._set_hint(_t("launcher.opening", "Abrindo {name}…", name=title_of(app)))

    def _clone_repository(self) -> None:
        title = _t("launcher.clone.title", "Clonar repositório")
        source = simpledialog.askstring(
            title, _t("launcher.clone.prompt", "Endereço do repositório (https://… ou git@…):"), parent=self
        )
        if not source:
            return
        try:
            source = actions.validate_clone_source(source)
        except actions.CloneError as exc:
            messagebox.showerror(title, str(exc), parent=self)
            return
        parent = filedialog.askdirectory(parent=self, title=_t("launcher.clone.dest", "Clonar em qual pasta?"))
        if not parent:
            return
        name = actions.repo_name_from_url(source)
        self._set_hint(_t("launcher.clone.running", "Clonando {name}…", name=name))
        result: dict[str, Any] = {}

        def work() -> None:
            try:
                result["dest"] = actions.git_clone(source, Path(parent))
            except Exception as exc:
                result["error"] = str(exc)

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        self._poll_clone(thread, result, title)

    def _poll_clone(self, thread: threading.Thread, result: dict[str, Any], title: str) -> None:
        if thread.is_alive():
            self._clone_job = self.after(250, lambda: self._poll_clone(thread, result, title))
            return
        self._clone_job = None
        self._set_hint("")
        if "dest" in result:
            dest = result["dest"]
            message = _t("launcher.clone.done", "Repositório clonado em {path}.\n\nAbrir no editor?", path=dest)
            if messagebox.askyesno(title, message, parent=self):
                self._spawn_editor(str(dest))
        else:
            messagebox.showerror(title, result.get("error", ""), parent=self)

    # Teclado

    def _on_arrow(self, event: tk.Event, dx: int, dy: int) -> str | None:
        """Setas movem a seleção entre os azulejos; no campo de busca só ``Down`` sai dele."""
        if event.widget is self._search and dy == 0:
            return None
        if not self._tile_pos:
            return None
        target = neighbor_tile(self._tile_pos, self._selected, dx, dy)
        if target is None:
            return "break"
        self._canvas.focus_set()
        self._select(target)
        return "break"

    def _on_return(self, event: tk.Event) -> None:
        if event.widget is self._search or not self._selected:
            return
        for app, _cx, _y in self._tile_pos:
            if app.key == self._selected:
                self._launch(app)
                return

    def _select(self, key: str) -> None:
        self._selected = key
        for app, _cx, y in self._tile_pos:
            if app.key == key:
                self._scroll_to(y)
                break
        self._layout()

    def _scroll_to(self, y: int) -> None:
        """Rola o conteúdo até o azulejo em ``y`` (coordenada sem rolagem) ficar à vista."""
        height = self._canvas.winfo_height()
        view_top, view_bottom = HEADER_H + 6, height - TASKBAR_H - 6
        if y + self._offset < view_top:
            self._offset = view_top - y
        elif y + self._offset + CELL_H > view_bottom:
            self._offset = view_bottom - y - CELL_H

    def _open_with(self, app: AppEntry, kind: str) -> None:
        if kind == "dir":
            chosen = [filedialog.askdirectory(parent=self, title=title_of(app))]
        elif kind == "file":
            chosen = [filedialog.askopenfilename(parent=self, title=title_of(app))]
        else:
            first = filedialog.askopenfilename(parent=self, title=_t("launcher.first_file", "Primeiro arquivo"))
            second = filedialog.askopenfilename(parent=self, title=_t("launcher.second_file", "Segundo arquivo")) if first else ""
            chosen = [first, second]
        paths = [p for p in chosen if p]
        if len(paths) == len(chosen):
            self._launch(app, paths)
