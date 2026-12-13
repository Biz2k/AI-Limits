"""Сессии Claude Code (`claude -p`, потоковый JSON, 1.7.2) под аккаунтами Claude AI Limits — как сессии agy и Codex.

Опыт 29.11.2026 (Claude Code 2.1.319):
  - `claude -p --input-format stream-json --output-format stream-json --verbose --include-partial-messages
    --permission-prompts host --permission-prompt-tool stdio --strict-mcp-config`; вход — переменная
    CLAUDE_CODE_OAUTH_TOKEN с обычным access-токеном (refresh-токена у сессии нет — обновляет один AI Limits,
    cloud.claude_session_token), дом — CLAUDE_CONFIG_DIR; файла входа в доме нет;
  - stdin: control_request initialize (ответ: models с уровнями, account), сообщения {"type":"user",...};
    stdout: system/init (session_id), stream_event (куски ответа и размышлений), assistant (tool_use), user
    (tool_result), result (конец хода);
  - разрешения: control_request can_use_tool → control_response allow (updatedInput) / deny — решают владелец или
    оркестратор, правила набора (--allow) — agent_hub.rule_allows;
  - токен истёк (ход кончился ошибкой 401): Claude Code сам новый не просит — control_request oauth_token_refresh
    он шлёт только при CLAUDE_CODE_ENTRYPOINT своих приложений (claude-desktop, local-agent, claude-vscode; проверено
    30.11.2026). Поэтому AI Limits берёт свежий токен, перезапускает Claude Code с --resume и повторяет ход (выбор
    владельца); если в ходе уже были инструменты — не повторяет сообщение, а просит продолжить (`_relogin`);
  - инструмент PowerShell: 29.11.2026 падал на разборе команды («malformed syntax», pwsh из WindowsApps) и был
    выключен; 30.11.2026 на том же Claude Code 2.1.319 и pwsh 7.7.0 — 8 разных команд верно (here-строка, блоки,
    кавычки, $PID) — включён (CLAUDE_CODE_USE_POWERSHELL_TOOL=1), Bash тоже доступен.
"""
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time

import accounts as A
import agent_hub as H
import agent_sessions as S
import cloud
import storage

KIND = "claude"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_EFFORT = "medium"
MODES = {"default": "default", "accept-edits": "acceptEdits", "auto": "auto", "plan": "plan"}
MODE_TEXT = {  # для list_models: что делает режим Claude Code
    "default": "asks before file edits and commands — the owner or the orchestrator answers; allow rules apply",
    "accept-edits": "file edits without asking, commands ask; allow rules apply",
    "auto": "Claude Code's auto mode decides what is safe to run; the rest asks",
    "plan": "plans only, no changes",
}
EDIT_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
READ_TOOLS = {"Read": "file_path", "Glob": "path", "Grep": "path"}


# ---------------------------------------------------------------- Claude Code владельца
def claude_command():
    exe = os.environ.get("CLAUDE_EXE")
    if exe:
        import sys
        return [sys.executable, exe] if exe.endswith(".py") else [exe]
    path = A.find_cli("claude")
    if path:
        return [path]
    raise S.SessionError("Claude Code не найден — установите Claude Code")


def real_home():
    return os.path.dirname(storage.CLAUDE_CREDS)


def owner_mcp():
    """MCP-серверы Claude Code владельца (~/.claude.json → mcpServers, область user), без самого ai-limits."""
    cfg = S._load_json(os.path.join(os.path.dirname(real_home()), ".claude.json"), {}) or {}
    return {n: v for n, v in (cfg.get("mcpServers") or {}).items() if n != S.MCP_SELF and isinstance(v, dict)}


def available_skills():
    found = {}
    src = os.path.join(real_home(), "skills")
    for d in sorted(os.listdir(src)) if os.path.isdir(src) else []:
        path, md = os.path.join(src, d), os.path.join(src, d, "SKILL.md")
        if d.startswith(".") or not os.path.isfile(md):
            continue
        meta = S._frontmatter(md)
        found.setdefault(meta.get("name") or d, {"path": path, "description": meta.get("description", "")})
    return found


def catalog():
    return {"skills": [{"name": n, "description": s["description"]} for n, s in available_skills().items()],
            "mcp": [{"name": n, "kind": "url" if "url" in v else "command"} for n, v in owner_mcp().items()],
            "efforts": list(EFFORTS), "modes": list(MODES),
            "note": "Claude Code sessions (Claude accounts): skills and MCP servers of the owner's Claude Code; models — "
                    "list_models; plugins are not passed; commands run in PowerShell or Git Bash"}


