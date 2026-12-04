#!/usr/bin/env python3
"""Procura chamadas ``self.metodo()`` para métodos que não existem.

O que o lint de nomes não vê: depois de uma refatoração que renomeia ou remove um método,
sobra a chamada em algum caminho raro e o erro (``AttributeError``) só aparece quando o
usuário chega nele. Exemplos reais encontrados assim: ``PluginPanel._on_cards_configure`` e
``GitPanel._set_status``.

Para cada classe de ``src/``, confere se cada ``self.x(...)`` do corpo dos seus métodos existe
na própria classe, na hierarquia ou em alguma subclasse (os mixins do app chamam métodos que
só existem na classe final), ou se ``x`` é atribuído como atributo em algum ponto do projeto.

    python tools/check_self_calls.py      # sai com 1 se houver chamadas sem definição
"""

from __future__ import annotations

import ast
import importlib
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def subclasses(cls: type) -> set[type]:
    """Todas as subclasses (diretas e indiretas) já carregadas de ``cls``."""
    found: set[type] = set()
    for child in cls.__subclasses__():
        if child not in found:
            found.add(child)
            found |= subclasses(child)
    return found


def assigned_attributes(files: list[Path]) -> set[str]:
    """Nomes atribuídos como atributo (``obj.nome = ...``) em qualquer arquivo."""
    names: set[str] = set()
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Assign | ast.AnnAssign):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    names.update(x.attr for x in ast.walk(target) if isinstance(x, ast.Attribute))
    return names


def own_self_calls(cls_node: ast.ClassDef) -> list[tuple[str, int]]:
    """``(nome, linha)`` das chamadas ``self.nome()`` nos métodos da classe, sem as classes aninhadas."""
    calls: list[tuple[str, int]] = []

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                continue
            func = getattr(child, "func", None)
            if (
                isinstance(child, ast.Call)
                and isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "self"
            ):
                calls.append((func.attr, child.lineno))
            visit(child)

    visit(cls_node)
    return calls


def find_problems() -> list[tuple[str, str, str, int]]:
    """``(arquivo, classe, método, linha)`` de cada chamada sem definição."""
    sys.path.insert(0, str(ROOT))
    # Os hosts de extensões são scripts de subprocesso (leem sys.argv ao carregar), não módulos importáveis.
    files = sorted(p for p in (ROOT / "src").rglob("*.py") if "hosts" not in p.relative_to(ROOT / "src").parts[:3])
    attributes = assigned_attributes(files)
    problems: list[tuple[str, str, str, int]] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        modules = {}
        for path in files:
            name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
            try:
                modules[path] = importlib.import_module(name)
            except Exception as exc:  # noqa: BLE001 - módulo que não importa é reportado abaixo
                problems.append((str(path.relative_to(ROOT)), "-", f"não importa: {exc}", 0))
    for path, module in modules.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
            cls = getattr(module, node.name, None)
            if not isinstance(cls, type):
                continue
            family = [cls, *subclasses(cls)]
            for name, line in own_self_calls(node):
                if name not in attributes and not any(hasattr(k, name) for k in family):
                    problems.append((str(path.relative_to(ROOT)), node.name, name, line))
    return problems


def main() -> int:
    problems = find_problems()
    for file, cls, name, line in problems:
        print(f"{file}:{line}: {cls}.{name}() não está definido")
    if problems:
        print(f"{len(problems)} chamada(s) sem definição.")
        return 1
    print("Nenhuma chamada self.metodo() sem definição.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
