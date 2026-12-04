"""Execução opcional de código de extensões: confirmações, hosts Node e Python e limites de segurança."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

from src.extcompat import ExtensionStore
from src.extcompat.code import (
    RISK_PHRASE,
    CodeManager,
    CodeState,
    HostError,
    consent,
    locate,
    phrase_ok,
)
from src.extcompat.code.host import ExtensionHost, HostSpec, clean_env

NODE = locate.find("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js não está instalado")
PY = locate.find("python")

DOC = "primeira linha\nsegunda linha\n"


class FakeBridge:
    """Faz o papel da interface: guarda o que a extensão pediu e responde como o usuário responderia."""

    def __init__(self) -> None:
        self.text = DOC
        self.selection = {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 7}}
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.answers: dict[str, Any] = {"input": "Ana", "pick": 1, "message": 0, "clipboard": "copiado"}
        self.lock = threading.Lock()

    def context(self) -> dict[str, Any]:
        return {"document": {"text": self.text, "path": "/tmp/a.txt", "lang": "text", "dirty": False},
                "selections": [self.selection], "workspace": ["/tmp"]}

    def request(self, ext_id: str, op: str, payload: dict[str, Any]) -> Any:
        with self.lock:
            self.requests.append((op, payload))
        if op == "edit":
            lines = self.text.split("\n")
            for e in sorted(payload["edits"], key=lambda e: (e["range"]["start"]["line"], e["range"]["start"]["character"]), reverse=True):
                (sl, sc), (el, ec) = ((e["range"][k]["line"], e["range"][k]["character"]) for k in ("start", "end"))
                joined = "\n".join(lines)
                starts = [0]
                for ln in lines[:-1]:
                    starts.append(starts[-1] + len(ln) + 1)
                joined = joined[: starts[sl] + sc] + e["newText"] + joined[starts[el] + ec :]
                lines = joined.split("\n")
            self.text = "\n".join(lines)
            return {"ok": True, "text": self.text}
        return self.answers.get(op)

    def event(self, ext_id: str, op: str, payload: dict[str, Any]) -> None:
        with self.lock:
            self.events.append((op, payload))

    def ops(self) -> list[str]:
        return [op for op, _ in self.requests]


class FakeSink:
    def __init__(self) -> None:
        self.commands: dict[str, tuple[str, str, Any]] = {}

    def add(self, owner, cmd_id, label, category, handler):
        self.commands[cmd_id] = (label, category, handler)

    def remove(self, owner):
        prefix = owner.removeprefix("ext:")
        self.commands = {k: v for k, v in self.commands.items() if not k.startswith(f"ext.{prefix}.")}


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


VSCODE_JS = """
const vscode = require('vscode');
exports.activate = function (context) {
  const reg = vscode.commands.registerCommand;
  context.subscriptions.push(reg('demo.upper', async () => {
    const ed = vscode.window.activeTextEditor;
    const text = ed.document.getText(ed.selection);
    await ed.edit((b) => b.replace(ed.selection, text.toUpperCase()));
    await vscode.window.showInformationMessage('convertido: ' + text.length);
  }));
  reg('demo.ask', async () => 'oi ' + (await vscode.window.showInputBox({ prompt: 'nome' })));
  reg('demo.out', () => { const c = vscode.window.createOutputChannel('demo'); c.appendLine('linha de saída'); vscode.window.setStatusBarMessage('pronto'); });
  reg('demo.spawn', () => { try { require('node:child_process'); return 'rodou'; } catch (e) { return 'bloqueado'; } });
  reg('demo.leitura', () => require('fs').readFileSync('/etc/hostname', 'utf8'));
  reg('demo.config', () => vscode.workspace.getConfiguration('demo').get('largura', 0));
  reg('demo.trava', () => new Promise(() => {}));
  reg('demo.quebra', () => { throw new Error('falhou de propósito'); });
  vscode.languages.registerHoverProvider('*', {});
};
"""


def make_node_ext(root: Path, js: str = VSCODE_JS) -> Path:
    write(root, "package.json", json.dumps({
        "name": "demo", "publisher": "acme", "version": "1.0.0", "main": "./extension.js", "engines": {"vscode": "^1.80.0"},
        "contributes": {"commands": [{"command": "demo.upper", "title": "Demo: maiúsculas"}, {"command": "demo.ask", "title": "Demo: perguntar"}],
                        "configuration": {"properties": {"demo.largura": {"type": "number", "default": 80}}}},
    }))
    write(root, "extension.js", js)
    return root


@pytest.fixture
def env(tmp_path):
    store = ExtensionStore(tmp_path / "store", known=lambda: set())
    bridge, sink = FakeBridge(), FakeSink()
    state = CodeState(tmp_path / "state" / "code_state.json")
    manager = CodeManager(state, store, sink, bridge, data_root=tmp_path / "data")
    yield manager, store, bridge, sink, state
    manager.stop_all()


def prepared(env, make, name="ext"):
    manager, store, *_ = env
    src = make(Path(store.root).parent / "src" / name)
    ext = store.install(src)
    manager.state.set_enabled(True)
    manager.confirm(ext)
    return ext


# --- consentimento ----------------------------------------------------------------------------


def test_frase_de_confirmacao_ignora_caixa_e_espacos():
    assert phrase_ok("  assumo   o risco ", RISK_PHRASE) and not phrase_ok("assumo", RISK_PHRASE)


def test_impressao_digital_muda_quando_um_arquivo_muda(tmp_path):
    write(tmp_path, "a.js", "1")
    first = consent.fingerprint(tmp_path)
    write(tmp_path, "a.js", "2")
    assert first[0] != consent.fingerprint(tmp_path)[0] and first[1] == 1


def test_impressao_digital_recusa_pacote_grande_demais(tmp_path, monkeypatch):
    write(tmp_path, "a.js", "x" * 100)
    monkeypatch.setattr(consent, "MAX_BYTES", 10)
    assert consent.fingerprint(tmp_path) is None


def test_estado_persiste_e_extensao_perde_confirmacao_se_o_codigo_mudar(env):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    assert manager.status(ext).state in ("ready", "no_runtime")
    reloaded = CodeState(manager.state.path)
    assert reloaded.enabled and reloaded.granted(ext.id, consent.fingerprint(ext.path)[0])
    write(ext.path, "extension.js", "// alterado")
    assert manager.status(ext).state in ("changed", "no_runtime")


def test_nada_executa_com_o_recurso_desligado(env):
    manager, store, *_ = env
    ext = store.install(make_node_ext(Path(store.root).parent / "src" / "e"))
    assert manager.status(ext).state == "off"
    with pytest.raises(HostError):
        manager.run(ext, "demo.upper")
    with pytest.raises(HostError):
        manager.activate(ext)


def test_ambiente_do_processo_nao_leva_credenciais(monkeypatch, tmp_path):
    for key in ("GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "OPENAI_API_KEY", "MEU_SEGREDO"):
        monkeypatch.setenv(key, "x")
    env = clean_env(HostSpec(argv=["x"], cwd=tmp_path, home=tmp_path / "h"))
    assert not {"GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "OPENAI_API_KEY", "MEU_SEGREDO"} & set(env)
    assert env["HOME"] == str(tmp_path / "h") and "PATH" in env


def test_ativar_registra_comandos_na_paleta_e_desativar_remove(env):
    manager, store, bridge, sink, state = env
    ext = prepared(env, make_node_ext)
    if manager.status(ext).state == "no_runtime":
        pytest.skip("Node.js não está instalado")
    manager.activate(ext)
    assert sink.commands[f"ext.{ext.id}.demo.upper"][:2] == ("Demo: maiúsculas", ext.name)
    assert state.active(ext.id) and manager.restore() == [ext.id]
    manager.deactivate(ext.id)
    assert not sink.commands and not state.active(ext.id)


# --- Node (VS Code) ----------------------------------------------------------------------------


@needs_node
def test_node_comando_edita_o_documento_e_mostra_mensagem(env):
    manager, store, bridge, *_ = env
    ext = prepared(env, make_node_ext)
    manager.run(ext, "demo.upper")
    assert bridge.text == "PRIMEIRa linha\nsegunda linha\n"
    assert bridge.ops() == ["edit", "message"] and bridge.requests[1][1]["text"] == "convertido: 7"


@needs_node
def test_node_pedido_de_entrada_volta_ao_codigo(env):
    manager, store, bridge, *_ = env
    ext = prepared(env, make_node_ext)
    assert manager.run(ext, "demo.ask") == "oi Ana"
    assert bridge.requests[0][1]["prompt"] == "nome"


@needs_node
def test_node_saida_status_e_configuracao_padrao(env):
    manager, store, bridge, *_ = env
    ext = prepared(env, make_node_ext)
    manager.run(ext, "demo.out")
    assert manager.run(ext, "demo.config") == 80
    assert any("linha de saída" in line for line in manager.output(ext.id))
    assert ("status", "pronto") in [(op, p.get("text")) for op, p in bridge.events]


@needs_node
def test_node_apis_sem_suporte_sao_avisadas_sem_quebrar(env):
    manager, store, bridge, *_ = env
    ext = prepared(env, make_node_ext)
    manager.run(ext, "demo.config")
    assert any(op == "unsupported" and p["api"] == "languages.registerHoverProvider" for op, p in bridge.events)


@needs_node
def test_node_child_process_e_bloqueado(env):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    assert manager.run(ext, "demo.spawn") == "bloqueado"


@needs_node
def test_node_nao_le_arquivos_fora_da_pasta_da_extensao(env):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    if not NODE.isolated:
        pytest.skip("este Node não tem o modelo de permissões")
    with pytest.raises(HostError, match="ERR_ACCESS_DENIED|Access to this API has been restricted|permission"):
        manager.run(ext, "demo.leitura")


@needs_node
def test_node_erro_no_comando_chega_como_erro_e_o_processo_segue(env):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    with pytest.raises(HostError, match="falhou de propósito"):
        manager.run(ext, "demo.quebra")
    assert manager.run(ext, "demo.config") == 80


@needs_node
def test_node_comando_que_trava_e_encerrado_por_tempo(env, monkeypatch):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    manager.run(ext, "demo.config")  # sobe o processo
    host = manager._hosts[ext.id]
    with pytest.raises(HostError, match="travou"):
        host.execute("demo.trava", [], {"document": None, "selections": [], "workspace": []}, timeout=1.0)
    assert not host.alive and manager.status(ext).state in ("ready", "active")


@needs_node
def test_node_falha_na_ativacao_vira_erro_legivel(env):
    manager, store, *_ = env
    ext = prepared(env, lambda r: make_node_ext(r, "throw new Error('quebrou ao ativar');"))
    with pytest.raises(HostError, match="quebrou ao ativar"):
        manager.run(ext, "demo.upper")


@needs_node
def test_node_modulo_que_nao_existe_falha_sem_derrubar_o_codis(env):
    manager, store, *_ = env
    ext = prepared(env, lambda r: make_node_ext(r, "require('modulo-que-nao-existe');"))
    with pytest.raises(HostError, match="Cannot find module"):
        manager.run(ext, "demo.upper")


@needs_node
def test_node_codigo_alterado_depois_da_confirmacao_nao_inicia(env):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    write(ext.path, "extension.js", VSCODE_JS + "\n// mudou")
    with pytest.raises(HostError, match="mudou"):
        manager.run(ext, "demo.upper")
    assert not manager._hosts


# --- Python (Sublime Text) -----------------------------------------------------------------------

SUBLIME_PY = """
import sublime
import sublime_plugin


