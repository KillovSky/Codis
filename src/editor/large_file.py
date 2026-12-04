"""Module: large_file - buffer virtual para abrir arquivos gigantes no editor.

O arquivo fica mapeado em memória (``mmap``) e o Tk só recebe a janela de linhas que está na tela:

  Tier 1 (< GIANT_FILE_BYTES)  - inserção em fatias, recursos pesados desligados.
  Tier 2 (>= GIANT_FILE_BYTES) - janela virtual de ``VIEWPORT_LINES`` linhas sobre este buffer.

O índice guarda o deslocamento de uma linha a cada ``STRIDE``: 8 bytes por 64 linhas em vez de
dezenas de bytes por linha, então o custo de memória quase não cresce com o arquivo. O deslocamento
das demais linhas sai de uma busca curta a partir da marca anterior. Com o NumPy instalado a
varredura usa vetorização; sem ele, cai em ``bytes.find``.
"""

from __future__ import annotations

import codecs
import contextlib
import difflib
import mmap
import threading
from array import array
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.fileio import commit_temp, resolve_target, temp_path_for

STRIDE = 64
_SCAN_BLOCK = 16 * 1024 * 1024
_COPY_BLOCK = 64 * 1024 * 1024
_RUN_LINES = 20_000

_numpy: Any = False  # False: ainda não tentou importar; None: indisponível
_USE_NUMPY = True  # os testes desligam para exercitar a varredura sem NumPy


def _load_numpy() -> Any:
    """Importa o NumPy só quando um arquivo gigante precisa ser varrido (importá-lo custa na partida)."""
    global _numpy
    if _numpy is False:
        try:
            import numpy

            _numpy = numpy
        except ImportError:
            _numpy = None
    return _numpy


def _block_end(mm: mmap.mmap, pos: int, size: int, block: int) -> int:
    """Fim do bloco que começa em ``pos``, sempre logo depois de um ``\\n`` (ou no fim do arquivo)."""
    end = min(pos + block, size)
    if end >= size:
        return size
    cut = mm.rfind(b"\n", pos, end)
    if cut < 0:  # linha maior que o bloco: estende até o fim dela
        cut = mm.find(b"\n", end)
        return size if cut < 0 else cut + 1
    return cut + 1


class _Scan:
    """Resultado da varredura: marcas de linha e contagens para o tipo de quebra de linha."""

    __slots__ = ("marks", "newlines", "crlf", "cr")

    def __init__(self) -> None:
        self.marks = array("Q", [0])
        self.newlines = 0
        self.crlf = 0
        self.cr = 0


def _scan_block_numpy(np: Any, mm: mmap.mmap, pos: int, end: int, out: _Scan) -> None:
    data = np.frombuffer(mm, dtype=np.uint8, count=end - pos, offset=pos)
    try:
        nl = np.flatnonzero(data == 10)
        if nl.size:
            first = (STRIDE - 1 - out.newlines) % STRIDE  # próxima quebra que fecha um grupo de STRIDE linhas
            out.marks.frombytes((nl[first::STRIDE] + (pos + 1)).astype(np.uint64).tobytes())
            inner = nl[nl > 0]
            out.crlf += int(np.count_nonzero(data[inner - 1] == 13))
        out.cr += int(np.count_nonzero(data == 13))
        out.newlines += int(nl.size)
    finally:
        del data


def _scan_block_python(block: bytes, pos: int, out: _Scan) -> None:
    out.crlf += block.count(b"\r\n")
    out.cr += block.count(b"\r")
    count = out.newlines
    find = block.find
    i = find(b"\n")
    while i >= 0:
        count += 1
        if count % STRIDE == 0:
            out.marks.append(pos + i + 1)
        i = find(b"\n", i + 1)
    out.newlines = count


def scan(mm: mmap.mmap, size: int, cancelled: Callable[[], bool] = lambda: False, use_numpy: bool = True) -> _Scan | None:
    """Varre o arquivo mapeado. Devolve ``None`` se ``cancelled()`` ficou verdadeiro no meio."""
    out = _Scan()
    np = _load_numpy() if use_numpy else None
    pos = 0
    while pos < size:
        if cancelled():
            return None
        end = _block_end(mm, pos, size, _SCAN_BLOCK)
        if np is not None:
            _scan_block_numpy(np, mm, pos, end, out)
        else:
            _scan_block_python(mm[pos:end], pos, out)
        pos = end
    return out


