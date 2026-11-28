"""MCP-сервер AI Limits (1.6.3): для модели-оркестратора — субагенты agy под сохранёнными Google-аккаунтами AI Limits,
у каждой сессии свой набор навыков, MCP-серверов, плагинов и разрешений. Только стандартная библиотека.

Работает внутри окна AI Limits (галочка «MCP-сервер» в меню ⚙): транспорт Streamable HTTP, адрес
http://127.0.0.1:<порт>/mcp?key=<ключ> — только с этого ПК; без верного ключа и с чужим Origin (страница в
браузере) — отказ. В настройки программ AI Limits ничего не пишет: подключает сама модель по промту («Скопировать
промт для MCP-сервера» в меню ⚙). Инструменты: catalog, list_accounts, list_profiles, save_profile, run_task,
get_task, list_sessions, open_window. Токены, ключи и адреса MCP-серверов не выдаются. Сессии — agent_sessions.py.
"""
import hmac
import http.server
import json
import os
import secrets
import socket
import sys
import threading
import types
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent_sessions as S  # noqa: E402
import version  # noqa: E402
from i18n import T  # noqa: E402

DEFAULT_PORT = 47811  # постоянный: ссылка в программах не меняется

SERVER = {"name": "ai-limits", "version": version.__version__}
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = (
    "Runs Gemini sub-agents through the Antigravity CLI (agy) under the owner's saved Google accounts, several at "
    "once. Each session gets only what you pass: skills, MCP servers, plugins, permission rules, model, effort, "
    "mode, working folder and instructions. Call `catalog` first to see what exists, `list_accounts` for account "
    "names. `run_task` with wait=false returns a session id at once; poll `get_task`. Pass `session` to continue a "
    "closed session (same conversation). Never ask a sub-agent to run /logout.")

_SET = {  # общая схема набора сессии
    "profile": {"type": "string", "description": "Saved profile (see list_profiles); the fields below add to it."},
    "skills": {"type": "array", "items": {"type": "string"}, "description": "Skill names from catalog; [\"*\"] = all."},
    "mcp": {"type": "array", "items": {"type": "string"}, "description": "MCP server names from catalog; [\"*\"] = all."},
    "plugins": {"type": "array", "items": {"type": "string"}, "description": "Plugin names from catalog."},
    "allow": {"type": "array", "items": {"type": "string"},
              "description": "agy permission rules for this session only, e.g. command(git), mcp(siemens-toolkit/*), "
                             "read_file(D:\\\\Work). unsandboxed(...) is refused."},
    "model": {"type": "string", "description": "agy model, e.g. gemini-4-neon (default from list_accounts)."},
    "effort": {"type": "string", "enum": list(S.EFFORTS)},
    "mode": {"type": "string", "enum": list(S.MODES),
             "description": "auto = edits and safe commands without asking; plan = no changes."},
    "rules": {"type": "string", "description": "Instructions for the session (GEMINI.md): text or a file path."},
}
_CWD = {"cwd": {"type": "string", "description": "Absolute working folder; it is trusted automatically."}}


def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


TOOLS = [
    {"name": "catalog", "description": "What the owner has: skills with descriptions, MCP server names, plugins, the "
     "owner's own permission rules and settings (for reference only; sessions do not inherit them), efforts, modes.",
     "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "list_accounts", "description": "Saved Google accounts by name, default model and effort, open sessions.",
     "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "list_profiles", "description": "Saved session profiles (reusable sets).",
     "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "save_profile", "description": "Save or replace a named session profile.",
     "inputSchema": _obj(dict({"name": {"type": "string"}}, **{k: v for k, v in _SET.items() if k != "profile"},
                              **_CWD), ["name"])},
    {"name": "run_task", "description": "Run one prompt in a new (or continued) agy session under an account and "
     "return its answer. wait=false returns {session, status: RUNNING} at once; then poll get_task.",
     "inputSchema": _obj(dict({"account": {"type": "string", "description": "Account name from list_accounts."},
                               "prompt": {"type": "string"},
                               "session": {"type": "string", "description": "Continue this closed session."},
                               "wait": {"type": "boolean", "default": True},
                               "timeout_s": {"type": "integer", "description": "agy time limit, seconds."}},
                              **_SET, **_CWD), ["account", "prompt", "cwd"])},
    {"name": "get_task", "description": "State and result of a session started by run_task.",
     "inputSchema": _obj({"session": {"type": "string"}}, ["session"]), "annotations": {"readOnlyHint": True}},
    {"name": "list_sessions", "description": "Recent sessions: id, account, open or closed, set, profile.",
     "inputSchema": _obj({"limit": {"type": "integer", "default": 20}}), "annotations": {"readOnlyHint": True}},
    {"name": "open_window", "description": "Open an interactive agy session for the owner in a new console window.",
     "inputSchema": _obj(dict({"account": {"type": "string"},
                               "session": {"type": "string", "description": "Continue this closed session."}},
                              **_SET, **_CWD), ["account", "cwd"])},
]
_RUNNING = {}  # номер сессии → поток фоновой задачи