class UpperSelectionCommand(sublime_plugin.TextCommand):
    def run(self, edit, sufixo=""):
        for region in self.view.sel():
            self.view.replace(edit, region, self.view.substr(region).upper() + sufixo)
        sublime.status_message("feito")


class PerguntarCommand(sublime_plugin.WindowCommand):
    def run(self):
        self.window.show_input_panel("nome", "", lambda v: self.window.status_message("oi " + v), None, None)


class ProibidoCommand(sublime_plugin.ApplicationCommand):
    def run(self, o="subprocess", alvo=""):
        if o == "subprocess":
            import subprocess, sys
            subprocess.run([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        elif o == "leitura":
            open(alvo).read()
        elif o == "escrita":
            open(alvo, "w").write("x")
        elif o == "dados":
            open(sublime.cache_path() + "/ok.txt", "w").write("x")
"""


def make_sublime_pkg(root: Path) -> Path:
    write(root, "plugin.py", SUBLIME_PY)
    write(root, "Default.sublime-commands", json.dumps([{"caption": "Demo: maiúsculas", "command": "upper_selection", "args": {"sufixo": "!"}}]))
    write(root, "Mono.sublime-color-scheme", json.dumps({"globals": {"background": "#000000", "foreground": "#ffffff"}}))
    return root


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_comandos_sao_descobertos_sem_importar_o_plugin(env):
    manager, store, *_ = env
    ext = store.install(make_sublime_pkg(Path(store.root).parent / "src" / "pkg"))
    names = {c.id: c for c in ext.code.commands}
    assert set(names) == {"upper_selection", "perguntar", "proibido"} and ext.code.runtime == "python"
    assert names["upper_selection"].title == "Demo: maiúsculas" and names["upper_selection"].args == {"sufixo": "!"}


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_comando_de_texto_edita_so_o_que_mudou(env):
    manager, store, bridge, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    manager.run(ext, "upper_selection", {"sufixo": "!"})
    assert bridge.text == "PRIMEIR!a linha\nsegunda linha\n"
    edit = bridge.requests[0][1]["edits"][0]
    assert edit["range"] == {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 7}}
    assert ("status", "feito") in [(op, p.get("text")) for op, p in bridge.events]


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_painel_de_entrada_usa_o_pedido_do_codis(env):
    manager, store, bridge, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    manager.run(ext, "perguntar")
    assert bridge.ops() == ["input"] and ("status", "oi Ana") in [(op, p.get("text")) for op, p in bridge.events]


def proibido(modo, tmp_path):
    """Argumentos do comando `proibido`: ler este arquivo de teste (fora das pastas permitidas) ou gravar em tmp_path."""
    alvo = {"leitura": Path(__file__), "escrita": tmp_path / "fora.txt"}.get(modo, "")
    return {"o": modo, "alvo": str(alvo)}


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
@pytest.mark.parametrize("modo", ["subprocess", "leitura", "escrita"])
def test_sublime_operacoes_perigosas_sao_bloqueadas(env, modo, tmp_path):
    manager, store, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    with pytest.raises(HostError, match="PermissionError"):
        manager.run(ext, "proibido", proibido(modo, tmp_path))
    assert not (tmp_path / "fora.txt").exists()


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_pode_gravar_na_propria_pasta_de_dados(env):
    manager, store, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    manager.run(ext, "proibido", {"o": "dados"})
    assert (manager.data_root / ext.id / "ok.txt").read_text() == "x"


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_comando_inexistente_e_erro_claro(env):
    manager, store, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    with pytest.raises(HostError, match="não existe"):
        manager.run(ext, "nao_existe")


def test_runtime_ausente_e_reportado(env, monkeypatch):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    monkeypatch.setattr(locate, "find", lambda kind, configured=None: None)
    status = manager.status(ext)
    assert status.state == "no_runtime" and "Node.js" in status.text


def test_supervisor_encerra_processo_que_inunda_a_saida(tmp_path, monkeypatch):
    from src.extcompat.code import host as host_mod

    monkeypatch.setattr(host_mod, "FLOOD_LIMIT", 50)
    script = tmp_path / "flood.py"
    script.write_text("import sys\nfor i in range(100000):\n    print('{\"t\":\"evt\",\"op\":\"log\",\"text\":\"x\"}')\n", encoding="utf-8")
    import sys

    h = ExtensionHost("x", HostSpec([sys.executable, str(script)], tmp_path, tmp_path / "home"), lambda op, m: None, lambda op, m: None)
    with pytest.raises(HostError):
        h.start({"t": "init"}, timeout=10)
    assert not h.alive and any("excesso" in line for line in h.output)
    h.stop()


def test_supervisor_nao_inicia_executavel_inexistente(tmp_path):
    h = ExtensionHost("x", HostSpec(["/nao/existe/node"], tmp_path, tmp_path / "home"), lambda op, m: None, lambda op, m: None)
    with pytest.raises(HostError, match="não foi possível iniciar"):
        h.start({"t": "init"})


def test_localiza_runtime_escolhido_pelo_usuario(tmp_path):
    if shutil.which("python3") is None and PY is None:
        pytest.skip("sem Python")
    assert locate.find("python", PY.path).path == PY.path
    assert locate.find("python", str(tmp_path / "nao-existe")) is not None  # cai nos candidatos padrão


def test_falha_na_ativacao_traz_a_saida_real_do_processo(tmp_path):
    import sys

    script = tmp_path / "morre.py"
    script.write_text("import sys\nprint('ERR_ACCESS_DENIED: FileSystemRead', file=sys.stderr)\nsys.exit(3)\n", encoding="utf-8")
    h = ExtensionHost("x", HostSpec([sys.executable, str(script)], tmp_path, tmp_path / "home"), lambda op, m: None, lambda op, m: None)
    with pytest.raises(HostError) as err:
        h.start({"t": "init"}, timeout=10)
    assert "ERR_ACCESS_DENIED" in str(err.value) and "código 3" in str(err.value)
    assert h._proc.stdin.closed and h._proc.stdout.closed and h._proc.stderr.closed


@needs_node
def test_autoteste_desliga_o_isolamento_quando_ele_falha_e_avisa(env):
    import dataclasses

    manager, *_ = env
    broken = dataclasses.replace(NODE, isolation=("--flag-que-nao-existe",))
    check = manager.check_runtime(broken)
    assert not check.problem and not check.runtime.isolated and check.runtime.note
    assert manager.check_runtime(broken) is check  # em cache


@needs_node
def test_autoteste_aprova_node_com_isolamento_funcional(env):
    manager, *_ = env
    check = manager.check_runtime(NODE)
    assert not check.problem and check.runtime.isolation == NODE.isolation


def test_autoteste_reporta_runtime_que_nao_sobe(env, tmp_path):
    import dataclasses

    manager, *_ = env
    fake = tmp_path / "node-falso.py"
    fake.write_text("import sys\nprint('quebrado', file=sys.stderr)\nsys.exit(1)\n", encoding="utf-8")
    import sys

    runtime = locate.RuntimeInfo("python", sys.executable, "3.12", ())
    manager._spec = lambda kind, e, s, r: HostSpec([sys.executable, str(fake)], s, s)  # type: ignore[method-assign]
    check = manager.check_runtime(dataclasses.replace(runtime))
    assert "quebrado" in check.problem


# --- permissões por extensão -----------------------------------------------------------------------

from src.extcompat.code import permissions as perms  # noqa: E402
from src.extcompat.code import sandbox  # noqa: E402

PERMISSIONS_JS = """
const vscode = require('vscode');
exports.activate = function () {
  const reg = vscode.commands.registerCommand;
  reg('p.spawn', () => require('child_process').execSync('echo oi').toString().trim());
  reg('p.leitura', () => require('fs').readFileSync(__ALVO__, 'utf8').length > 0);
  reg('p.env', () => process.env.CODIS_TESTE_SEGREDO || 'ausente');
  reg('p.addon', () => { try { process.dlopen({ exports: {} }, '/nao/existe.node'); } catch (e) { return e.message; } });
};
"""


def test_permissoes_desconhecidas_sao_ignoradas_e_sem_isolamento_vale_tudo():
    assert perms.parse(["files", "xyz", 3, None]) == {"files"}
    assert perms.effective(["unrestricted"]) == set(perms.ALL)
    assert perms.level([]) == perms.NONE and perms.level(["env"]) == perms.MEDIUM
    assert perms.level(["env", "files"]) == perms.HIGH and perms.level(["unrestricted"]) == perms.CRITICAL


def test_frase_de_confirmacao_cresce_com_o_risco():
    assert consent.phrase_for([]) == consent.RUN_PHRASE and consent.phrase_for(["env"]) == consent.RUN_PHRASE
    assert consent.phrase_for(["process"]) == consent.RISK_PHRASE
    assert consent.phrase_for(["files", "unrestricted"]) == consent.UNRESTRICTED_PHRASE


def test_confirmacao_guarda_permissoes_e_antigas_valem_como_nenhuma(env):
    manager, store, *_ = env
    ext = prepared(env, make_node_ext)
    assert manager.permissions(ext) == frozenset()
    manager.confirm(ext, {"process", "env", "bogus"})
    assert CodeState(manager.state.path).permissions(ext.id) == {"process", "env"}
    data = json.loads(manager.state.path.read_text(encoding="utf-8"))
    del data["extensions"][ext.id]["permissions"]
    manager.state.path.write_text(json.dumps(data), encoding="utf-8")
    assert CodeState(manager.state.path).permissions(ext.id) == frozenset()


def test_deteccao_sugere_permissoes_pelo_codigo(tmp_path):
    write(tmp_path, "a.js", "const cp = require('child_process'); const t = process.env.TOKEN;")
    write(tmp_path, "b.py", "import ctypes, subprocess\nhome = os.path.expanduser('~')")
    write(tmp_path, "lib/x.node", "bin")
    write(tmp_path, "c.js", "if (process.env.NODE_ENV === 'production') {}")
    found = perms.detect(tmp_path)
    assert set(found) == {"process", "env", "native", "files"}
    assert found["native"] and "c.js" not in found["env"]


def permissions_ext(root):
    return make_node_ext(root, PERMISSIONS_JS.replace("__ALVO__", json.dumps(str(Path(__file__)))))


def test_plano_do_node_traduz_permissoes_em_flags(tmp_path):
    rt = locate.RuntimeInfo("node", "node", "22.0", ("--permission",), allows=("--allow-child-process", "--allow-worker", "--allow-addons"))
    base = sandbox.plan(rt, [], read=[tmp_path], write=[tmp_path])
    assert base.isolated and f"--allow-fs-read={tmp_path}" in base.flags and "--allow-child-process" not in base.flags
    wide = sandbox.plan(rt, ["files", "process", "native"])
    assert wide.isolated and {"--allow-fs-read=*", "--allow-fs-write=*", "--allow-child-process", "--allow-addons"} <= set(wide.flags)
    assert sandbox.plan(rt, ["unrestricted"]).flags == () and not sandbox.plan(rt, ["unrestricted"]).isolated


def test_plano_avisa_quando_o_node_nao_consegue_liberar_so_a_permissao(tmp_path):
    old = locate.RuntimeInfo("node", "node", "20.0", ("--experimental-permission",), allows=("--allow-child-process",))
    plan = sandbox.plan(old, ["native"])
    assert not plan.isolated and plan.flags == () and "Módulos nativos" in plan.notes[0]
    assert sandbox.plan(locate.RuntimeInfo("node", "node", "18.0"), []).notes  # sem modelo de permissões


@needs_node
def test_node_com_permissao_de_processos_executa_child_process(env):
    manager, store, *_ = env
    ext = prepared(env, permissions_ext)
    if "--allow-child-process" not in NODE.allows and NODE.isolated:
        pytest.skip("este Node não libera child_process separadamente")
    with pytest.raises(HostError):
        manager.run(ext, "p.spawn")
    manager.confirm(ext, {"process"})
    assert manager.run(ext, "p.spawn") == "oi"


@needs_node
def test_node_com_permissao_de_arquivos_le_fora_da_pasta(env):
    manager, store, *_ = env
    ext = prepared(env, permissions_ext)
    manager.confirm(ext, {"files"})
    assert manager.run(ext, "p.leitura") is True


@needs_node
def test_node_ambiente_so_chega_com_a_permissao(env, monkeypatch):
    manager, store, *_ = env
    monkeypatch.setenv("CODIS_TESTE_SEGREDO", "valor")
    ext = prepared(env, permissions_ext)
    assert manager.run(ext, "p.env") == "ausente"
    manager.confirm(ext, {"env"})  # reinicia o processo com o novo ambiente
    assert manager.run(ext, "p.env") == "valor"


@needs_node
def test_node_modulo_nativo_so_com_a_permissao(env):
    manager, store, *_ = env
    ext = prepared(env, permissions_ext)
    assert "Módulos nativos" in manager.run(ext, "p.addon")
    manager.confirm(ext, {"unrestricted"})
    assert "Módulos nativos" not in (manager.run(ext, "p.addon") or "")


@needs_node
def test_node_sem_isolamento_ignora_o_modelo_de_permissoes(env):
    manager, store, *_ = env
    ext = prepared(env, permissions_ext)
    manager.confirm(ext, {"unrestricted"})
    assert manager.run(ext, "p.spawn") == "oi" and manager.run(ext, "p.leitura") is True


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
@pytest.mark.parametrize(("modo", "perm"), [("subprocess", "process"), ("leitura", "files"), ("escrita", "files")])
def test_sublime_permissao_libera_a_operacao_bloqueada(env, modo, perm, tmp_path):
    manager, store, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    with pytest.raises(HostError, match="exige a permissão"):
        manager.run(ext, "proibido", proibido(modo, tmp_path))
    manager.confirm(ext, {perm})
    manager.run(ext, "proibido", proibido(modo, tmp_path))
    if modo == "escrita":
        assert (tmp_path / "fora.txt").read_text() == "x"


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_dispositivo_nulo_nao_conta_como_leitura_fora_da_pasta(tmp_path):
    # No Windows, subprocess.DEVNULL abre "nul"; o gancho não pode tratar isso como acesso a arquivo.
    script = (
        "import importlib.util, os, sys\n"
        "pasta, caminho = sys.argv[1], sys.argv[2]\n"
        "sys.argv = ['py_host.py', pasta, pasta]\n"
        "spec = importlib.util.spec_from_file_location('py_host', caminho)\n"
        "host = importlib.util.module_from_spec(spec); spec.loader.exec_module(host)\n"
        "host._READ_ROOTS = []; host._WRITE_ROOTS = []\n"
        "host._audit('open', (os.devnull, 'r'))\n"
        "host._audit('open', (os.devnull, 'w'))\n"
        "try:\n"
        "    host._audit('open', (pasta + '/outro.txt', 'r'))\n"
        "except PermissionError:\n"
        "    print('bloqueado', file=sys.__stdout__)\n"
    )
    hosts = Path(__file__).resolve().parent.parent / "src" / "extcompat" / "code" / "hosts" / "py_host.py"
    out = subprocess.run([PY.path, "-c", script, str(tmp_path), str(hosts)],
                         capture_output=True, text=True, timeout=30, check=False)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "bloqueado"


@pytest.mark.skipif(PY is None, reason="Python não encontrado")
def test_sublime_sem_isolamento_nao_instala_o_gancho(env, tmp_path):
    manager, store, *_ = env
    ext = prepared(env, make_sublime_pkg, "pkg")
    manager.confirm(ext, {"unrestricted"})
    manager.run(ext, "proibido", proibido("escrita", tmp_path))
    assert (tmp_path / "fora.txt").exists()


def test_ambiente_completo_so_com_a_permissao_de_ambiente(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    spec = HostSpec(argv=["x"], cwd=tmp_path, home=tmp_path / "h", permissions=frozenset({"env"}))
    assert clean_env(spec)["GITHUB_TOKEN"] == "x" and clean_env(spec)["CODIS_EXTENSION_HOST"] == "1"
    assert "GITHUB_TOKEN" not in clean_env(HostSpec(argv=["x"], cwd=tmp_path, home=tmp_path / "h"))