# ---------------------------------------------------------------- аккаунты Claude
def accounts():
    """Аккаунты Claude для сессий: профили AI Limits и аккаунт, под которым вошёл Claude Code (вход — только чтение,
    обновление — как и раньше при опросе лимитов). [{"kind": "claude", "key", "email", "name", "profile", "mcp"}]."""
    gui = S._load_json(os.path.join(storage.APPDIR, "gui.json"), {}) or {}
    names, off = gui.get("names") or {}, {k.lower() for k in gui.get("mcp_off") or []}
    main = (A.claude_ide_email() or "").lower()
    taken = {a["name"].lower() for a in S.load_accounts()}
    out, seen = [], set()

    def add(email, profile):
        key = A.ident("claude", email)
        if key in seen:
            return
        seen.add(key)
        name = names.get(key)
        if not name:
            name = email.split("@")[0]
            if name.lower() in taken:
                name = "claude-" + name
        taken.add(name.lower())
        in_prog = email.lower() == main
        out.append({"kind": KIND, "key": key, "email": email, "name": name, "mcp": key not in off,
                    "profile": None if in_prog else profile, "in_program": in_prog})

    for p in A.load_profiles():
        if p.get("kind") == "claude" and p.get("email"):
            add(p["email"], p)
    if main and os.path.exists(storage.CLAUDE_CREDS):
        add(A.claude_ide_email(), None)
    return out


def find_account(key):
    for a in accounts():
        if a["key"] == key:
            return a
    raise S.SessionError("аккаунта Claude этой сессии в AI Limits больше нет")


AUTH_ERROR = re.compile(r"\b401\b|authenticat|oauth (access )?token", re.I)  # ход упал на входе: токен истёк или отозван
CONTINUE_TEXT = ("Your previous turn was interrupted by a sign-in error; the sign-in has been renewed. Continue the task "
                 "from where you stopped and do not repeat actions that already completed.")


def token(acc, stale=None):
    try:
        return cloud.claude_session_token(acc["profile"], stale)
    except (OSError, ValueError, KeyError) as e:
        raise S.SessionError(f"нет входа Claude аккаунта {acc['name']}: {e}") from None
    except RuntimeError as e:
        raise S.SessionError(f"вход Claude аккаунта {acc['name']}: {e}") from None


# ---------------------------------------------------------------- набор и дом
def resolve_spec(spec):
    s = dict(spec)
    s["skills"] = S._pick(spec["skills"], available_skills(), "навыка Claude Code")
    s["mcp"] = S._pick(spec["mcp"], owner_mcp(), "MCP-сервера Claude Code")
    if spec.get("plugins"):
        raise S.SessionError("плагины в сессию Claude Code не передаются — уберите plugins")
    s["plugins"] = []
    s["allow"] = S.check_rules(spec["allow"])
    if s.get("mode") and s["mode"] not in MODES:
        raise S.SessionError(f"режим — один из: {', '.join(MODES)}")
    if s.get("effort") and s["effort"] not in EFFORTS:
        raise S.SessionError(f"уровень размышления Claude — один из: {', '.join(EFFORTS)}")
    return s


def build_home(home, spec):
    """CLAUDE_CONFIG_DIR сессии: mcp.json с выбранными MCP-серверами владельца, копии выбранных навыков."""
    os.makedirs(home, exist_ok=True)
    servers = owner_mcp()
    S._write_json(os.path.join(home, "mcp.json"), {"mcpServers": {n: servers[n] for n in spec["mcp"] if n in servers}})
    skills = available_skills()
    for n in spec["skills"]:
        dst = os.path.join(home, "skills", n)
        if os.path.isdir(skills[n]["path"]) and not os.path.exists(dst):
            shutil.copytree(skills[n]["path"], dst)
            md = os.path.join(dst, "SKILL.md")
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
            "pid": os.getpid(), "profile": a.profile, "spec": spec, "agy_model": ["Claude Code"],
            "started": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "ended": None}
    S._write_json(os.path.join(S.session_dir(sid), "session.json"), info)
    return info, home