def _ns(args, **extra):
    a = types.SimpleNamespace(account=None, prompt=None, profile=None, skills=None, mcp=None, plugins=None,
                              allow=None, model=None, effort=None, mode=None, cwd=None, rules=None, session=None,
                              extra=[], raw=[])
    for k, v in args.items():
        if hasattr(a, k):
            setattr(a, k, v)
    for k, v in extra.items():
        setattr(a, k, v)
    return a


def _session_brief(s):
    sp = s.get("spec") or {}
    return {"session": s.get("id"), "account": s.get("name"), "kind": s.get("kind"), "open": bool(s.get("live")),
            "started": s.get("started"), "ended": s.get("ended"), "profile": s.get("profile"),
            "cwd": sp.get("cwd"), "skills": sp.get("skills"), "mcp": sp.get("mcp"), "plugins": sp.get("plugins"),
            "allow": sp.get("allow"), "model": s.get("agy_model"), "mode": sp.get("mode")}


def tool_catalog(args):
    return S.catalog()


def tool_list_accounts(args):
    cfg = S.load_config()
    live = {}
    for s in S.all_sessions():
        if s["live"]:
            live[s["name"]] = live.get(s["name"], 0) + 1
    out = []
    for acc in S.load_accounts():
        m = dict(S.DEFAULTS, **cfg.get("default", {}), **cfg.get("accounts", {}).get(acc["email"].lower(), {}))
        out.append({"name": acc["name"], "model": m.get("model"), "effort": m.get("effort"),
                    "signed_in": bool(acc["refresh_token"]), "open_sessions": live.get(acc["name"], 0)})
    return {"accounts": out}


def tool_list_profiles(args):
    d = S.profiles_dir()
    names = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
    return {"profiles": {n: S.load_profile(n) for n in names}}


def tool_save_profile(args):
    S.cmd_profile(_ns(args, action="save", name=args["name"]))
    return {"saved": args["name"], "profile": S.load_profile(args["name"])}


def tool_run_task(args):
    extra = ["--print-timeout", f"{int(args['timeout_s'])}s"] if args.get("timeout_s") else []
    prepared = S.open_session(_ns(args), "run")  # ошибки набора и входа — сразу, до запуска agy
    sid = prepared[0]["id"]
    if args.get("wait", True):
        return S.execute(prepared, args["prompt"], extra)
    t = threading.Thread(target=S.execute, args=(prepared, args["prompt"], extra), daemon=True)
    _RUNNING[sid] = t
    t.start()
    return {"session": sid, "account": prepared[0]["name"], "status": "RUNNING"}


def tool_get_task(args):
    sid = args["session"]
    res = S._load_json(os.path.join(S.session_dir(sid), "result.json"))
    info = S.load_session(sid)
    t = _RUNNING.get(sid)
    if t and t.is_alive() or (not res and S._alive(info.get("pid"))):
        return {"session": sid, "status": "RUNNING", "started": info.get("started")}
    if res and (not info.get("pid") or info.get("ended")):
        return res
    return {"session": sid, "status": "CLOSED", "ended": info.get("ended"),
            "note": "interactive session or no result recorded"}


def tool_list_sessions(args):
    return {"sessions": [_session_brief(s) for s in S.all_sessions()[:int(args.get("limit") or 20)]]}


def tool_open_window(args):
    a = _ns(args)
    S.check_rules(a.allow or [])
    info = S.start_window(a)  # окно консоли с agy; сессию закроет поток окна AI Limits, когда agy выйдет
    return {"opened": True, "session": info["id"], "account": info["name"]}


HANDLERS = {"catalog": tool_catalog, "list_accounts": tool_list_accounts, "list_profiles": tool_list_profiles,
            "save_profile": tool_save_profile, "run_task": tool_run_task, "get_task": tool_get_task,
            "list_sessions": tool_list_sessions, "open_window": tool_open_window}


