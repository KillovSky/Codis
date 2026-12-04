'use strict';
// Host Node das extensões do VS Code: um subconjunto da API `vscode` falando com o Codis por
// JSON em linhas (stdin/stdout). Uso: node node_host.js <pasta-da-extensao> <pasta-de-dados>

const fs = require('fs');
const path = require('path');
const Module = require('module');
const readline = require('readline');

const rawWrite = process.stdout.write.bind(process.stdout);
const [extPath, storagePath] = process.argv.slice(2);

let nextReq = 1;
const pending = new Map();
const handlers = new Map();
const unsupported = new Set();
let activeCtx = { document: null, selections: [], workspace: [] };
let userSettings = {};
let manifest = {};

function send(msg) {
  rawWrite(JSON.stringify(msg) + '\n');
}

function log(level, args) {
  const text = args.map((a) => (typeof a === 'string' ? a : require('util').inspect(a, { depth: 2 }))).join(' ');
  send({ t: 'evt', op: 'log', level, text: text.slice(0, 4000) });
}

for (const level of ['log', 'info', 'warn', 'error', 'debug']) {
  console[level] = (...args) => log(level, args);
}
process.stdout.write = (chunk) => { log('stdout', [String(chunk)]); return true; };
process.stderr.write = (chunk) => { log('stderr', [String(chunk)]); return true; };

function request(op, payload) {
  return new Promise((resolve, reject) => {
    const id = nextReq++;
    pending.set(id, { resolve, reject });
    send({ t: 'req', id, op, ...payload });
  });
}

function noteUnsupported(name) {
  if (!unsupported.has(name)) {
    unsupported.add(name);
    send({ t: 'evt', op: 'unsupported', api: name });
  }
}

// --- tipos básicos --------------------------------------------------------------------

class Disposable {
  constructor(fn) { this._fn = fn; }
  dispose() { if (this._fn) { const f = this._fn; this._fn = null; f(); } }
  static from(...items) { return new Disposable(() => items.forEach((i) => i && i.dispose && i.dispose())); }
}

class EventEmitter {
  constructor() { this._ls = []; this.event = (fn, thisArg) => { const l = thisArg ? fn.bind(thisArg) : fn; this._ls.push(l); return new Disposable(() => { this._ls = this._ls.filter((x) => x !== l); }); }; }
  fire(e) { for (const l of [...this._ls]) { try { l(e); } catch (err) { console.error(err); } } }
  dispose() { this._ls = []; }
}

class Position {
  constructor(line, character) { this.line = line; this.character = character; }
  isEqual(o) { return this.line === o.line && this.character === o.character; }
  isBefore(o) { return this.line < o.line || (this.line === o.line && this.character < o.character); }
  isAfter(o) { return !this.isEqual(o) && !this.isBefore(o); }
  isBeforeOrEqual(o) { return !this.isAfter(o); }
  isAfterOrEqual(o) { return !this.isBefore(o); }
  compareTo(o) { return this.isBefore(o) ? -1 : this.isAfter(o) ? 1 : 0; }
  translate(dl = 0, dc = 0) { return new Position(this.line + dl, this.character + dc); }
  with(line = this.line, character = this.character) { return new Position(line, character); }
}

class Range {
  constructor(a, b, c, d) {
    const s = typeof a === 'number' ? new Position(a, b) : a;
    const e = typeof a === 'number' ? new Position(c, d) : b;
    if (e.isBefore(s)) { this.start = e; this.end = s; } else { this.start = s; this.end = e; }
  }
  get isEmpty() { return this.start.isEqual(this.end); }
  get isSingleLine() { return this.start.line === this.end.line; }
  contains(x) { const p = x instanceof Range ? x : new Range(x, x); return !p.start.isBefore(this.start) && !p.end.isAfter(this.end); }
  isEqual(o) { return this.start.isEqual(o.start) && this.end.isEqual(o.end); }
  with(start = this.start, end = this.end) { return new Range(start, end); }
}

class Selection extends Range {
  constructor(a, b, c, d) {
    super(a, b, c, d);
    const anchor = typeof a === 'number' ? new Position(a, b) : a;
    const active = typeof a === 'number' ? new Position(c, d) : b;
    this.anchor = anchor; this.active = active;
  }
  get isReversed() { return this.anchor.isAfter(this.active); }
}

