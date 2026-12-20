"""Сессии Codex (`codex app-server`, 1.7.1) под аккаунтами ChatGPT AI Limits — как сессии agy (agent_hub).

Решения владельца 29.11.2026: каждая сессия — на сохранённом входе AI Limits и не мешает другим; на аккаунте,
под которым сейчас работает Codex, — тоже можно, с его входом. Опыты 29.11.2026 (Codex 0.164.0):
  - JSON-RPC построчно по stdio (без поля "jsonrpc"); initialize {clientInfo, capabilities: {experimentalApi: true}}
    → уведомление initialized → account/login/start {type: "chatgptAuthTokens", accessToken, chatgptAccountId,
    chatgptPlanType}: Codex получает только access-токен, refresh-токена у него нет — обновляет токен один AI Limits
    (cloud.codex_session_tokens, под замком: OpenAI при обновлении меняет refresh-токен). На 401 Codex просит новый
    запросом account/chatgptAuthTokens/refresh. Метод помечен UNSTABLE — может измениться;
  - model/list (модели и уровни), thread/start {cwd, approvalPolicy, sandbox, model, developerInstructions},
    thread/resume {threadId}, turn/start {threadId, input, effort, model} → item/started, item/agentMessage/delta,
    item/reasoning/summaryTextDelta, item/completed, turn/completed {turn: {status, error}}, turn/interrupt;
  - разрешения — запросы сервера item/commandExecution/requestApproval, item/fileChange/requestApproval,
    item/permissions/requestApproval, mcpServer/elicitation/request: решают владелец или оркестратор (кто первый),
    правила набора (--allow) — agent_hub.rule_allows;
  - CODEX_HOME — свой у каждой сессии (agents\\sessions\\<номер>\\home): config.toml с выбранными MCP-серверами
    владельца, копии выбранных навыков; файла входа там нет. 4 сессии одновременно (по 2 на 2 аккаунта) — без помех.
"""
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time

try:
    import tomllib
except ImportError:  # pragma: no cover — Python 3.11+
    tomllib = None

import accounts as A
import agent_hub as H
import agent_sessions as S
import cloud
import storage
import version

KIND = "codex"
EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")  # persistent — GPT-6.3 Astra (Codex 0.179)
OWN_EFFORTS = ("ultra", "persistent")  # есть только у Codex
DEFAULT_EFFORT = "medium"  # владелец 29.11.2026
# Режим набора → (approvalPolicy, sandbox) Codex. Песочница Windows у сессий не настроена (windowsSandbox/readiness —
# notConfigured; настройка — на CODEX_HOME владельца), и без вопроса Codex команды отклоняет («rejected by policy» —
# замечание тестировщика 29.11.2026, режим auto был approval never). Поэтому Codex всегда спрашивает, а режим решает
# AI Limits (`AUTO_APPROVE`, `_mode_allows`): accept-edits — правки внутри рабочей папки сам, auto — ещё команды
# только для чтения и сборки / тесты из списка (владелец 02.12.2026: не «одобрять всё» — песочницы нет); остальное
# спрашивает; правила allow — во всех режимах; опасное (стоп-список) — всегда вопрос.
MODES = {
    "default": ("untrusted", "workspace-write"),
    "accept-edits": ("untrusted", "workspace-write"),
    "auto": ("untrusted", "workspace-write"),
    "plan": ("untrusted", "read-only"),
}
AUTO_APPROVE = {"accept-edits": ("edit",), "auto": ("edit", "execute")}
MODE_TEXT = {  # для list_models: как режим ведёт себя на деле (замечание тестировщика 29.11.2026)
    "default": "asks for every command and file edit — the owner or the orchestrator answers; allow rules apply",
    "accept-edits": "file edits inside the working folder are approved by AI Limits, commands ask; allow rules apply",
    "auto": "AI Limits approves file edits inside the working folder and read-only commands (reading, searching, "
            "git status/log/diff/show, builds and tests from a list); other commands ask; allow rules apply "
            "(Codex sessions have no Windows sandbox)",
    "plan": "read-only sandbox: no changes",
}
_PWSH = re.compile(r'^\s*"?[^"]*?(?:pwsh|powershell)(?:\.exe)?"?\s+(?:-NoProfile\s+)?-Command\s+(.*)$', re.I | re.S)