def _result(obj, error=False):
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2)
    out = {"content": [{"type": "text", "text": text}], "isError": error}
    if isinstance(obj, dict) and not error:
        out["structuredContent"] = obj
    return out


def handle(msg):
    """Один запрос JSON-RPC → ответ (или None для уведомлений)."""
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:  # уведомление (notifications/initialized и т. п.)
        return None
    try:
        if method == "initialize":
            v = params.get("protocolVersion")
            result = {"protocolVersion": v if v in PROTOCOLS else PROTOCOLS[0], "serverInfo": SERVER,
                      "capabilities": {"tools": {"listChanged": False}}, "instructions": INSTRUCTIONS}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            name = params.get("name")
            if name not in HANDLERS:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
            args = params.get("arguments") or {}
            schema = next(t["inputSchema"] for t in TOOLS if t["name"] == name)
            missing = [k for k in schema["required"] if args.get(k) in (None, "")]
            unknown = [k for k in args if k not in schema["properties"]]
            try:
                if missing or unknown:
                    raise ValueError(", ".join((["нет: " + ", ".join(missing)] if missing else [])
                                               + (["лишние: " + ", ".join(unknown)] if unknown else [])))
                result = _result(HANDLERS[name](args))
            except S.SessionError as e:
                result = _result(f"ошибка: {e}", error=True)
            except (KeyError, TypeError, ValueError) as e:
                result = _result(f"ошибка в параметрах: {e}", error=True)
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    except Exception as e:  # сервер не должен падать из-за одного запроса
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


# ---------------------------------------------------------------- транспорт: Streamable HTTP

def new_key():
    return secrets.token_urlsafe(24)


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "ai-limits-mcp"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # без вывода в консоль (у оконного exe её нет)
        pass

    def _send(self, code, body=None):
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        if data:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _refused(self):
        """Код отказа или 0: путь /mcp, верный ключ (?key= или Authorization: Bearer), Origin — только локальный
        (защита от страниц в браузере, которые обращаются к 127.0.0.1)."""
        u = urllib.parse.urlsplit(self.path)
        if u.path.rstrip("/") != "/mcp":
            return 404
        key = dict(urllib.parse.parse_qsl(u.query)).get("key", "")
        auth = self.headers.get("Authorization", "")
        if not key and auth.lower().startswith("bearer "):
            key = auth[7:].strip()
        if not hmac.compare_digest(key.encode(), self.server.key.encode()):
            return 401
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlsplit(origin).hostname not in ("127.0.0.1", "localhost", "::1"):
            return 403
        return 0

    def do_POST(self):
        code = self._refused()
        if code:
            return self._send(code, {"error": {401: "wrong key", 403: "origin not allowed"}.get(code, "not found")})
        try:
            msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
        except ValueError:
            return self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
        resp = [r for r in map(handle, msg) if r] if isinstance(msg, list) else handle(msg)
        self._send(200, resp) if resp else self._send(202)

    def do_GET(self):  # потока событий (SSE) нет — по спецификации ответ 405
        code = self._refused()
        self._send(code or 405)

    do_DELETE = do_GET


class _HTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = False  # на Windows SO_REUSEADDR дал бы занять порт другой программы
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class McpHttpServer:
    """Сервер в отдельном потоке окна: start() — OSError, если порт занят; stop()."""

    def __init__(self, port, key):
        self.port, self.key, self.httpd, self.thread = int(port), key, None, None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/mcp?key={self.key}"

    def start(self):
        self.httpd = _HTTPServer(("127.0.0.1", self.port), _Handler)
        self.httpd.key = self.key
        self.port = self.httpd.server_address[1]  # порт 0 (проверки) — выбранный системой
        S.sweep()  # сессии, брошенные прежним запуском окна: убрать их файлы входа
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="mcp-http", daemon=True)
        self.thread.start()
        return self

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


def prompt(url):
    """Текст для модели: подключить себе этот сервер (на языке интерфейса)."""
    return T("Подключи себе MCP-сервер «ai-limits» по ссылке {url} (транспорт Streamable HTTP). Используй свою "
             "команду добавления MCP-серверов, например: Claude Code — claude mcp add --transport http --scope user "
             "ai-limits \"{url}\"; Codex — codex mcp add ai-limits --url \"{url}\"; Antigravity (agy) — agy mcp add "
             "ai-limits \"{url}\". Если сервер с этим именем уже есть — замени его. В ссылке ключ доступа: не "
             "показывай её и не записывай в файлы проектов. После подключения скажи, что сервер появится в новом "
             "сеансе.", url=url)