# ---------------------------------------------------------------- модели
def parse_models(res):
    models = []
    for m in res.get("models") or []:
        if not isinstance(m, dict) or not m.get("value"):
            continue
        models.append({"model": m["value"], "name": m.get("displayName") or m["value"],
                       "resolved": m.get("resolvedModel"),
                       **({"description": m["description"]} if isinstance(m.get("description"), str)
                          and m["description"].strip() else {}),
                       "levels": list(m.get("supportedEffortLevels") or []) if m.get("supportsEffort", True) else []})
    return {"models": models, "modes": [{"mode": k, "description": MODE_TEXT[k]} for k in MODES],
            "agy_default": {"model": "default", "effort": DEFAULT_EFFORT}}


def default_for(acc):
    return {"model": "default", "effort": DEFAULT_EFFORT}


def _known(acc, model):
    data = H.load_models(acc["key"]) or {}
    return next((m for m in data.get("models") or [] if model in (m["model"], m.get("resolved"))), None)


def check_model(acc, model, effort):
    if effort and effort not in EFFORTS:
        raise S.SessionError(f"уровень размышления Claude — один из: {', '.join(EFFORTS)}")
    data = H.load_models(acc["key"])
    if not data or not model:
        return
    m = _known(acc, model)
    if not m:
        raise S.SessionError(f"у аккаунта нет модели {model}; есть: "
                             f"{', '.join(x['model'] for x in data.get('models') or [])} (list_models)")
    if effort and m["levels"] and effort not in m["levels"]:
        raise S.SessionError(f"у модели {model} уровни: {', '.join(m['levels'])} — {effort} нет (list_models)")


def probe_models(acc):
    """Модели аккаунта без сессии: claude -p во временном доме — только initialize, без хода."""
    home = os.path.join(S.DATA, "probe-" + secrets.token_hex(4))
    info = {"id": "probe", "email": acc["email"], "name": acc["name"], "key": acc["key"], "kind": KIND,
            "spec": {"cwd": S.DATA, "skills": [], "mcp": [], "plugins": [], "allow": []}}
    os.makedirs(home, exist_ok=True)
    sess = ClaudeSession(H.Hub(), info, home, probe=True)
    try:
        sess.start()
    finally:
        try:
            sess.stop()
        finally:
            H.remove_dir(home)
    return H.load_models(acc["key"])


def _tool_text(content):
    if isinstance(content, str):
        return content
    out = []
    for c in content or []:
        if isinstance(c, dict) and c.get("type") == "text":
            out.append(c.get("text") or "")
    return "\n".join(out)


def tool_view(name, inp):
    """(заголовок для ленты, описание для правил rule_allows) по вызову инструмента Claude Code."""
    inp = inp or {}
    if name in ("Bash", "PowerShell"):
        cmd = str(inp.get("command") or "")
        return cmd, {"kind": "execute", "rawInput": {"command": cmd}}
    if name in EDIT_TOOLS:
        p = str(inp.get(EDIT_TOOLS[name]) or "")
        return f"правка: {p}", {"kind": "edit", "rawInput": {"path": p}}
    if name in READ_TOOLS:
        # Glob и Grep без path ищут в рабочей папке («.»), шаблон — не путь (ревью 13.12.2026: «*.py» проверялся как
        # путь); у Glob шаблон может быть абсолютным — тогда он тоже путь для правил
        p = str(inp.get(READ_TOOLS[name]) or ("" if name == "Read" else "."))
        raw = {"path": p}
        pat = str(inp.get("pattern") or "")
        if name == "Glob" and re.match(r"^([A-Za-z]:)?[\\/]", pat):
            raw["pattern_path"] = pat
        elif name == "Glob" and ".." in re.split(r"[\\/]", pat):  # ../secret/* — выходит из папки поиска
            raw["pattern_path"] = os.path.join(p, pat)
        return f"{name}: {inp.get(READ_TOOLS[name]) or pat}", {"kind": "read", "rawInput": raw}
    if name.startswith("mcp__"):
        rest = name[5:]
        return rest.replace("__", "/", 1), {"kind": "mcp", "name": rest}
    return name, {"kind": "other", "name": name}