# ---------------------------------------------------------------- Codex владельца
def codex_command():
    exe = os.environ.get("CODEX_EXE")
    if exe:
        return [sys.executable, exe] if exe.endswith(".py") else [exe]
    for p in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "OpenAI", "Codex", "bin", "codex.exe"),
              shutil.which("codex")):
        if p and os.path.isfile(p):
            return [p]
    raise S.SessionError("Codex не найден — установите Codex")


def real_home():
    return os.path.dirname(storage.CODEX_AUTH)


def owner_config():
    try:
        with open(os.path.join(real_home(), "config.toml"), "rb") as f:
            return tomllib.load(f) if tomllib else {}
    except (OSError, ValueError):
        return {}


def owner_mcp():
    return {n: v for n, v in (owner_config().get("mcp_servers") or {}).items()
            if n != S.MCP_SELF and isinstance(v, dict)}


def skill_sources():
    return [os.path.join(real_home(), "skills"), os.path.join(S.REAL_HOME, ".agents", "skills")]


def available_skills():
    found = {}
    for src in skill_sources():
        for d in sorted(os.listdir(src)) if os.path.isdir(src) else []:
            path = os.path.join(src, d)
            md = os.path.join(path, "SKILL.md")
            if d.startswith(".") or not os.path.isfile(md):
                continue
            meta = S._frontmatter(md)
            found.setdefault(meta.get("name") or d, {"path": path, "description": meta.get("description", "")})
    return found


def catalog():
    return {"skills": [{"name": n, "description": s["description"]} for n, s in available_skills().items()],
            "mcp": [{"name": n, "kind": "url" if "url" in v else "command"} for n, v in owner_mcp().items()],
            "efforts": list(EFFORTS), "modes": list(MODES),
            "note": "Codex sessions (ChatGPT accounts): skills and MCP servers of the owner's Codex; models — "
                    "list_models; plugins are not passed"}


# ---------------------------------------------------------------- аккаунты ChatGPT
def _gui():
    return S._load_json(os.path.join(storage.APPDIR, "gui.json"), {}) or {}


def accounts():
    """Аккаунты ChatGPT для сессий: профили AI Limits и аккаунт, под которым вошёл Codex (его вход — только
    чтение). [{"kind": "codex", "key", "email", "name", "profile" (None — вход Codex), "mcp", "in_codex"}]."""
    gui = _gui()
    names, off = gui.get("names") or {}, {k.lower() for k in gui.get("mcp_off") or []}
    main = (A.codex_ide_email() or "").lower()
    taken = {a["name"].lower() for a in S.load_accounts()}
    out, seen = [], set()

    def add(email, profile):
        key = A.ident("chatgpt", email)
        if key in seen:
            return
        seen.add(key)
        name = names.get(key)
        if not name:
            name = email.split("@")[0]
            if name.lower() in taken:
                name = "codex-" + name
        taken.add(name.lower())
        in_codex = email.lower() == main
        out.append({"kind": KIND, "key": key, "email": email, "name": name, "mcp": key not in off,
                    "profile": None if in_codex else profile, "in_codex": in_codex})

    for p in A.load_profiles():
        if p.get("kind") == "chatgpt" and p.get("email"):
            add(p["email"], p)
    if main:
        add(A.codex_ide_email(), None)
    return out


def find_account(key):
    for a in accounts():
        if a["key"] == key:
            return a
    raise S.SessionError("аккаунта ChatGPT этой сессии в AI Limits больше нет")


def tokens(acc, stale=None):
    try:
        return cloud.codex_session_tokens(acc["profile"], stale)
    except (OSError, ValueError) as e:
        raise S.SessionError(f"нет входа ChatGPT аккаунта {acc['name']}: {e}") from None
    except RuntimeError as e:
        raise S.SessionError(f"вход ChatGPT аккаунта {acc['name']}: {e}") from None