class Uri {
  constructor(scheme, authority, p, query, fragment) { this.scheme = scheme; this.authority = authority || ''; this.path = p || ''; this.query = query || ''; this.fragment = fragment || ''; }
  get fsPath() { return this.scheme === 'file' ? this.path.replace(/^\/([A-Za-z]:)/, '$1') : this.path; }
  static file(p) { return new Uri('file', '', String(p).replace(/\\/g, '/').replace(/^([A-Za-z]:)/, '/$1')); }
  static parse(s) { const m = /^([a-z][\w+.-]*):(?:\/\/([^/?#]*))?([^?#]*)(?:\?([^#]*))?(?:#(.*))?$/i.exec(String(s)); return m ? new Uri(m[1], m[2], m[3], m[4], m[5]) : Uri.file(s); }
  static joinPath(base, ...parts) { return new Uri(base.scheme, base.authority, path.posix.join(base.path, ...parts)); }
  with(c) { return new Uri(c.scheme ?? this.scheme, c.authority ?? this.authority, c.path ?? this.path, c.query ?? this.query, c.fragment ?? this.fragment); }
  toString() { return this.scheme === 'file' ? 'file://' + this.path : `${this.scheme}://${this.authority}${this.path}`; }
  toJSON() { return { scheme: this.scheme, path: this.path, fsPath: this.fsPath }; }
}

class TextEdit {
  constructor(range, newText) { this.range = range; this.newText = newText; }
  static replace(range, text) { return new TextEdit(range, text); }
  static insert(pos, text) { return new TextEdit(new Range(pos, pos), text); }
  static delete(range) { return new TextEdit(range, ''); }
}

class WorkspaceEdit {
  constructor() { this._edits = []; }
  replace(uri, range, text) { this._edits.push({ uri, edit: TextEdit.replace(range, text) }); }
  insert(uri, pos, text) { this._edits.push({ uri, edit: TextEdit.insert(pos, text) }); }
  delete(uri, range) { this._edits.push({ uri, edit: TextEdit.delete(range) }); }
}

class CancellationTokenSource {
  constructor() { this._e = new EventEmitter(); this.token = { isCancellationRequested: false, onCancellationRequested: this._e.event }; }
  cancel() { this.token.isCancellationRequested = true; this._e.fire(); }
  dispose() {}
}

// --- documento e editor ----------------------------------------------------------------

function buildDocument(snapshot) {
  if (!snapshot) return undefined;
  let text = snapshot.text;
  const lineStarts = () => { const s = [0]; for (let i = 0; i < text.length; i++) if (text[i] === '\n') s.push(i + 1); return s; };
  const doc = {
    uri: Uri.file(snapshot.path || 'untitled'),
    fileName: snapshot.path || 'untitled',
    languageId: snapshot.lang || 'plaintext',
    isUntitled: !snapshot.path,
    isDirty: !!snapshot.dirty,
    isClosed: false,
    version: 1,
    eol: 1,
    get lineCount() { return lineStarts().length; },
    getText(range) {
      if (!range) return text;
      return text.slice(doc.offsetAt(range.start), doc.offsetAt(range.end));
    },
    offsetAt(pos) { const s = lineStarts(); const l = Math.min(Math.max(pos.line, 0), s.length - 1); return Math.min(s[l] + pos.character, l + 1 < s.length ? s[l + 1] - 1 : text.length); },
    positionAt(off) { const s = lineStarts(); off = Math.min(Math.max(off, 0), text.length); let l = 0; while (l + 1 < s.length && s[l + 1] <= off) l++; return new Position(l, off - s[l]); },
    lineAt(arg) {
      const n = typeof arg === 'number' ? arg : arg.line;
      const lines = text.split('\n');
      if (n < 0 || n >= lines.length) throw new Error('Illegal value for `line`');
      const t = lines[n];
      const range = new Range(n, 0, n, t.length);
      const full = new Range(n, 0, n + 1 < lines.length ? n + 1 : n, n + 1 < lines.length ? 0 : t.length);
      return { lineNumber: n, text: t, range, rangeIncludingLineBreak: full, firstNonWhitespaceCharacterIndex: t.length - t.trimStart().length, isEmptyOrWhitespace: t.trim() === '' };
    },
    getWordRangeAtPosition(pos, re) {
      const t = doc.lineAt(pos.line).text; const rx = re || /[A-Za-z0-9_]+/g; const g = new RegExp(rx.source, rx.flags.includes('g') ? rx.flags : rx.flags + 'g'); let m;
      while ((m = g.exec(t))) { if (m.index <= pos.character && pos.character <= m.index + m[0].length) return new Range(pos.line, m.index, pos.line, m.index + m[0].length); if (m[0] === '') g.lastIndex++; }
      return undefined;
    },
    validateRange(r) { return r; }, validatePosition(p) { return p; },
    save() { return Promise.resolve(false); },
    _set(t) { text = t; },
  };
  return doc;
}

function buildEditor(ctx) {
  const doc = buildDocument(ctx.document);
  if (!doc) return undefined;
  const sels = (ctx.selections || []).map((s) => new Selection(s.start.line, s.start.character, s.end.line, s.end.character));
  if (!sels.length) sels.push(new Selection(0, 0, 0, 0));
  const editor = {
    document: doc, selection: sels[0], selections: sels, visibleRanges: [new Range(0, 0, 0, 0)], viewColumn: 1,
    options: { tabSize: 4, insertSpaces: true },
    edit(callback) {
      const ops = [];
      const builder = {
        replace(where, text) { ops.push({ range: where instanceof Range ? where : new Range(where, where), text: String(text) }); },
        insert(pos, text) { ops.push({ range: new Range(pos, pos), text: String(text) }); },
        delete(range) { ops.push({ range, text: '' }); },
        setEndOfLine() {},
      };
      callback(builder);
      const edits = ops.map((o) => ({ range: { start: { line: o.range.start.line, character: o.range.start.character }, end: { line: o.range.end.line, character: o.range.end.character } }, newText: o.text }));
      return request('edit', { edits }).then((r) => { if (r && typeof r.text === 'string') doc._set(r.text); return !!(r && r.ok); });
    },
    insertSnippet(snippet) { const value = typeof snippet === 'string' ? snippet : snippet.value; return editor.edit((b) => b.replace(editor.selection, value.replace(/\$\{\d+:([^}]*)\}|\$\d+/g, '$1'))); },
    revealRange() {}, setDecorations() {}, show() {}, hide() {},
  };
  return editor;
}

// --- API `vscode` ---------------------------------------------------------------------

function unsupportedNamespace(name) {
  return new Proxy({}, {
    get(_, prop) {
      if (prop === 'then' || typeof prop === 'symbol') return undefined;
      return () => { noteUnsupported(`${name}.${String(prop)}`); return new Disposable(() => {}); };
    },
  });
}

function messageFn(level) {
  return (message, ...rest) => {
    const items = rest.filter((x) => typeof x === 'string' || (x && typeof x.title === 'string'));
    const titles = items.map((x) => (typeof x === 'string' ? x : x.title));
    return request('message', { level, text: String(message), items: titles }).then((i) => (typeof i === 'number' && i >= 0 ? items[i] : undefined));
  };
}

function getConfiguration(section) {
  const props = ((manifest.contributes || {}).configuration || {});
  const all = Array.isArray(props) ? Object.assign({}, ...props.map((p) => p.properties || {})) : (props.properties || {});
  const read = (key) => {
    const full = section ? `${section}.${key}` : key;
    if (Object.prototype.hasOwnProperty.call(userSettings, full)) return userSettings[full];
    return all[full] ? all[full].default : undefined;
  };
  return {
    get(key, dflt) { const v = read(key); return v === undefined ? dflt : v; },
    has(key) { return read(key) !== undefined; },
    inspect(key) { return { key, defaultValue: read(key) }; },
    update(key, value) { userSettings[section ? `${section}.${key}` : key] = value; return Promise.resolve(); },
  };
}

const onNever = () => new EventEmitter().event;

const vscode = {
  version: '1.85.0',
  Disposable, EventEmitter, Position, Range, Selection, Uri, TextEdit, WorkspaceEdit, CancellationTokenSource,
  StatusBarAlignment: { Left: 1, Right: 2 }, ConfigurationTarget: { Global: 1, Workspace: 2, WorkspaceFolder: 3 },
  ViewColumn: { Active: -1, Beside: -2, One: 1, Two: 2, Three: 3 }, ExtensionMode: { Production: 1, Development: 2, Test: 3 },
  DiagnosticSeverity: { Error: 0, Warning: 1, Information: 2, Hint: 3 }, EndOfLine: { LF: 1, CRLF: 2 },
  TextEditorRevealType: { Default: 0, InCenter: 1, InCenterIfOutsideViewport: 2, AtTop: 3 },
  commands: {
    registerCommand(id, fn, thisArg) { handlers.set(id, thisArg ? fn.bind(thisArg) : fn); send({ t: 'evt', op: 'command', id }); return new Disposable(() => handlers.delete(id)); },
    registerTextEditorCommand(id, fn, thisArg) {
      return vscode.commands.registerCommand(id, (...a) => { const ed = vscode.window.activeTextEditor; if (!ed) return undefined; return ed.edit((b) => fn.call(thisArg, ed, b, ...a)); });
    },
    executeCommand(id, ...args) {
      const h = handlers.get(id);
      if (h) { try { return Promise.resolve(h(...args)); } catch (e) { return Promise.reject(e); } }
      noteUnsupported(`commands.executeCommand(${id})`);
      return Promise.resolve(undefined);
    },
    getCommands() { return Promise.resolve([...handlers.keys()]); },
  },
  window: {
    get activeTextEditor() { return buildEditorCached(); },
    get visibleTextEditors() { const e = buildEditorCached(); return e ? [e] : []; },
    showInformationMessage: messageFn('info'), showWarningMessage: messageFn('warning'), showErrorMessage: messageFn('error'),
    showInputBox(options = {}) { return request('input', { prompt: options.prompt || options.title || '', value: options.value || '', password: !!options.password }).then((v) => (typeof v === 'string' ? v : undefined)); },
    showQuickPick(items, options = {}) {
      return Promise.resolve(items).then((list) => {
        const labels = list.map((i) => (typeof i === 'string' ? i : i.label));
        return request('pick', { title: options.title || options.placeHolder || '', items: labels, multi: !!options.canPickMany }).then((r) => {
          if (options.canPickMany) return Array.isArray(r) ? r.map((i) => list[i]) : undefined;
          return typeof r === 'number' && r >= 0 ? list[r] : undefined;
        });
      });
    },
    setStatusBarMessage(text, hide) { send({ t: 'evt', op: 'status', text: String(text) }); const d = new Disposable(() => send({ t: 'evt', op: 'status', text: '' })); if (typeof hide === 'number') setTimeout(() => d.dispose(), hide); return d; },
    createStatusBarItem() {
      let text = ''; let shown = false;
      const push = () => send({ t: 'evt', op: 'status', text: shown ? text : '' });
      return { get text() { return text; }, set text(v) { text = v; if (shown) push(); }, show() { shown = true; push(); }, hide() { shown = false; push(); }, dispose() { shown = false; push(); } };
    },
    createOutputChannel(name) {
      const emit = (text) => send({ t: 'evt', op: 'output', channel: name, text });
      return { name, append: (v) => emit(String(v)), appendLine: (v) => emit(String(v) + '\n'), replace: (v) => emit(String(v) + '\n'), clear() {}, show() {}, hide() {}, dispose() {} };
    },
    withProgress(_o, task) { return Promise.resolve(task({ report() {} }, new CancellationTokenSource().token)); },
    onDidChangeActiveTextEditor: onNever(), onDidChangeTextEditorSelection: onNever(), onDidChangeVisibleTextEditors: onNever(), onDidChangeWindowState: onNever(),
    createTerminal() { noteUnsupported('window.createTerminal'); return { sendText() {}, show() {}, dispose() {} }; },
    createWebviewPanel() { noteUnsupported('window.createWebviewPanel'); throw new Error('Webview não é suportado pelo Codis'); },
    registerTreeDataProvider() { noteUnsupported('window.registerTreeDataProvider'); return new Disposable(() => {}); },
    createTextEditorDecorationType() { return { key: 'x', dispose() {} }; },
  },
  workspace: {
    get workspaceFolders() { return (activeCtx.workspace || []).map((p, i) => ({ uri: Uri.file(p), name: path.basename(p), index: i })); },
    get rootPath() { return (activeCtx.workspace || [])[0]; },
    get name() { return path.basename((activeCtx.workspace || [''])[0] || ''); },
    get textDocuments() { const e = buildEditorCached(); return e ? [e.document] : []; },
    getConfiguration,
    onDidChangeConfiguration: onNever(), onDidChangeTextDocument: onNever(), onDidSaveTextDocument: onNever(), onDidOpenTextDocument: onNever(), onDidCloseTextDocument: onNever(), onDidChangeWorkspaceFolders: onNever(),
    getWorkspaceFolder(uri) { return (vscode.workspace.workspaceFolders || []).find((f) => uri.fsPath.startsWith(f.uri.fsPath)); },
    asRelativePath(p) { const f = (activeCtx.workspace || [])[0]; const s = typeof p === 'string' ? p : p.fsPath; return f && s.startsWith(f) ? path.relative(f, s) : s; },
    applyEdit() { noteUnsupported('workspace.applyEdit'); return Promise.resolve(false); },
    openTextDocument() { noteUnsupported('workspace.openTextDocument'); return Promise.reject(new Error('openTextDocument não é suportado pelo Codis')); },
    registerTextDocumentContentProvider() { return new Disposable(() => {}); },
    findFiles() { noteUnsupported('workspace.findFiles'); return Promise.resolve([]); },
    fs: { readFile() { return Promise.reject(new Error('workspace.fs não é suportado pelo Codis')); } },
  },
  env: {
    appName: 'Codis', appRoot: '', language: 'pt-br', uiKind: 1, machineId: 'codis', sessionId: 'codis', remoteName: undefined, shell: '',
    clipboard: { readText: () => request('clipboard', { op: 'read' }).then((v) => v || ''), writeText: (t) => request('clipboard', { op: 'write', text: String(t) }).then(() => undefined) },
    openExternal() { noteUnsupported('env.openExternal'); return Promise.resolve(false); },
  },
  extensions: {
    getExtension(id) { return id.toLowerCase() === `${manifest.publisher}.${manifest.name}`.toLowerCase() ? { id, extensionPath: extPath, packageJSON: manifest, isActive: true, exports: undefined } : undefined; },
    get all() { return []; }, onDidChange: onNever(),
  },
  languages: unsupportedNamespace('languages'), debug: unsupportedNamespace('debug'), tasks: unsupportedNamespace('tasks'),
  scm: unsupportedNamespace('scm'), tests: unsupportedNamespace('tests'), notebooks: unsupportedNamespace('notebooks'),
  authentication: unsupportedNamespace('authentication'), lm: unsupportedNamespace('lm'), chat: unsupportedNamespace('chat'),
};

let cachedEditor = null; let cachedFor = null;
function buildEditorCached() { if (cachedFor !== activeCtx) { cachedEditor = buildEditor(activeCtx); cachedFor = activeCtx; } return cachedEditor; }

// --- memento e contexto -----------------------------------------------------------------

function memento(file, persist) {
  let data = {};
  const target = path.join(storagePath, file);
  if (persist) { try { data = JSON.parse(fs.readFileSync(target, 'utf8')); } catch (_) { data = {}; } }
  const save = () => { if (persist) { try { fs.writeFileSync(target, JSON.stringify(data)); } catch (_) { /* sem permissão: segue só em memória */ } } };
  return {
    keys: () => Object.keys(data),
    get: (k, d) => (k in data ? data[k] : d),
    update: (k, v) => { if (v === undefined) delete data[k]; else data[k] = v; save(); return Promise.resolve(); },
    setKeysForSync() {},
  };
}

function makeContext() {
  const secrets = new Map();
  return {
    subscriptions: [], extensionPath: extPath, extensionUri: Uri.file(extPath), extensionMode: 1,
    storagePath, globalStoragePath: storagePath, logPath: storagePath, storageUri: Uri.file(storagePath), globalStorageUri: Uri.file(storagePath), logUri: Uri.file(storagePath),
    globalState: memento('global.json', true), workspaceState: memento('workspace.json', true),
    secrets: { get: (k) => Promise.resolve(secrets.get(k)), store: (k, v) => { secrets.set(k, v); return Promise.resolve(); }, delete: (k) => { secrets.delete(k); return Promise.resolve(); }, onDidChange: onNever() },
    environmentVariableCollection: { replace() {}, append() {}, prepend() {}, clear() {} },
    asAbsolutePath: (rel) => path.join(extPath, rel),
    extension: { id: `${manifest.publisher}.${manifest.name}`, extensionPath: extPath, packageJSON: manifest },
  };
}

// --- carregamento ------------------------------------------------------------------------

// Permissões concedidas a esta extensão (vêm na mensagem `init`). Sem elas valem as restrições
// básicas; com o modelo de permissões do Node ativo, o próprio Node as impõe também.
let granted = new Set();
const can = (perm) => granted.has('unrestricted') || granted.has(perm);
const PROCESS_MODULES = new Set(['child_process', 'worker_threads', 'cluster']);

const originalLoad = Module._load;
Module._load = function (request_, parent, isMain) {
  const name = request_.replace(/^node:/, '');
  if (request_ === 'vscode') return vscode;
  if (PROCESS_MODULES.has(name) && !can('process')) {
    throw new Error(`O módulo '${name}' exige a permissão "Processos" desta extensão`);
  }
  return originalLoad.apply(this, arguments);
};

function applyPermissions(list) {
  granted = new Set(Array.isArray(list) ? list : []);
  if (!can('native')) {
    process.dlopen = () => { throw new Error('Carregar módulos nativos exige a permissão "Módulos nativos" desta extensão'); };
  }
}

let extModule = null;
let context = null;

async function init(msg) {
  applyPermissions(msg.permissions);
  userSettings = msg.settings || {};
  activeCtx = { document: null, selections: [], workspace: msg.workspace || [] };
  try { fs.mkdirSync(storagePath, { recursive: true }); } catch (_) { /* já existe ou sem permissão */ }
  manifest = JSON.parse(fs.readFileSync(path.join(extPath, 'package.json'), 'utf8'));
  const main = msg.main || manifest.main || 'extension.js';
  const entry = path.resolve(extPath, main);
  if (!entry.startsWith(path.resolve(extPath) + path.sep)) throw new Error('main fora da pasta da extensão');
  const resolved = fs.existsSync(entry) ? entry : (fs.existsSync(entry + '.js') ? entry + '.js' : entry);
  extModule = require(resolved);
  context = makeContext();
  if (extModule && typeof extModule.activate === 'function') await extModule.activate(context);
  send({ t: 'ready', commands: [...handlers.keys()], unsupported: [...unsupported] });
}

async function exec(msg) {
  activeCtx = msg.ctx || activeCtx;
  const h = handlers.get(msg.command);
  if (!h) throw new Error(`comando '${msg.command}' não está registrado pela extensão`);
  const value = await h(...(msg.args || []));
  send({ t: 'result', id: msg.id, ok: true, value: value === undefined ? null : JSON.parse(JSON.stringify(value, (k, v) => (typeof v === 'function' ? undefined : v))) });
}

async function shutdown() {
  try { if (context) for (const d of context.subscriptions) { try { d && d.dispose && d.dispose(); } catch (_) { /* segue */ } } } catch (_) { /* segue */ }
  try { if (extModule && typeof extModule.deactivate === 'function') await extModule.deactivate(); } catch (_) { /* segue */ }
  process.exit(0);
}

const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
  let msg;
  try { msg = JSON.parse(line); } catch (_) { return; }
  if (msg.t === 'init') init(msg).catch((e) => send({ t: 'error', where: 'activate', message: String((e && e.stack) || e).slice(0, 4000) }));
  else if (msg.t === 'exec') exec(msg).catch((e) => send({ t: 'result', id: msg.id, ok: false, error: String((e && e.message) || e).slice(0, 2000) }));
  else if (msg.t === 'reply') { const p = pending.get(msg.id); if (p) { pending.delete(msg.id); msg.ok === false ? p.reject(new Error(msg.error || 'recusado')) : p.resolve(msg.value); } }
  else if (msg.t === 'shutdown') shutdown();
});
rl.on('close', () => process.exit(0));
process.on('uncaughtException', (e) => send({ t: 'evt', op: 'log', level: 'error', text: String((e && e.stack) || e).slice(0, 4000) }));
process.on('unhandledRejection', (e) => send({ t: 'evt', op: 'log', level: 'error', text: 'Promise rejeitada: ' + String((e && e.message) || e).slice(0, 2000) }));