class ClaudeSession(H.AcpSession):
    """Сессия Claude Code: тот же список, лента, разрешения и действия, что у сессий agy и Codex."""
    MODE_TEXT = MODE_TEXT

    def __init__(self, hub, info, home=None, probe=False):
        self.probe = probe
        super().__init__(hub, info, home)
        self.token = None
        self.streamed = set()   # id сообщений, текст которых пришёл кусками (stream_event)
        self.msg_id = None      # сообщение, которое сейчас идёт кусками
        self.cancelled = False

    def _path(self, name):
        if getattr(self, "probe", False):
            return os.path.join(self.home, name)
        return super()._path(name)

    def _save(self):
        if not getattr(self, "probe", False):
            super()._save()

    def _release(self):  # файла входа у сессии Claude Code нет — токен только в окружении процесса
        if not getattr(self, "probe", False):
            self.info.update(pid=None, ended=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            self._save()

    def _account(self):
        return find_account(self.info["key"])

    def _control(self, subtype, timeout=60, **req):
        """Управляющий запрос к Claude Code; ждать ответа (timeout None — не ждать)."""
        with self.lock:
            self.rid += 1
            rid = f"ail-{self.rid}"
            slot = self.waiting[rid] = {"done": threading.Event()}
        self._send({"type": "control_request", "request_id": rid, "request": dict(req, subtype=subtype)})
        if timeout is None:
            return None
        if not slot["done"].wait(timeout):
            raise S.SessionError(f"Claude Code не ответил на {subtype} за {timeout} с")
        if "error" in slot:
            raise S.SessionError(f"{subtype}: {slot['error']}")
        return slot.get("result") or {}

    def _choose(self):
        model = self.spec.get("model")
        effort = self.spec.get("effort")
        if not effort:
            m = _known(self._account_safe(), model or "default")
            effort = DEFAULT_EFFORT if not m or not m["levels"] or DEFAULT_EFFORT in m["levels"] else None
        return model, effort

    def _account_safe(self):
        return {"key": self.info["key"]}

    def start(self, resume=False, configure=True, keep=False):
        """keep — перезапуск посреди хода (`_relogin`): состояние «работает» не меняется."""
        if not keep:
            self._set_state("starting")
        try:  # сбой входа или запуска — в ленту и «приостановлена»; до 13.12.2026 после _relogin сессия оставалась
            launched = self._launch(resume)  # «работает» навсегда (ревью)
        except Exception as e:
            self._start_failed(e)
            raise
        return self._started(launched, keep)

    def _launch(self, resume):
        """Вход и запуск процесса Claude Code с флагами набора."""
        acc = self._account()
        if self.home is None:
            self.home = os.path.join(S.session_dir(self.id), "home")
        if not os.path.exists(os.path.join(self.home, "mcp.json")):  # без него Claude Code сразу выходит (--mcp-config)
            build_home(self.home, self.spec)
        self.info.update(pid=os.getpid(), ended=None)
        self.token = token(acc)
        model, effort = self._choose()
        mode = MODES[self.spec.get("mode") or "default"]
        args = claude_command() + [
            "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages", "--permission-prompts", "host", "--permission-prompt-tool", "stdio",
            "--strict-mcp-config", "--mcp-config", os.path.join(self.home, "mcp.json"), "--permission-mode", mode]
        if model:
            args += ["--model", model]
        if effort:
            args += ["--effort", effort]
        text = rules_text(self.spec)
        if text:
            args += ["--append-system-prompt", text]
        if resume and self.info.get("claude_session"):
            args += ["--resume", self.info["claude_session"]]
        env = {k: v for k, v in os.environ.items()
               if not (k.upper().startswith("CLAUDE") or k.upper().startswith("ANTHROPIC"))}
        env.update(CLAUDE_CONFIG_DIR=self.home, CLAUDE_CODE_OAUTH_TOKEN=self.token, CLAUDE_CODE_SDK_HAS_OAUTH_REFRESH="1",
                   CLAUDE_CODE_USE_POWERSHELL_TOOL="1")
        proc = subprocess.Popen(args, cwd=self.spec["cwd"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, creationflags=S.NO_WINDOW)
        return proc, model, effort

    def _started(self, launched, keep):
        """Процесс запущен: initialize, модели аккаунта, нынешние настройки."""
        proc, model, effort = launched
        with self.lock:
            self.proc = proc
        threading.Thread(target=self._reader, args=(proc,), name=f"claude-{self.id}", daemon=True).start()
        try:
            res = self._control("initialize", 90)
            data = parse_models(res)
            if data["models"]:
                H.save_models(self.info["key"], data)
            with self.lock:
                self.info["config"] = {"model": model or "default", "thought_level": effort,
                                       "mode": self.spec.get("mode") or "default"}
                self.info["agy_model"] = ["Claude Code", model or "default", effort or ""]
        except Exception as e:
            self._start_failed(e)
            raise
        self.cfg_dirty = set()  # модель, уровень и режим — флагами этого запуска
        if not keep:
            self._set_state("idle")
        return self

    def config(self):
        with self.lock:
            cfg = dict(self.info.get("config") or {})
        if not cfg:
            return {}
        m = _known(self._account_safe(), cfg.get("model") or "default")
        return dict(cfg, thought_levels=m["levels"] if m else list(EFFORTS))

    def snapshot(self, events=0):
        return dict(super().snapshot(events), agent="claude")

    # ---------------- сообщения Claude Code
    def _on_message(self, msg):
        t = msg.get("type")
        if t == "control_response":
            r = msg.get("response") or {}
            with self.lock:
                slot = self.waiting.pop(r.get("request_id"), None)
            if slot is not None:
                if r.get("subtype") == "error":
                    slot["error"] = r.get("error") or "ошибка"
                else:
                    slot["result"] = r.get("response") or {}
                slot["done"].set()
            return
        if t == "control_request":
            return self._on_request(msg.get("request_id"), msg.get("request") or {})
        if t == "system" and msg.get("subtype") == "init":
            if msg.get("session_id"):
                self.info["claude_session"] = msg["session_id"]
                self._save()
            if msg.get("model"):
                with self.lock:
                    self.info.setdefault("config", {})["resolved"] = msg["model"]
        elif t == "stream_event":
            ev = msg.get("event") or {}
            if ev.get("type") == "message_start":
                self.msg_id = (ev.get("message") or {}).get("id")
            elif ev.get("type") == "content_block_delta":
                d = ev.get("delta") or {}
                if d.get("type") == "text_delta":
                    self.streamed.add(self.msg_id)
                    self._on_update({"sessionUpdate": "agent_message_chunk", "content": {"text": d.get("text", "")}})
                elif d.get("type") == "thinking_delta":
                    self._on_update({"sessionUpdate": "agent_thought_chunk",
                                     "content": {"text": d.get("thinking", "")}})
        elif t == "assistant":
            mid = (msg.get("message") or {}).get("id")
            for c in (msg.get("message") or {}).get("content") or []:
                if c.get("type") == "text" and mid not in self.streamed and c.get("text"):
                    self._on_update({"sessionUpdate": "agent_message_chunk", "content": {"text": c["text"]}})
                elif c.get("type") == "tool_use":
                    with self.lock:
                        if self.turn is not None:
                            self.turn["tools"] = True
                    title, tool = tool_view(c.get("name") or "", c.get("input"))
                    self._seal()
                    args = H.call_args(c.get("input")) if tool["kind"] == "mcp" else None
                    self._event("tool", title, tool_id=c.get("id"), tool_kind=tool["kind"], status="in_progress",
                                **({"args": args} if args else {}))
        elif t == "user":
            for c in (msg.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    text = _tool_text(c.get("content"))
                    self._on_update({"sessionUpdate": "tool_call_update", "toolCallId": c.get("tool_use_id"),
                                     "status": "failed" if c.get("is_error") else "completed",
                                     "rawOutput": {"output": text, "exit_code": None}})
        elif t == "result":
            failed = msg.get("is_error") or msg.get("subtype") not in ("success", None)
            with self.lock:
                mine = self.turn is not None
                relogin = (mine and failed and not self.cancelled and not self.turn.get("relogin")
                           and bool(AUTH_ERROR.search(str(msg.get("result") or ""))))
                if relogin:
                    self.turn["relogin"] = True
            if relogin:
                self.streamed.clear()
                threading.Thread(target=self._relogin, daemon=True).start()
                return
            with self.lock:
                if mine and not "".join(self.turn["text"]).strip() and msg.get("result"):
                    self.turn["text"] = [str(msg["result"])]
            if not mine:
                return
            self.streamed.clear()
            if self.cancelled:
                self._end_turn({"result": {"stopReason": "cancelled"}})
            elif msg.get("is_error") or msg.get("subtype") not in ("success", None):
                self._end_turn({"error": {"message": str(msg.get("result") or msg.get("subtype") or "ход не удался")}})
            else:
                self._end_turn({"result": {"stopReason": msg.get("stop_reason") or "end_turn"}})

    def _on_request(self, rid, req):
        sub = req.get("subtype")
        if sub == "oauth_token_refresh":
            threading.Thread(target=self._refresh, args=(rid,), daemon=True).start()
            return
        if sub != "can_use_tool":
            self._send({"type": "control_response", "response": {"subtype": "error", "request_id": rid,
                                                                 "error": f"{sub} is not supported"}})
            return
        name, inp = req.get("tool_name") or "", req.get("input") or {}
        title, tool = tool_view(name, inp)
        if H.rule_denies(self.spec.get("allow") or [], tool, self.spec.get("cwd")):
            self._answer_tool(rid, inp, False, "denied by the session's deny rules")
            self._rejected_by_rule(title)
            return
        if H.rule_allows(self.spec.get("allow") or [], tool, self.spec.get("cwd")):
            self._answer_tool(rid, inp, True)
            self._event("permission", title, decision="allow", who="правило")
            return
        if H.deny_rest(self.spec.get("allow") or []):
            self._answer_tool(rid, inp, False, "denied by the session's deny rules")
            self._rejected_by_rule(title)
            return
        self._ask({"rid": rid, "tool": tool, "options": [], "title": title, "input": inp})

    def _answer_tool(self, rid, inp, allow, reason=None):
        resp = {"behavior": "allow", "updatedInput": inp} if allow else \
            {"behavior": "deny", "message": "Отклонено владельцем или оркестратором в AI Limits" +
             (f": {reason}" if reason else "")}
        self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid,
                                                             "response": resp}})

    def _refresh(self, rid):
        try:
            self.token = token(self._account(), stale=self.token)
            self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid,
                                                                 "response": {"accessToken": self.token}}})
            self._event("note", "токен Claude обновлён")
        except Exception as e:
            self._event("error", f"не удалось обновить токен: {e}")
            try:
                self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid,
                                                                     "response": {"accessToken": None}}})
            except S.SessionError:
                pass

    def _relogin(self):
        """Ход кончился ошибкой входа (401): свежий токен (профиль AI Limits обновляет сам, вход Claude Code — тоже,
        если сессия получила 401 на нынешнем токене), перезапуск Claude Code с --resume (разговор сохраняется) и тот
        же ход ещё раз. Были инструменты — не повторять сообщение (действия выполнились бы дважды), а попросить
        продолжить. Не вышло — ход с ошибкой; второй 401 в том же ходе — тоже ошибка (без круга)."""
        with self.lock:
            turn = self.turn
        if turn is None:
            return
        old = self.token
        try:
            new = token(self._account(), stale=old)
            if new == old:
                raise S.SessionError("AI Limits не получил новый токен")
        except Exception as e:
            self._end_turn({"error": {"message": f"ошибка входа Claude, токен не обновлён: {e}"}})
            return
        if not self._restart():
            return  # start уже записал ошибку и приостановил сессию
        again = CONTINUE_TEXT if turn.get("tools") else turn.get("prompt") or CONTINUE_TEXT
        self._event("note", "токен Claude обновлён — Claude Code перезапущен, ход " +
                    ("продолжен" if again == CONTINUE_TEXT else "повторён"))
        with self.lock:
            turn["text"] = []
            self.turn = turn
        self._send({"type": "user", "message": {"role": "user", "content": again}})

    def _restart(self):
        """Перезапуск Claude Code с --resume (разговор сохраняется): новый токен или новые модель / уровень / режим —
        они задаются только флагами запуска. Прежний процесс уходит молча; False — не запустился (ошибка в ленте)."""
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
            self.start(resume=True, keep=True)
        except Exception:
            return False
        return True

    def _check_model(self, model, effort):
        check_model({"key": self.info["key"], "name": self.info.get("name")}, model, effort)

    # ---------------- действия
    def _prompt(self, text, who, queued=False):
        if not queued:
            self._event("user", text, who=who)
        if self.cfg_dirty and self.proc and self.proc.poll() is None:  # сменили модель / уровень / режим
            if not self._restart():
                return
            self._event("note", "Claude Code перезапущен с новыми настройками")
        text = self._with_note(text)
        with self.lock:
            self.rid += 1
            self.turn = {"rid": f"turn-{self.rid}", "who": who, "text": [], "prompt": text}
            self.cancelled = False
        self._set_state("working")
        self._send({"type": "user", "message": {"role": "user", "content": text}})

    NUDGE_AFTER_REJECT = False  # Claude Code после отказа продолжает ход сам

    def answer(self, allow, who, reason=None):
        p = self._take()
        self._answer_tool(p["rid"], p["input"], allow, reason)
        self._answered(p, allow, who, reason)

    def cancel(self, who):
        if self.turn is None:
            raise S.SessionError("агент сейчас не работает")
        self._link_stop(who, force=True)
        with self.lock:
            self.queue.clear()
        self.cancelled = True
        for p in self._drop_asks():
            self._answer_tool(p["rid"], p["input"], False)
        self._control("interrupt", None)
        self._event("note", "ход прерван", who=who)