# ---------------------------------------------------------------- набор и дом
def resolve_spec(spec):
    s = dict(spec)
    s["skills"] = S._pick(spec["skills"], available_skills(), "навыка Codex")
    s["mcp"] = S._pick(spec["mcp"], owner_mcp(), "MCP-сервера Codex")
    if spec.get("plugins"):
        raise S.SessionError("плагины в сессии Codex не передаются — уберите plugins")
    s["plugins"] = []
    s["allow"] = S.check_rules(spec["allow"])
    if s.get("mode") and s["mode"] not in MODES:
        raise S.SessionError(f"режим — один из: {', '.join(MODES)}")
    if s.get("effort") and s["effort"] not in EFFORTS:
        raise S.SessionError(f"уровень размышления Codex — один из: {', '.join(EFFORTS)}")
    return s


def _toml(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{json.dumps(str(k))} = {_toml(x)}" for k, x in v.items()) + " }"
    return json.dumps(str(v), ensure_ascii=False)


def mcp_toml(servers):
    out = []
    for name, cfg in servers.items():
        out.append(f"[mcp_servers.{json.dumps(name)}]")
        out += [f"{json.dumps(str(k))} = {_toml(v)}" for k, v in cfg.items()]
        out.append("")
    return "\n".join(out)


def build_home(home, spec):
    """CODEX_HOME сессии: config.toml с выбранными MCP-серверами владельца, копии выбранных навыков."""
    os.makedirs(home, exist_ok=True)
    servers = owner_mcp()
    with open(os.path.join(home, "config.toml"), "w", encoding="utf-8") as f:
        f.write(mcp_toml({n: servers[n] for n in spec["mcp"] if n in servers}))
    skills = available_skills()
    for n in spec["skills"]:
        dst = os.path.join(home, "skills", n)
        if os.path.isdir(skills[n]["path"]) and not os.path.exists(dst):
            shutil.copytree(skills[n]["path"], dst)
            md = os.path.join(dst, "SKILL.md")  # с BOM Codex навык не видит: «missing YAML frontmatter delimited by ---»
            with open(md, "rb") as f:
                raw = f.read()
            if raw.startswith(b"\xef\xbb\xbf"):
                with open(md, "wb") as f:
                    f.write(raw[3:])


def rules_text(spec):
    r = spec.get("rules") or ""
    if r and os.path.isfile(r):
        with open(r, encoding="utf-8") as f:
            return f.read()
    return r


def open_session(acc, a):
    base = S.load_profile(a.profile) if a.profile else {}
    spec = S.merge_spec(base, a)
    spec["cwd"] = os.path.abspath(spec.get("cwd") or os.getcwd())
    spec = resolve_spec(spec)
    sid = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    root = S.sessions_root()
    if not os.path.isdir(root):
        os.makedirs(root)
        S._restrict(root)
    home = os.path.join(S.session_dir(sid), "home")
    build_home(home, spec)
    info = {"id": sid, "email": acc["email"], "name": acc["name"], "key": acc["key"], "kind": KIND,
            "pid": os.getpid(), "profile": a.profile, "spec": spec, "agy_model": ["Codex"],
            "started": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "ended": None}
    S._write_json(os.path.join(S.session_dir(sid), "session.json"), info)
    return info, home


# ---------------------------------------------------------------- модели
def parse_models(res):
    models = []
    for m in res.get("data") or []:
        if not isinstance(m, dict) or m.get("hidden"):
            continue
        lv = [e.get("reasoningEffort") if isinstance(e, dict) else e for e in m.get("supportedReasoningEfforts") or []]
        models.append({"model": m.get("id") or m.get("model"), "name": m.get("displayName") or m.get("id"),
                       "levels": [x for x in lv if x], "default_level": m.get("defaultReasoningEffort"),
                       **({"description": m["description"]} if isinstance(m.get("description"), str)
                          and m["description"].strip() else {}),
                       **({"default": True} if m.get("isDefault") else {})})
    default = next((m for m in models if m.get("default")), models[0] if models else {})
    return {"models": models, "modes": [{"mode": k, "description": MODE_TEXT[k]} for k in MODES],
            "agy_default": {"model": default.get("model"), "effort": default.get("default_level")}}


