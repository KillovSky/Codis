"""Os textos traduzidos precisam usar os mesmos campos ``{nome}`` do pt-BR: um campo diferente
vira ``KeyError`` no ``str.format`` e a interface mostra o texto cru."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parent.parent / "src" / "locales"
FIELD = re.compile(r"\{(\w*)\}")
FILES = sorted(p for p in LOCALES.glob("*.json") if p.stem != "pt-BR")


def _load(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_campos_de_formatacao_iguais_ao_pt_br(path):
    base = _load(LOCALES / "pt-BR.json")
    problemas = [
        f"{key}: {sorted(FIELD.findall(base[key]))} != {sorted(FIELD.findall(text))}"
        for key, text in _load(path).items()
        if key in base and sorted(FIELD.findall(text)) != sorted(FIELD.findall(base[key]))
    ]
    assert not problemas, "\n".join(problemas[:10])