class _Piece:
    """Trecho contíguo do texto: ``count`` linhas do original a partir de ``start`` ou ``lines`` novas."""

    __slots__ = ("start", "count", "lines")

    def __init__(self, start: int, count: int, lines: list[str] | None = None) -> None:
        self.start = start
        self.count = count
        self.lines = lines


def _same_codec(a: str, b: str) -> bool:
    try:
        return codecs.lookup(a).name == codecs.lookup(b).name
    except LookupError:
        return False


class VirtualFileBuffer:
    """Arquivo mapeado em memória com índice esparso de linhas e um dicionário de linhas editadas.

    - O índice é montado em uma thread; ``is_ready`` indica quando termina.
    - O texto é uma lista de pedaços: trechos de linhas do arquivo original e trechos de linhas
      novas (``_Piece``). Inserir ou apagar linhas só mexe nessa lista, então os números de linha
      seguintes se ajustam sozinhos e ``total_lines`` acompanha as edições.
    - O salvamento copia do mmap, em blocos, tudo o que não foi editado; só as linhas novas
      e a última passam pelo Python. Depois de salvar o arquivo é reaberto e reindexado.
    """

    def __init__(
        self,
        path: Path,
        encoding: str,
        eol: str,
        on_ready: Callable[[int], None],
    ) -> None:
        self._path = Path(path)
        self._encoding = encoding
        self._on_ready = on_ready

        self._f: Any = None
        self._mm: mmap.mmap | None = None
        self._size = 0
        self._marks = array("Q", [0])
        self._pieces: list[_Piece] = []
        self._orig_total = 0
        self._final_nl = True  # o arquivo original termina em quebra de linha
        self._lock = threading.RLock()

        self.is_ready = False
        self.total_lines = 0  # linhas do texto atual (com as edições)
        self.error: str | None = None
        self.detected_eol = ""  # "\n" ou "\r\n" quando o arquivo todo usa o mesmo; "" se misto ou indefinido

        self._cancelled = False
        self._thread = threading.Thread(target=self._build_index, daemon=True, name="vfb-index")
        self._thread.start()

    # --- índice ---------------------------------------------------------------------------

    def _open(self) -> None:
        self._f = open(self._path, "rb")  # noqa: SIM115 - fica aberto enquanto o mmap existir
        self._size = self._path.stat().st_size
        self._mm = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ) if self._size else None

    def _release(self) -> None:
        with contextlib.suppress(OSError, ValueError, BufferError):
            if self._mm is not None:
                self._mm.close()
        self._mm = None
        with contextlib.suppress(OSError):
            if self._f is not None:
                self._f.close()
        self._f = None

    def _index(self) -> bool:
        """Abre o arquivo e monta o índice; ``False`` se foi cancelado."""
        self._open()
        if self._mm is None:
            self._publish(array("Q", [0]), 1, "", True)
            return True
        found = scan(self._mm, self._size, lambda: self._cancelled, use_numpy=_USE_NUMPY)
        if found is None:
            return False
        total = found.newlines + (0 if self._mm[self._size - 1 : self._size] == b"\n" else 1)
        eol = ""
        if found.newlines:
            if found.crlf == found.newlines and found.cr == found.crlf:
                eol = "\r\n"
            elif found.crlf == 0 and found.cr == 0:
                eol = "\n"
        self._publish(found.marks, total, eol, self._mm[self._size - 1 : self._size] == b"\n")
        return True

    def _publish(self, marks: array, total: int, eol: str, final_nl: bool) -> None:
        with self._lock:
            self._marks = marks
            self._orig_total = self.total_lines = total
            self._pieces = [_Piece(0, total)]
            self._final_nl = final_nl
            self.detected_eol = eol
            self.is_ready = True

    def _build_index(self) -> None:
        try:
            if self._index():
                self._on_ready(self.total_lines)
        except (OSError, ValueError) as exc:
            if not self._cancelled:
                self.error = str(exc)
                self._on_ready(0)

    # --- leitura --------------------------------------------------------------------------

    def _line_start(self, line: int) -> int:
        """Deslocamento em bytes do início de ``line`` (``total_lines`` devolve o fim do arquivo)."""
        if line >= self._orig_total:
            return self._size
        group, rest = divmod(line, STRIDE)
        pos = self._marks[group]
        mm = self._mm
        for _ in range(rest):
            pos = mm.find(b"\n", pos) + 1
        return pos

    def _read_lines(self, start: int, end: int) -> list[str]:
        """Linhas do arquivo no disco (sem as edições), em uma única leitura e decodificação."""
        end = min(end, self._orig_total)
        if start >= end:
            return []
        if self._mm is None:
            return [""]
        text = self._mm[self._line_start(start) : self._line_start(end)].decode(self._encoding, errors="replace")
        parts = text.split("\n")
        tail = parts.pop()  # vazio se o trecho termina em quebra; senão, a última linha sem terminador
        lines = [p[:-1] if p.endswith("\r") else p for p in parts]
        if tail:
            lines.append(tail)
        return lines

    def get_lines(self, start: int, end: int) -> list[str]:
        """Linhas ``[start, end)`` (base 0) do texto atual, com as edições."""
        if not self.is_ready:
            return []
        with self._lock:
            return self._composed(start, end)

    def _composed(self, start: int, end: int) -> list[str]:
        out: list[str] = []
        pos = 0
        for piece in self._pieces:
            nxt = pos + piece.count
            if nxt > start and pos < end:
                lo, hi = max(start, pos) - pos, min(end, nxt) - pos
                if piece.lines is None:
                    out.extend(self._read_lines(piece.start + lo, piece.start + hi))
                else:
                    out.extend(piece.lines[lo:hi])
            pos = nxt
            if pos >= end:
                break
        return out

    def _split(self, pos: int) -> int:
        """Garante que há uma divisa de pedaço na linha ``pos`` e devolve o índice do pedaço que começa nela."""
        at = 0
        for i, piece in enumerate(self._pieces):
            if at == pos:
                return i
            if at < pos < at + piece.count:
                cut = pos - at
                if piece.lines is None:
                    head, tail = _Piece(piece.start, cut), _Piece(piece.start + cut, piece.count - cut)
                else:
                    head, tail = _Piece(0, cut, piece.lines[:cut]), _Piece(0, piece.count - cut, piece.lines[cut:])
                self._pieces[i : i + 1] = [head, tail]
                return i + 1
            at += piece.count
        return len(self._pieces)

    def _coalesce(self) -> None:
        merged: list[_Piece] = []
        for piece in self._pieces:
            if piece.count == 0:
                continue
            last = merged[-1] if merged else None
            if last is not None and last.lines is None and piece.lines is None and last.start + last.count == piece.start:
                last.count += piece.count
            elif last is not None and last.lines is not None and piece.lines is not None:
                last.lines = last.lines + piece.lines
                last.count += piece.count
            else:
                merged.append(piece)
        self._pieces = merged

    def _replace(self, start: int, count: int, new: list[str]) -> None:
        """Troca as ``count`` linhas a partir de ``start`` por ``new`` (que pode ter outro tamanho)."""
        first = self._split(start)
        last = self._split(start + count)
        self._pieces[first:last] = [_Piece(0, len(new), list(new))] if new else []
        self.total_lines += len(new) - count
        self._coalesce()

    def flush_widget_edits(
        self,
        widget_lines: list[str],
        viewport_start: int,
        old_count: int | None = None,
        display: Callable[[str], str] | None = None,
    ) -> None:
        """Incorpora ao texto o que mudou na janela do widget.

        ``old_count`` é quantas linhas a janela tinha quando foi carregada (o widget pode ter hoje
        mais ou menos). ``display`` é a transformação que o editor aplica ao exibir (remover
        caracteres invisíveis, truncar linhas enormes): uma linha que só difere por isso não conta
        como edição e o texto original dela é mantido.
        """
        if not self.is_ready:
            return
        with self._lock:
            count = old_count if old_count is not None else min(len(widget_lines), self.total_lines - viewport_start)
            current = self._composed(viewport_start, viewport_start + count)
            shown = [display(ln) for ln in current] if display else current
            if shown == widget_lines:
                return
            head = 0
            limit = min(len(shown), len(widget_lines))
            while head < limit and shown[head] == widget_lines[head]:
                head += 1
            tail = 0
            while tail < limit - head and shown[-1 - tail] == widget_lines[-1 - tail]:
                tail += 1
            old_mid = shown[head : len(shown) - tail]
            new_mid = widget_lines[head : len(widget_lines) - tail]
            base = viewport_start + head
            if len(old_mid) * len(new_mid) <= 400_000:
                ops = difflib.SequenceMatcher(None, old_mid, new_mid, autojunk=False).get_opcodes()
            else:
                ops = [("replace", 0, len(old_mid), 0, len(new_mid))]
            for tag, i1, i2, j1, j2 in reversed(ops):
                if tag != "equal":
                    self._replace(base + i1, i2 - i1, new_mid[j1:j2])

    def has_edits(self) -> bool:
        """``True`` se o texto atual passou por alguma edição em relação ao arquivo."""
        return not (len(self._pieces) == 1 and self._pieces[0].lines is None)

    def edit_count(self) -> int:
        """Quantidade de linhas que vieram de edições."""
        return sum(p.count for p in self._pieces if p.lines is not None)

    # --- salvamento -----------------------------------------------------------------------

    def save_to_path(
        self,
        dest: Path,
        eol: str,
        encoding: str,
        trim_trailing: bool = False,
        insert_final_newline: bool = True,
    ) -> None:
        """Grava o arquivo completo, com as edições, em ``dest`` (escrita atômica).

        Quando o arquivo inteiro já usa ``eol``, a codificação não muda e não há ``trim_trailing``,
        os trechos sem edição são copiados do mmap sem decodificar. Nos demais casos eles são
        convertidos em blocos de linhas. Em seguida o mmap é solto (o Windows não substitui um
        arquivo mapeado) e o resultado é reaberto e reindexado.

        Raises:
            RuntimeError: Se o índice ainda não foi construído.
            OSError:      Erro de I/O ao escrever.
        """
        if not self.is_ready:
            raise RuntimeError("VirtualFileBuffer: índice ainda não pronto")
        target = resolve_target(dest)
        tmp = temp_path_for(target)
        verbatim = self.detected_eol == eol and not trim_trailing and _same_codec(encoding, self._encoding)
        with self._lock:
            try:
                with open(tmp, "wb") as out:
                    self._write_body(out, eol, encoding, trim_trailing, insert_final_newline, verbatim)
            except OSError:
                with contextlib.suppress(OSError):
                    tmp.unlink()
                raise
            self._release()
            try:
                commit_temp(tmp, target)
            except OSError:
                with contextlib.suppress(OSError):
                    tmp.unlink()
                self._open()  # as edições continuam valendo sobre o arquivo original
                raise
            self._reopen(target)

    def _reopen(self, path: Path) -> None:
        self._path = path
        self.is_ready = False
        try:
            self._index()
        except (OSError, ValueError) as exc:
            self.error = str(exc)

    def _write_body(
        self, out: Any, eol: str, encoding: str, trim: bool, final_newline: bool, verbatim: bool
    ) -> None:
        total = self.total_lines
        pos = 0

        def emit(text: str, add_eol: bool) -> None:
            if trim:
                text = text.rstrip()
            out.write((text + (eol if add_eol else "")).encode(encoding, errors="replace"))

        for piece in self._pieces:
            pos += piece.count
            is_last = pos == total
            if piece.lines is None:
                begin, end = piece.start, piece.start + piece.count
                # a última linha do arquivo original pode não ter terminador: ela passa pelo Python
                special = is_last or (end == self._orig_total and not self._final_nl)
                body_end = end - 1 if special else end
                if body_end > begin:
                    self._copy_run(out, begin, body_end, eol, encoding, trim, verbatim)
                if special:
                    emit(self._read_lines(end - 1, end)[0], not is_last or final_newline)
            else:
                lines = piece.lines
                body = lines[:-1] if is_last else lines
                for first in range(0, len(body), _RUN_LINES):
                    chunk = body[first : first + _RUN_LINES]
                    if trim:
                        chunk = [ln.rstrip() for ln in chunk]
                    out.write((eol.join(chunk) + eol).encode(encoding, errors="replace"))
                if is_last:
                    emit(lines[-1], final_newline)

    def _copy_run(self, out: Any, start: int, end: int, eol: str, encoding: str, trim: bool, verbatim: bool) -> None:
        """Escreve as linhas ``[start, end)`` (sem edições), cada uma com seu terminador."""
        if verbatim and self._mm is not None:
            view = memoryview(self._mm)
            try:
                pos, stop = self._line_start(start), self._line_start(end)
                while pos < stop:
                    nxt = min(pos + _COPY_BLOCK, stop)
                    out.write(view[pos:nxt])
                    pos = nxt
            finally:
                view.release()
            return
        for first in range(start, end, _RUN_LINES):
            lines = self._read_lines(first, min(first + _RUN_LINES, end))
            if trim:
                lines = [ln.rstrip() for ln in lines]
            out.write((eol.join(lines) + eol).encode(encoding, errors="replace"))

    # --- ciclo de vida --------------------------------------------------------------------

    def close(self) -> None:
        """Cancela a indexação em andamento e fecha o mmap e o arquivo."""
        self._cancelled = True
        if threading.current_thread() is not self._thread:
            self._thread.join(2.0)
        with self._lock:
            self._release()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self._release()