def default_for(acc):
    data = H.load_models(acc["key"]) or {}
    return {"model": (data.get("agy_default") or {}).get("model"), "effort": DEFAULT_EFFORT}


def check_model(acc, model, effort):
    """До открытия сессии — по запомненному списку аккаунта (нет списка — проверит сам Codex)."""
    if effort and effort not in EFFORTS:
        raise S.SessionError(f"уровень размышления Codex — один из: {', '.join(EFFORTS)}")
    data = H.load_models(acc["key"])
    if not data:
        return
    known = {m["model"]: m for m in data.get("models") or []}
    if model and model not in known:
        raise S.SessionError(f"у аккаунта нет модели {model}; есть: {', '.join(known)} (list_models)")
    m = known.get(model or (data.get("agy_default") or {}).get("model"))
    if m and effort and m["levels"] and effort not in m["levels"]:
        raise S.SessionError(f"у модели {m['model']} уровни: {', '.join(m['levels'])} — {effort} нет (list_models)")


def probe_models(acc):
    """Модели аккаунта без сессии: app-server во временном CODEX_HOME — вход и model/list, без хода."""
    home = os.path.join(S.DATA, "probe-" + secrets.token_hex(4))
    info = {"id": "probe", "email": acc["email"], "name": acc["name"], "key": acc["key"], "kind": KIND,
            "spec": {"cwd": S.DATA, "skills": [], "mcp": [], "plugins": [], "allow": []}}
    os.makedirs(home, exist_ok=True)
    sess = CodexSession(H.Hub(), info, home, probe=True)
    try:
        sess.start(configure=False)
    finally:
        try:
            sess.stop()
        finally:
            H.remove_dir(home)  # git Codex ещё может держать файлы в .tmp (WinError 32) — удалить, когда отпустит
    return H.load_models(acc["key"])


# ---------------------------------------------------------------- сессия
def inner_command(cmd):
    """Команда без оболочки: Codex на Windows присылает «"…pwsh.exe" -Command whoami»."""
    m = _PWSH.match(cmd or "")
    out = m.group(1).strip() if m else (cmd or "").strip()
    # кавычки вокруг всей команды — только если это одна строка: «"echo" ; Set-Content … ; "echo"» — три части
    # (ревью 13.12.2026: срезанные крайние кавычки прятали середину внутрь строки), «"…\git.exe" log» — тоже не одна
    if len(out) >= 2 and out[0] == out[-1] and out[0] in "'\"" and out[0] not in out[1:-1]:
        out = out[1:-1]
    return out


class CodexSession(H.AcpSession):
    """Сессия Codex: тот же список, лента, разрешения и действия, что у сессии agy, но протокол app-server."""
    MODE_TEXT = MODE_TEXT

    def __init__(self, hub, info, home=None, probe=False):
        self.probe = probe
        super().__init__(hub, info, home)
        self.items = {}       # itemId → предмет (правки файлов — для правил write_file)
        self.streamed = set()  # itemId ответов, пришедших кусками
        self.token = None

    def _path(self, name):
        if getattr(self, "probe", False):
            return os.path.join(self.home, name)
        return super()._path(name)

    def _save(self):
        if not getattr(self, "probe", False):
            super()._save()

    def _release(self):  # файла входа у сессии Codex нет — только время конца в session.json
        if not getattr(self, "probe", False):
            self.info.update(pid=None, ended=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            self._save()

    # протокол: без поля "jsonrpc"
    def _send(self, obj):
        obj = {k: v for k, v in obj.items() if k != "jsonrpc"}
        super()._send(obj)

    def _account(self):
        return find_account(self.info["key"])

    def start(self, resume=False, configure=True):
        self._set_state("starting")
        try:  # сбой до запуска процесса — в ленту и «приостановлена» (ревью 13.12.2026)
            acc = self._account()
            if self.home is None:
                self.home = os.path.join(S.session_dir(self.id), "home")
                build_home(self.home, self.spec)
            self.info.update(pid=os.getpid(), ended=None)
            env = dict(os.environ, CODEX_HOME=self.home)
            proc = subprocess.Popen(codex_command() + ["app-server"], cwd=self.spec["cwd"], env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    creationflags=S.NO_WINDOW)
        except Exception as e:
            self._start_failed(e)
            raise
        with self.lock:
            self.proc = proc
        threading.Thread(target=self._reader, args=(proc,), name=f"codex-{self.id}", daemon=True).start()
        try:
            self._request("initialize", {"clientInfo": {"name": "ai-limits", "title": "AI Limits",
                                                        "version": version.__version__},
                                         "capabilities": {"experimentalApi": True}}, 60)
            self._send({"method": "initialized"})
            tok = tokens(acc)
            self.token = tok["access_token"]
            self._request("account/login/start", {"type": "chatgptAuthTokens", "accessToken": tok["access_token"],
                                                  "chatgptAccountId": tok["account_id"],
                                                  "chatgptPlanType": tok["plan"]}, 60)
            try:
                data = parse_models(self._request("model/list", {"limit": 100}, 30))
                if data["models"]:
                    H.save_models(self.info["key"], data)
            except S.SessionError:
                pass
            if configure:
                self._open_thread(resume)
        except Exception as e:
            self._start_failed(e)
            raise
        self._set_state("idle")
        return self

    def _choose(self):
        """(модель, уровень): заданные — как есть; уровень по умолчанию (medium) — если он есть у модели."""
        data = H.load_models(self.info["key"]) or {}
        model = self.spec.get("model") or (data.get("agy_default") or {}).get("model")
        effort = self.spec.get("effort")
        if not effort:
            m = next((x for x in data.get("models") or [] if x["model"] == model), None)
            effort = DEFAULT_EFFORT if not m or not m["levels"] or DEFAULT_EFFORT in m["levels"] else m.get("default_level")
        return self.spec.get("model"), model, effort

    def _open_thread(self, resume):
        policy, sandbox = MODES[self.spec.get("mode") or "default"]
        asked, model, effort = self._choose()
        params = {"cwd": self.spec["cwd"], "approvalPolicy": policy, "sandbox": sandbox}
        if asked:
            params["model"] = asked
        text = rules_text(self.spec)
        if text:
            params["developerInstructions"] = text
        if resume and self.info.get("thread"):
            res = self._request("thread/resume", dict(params, threadId=self.info["thread"]), 120)
        else:
            res = self._request("thread/start", params, 120)
            self.info["thread"] = (res.get("thread") or {}).get("id")
        with self.lock:
            self.effort = effort
            self.cfg_dirty = set()  # модель, уровень и режим — из набора
            self.info["config"] = {"model": res.get("model") or model, "thought_level": effort,
                                   "mode": self.spec.get("mode") or "default"}
            self.info["agy_model"] = ["Codex", self.info["config"]["model"] or "", effort or ""]

    def config(self):
        with self.lock:
            cfg = dict(self.info.get("config") or {})
        if not cfg:
            return {}
        m = next((x for x in (H.load_models(self.info["key"]) or {}).get("models") or []
                  if x["model"] == cfg.get("model")), None)
        return dict(cfg, thought_levels=m["levels"] if m else list(EFFORTS))

    def snapshot(self, events=0):
        return dict(super().snapshot(events), agent="codex")

    # ---------------- сообщения сервера
    def _on_message(self, msg):
        if "id" in msg and "method" not in msg:  # ответ на наш запрос
            with self.lock:
                slot = self.waiting.pop(msg["id"], None)
                turn = self.turn if self.turn and self.turn["rid"] == msg["id"] else None
            if slot is not None:
                slot.update({k: msg[k] for k in ("result", "error") if k in msg})
                slot["done"].set()
            if turn:
                if "error" in msg:
                    self._end_turn({"error": msg["error"]})
                else:
                    turn["id"] = ((msg.get("result") or {}).get("turn") or {}).get("id")
            return
        method, params = msg.get("method"), msg.get("params") or {}
        if "id" in msg:
            return self._on_request(msg["id"], method, params)
        if method == "item/agentMessage/delta":
            self.streamed.add(params.get("itemId"))
            self._on_update({"sessionUpdate": "agent_message_chunk", "content": {"text": params.get("delta", "")}})
        elif method == "item/reasoning/summaryTextDelta":
            self._on_update({"sessionUpdate": "agent_thought_chunk", "content": {"text": params.get("delta", "")}})
        elif method == "item/started":
            self._item_started(params.get("item") or {})
        elif method == "item/completed":
            self._item_completed(params.get("item") or {})
        elif method == "turn/completed":
            turn = params.get("turn") or {}
            status = turn.get("status")
            with self.lock:
                mine = self.turn is not None
            if not mine:
                return
            if status == "failed":
                self._end_turn({"error": {"message": (turn.get("error") or {}).get("message") or "ход не удался"}})
            else:
                self._end_turn({"result": {"stopReason": "end_turn" if status == "completed" else "cancelled"}})
        elif method == "turn/started":  # ход сжатия начинается без turn/start — его номер нужен для «Прервать»
            with self.lock:
                if self.turn is not None and not self.turn.get("id"):
                    self.turn["id"] = (params.get("turn") or {}).get("id")
        elif method == "thread/name/updated" and params.get("name"):
            self._on_update({"sessionUpdate": "session_info_update", "title": params["name"]})

    def _item_started(self, it):
        kind, iid = it.get("type"), it.get("id")
        if kind == "commandExecution":
            self._event_tool(iid, inner_command(it.get("command")), "execute")
        elif kind == "fileChange":
            self.items[iid] = it
            paths = [c.get("path") for c in it.get("changes") or [] if c.get("path")]
            self._event_tool(iid, "правка: " + ", ".join(paths), "edit")
        elif kind == "mcpToolCall":
            self._event_tool(iid, f"{it.get('server')}/{it.get('tool')}", "mcp", H.call_args(it.get("arguments")))
        elif kind == "webSearch":
            self._event_tool(iid, "поиск: " + str(it.get("query") or ""), "search")

    def _event_tool(self, iid, title, kind, args=None):
        self._seal()
        self._event("tool", title, tool_id=iid, tool_kind=kind, status="in_progress", **({"args": args} if args else {}))

    def _item_completed(self, it):
        kind, iid = it.get("type"), it.get("id")
        if kind == "contextCompaction":
            self._event("note", "разговор сжат (/compact)")
        elif kind == "agentMessage":
            if iid not in self.streamed and it.get("text"):
                self._on_update({"sessionUpdate": "agent_message_chunk", "content": {"text": it["text"]}})
            self._seal()
        elif kind in ("commandExecution", "fileChange", "mcpToolCall", "webSearch"):
            ok = it.get("status") in ("completed", None) and not it.get("error")
            out = it.get("aggregatedOutput") if kind == "commandExecution" else ""
            if kind == "mcpToolCall" and it.get("error"):
                out = str((it.get("error") or {}).get("message") if isinstance(it.get("error"), dict) else it["error"])
            self._on_update({"sessionUpdate": "tool_call_update", "toolCallId": iid,
                             "status": "completed" if ok else "failed",
                             "rawOutput": {"output": out or "", "exit_code": it.get("exitCode")}})

    # ---------------- запросы сервера: разрешения и токен
    def _on_request(self, rid, method, params):
        if method == "account/chatgptAuthTokens/refresh":
            threading.Thread(target=self._refresh, args=(rid,), daemon=True).start()
            return
        tool, title = None, None
        if method in ("item/commandExecution/requestApproval", "execCommandApproval"):
            cmd = params.get("command")
            cmd = " ".join(cmd) if isinstance(cmd, list) else inner_command(cmd)
            tool, title = {"kind": "execute", "rawInput": {"command": cmd}}, cmd
        elif method in ("item/fileChange/requestApproval", "applyPatchApproval"):
            it = self.items.get(params.get("itemId")) or {}
            paths = [c.get("path") for c in it.get("changes") or [] if c.get("path")] or \
                list((params.get("fileChanges") or {}).keys())
            tool = {"kind": "edit", "rawInput": {f"path{i}": p for i, p in enumerate(paths)}}
            title = "правка: " + (", ".join(paths) or (params.get("reason") or "файлы"))
        elif method == "item/permissions/requestApproval":
            tool, title = {"kind": "permissions"}, "дополнительные права: " + (params.get("reason") or "")
        elif method == "mcpServer/elicitation/request":
            tool = {"kind": "mcp", "name": str(params.get("serverName") or "")}
            title = f"MCP {params.get('serverName') or ''}: {params.get('message') or ''}".strip()
        if tool is None:
            self._send({"id": rid, "error": {"code": -32601, "message": "not supported"}})
            return
        cwd = self.spec.get("cwd")
        if H.rule_denies(self.spec.get("allow") or [], tool, cwd):
            self._send({"id": rid, "result": self._decision(method, params, False)})
            self._rejected_by_rule(title)
            return
        if tool["kind"] in ("execute", "edit") and H.rule_allows(self.spec.get("allow") or [], tool, cwd):
            self._send({"id": rid, "result": self._decision(method, params, True)})
            self._event("permission", title, decision="allow", who="правило")
            return
        mode = self.spec.get("mode") or "default"
        if self._mode_allows(mode, tool, cwd):
            self._send({"id": rid, "result": self._decision(method, params, True)})
            self._event("permission", title, decision="allow", who="режим")
            return
        if H.deny_rest(self.spec.get("allow") or []):
            self._send({"id": rid, "result": self._decision(method, params, False)})
            self._rejected_by_rule(title)
            return
        self._ask({"rid": rid, "tool": tool, "options": [], "title": title, "method": method, "params": params})

    @staticmethod
    def _mode_allows(mode, tool, cwd):
        """Одобряет ли режим сам (песочницы Windows у сессий нет — поэтому не «всё подряд»): accept-edits и auto —
        правки внутри рабочей папки; auto — ещё команды только для чтения и сборки / тесты из списка
        (`agent_hub.safe_command`). Опасное (`agent_hub.dangerous`) — никогда."""
        kinds = AUTO_APPROVE.get(mode, ())
        raw = tool.get("rawInput") or {}
        if tool["kind"] == "edit" and "edit" in kinds:
            return H.inside([v for v in raw.values() if isinstance(v, str)], cwd)
        if tool["kind"] == "execute" and "execute" in kinds:
            cmd = str(raw.get("command") or "")
            return H.safe_command(cmd) and not H.dangerous(cmd, cwd)
        return False

    @staticmethod
    def _decision(method, params, allow):
        if method in ("execCommandApproval", "applyPatchApproval"):
            return {"decision": "approved" if allow else "denied"}
        if method == "item/permissions/requestApproval":
            return {"permissions": params.get("permissions") or {}, "scope": "turn"} if allow else {"permissions": {}}
        if method == "mcpServer/elicitation/request":
            return {"action": "accept" if allow else "decline", "content": {} if allow else None}
        return {"decision": "accept" if allow else "decline"}

    def _refresh(self, rid):
        try:
            tok = tokens(self._account(), stale=self.token)
            self.token = tok["access_token"]
            self._send({"id": rid, "result": {"accessToken": tok["access_token"],
                                             "chatgptAccountId": tok["account_id"], "chatgptPlanType": tok["plan"]}})
            self._event("note", "токен ChatGPT обновлён")
        except Exception as e:
            self._event("error", f"не удалось обновить токен: {e}")
            try:
                self._send({"id": rid, "error": {"code": -32000, "message": "token refresh failed"}})
            except S.SessionError:
                pass

    # ---------------- действия
    def _prompt(self, text, who, queued=False):
        if not queued:  # из очереди — в ленте оно уже есть (с пометкой queued), второй раз не писать (тестировщик)
            self._event("user", text, who=who)
        if "rules" in self.cfg_dirty and self.proc and self.proc.poll() is None:
            # инструкции разработчика Codex задаются только в thread/start / thread/resume — перезапуск с продолжением
            if not self._restart():
                return
            self._event("note", "Codex перезапущен с новыми инструкциями")
        _, model, effort = self._choose()
        with self.lock:
            self.rid += 1
            self.turn = {"rid": self.rid, "who": who, "text": [], "id": None}
            rid = self.rid
            dirty, self.cfg_dirty = self.cfg_dirty, set()
            if dirty & {"model", "effort"}:  # сменили в открытой сессии — модель и уровень со следующего хода
                self.effort = effort
                self.info["config"] = dict(self.info.get("config") or {}, model=model, thought_level=effort)
                self.info["agy_model"] = ["Codex", model or "", effort or ""]
            effort = getattr(self, "effort", None) or effort
        self._set_state("working")
        if text.strip().lower() == "/compact":  # у Codex текст «/compact» — обычное сообщение; сжатие — запрос
            # протокола thread/compact/start (проверено опытом 02.12.2026): ход сжатия, элемент contextCompaction
            self._send({"id": rid, "method": "thread/compact/start", "params": {"threadId": self.info["thread"]}})
            return
        params = {"threadId": self.info["thread"], "input": [{"type": "text", "text": self._with_note(text)}]}
        if effort:
            params["effort"] = effort
        if self.spec.get("model"):
            params["model"] = self.spec["model"]
        if "mode" in dirty:  # режим: песочница Codex (plan — только чтение); одобрения решает AI Limits (AUTO_APPROVE)
            sandbox = MODES[self.spec.get("mode") or "default"][1]
            params["sandboxPolicy"] = {"type": "readOnly" if sandbox == "read-only" else "workspaceWrite"}
        self._send({"id": rid, "method": "turn/start", "params": params})

    def _restart(self):
        """Перезапуск app-server с thread/resume (разговор сохраняется) — для новых инструкций разработчика. Прежний
        процесс уходит молча (self.proc = None до остановки — поток чтения не приостанавливает сессию)."""
        with self.lock:
            proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            try:
                proc.stdin.close()
                proc.wait(3)
            except Exception:
                pass
            if proc.poll() is None:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                               creationflags=S.NO_WINDOW)
        try:
            self.start(resume=True)
        except Exception:
            return False
        return True

    def _check_model(self, model, effort):
        check_model(self._account_info(), model, effort)

    def _account_info(self):
        return {"key": self.info["key"], "name": self.info.get("name")}

    NUDGE_AFTER_REJECT = False  # Codex после отказа продолжает ход сам

    def answer(self, allow, who, reason=None):
        p = self._take()  # причину Codex не передать (в ответе протокола только решение) — она в ленте
        self._send({"id": p["rid"], "result": self._decision(p["method"], p["params"], allow)})
        self._answered(p, allow, who, reason)

    def close(self, who):
        super().close(who)
        tmp = os.path.join(self.home or "", ".tmp")  # служебная копия плагинов Codex (с .git) — для продолжения не нужна
        if self.home and os.path.isdir(tmp):
            H.remove_dir(tmp)

    def cancel(self, who):
        if self.turn is None:
            raise S.SessionError("агент сейчас не работает")
        self._link_stop(who, force=True)
        with self.lock:
            self.queue.clear()
            turn_id = self.turn.get("id")
        for p in self._drop_asks():
            self._send({"id": p["rid"], "result": self._decision(p["method"], p["params"], False)})
        if turn_id:
            self._request("turn/interrupt", {"threadId": self.info["thread"], "turnId": turn_id}, None)
        self._event("note", "ход прерван", who=who)
