"""Сессии агентов agy по протоколу ACP (`agy acp`, 1.7.0): долгоживущие, их держит окно AI Limits.

Сессией управляют оркестратор (MCP-сервер, mcp_server.py) и владелец (окно «Сессии агентов», ui_sessions.py).
Дом, вход и набор сессии готовит agent_sessions.open_session. Опыты 28.11.2026 (agy 1.5.19):
  - один процесс `agy acp` = одна сессия; initialize → session/new {cwd, mcpServers} (MCP-серверы agy в этом режиме
    из mcp_config.json дома не берёт — передаём сами) → session/set_config_option: model (имя без уровня),
    thought_level (low|medium|high|xhigh), mode (default|accept-edits|auto|plan);
  - session/prompt → поток session/update (agent_message_chunk, agent_thought_chunk, tool_call, tool_call_update,
    session_info_update …) и ответ {stopReason};
  - session/request_permission {toolCall, options[{optionId, kind: allow_once|allow_always|reject_once…}]} —
    правила из settings.json agy здесь не применяет: правила набора (--allow) проверяем сами, остальное ждёт решения
    владельца или оркестратора (кто первый);
  - session/load {sessionId, cwd, mcpServers} — продолжение после перезапуска (agy повторяет историю потоком —
    её не пишем, лента уже есть в events.jsonl).
  - ответ session/new (и set_config_option): configOptions [{id: model|thought_level|mode, currentValue,
    options[{value, name, description}]}] и models.availableModels [{modelId}] — модели аккаунта с уровнем в имени
    (gemini-4-neon-high, …-xhigh); модель без уровня в имени — уровень не выбирается. Запоминаем по аккаунту в
    models.json папки agents (MCP list_models, 1.7.1).
"""
import datetime as dt
import fnmatch
import json
import os
import re
import subprocess
import threading
import time
import types

import agent_links as L
import agent_sessions as S

STATES = ("starting", "working", "permission", "idle", "error", "suspended", "closed")
OPEN = ("starting", "working", "permission", "idle", "error")  # процесс есть
EFFORT_ACP = {"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}
MAX_EVENTS = 2000
KEEP_CLOSED_DAYS = 7     # закрытые сессии старше — удаляются сами (владелец 29.11.2026)
PURGE_EVERY = 3600       # окно может работать неделями — проверять раз в час
MODELS_FILE = "models.json"  # модели и уровни аккаунтов — из последнего ответа session/new
_MODELS_LOCK = threading.Lock()
OUT_LINES, OUT_CHARS = 6, 700  # сколько вывода держать в ленте: начало и конец (полный — файлом рядом с лентой)
OUT_HEAD, OUT_HEAD_CHARS = 2, 200
# agy на session/new и session/load ждёт запуска MCP-серверов только 5 с («Failed to preload the session's MCP
# servers: context deadline exceeded» в его журнале), и первый ход уходит без их инструментов — модель отвечает «такого
# инструмента нет» (05.12.2026: siemens-toolkit поднимался 6,6 с). Готовый сервер agy описывает файлами в
# <дом>\.gemini\antigravity-cli\mcp\<сервер>\ — их ждём сами перед первым ходом, не дольше MCP_WAIT.
MCP_WAIT = 45
ARGS_CHARS = 4000  # аргументы вызова MCP в ленте (отзыв тулкита 05.12.2026: без них не видно, что вызвано)
NUDGE = ("[AI Limits] The tool call {calls} was rejected{reason}. Your turn ended right after the rejection, but the "
         "task is not finished: continue it without that action and do not work around the rejection with another "
         "command or tool. If the task cannot be done without it, say what you need.")


def tool_result(u):
    """(код завершения или None, начало и конец вывода) — для ленты; полный вывод — tool_output."""
    code, full = tool_output(u)
    return code, short_output(full)[0]


def short_output(text):
    """(вывод для ленты, укорочен ли): непустые строки; длинный — первые OUT_HEAD строк, «…» и последние."""
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]
    cut = len(lines) > OUT_LINES
    if cut:
        lines = lines[:OUT_HEAD] + ["…"] + lines[-(OUT_LINES - OUT_HEAD - 1):]
    out = "\n".join(lines)
    if len(out) > OUT_CHARS:
        out, cut = out[:OUT_HEAD_CHARS] + "\n…\n" + out[-(OUT_CHARS - OUT_HEAD_CHARS):], True
    return out, cut


def tool_output(u):
    """(код завершения или None, весь вывод) из tool_call_update agy: rawOutput {output, exit_code}
    или content[].content.text; из текста agy берётся часть после «Command output:»."""
    raw = u.get("rawOutput") if isinstance(u.get("rawOutput"), dict) else {}
    text = raw.get("output") if isinstance(raw.get("output"), str) else ""
    if not text:
        for c in u.get("content") or []:
            inner = c.get("content") if isinstance(c, dict) else None
            if isinstance(inner, dict) and isinstance(inner.get("text"), str):
                text += inner["text"]
    code = raw.get("exit_code")
    if code is None and "Command exited with code " in text:
        try:
            code = int(text.split("Command exited with code ", 1)[1].split(".", 1)[0])
        except ValueError:
            code = None
    if "Command output:" in text:
        text = text.split("Command output:", 1)[1]
    return code, text.replace("\r\n", "\n").strip("\n")


def call_args(raw):
    """Аргументы вызова MCP для ленты — JSON, не длиннее ARGS_CHARS."""
    if raw in (None, "", {}, []):
        return None
    s = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    return s if len(s) <= ARGS_CHARS else s[:ARGS_CHARS] + "…"


def _ns(**kw):
    a = types.SimpleNamespace(account=None, prompt=None, profile=None, skills=None, mcp=None, plugins=None, allow=None,
                              model=None, effort=None, mode=None, cwd=None, rules=None, session=None, extra=[], raw=[])
    for k, v in kw.items():
        setattr(a, k, v)
    return a


def parse_config(res):
    """Ответ agy (session/new, session/load, set_config_option) → (нынешние {model, thought_level, mode},
    допустимые значения {id: [...]}, модели аккаунта {models, modes} или None — в ответе нет availableModels
    (так у set_config_option)."""
    opts = {o.get("id"): o for o in res.get("configOptions") or [] if isinstance(o, dict) and o.get("id")}
    current = {k: o["currentValue"] for k, o in opts.items() if o.get("currentValue") is not None}
    allowed = {k: [x.get("value") for x in o.get("options") or [] if isinstance(x, dict)] for k, o in opts.items()}
    avail = [m.get("modelId") for m in ((res.get("models") or {}).get("availableModels") or [])
             if isinstance(m, dict) and m.get("modelId")]
    if not avail:
        return current, allowed, None
    names = {x.get("value"): x.get("name") for x in (opts.get("model") or {}).get("options") or []
             if isinstance(x, dict) and x.get("value")}
    descs = {x.get("value"): x.get("description") for x in (opts.get("model") or {}).get("options") or []
             if isinstance(x, dict) and isinstance(x.get("description"), str) and x["description"].strip()}
    bases, levels = list(names), {}
    for mid in avail:  # имя, которое agy сам даёт как модель (gpt-oss-120b-medium), — модель, а не модель + уровень
        base, _, lvl = mid.rpartition("-")
        if mid not in names and base and lvl in S.EFFORTS:
            levels.setdefault(base, []).append(lvl)
        else:
            levels.setdefault(mid, [])
    bases += [b for b in levels if b not in bases]
    models = []
    for b in bases:
        lv = sorted(set(levels.get(b, [])), key=list(S.EFFORTS).index)
        own = b.rpartition("-")[2]
        note = "fixed thinking level" + (f" ({own})" if own in S.EFFORTS else "")
        models.append(dict({"model": b, "name": names.get(b) or b, "levels": lv},
                           **({"description": descs[b]} if b in descs else {}), **({} if lv else {"note": note})))
    modes = [{"mode": x.get("value"), "description": x.get("description") or x.get("name") or ""}
             for x in (opts.get("mode") or {}).get("options") or [] if isinstance(x, dict)]
    agy = {"model": current.get("model"), "effort": current.get("thought_level")}  # что agy выбрал сам
    return current, allowed, {"models": models, "modes": modes, "agy_default": agy}


def models_path():
    return os.path.join(S.DATA, MODELS_FILE)


def load_models(email):
    """Модели аккаунта из последней сессии: {models: [{model, name, levels}], modes, at} или None."""
    return (S._load_json(models_path(), {}) or {}).get(email.lower())


def save_models(email, data):
    with _MODELS_LOCK:
        allm = S._load_json(models_path(), {}) or {}
        allm[email.lower()] = dict(data, at=time.strftime("%Y-%m-%d %H:%M"))
        S._write_json(models_path(), allm)


def model_levels(email, model):
    """Уровни модели аккаунта по запомненному списку; None — модели нет в списке или списка нет."""
    data = load_models(email) or {}
    m = next((x for x in data.get("models") or [] if x.get("model") == model), None)
    return m["levels"] if m else None


def session_options(spec, email):
    """(модель, уровень, заметка) для set_config_option. Заданные явно — как есть (их проверяет check_model).
    Наборы моделей у аккаунтов одной подписки разные (владелец 29.11.2026: у части «Про» нет gemini-4-neon):
    модель по умолчанию, которой у аккаунта нет, не ставится — остаётся модель, выбранная самим agy; уровень по
    умолчанию, которого у модели нет (или уровень у неё фиксированный), — тоже."""
    model, effort = model_options(spec, email)
    data = load_models(email)
    if not data:
        return model, effort, None
    known = [m["model"] for m in data.get("models") or []]
    agy = data.get("agy_default") or {}
    note = None
    if model and not spec.get("model") and model not in known:
        note = f"модели по умолчанию {model} у аккаунта нет — оставлена модель agy {agy.get('model') or ''}".rstrip()
        model = None
    if effort and not spec.get("effort") and not spec.get("model"):
        levels = model_levels(email, model or agy.get("model"))
        if levels is not None and effort not in levels:
            effort = None
    return model, effort, note


def default_for(email):
    """Модель и уровень, с которыми откроется сессия без model/effort."""
    model, effort, _ = session_options({}, email)
    agy = (load_models(email) or {}).get("agy_default") or {}
    return {"model": model or agy.get("model"), "effort": effort or (None if model else agy.get("effort"))}


def check_model(email, model, effort):
    """Проверка модели и уровня по запомненному списку аккаунта (до открытия сессии); списка нет — не проверяем."""
    data = load_models(email)
    if not data or not (model or effort):
        return
    known = [x["model"] for x in data.get("models") or []]
    if model:
        model, effort = model_options({"model": model, "effort": effort}, email)
        if model not in known:
            raise S.SessionError(f"у аккаунта нет модели {model}; есть: {', '.join(known)} (list_models)")
    else:
        model, effort = default_for(email)["model"], EFFORT_ACP.get(effort)
    levels = model_levels(email, model) or []
    if model and effort and levels and effort not in levels:
        raise S.SessionError(f"у модели {model} уровни: {', '.join(levels)} — {effort} нет (list_models)")


def probe_models(email):
    """Модели аккаунта без сессии в окне: agy acp — initialize и session/new (запроса к модели нет, лимит не
    тратится), затем процесс остановлен, папка с домом и входом удалена."""
    os.makedirs(S.DATA, exist_ok=True)
    info, home, _ = S.open_session(_ns(account=email, cwd=S.DATA), "probe")
    sess = AcpSession(Hub(), info, home)
    try:
        sess.start(configure=False)  # модель не выбираем: модели по умолчанию у аккаунта может не быть
    finally:
        try:
            sess.stop()
        finally:
            S.safe_rmtree(S.session_dir(info["id"]))
    return load_models(email)


def acp_mcp(names):
    """Серверы набора — в виде ACP (stdio: name/command/args/env[]; http: type/name/url/headers[])."""
    servers, out = S.owner_mcp(), []
    for n in names:
        v = servers.get(n) or {}
        url = v.get("url") or v.get("serverUrl")
        if url:
            out.append({"type": "http", "name": n, "url": url,
                        "headers": [{"name": k, "value": x} for k, x in (v.get("headers") or {}).items()]})
        elif v.get("command"):
            out.append({"name": n, "command": v["command"], "args": list(v.get("args") or []),
                        "env": [{"name": k, "value": x} for k, x in (v.get("env") or {}).items()]})
    return out


def model_options(spec, email):
    """(модель без уровня, уровень ACP) из набора и настроек по умолчанию (agent_sessions.model_for)."""
    args = S.model_for(email, spec.get("model"), spec.get("effort"))
    model = args[args.index("--model") + 1] if "--model" in args else None
    effort = args[args.index("--effort") + 1] if "--effort" in args else None
    known = {m.get("model") for m in (load_models(email) or {}).get("models") or []}
    if model and model not in known:  # gemini-4-neon-low → модель + уровень; gpt-oss-120b-medium — модель agy
        base, _, lvl = model.rpartition("-")
        if base and lvl in S.EFFORTS:
            model, effort = base, effort or lvl
    return model, EFFORT_ACP.get(effort) if effort else None


# ---------------- разбор команд: безопасные (только чтение) и опасные (владелец 02.12.2026)
# Команды, которые только читают: в режиме «Авто» у Codex AI Limits одобряет их сам (у agy и Claude Code «Авто»
# решают они сами). Имена — без регистра; у git — только перечисленные подкоманды.
SAFE_COMMANDS = {
    "get-content", "gc", "cat", "type", "select-string", "sls", "rg", "grep", "findstr", "get-childitem", "gci", "ls",
    "dir", "get-item", "gi", "test-path", "resolve-path", "split-path", "join-path", "get-location", "pwd",
    "get-date", "get-filehash", "get-command", "measure-object", "select-object", "sort-object", "format-table",
    "format-list", "out-string", "out-null", "write-output", "echo", "write-host", "wc", "head", "tail", "where.exe",
}
GIT_SAFE = {"status", "log", "diff", "show", "rev-parse", "ls-files", "grep", "blame", "describe", "shortlog",
            "cat-file"}
BUILD_SAFE = (("dotnet", "build"), ("dotnet", "test"), ("pytest",), ("python", "-m", "pytest"), ("npm", "test"),
              ("cargo", "build"), ("cargo", "test"), ("go", "build"), ("go", "test"), ("go", "vet"))
UNSAFE_ARGS = re.compile(r"^(--output|--pre\b|--pre=|--open-files-in-pager)", re.I)  # пишут в файл / запускают
# Опасное — всегда вопрос владельцу или оркестратору, даже в «Авто» и при подходящем правиле allow.
DANGER = [re.compile(p, re.I) for p in (
    r"\b(remove-item|rm|del|erase|rd|rmdir|ri)\b[^;|]*(\s-r\b|\s-recurse|\s/s\b|\s-rf\b|\s-fr\b)",
    r"\bgit\s+(push|clean|rebase|filter-branch|update-ref|restore|reset\s+--hard|checkout\s+--|branch\s+-[dDmM]|"
    r"stash\s+(drop|clear)|reflog\s+expire|gc\b)",
    r"\b(format|diskpart|bcdedit|shutdown|restart-computer|stop-computer|vssadmin)\b",
    r"\breg(\.exe)?\s+(add|delete|import|load|unload|restore)\b",
    r"\b(set|new|remove|rename)-itemproperty\b", r"\b(hklm|hkcu|hkey_local_machine|hkey_current_user)\b",
    r"\b(stop-service|set-service|new-service|remove-service|restart-service)\b",
    r"\bsc(\.exe)?\s+(config|delete|stop|create|failure)\b",
    r"\b(takeown|icacls|cacls|set-acl|set-executionpolicy|schtasks|register-scheduledtask|"
    r"unregister-scheduledtask)\b",
    r"\b(invoke-expression|iex)\b", r"\bnet(\.exe)?\s+(user|localgroup|share)\b",
    r"\b(stop-process|taskkill|kill)\b", r"\b(cipher)\s+/w",
)]
_DELETE = re.compile(r"^\s*(remove-item|rm|del|erase|rd|rmdir|ri)\b", re.I)
# Кусок файла по строкам — так читает Codex: (Get-Content файл)[10..80] — только чтение (замечание оркестратора
# 02.12.2026: со скобками команда не проходила ни «Авто», ни allow, каждое чтение ждало ручного разрешения).
# Внутри скобок — одна команда чтения без переменных, подстановок и разделителей; индекс — числа.
# Слова разделены пробелами и не пересекаются друг с другом: без вложенных повторов, иначе на длинном пути без [a..b]
# разбор шёл экспоненциально долго (ревью 13.12.2026: 12 знаков — 5 с, сессия Codex висела на 100 % CPU). Только в
# начале части команды (после ; | & или перевода строки, можно «$x =»): в середине это аргумент другой команды —
# «Remove-Item tmp\a (Get-Content list.txt)[0]» удаляет путь из файла.
_READ_WORD = r"(?:\"[^\"$`]*\"|'[^']*'|[^()\[\]{}$`;|&<>@\"'\s]+)"
_READ_SLICE = re.compile(r"(^|[;|&\n])(\s*(?:\$[\w:]+\s*=\s*)?)\(\s*((?:get-content|gc|cat|type)(?:\.exe)?"
                         r"(?:\s+" + _READ_WORD + r")+)\s*\)\s*\[\s*-?\d+\s*(?:\.\.\s*-?\d+\s*)?\]", re.I)


def unwrap_reads(cmd):
    """(Get-Content файл)[a..b] → Get-Content файл: для разбора и правил это обычное чтение файла."""
    return _READ_SLICE.sub(lambda m: m.group(1) + m.group(2) + m.group(3), cmd or "")


def split_command(cmd):
    """Части команды по ; | && || и переводам строк (кавычки учитываются). None — в команде есть то, что может
    выполнить скрытый код или писать в файл: $( ), ( ), { }, `, @( ), &, перенаправление > кроме >$null и 2>&1.
    Чтение куска файла (Get-Content файл)[a..b] — не скобки, а обычный Get-Content (unwrap_reads)."""
    parts, cur, q, i, s = [], [], None, 0, unwrap_reads(cmd)
    while i < len(s):
        c = s[i]
        if q:
            if c == q:
                q = None
            elif c == "$" and q == '"' and s[i + 1:i + 2] == "(":
                return None
            elif (c == "`" and q == '"') or (c == "\\" and s[i + 1:i + 2] == q):
                return None  # "`"" (PowerShell) и "\"" (bash): где кончается строка, зависит от оболочки — не угадать
            cur.append(c)
        elif c == "\\" and s[i + 1:i + 2] in ("'", '"'):  # \" — в bash и cmd это не конец строки
            return None
        elif c == "#" and (not cur or cur[-1].isspace()):
            return None  # комментарий: в нём кавычка ломала бы разбор («echo hi # "» + перевод строки + команда)
        elif c in "'\"":
            q = c
            cur.append(c)
        elif c in "`{}()" or (c == "@" and s[i + 1:i + 2] == "("):
            return None
        elif c in ";\n" or (c == "|" and s[i + 1:i + 2] != "|") or s[i:i + 2] in ("&&", "||"):
            parts.append("".join(cur))
            cur = []
            i += 2 if s[i:i + 2] in ("&&", "||") else 1
            continue
        elif c == ">":
            rest = s[i + 1:].lstrip()
            m = re.match(r"(\$null|&1)(?=$|[\s;|])", rest, re.I)  # не «>$null.txt»
            if not m:
                return None
            cur.append(c + rest[:m.end()])
            i = len(s) - len(rest) + m.end()
            continue
        elif c == "&":
            return None
        else:
            cur.append(c)
        i += 1
    if q:
        return None
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _words(part):
    """Слова части команды (кавычки снимаются); присваивание «$x = …» — только правая часть."""
    part = re.sub(r"^\$[\w:]+\s*=\s*", "", part.strip())
    return [w.strip("'\"") for w in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", part)]


def _safe_part(part):
    if re.fullmatch(r"\$[\w:]+(\[[^\]]*\])*", part.strip()):  # просто вывести переменную
        return True
    w = _words(part)
    if not w:
        return True
    name = w[0].lower()
    if name.endswith(".exe") and name != "where.exe":
        name = name[:-4]
    if any(UNSAFE_ARGS.match(x) for x in w[1:]):
        return False
    if name in SAFE_COMMANDS:
        return True
    if name == "git":
        rest = w[1:]
        if "-c" in rest:  # git -c core.pager=… / alias — запуск произвольной команды
            return False
        while rest and rest[0].lower() in ("--no-pager", "-p"):
            rest = rest[1:]
        if len(rest) >= 2 and rest[0] == "-C":
            rest = rest[2:]
        return bool(rest) and rest[0].lower() in GIT_SAFE
    low = [x.lower() for x in w]
    return any(tuple(low[:len(b)]) == b for b in BUILD_SAFE)


def safe_command(cmd):
    """Команда только читает (или собирает / тестирует из списка): каждая её часть безопасна, опасного нет."""
    parts = split_command(cmd)
    return bool(parts) and not dangerous(cmd) and all(_safe_part(p) for p in parts)


def dangerous(cmd, cwd=None):
    """Опасная команда — всегда спрашивать: по списку DANGER или удаление пути вне рабочей папки (cwd)."""
    if any(r.search(cmd or "") for r in DANGER):
        return True
    if cwd:
        for part in split_command(cmd) or [cmd or ""]:
            if _DELETE.match(part):
                for w in _words(part)[1:]:
                    if w.startswith("-"):  # -Path:D:\x — значение после двоеточия; прочие ключи пропускаем
                        w = w.split(":", 1)[1] if re.match(r"-\w+:.", w) else ""
                        if not w:
                            continue
                    # $env:TEMP\x, %TEMP%, ~ — куда укажет, не знаем; \Users\x — от корня диска (ревью 13.12.2026)
                    if ".." in w.replace("\\", "/").split("/") or re.search(r"[$%~]", w) or not within(w, cwd):
                        return True
    return False


def within(path, base):
    """Путь (относительный — от base) — сама папка base или внутри неё. Граница — по разделителю: D:\\repo_secret
    не внутри D:\\repo (до 13.12.2026 сравнение было по началу строки)."""
    b = os.path.normcase(os.path.abspath(base)).rstrip("\\/")
    p = os.path.normcase(os.path.abspath(os.path.join(base, path)))
    return p == b or p.startswith(b + os.sep)


def inside(paths, cwd):
    """Все пути — внутри рабочей папки (относительные считаются от неё)."""
    if not paths or not cwd:
        return False
    base = os.path.normcase(os.path.abspath(cwd)).rstrip("\\/") + os.sep
    return all(os.path.normcase(os.path.abspath(os.path.join(cwd, p))).startswith(base) for p in paths)


def _rule_command(cmd, arg):
    return fnmatch.fnmatchcase(cmd, arg) or cmd == arg or cmd.startswith(arg + " ")


def mcp_call(tool):
    """Вызов MCP у agy (с 08.12.2026): (сервер, инструмент, аргументы) или None."""
    raw = tool.get("rawInput") or tool.get("args") or {}
    if isinstance(raw, dict) and raw.get("ServerName") and raw.get("ToolName") and \
            (tool.get("name") or "call_mcp_tool") == "call_mcp_tool":
        return str(raw["ServerName"]), str(raw["ToolName"]), raw.get("Arguments")
    return None


def _mcp_match(tool, arg):
    """Подходит ли вызов MCP под mcp(сервер/инструмент) или mcp(сервер) (= все его инструменты). Имена: Claude Code —
    «сервер__инструмент»; agy — «mcp_<сервер>_<инструмент>» (в name или в заголовке «Run …»; где кончается имя
    сервера, видно только по правилу — до 05.12.2026 у agy срабатывало лишь mcp(*)). agy с 08.12.2026: name
    «call_mcp_tool», kind «execute», rawInput {ServerName, ToolName, Arguments} — правила не срабатывали вовсе,
    каждый вызов спрашивал. Команды — не MCP."""
    server, _, pat = arg.partition("/")
    full = f"{server}/{pat or '*'}"
    mcp = mcp_call(tool)
    if mcp:
        return fnmatch.fnmatchcase(f"{mcp[0]}/{mcp[1]}", full)
    if (tool.get("kind") or "") == "execute":
        return False
    name, title = tool.get("name") or "", str(tool.get("title") or "")
    if title.startswith("Run "):
        title = title[4:].strip()
    for n in (name, title):
        if n.startswith("mcp_") and not n.startswith("mcp__"):
            if fnmatch.fnmatchcase(n[4:], f"{server}_{pat or '*'}"):
                return True
        elif n == name and n and fnmatch.fnmatchcase(n.replace("__", "/"), full if "/" in n.replace("__", "/") else arg):
            return True
    return False


def _rule_matches(rules, tool, cwd, safe):
    """Подходит ли вызов под одно из правил (без deny); safe — опасная команда не подходит никогда."""
    raw = tool.get("rawInput") or tool.get("args") or {}
    kind, name = tool.get("kind") or "", tool.get("name") or ""
    cmd = str(raw.get("CommandLine") or raw.get("command") or "").strip()
    paths = [str(v) for k, v in raw.items() if isinstance(v, str) and ("path" in k.lower() or "file" in k.lower())]
    if cmd and kind == "execute":
        if safe and dangerous(cmd, cwd):
            return False
        cmd_rules = [r.split("(", 1)[1][:-1].strip() for r in rules if r.split("(", 1)[0] == "command"]
        parts = split_command(cmd)
        if not safe and cmd_rules and any(_rule_command(p, a) for p in list(parts or []) + [cmd] for a in cmd_rules):
            return True  # deny: хватает одной части или всей строки (и команды, которые не разбираются по частям)
        if cmd_rules and parts and all(any(_rule_command(p, a) for a in cmd_rules) for p in parts):
            return True
        if cmd_rules and any(cmd == a for a in cmd_rules):  # точно та же строка, что в правиле
            return True
    for r in rules:
        what, arg = r.split("(", 1)
        arg = arg[:-1].strip()
        if what == "command":
            continue
        elif what in ("read_file", "write_file") and paths:
            ok_kind = kind in ("read", "search") if what == "read_file" else kind in ("edit", "delete", "move", "read")
            # относительный путь — от рабочей папки сессии (не от папки AI Limits); её нет — не разрешаем
            full = [p if os.path.isabs(p) else os.path.join(cwd, p) if cwd else None for p in paths]
            if ok_kind and all(f and within(f, arg) for f in full):
                return True
        elif what == "mcp" and _mcp_match(tool, arg):
            return True
    return False


def rule_allows(rules, tool, cwd=None):
    """Разрешает ли правило набора (--allow) вызов инструмента toolCall: command(…), read_file(…), write_file(…),
    mcp(сервер/инструмент). Сомнение — не разрешает (решат владелец или оркестратор). Команда: составная — каждая
    часть под своё правило («command(git *)» не одобряет «git status; Remove-Item …»); опасная — никогда.
    Подходит под deny(…) — не разрешает."""
    if rule_denies(rules, tool, cwd):
        return False
    return _rule_matches([r for r in rules if not r.startswith("deny(")], tool, cwd, True)


def rule_denies(rules, tool, cwd=None):
    """Отклонить ли вызов без вопроса по deny(<правило>) — те же правила, что и у разрешений (опасная команда тоже).
    Проверяется до правил allow и режима: deny сильнее."""
    inner = [r[5:-1].strip() for r in rules if r.startswith("deny(") and r.endswith(")")]
    inner = [r for r in inner if r != "*"]
    return bool(inner) and _rule_matches(inner, tool, cwd, False)


def deny_rest(rules):
    """deny(*): всё, что не разрешили правила allow и режим, — отказ вместо вопроса (оценочные прогоны: «вне
    правил — отказ»). Проверяется последним, перед вопросом владельцу или оркестратору."""
    return any(r.replace(" ", "") == "deny(*)" for r in rules)


# Что режим значит на деле — в снимке сессии (`config.mode_means`) и в заметке агенту о смене режима (владелец
# 02.12.2026: оркестратор не понял, что сессия в «плане» и править не может). У Codex и Claude Code — свои.
MODE_TEXT = {
    "default": "asks before file edits and commands that the allow rules do not cover",
    "accept-edits": "file edits without asking, commands ask",
    "auto": "file edits and safe commands without asking",
    "plan": "read-only: plans and reads, makes no changes",
}
RULES_SHOWN = 400  # сколько знаков инструкций сессии показывать в снимке


class AcpSession:
    """Одна сессия: процесс agy acp, лента событий, очередь сообщений, ожидающее разрешение."""
    MODE_TEXT = MODE_TEXT

    def __init__(self, hub, info, home=None):
        self.hub, self.info, self.home = hub, info, home
        self.id, self.spec = info["id"], info["spec"]
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.proc, self.rid, self.waiting = None, 0, {}
        self.turn = None          # {"rid", "who", "text": [...]} — идёт ход агента
        self.queue = []           # сообщения, пришедшие во время хода
        self.pending = None       # {"rid", "tool", "options", "title"}
        self.asks = []            # следующие запросы разрешения (агент спросил о нескольких сразу) — по одному
        self.rejects = []         # отказы в этом ходе: (заголовок, причина) — для продолжения agy и stop_reason
        self.nudged = False       # этот ход — продолжение после отказа (второй раз не подталкивать)
        self.stop_reason = None   # «permission_rejected» — ход кончился на отказе без ответа
        self.loading = False      # session/load повторяет историю — не писать её
        self.cfg_dirty = set()    # модель / уровень / режим сменили — агенту передать перед следующим ходом
        self.events = self._read_events()
        self.state = info.get("state") or "suspended"
        if self.state in OPEN:  # окно закрыли, процесса больше нет
            self.state = "suspended"
        self.last_response = info.get("last_response") or ""

    # ---------------- хранение
    def _path(self, name):
        return os.path.join(S.session_dir(self.id), name)

    def _read_events(self):
        out, tools = [], {}
        try:
            with open(self._path("events.jsonl"), encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    ev = json.loads(line)
                    if ev.get("kind") == "tool_status":  # итог команды — к её строке, отдельно не показывается
                        if ev.get("tool_id") in tools:
                            tools[ev["tool_id"]].update({k: ev[k] for k in ("status", "exit", "output") if k in ev})
                        continue
                    if ev.get("kind") == "tool" and ev.get("tool_id"):
                        tools[ev["tool_id"]] = ev
                    out.append(ev)
        except (OSError, ValueError):
            pass
        return out[-MAX_EVENTS:]

    def _event(self, kind, text="", **kw):
        ev = dict(kw, t=time.strftime("%H:%M:%S"), kind=kind, text=text)
        with self.lock:
            self.events.append(ev)
            del self.events[:-MAX_EVENTS]
            if getattr(self, "deleted", False):  # удалённая сессия: папки больше нет — не создавать её заново
                return ev
            try:
                with open(self._path("events.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            except OSError:
                pass
        self._changed()
        return ev

    def _save(self):
        if getattr(self, "deleted", False):
            return
        with self.lock:
            self.info.update(state=self.state, last_response=self.last_response[-4000:])
            info = {k: v for k, v in self.info.items() if k != "live"}
        S._write_json(self._path("session.json"), info)

    def _changed(self):
        with self.changed:
            self.changed.notify_all()
        self.hub._notify(self)

    def _set_state(self, st):
        with self.lock:
            self.state = st
        self._save()
        self._changed()

    # ---------------- протокол
    def _send(self, obj):
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        with self.lock:
            if not self.proc or self.proc.poll() is not None:
                raise S.SessionError("процесс агента не запущен")
            self.proc.stdin.write(data)
            self.proc.stdin.flush()

    def _request(self, method, params, timeout=60):
        with self.lock:
            self.rid += 1
            rid = self.rid
            slot = self.waiting[rid] = {"done": threading.Event()}
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        if timeout is None:
            return rid
        if not slot["done"].wait(timeout):
            raise S.SessionError(f"agy не ответил на {method} за {timeout} с")
        if "error" in slot:
            raise S.SessionError(f"{method}: {slot['error'].get('message', slot['error'])}")
        return slot.get("result") or {}

    def _reader(self, proc):
        for raw in proc.stdout:
            try:
                msg = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            try:
                self._on_message(msg)
            except Exception as e:  # один кривой ответ не роняет сессию
                self._event("error", f"{type(e).__name__}: {e}")
        with self.lock:
            gone = self.proc is proc
        if gone and self.state not in ("closed", "suspended"):
            for slot in list(self.waiting.values()):
                slot.setdefault("error", {"message": "процесс агента завершился"})
                slot["done"].set()
            self.turn, self.pending, self.asks, self.rejects, self.nudged = None, None, [], [], False
            self._event("error", "процесс агента завершился")
            self._set_state("suspended")
            self._release()

    def _on_message(self, msg):
        if "id" in msg and "method" not in msg:  # ответ на наш запрос
            with self.lock:
                slot = self.waiting.pop(msg["id"], None)
                turn = self.turn if self.turn and self.turn["rid"] == msg["id"] else None
            if slot is not None:
                slot.update({k: msg[k] for k in ("result", "error") if k in msg})
                slot["done"].set()
            if turn:
                self._end_turn(msg)
            return
        method, params = msg.get("method"), msg.get("params") or {}
        if method == "session/request_permission":
            return self._on_permission(msg["id"], params)
        if "id" in msg:  # другие запросы к клиенту (fs, terminal) — не умеем
            self._send({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "not supported"}})
            return
        if method == "session/update" and not self.loading:
            self._on_update(params.get("update") or {})

    def _on_update(self, u):
        kind = u.get("sessionUpdate")
        if kind in ("agent_message_chunk", "agent_thought_chunk"):
            text = (u.get("content") or {}).get("text", "")
            ev_kind = "agent" if kind == "agent_message_chunk" else "thought"
            with self.lock:
                if ev_kind == "agent" and self.turn is not None:
                    self.turn["text"].append(text)
                last = self.events[-1] if self.events else None
                if last and last["kind"] == ev_kind and not last.get("done"):
                    last["text"] += text  # кусок к текущему ответу (в файл — когда он закончится, _seal)
                else:
                    self._seal()
                    self.events.append({"t": time.strftime("%H:%M:%S"), "kind": ev_kind, "text": text})
            self._changed()
        elif kind == "tool_call":
            self._seal()
            title = u.get("title") or u.get("name") or ""
            extra = {}
            mcp = mcp_call(u)
            if mcp and call_args(mcp[2]):  # agy с 08.12.2026: вызов MCP — kind «execute»
                extra["args"] = call_args(mcp[2])
            elif u.get("kind") not in ("execute", "read", "edit", "delete", "move", "search") and \
                    call_args(u.get("rawInput")):  # вызов MCP и прочее: что именно вызвано
                extra["args"] = call_args(u.get("rawInput"))
            self._event("tool", title, tool_id=u.get("toolCallId"), tool_kind=u.get("kind"), status=u.get("status"),
                        **extra)
        elif kind == "tool_call_update" and u.get("status") in ("completed", "failed"):
            code, full = tool_output(u)
            output, cut = short_output(full)
            rec = {"kind": "tool_status", "tool_id": u.get("toolCallId"), "status": u["status"], "exit": code,
                   "output": output}
            if cut:  # в ленте — начало и конец; полностью — файлом рядом с лентой
                rec["output_file"] = self._save_output(u.get("toolCallId"), full)
            with self.lock:
                ev = next((e for e in reversed(self.events)
                           if e["kind"] == "tool" and e.get("tool_id") == u.get("toolCallId")), None)
                if ev:
                    ev.update({k: rec[k] for k in ("status", "exit", "output", "output_file") if rec.get(k)},
                              exit=code)
                try:  # сохранить итог — после перезапуска ✓/✕ и вывод на месте
                    with open(self._path("events.jsonl"), "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                except OSError:
                    pass
            self._changed()
        elif kind == "session_info_update" and u.get("title"):
            with self.lock:
                if not self.info.get("title_set"):
                    self.info["title"] = u["title"]
            self._save()
            self._changed()

    def _save_output(self, tool_id, text):
        """Полный вывод инструмента — outputs\\<id>.txt в папке сессии; путь (или None)."""
        if getattr(self, "deleted", False):
            return None
        name = re.sub(r"[^\w.-]", "_", str(tool_id or time.time()))[:80] + ".txt"
        path = os.path.join(S.session_dir(self.id), "outputs", name)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            return None
        return path

    def _seal(self):
        """Закончить текущий кусочный ответ или размышление: записать их в файл ленты."""
        with self.lock:
            last = self.events[-1] if self.events else None
            if last and last["kind"] in ("agent", "thought") and not last.get("done"):
                last["done"] = True
                try:
                    with open(self._path("events.jsonl"), "a", encoding="utf-8") as f:
                        f.write(json.dumps(last, ensure_ascii=False) + "\n")
                except OSError:
                    pass

    def _on_permission(self, rid, params):
        tool = params.get("toolCall") or {}
        options = params.get("options") or []
        title = tool.get("title") or tool.get("name") or "?"
        if rule_denies(self.spec.get("allow") or [], tool, self.spec.get("cwd")):
            opt = next((o for o in options if o.get("kind") == "reject_once"), None) or \
                next((o for o in options if str(o.get("kind", "")).startswith("reject")), None)
            outcome = {"outcome": "selected", "optionId": opt["optionId"]} if opt else {"outcome": "cancelled"}
            self._send({"jsonrpc": "2.0", "id": rid, "result": {"outcome": outcome}})
            self._rejected_by_rule(title)
            return
        if rule_allows(self.spec.get("allow") or [], tool, self.spec.get("cwd")):
            opt = next((o for o in options if o.get("kind") == "allow_once"), None) or \
                next((o for o in options if str(o.get("kind", "")).startswith("allow")), None)
            if opt:
                self._send({"jsonrpc": "2.0", "id": rid, "result": {"outcome": {"outcome": "selected",
                                                                                "optionId": opt["optionId"]}}})
                self._event("permission", title, decision="allow", who="правило")
                return
        if deny_rest(self.spec.get("allow") or []):
            opt = next((o for o in options if str(o.get("kind", "")).startswith("reject")), None)
            outcome = {"outcome": "selected", "optionId": opt["optionId"]} if opt else {"outcome": "cancelled"}
            self._send({"jsonrpc": "2.0", "id": rid, "result": {"outcome": outcome}})
            self._rejected_by_rule(title)
            return
        self._ask({"rid": rid, "tool": tool, "options": options, "title": title})

    def _ask(self, p):
        """Запрос разрешения ждёт решения. Агент может спросить о нескольких сразу (Codex запускает команды
        параллельно): первый — ожидающий, остальные — в очереди `asks`, следующий показывается после решения
        предыдущего. До 04.12.2026 второй запрос затирал первый: на первый отвечали, второй не видел никто, а агент
        ждал его ответа вечно (сессия «working» без событий)."""
        self._seal()
        with self.lock:
            if self.pending:
                self.asks.append(p)
                return
            self.pending = p
        self._event("permission", p["title"], decision=None, tool_kind=p["tool"].get("kind"))
        self._set_state("permission")

    def _take(self):
        """Забрать ожидающий запрос для ответа (нет — ошибка). Запрос остаётся ожидающим (с пометкой taken), пока
        ответ не отправлен (_answered): иначе следующий запрос агента, пришедший между ними, вставал ожидающим мимо
        очереди, а _answered первого затирал «permission» на «working» — второй запрос не видел никто (ревью
        13.12.2026)."""
        with self.lock:
            p = self.pending
            if p and not p.get("taken"):
                p["taken"] = True
                return p
        raise S.SessionError("нет запроса разрешения — его уже решили или он не приходил")

    def _rejected_by_rule(self, title):
        """Вызов отклонён правилом deny(…) без вопроса: в ленту и в отказы хода."""
        reason = "denied by the session's deny rules"
        with self.lock:
            self.rejects.append((title, reason))
            self._mark_reject()
        self._event("permission", title, decision="reject", who="правило", reason=reason)

    def _mark_reject(self):
        """Сколько кусков ответа было до последнего отказа (под self.lock): текст до отказа («Сейчас проверю…») —
        не ответ, ход всё равно кончился на отказе (ревью 13.12.2026: такой ход не подталкивался)."""
        self.reject_mark = len(self.turn["text"]) if self.turn else 0

    def _answered(self, p, allow, who, reason=None):
        """Ответ отправлен: в ленту; следующий запрос из очереди — ожидающий, иначе агент снова работает."""
        extra = {"reason": reason} if reason and not allow else {}
        self._event("permission", p["title"], decision="allow" if allow else "reject", who=who, **extra)
        with self.lock:
            if not allow:
                self.rejects.append((p["title"], reason))
                self._mark_reject()
            if self.pending is p:
                self.pending = None
            nxt = self.asks.pop(0) if self.asks and not self.pending else None
        if nxt:
            self._ask(nxt)
        else:
            self._set_state("working" if self.turn else "idle")

    def _drop_asks(self):
        """Все неотвеченные запросы (ожидающий и очередь) — для отказа при прерывании хода."""
        with self.lock:
            ps = [p for p in [self.pending] + self.asks if p and not p.get("taken")]  # на taken ответ уже ушёл
            self.pending, self.asks = None, []
        return ps

    NUDGE_AFTER_REJECT = True  # agy после отказа заканчивает ход сам (опыт 05.12.2026, две модели) — подтолкнуть

    def _end_turn(self, msg):
        self._seal()
        with self.lock:
            turn, self.turn = self.turn, None
            self.pending, self.asks = None, []
            # ответ именно этого хода (и пустой): иначе оркестратор принял бы прошлый ответ за новый
            text = "".join(turn["text"]).strip()
            self.last_response = text
            rejects, self.rejects = self.rejects, []
            after = "".join(turn["text"][getattr(self, "reject_mark", 0):]).strip() if rejects else text
            self.reject_mark = 0
            stop = (msg.get("result") or {}).get("stopReason")
            silent = bool(rejects) and not after and "error" not in msg and stop in (None, "end_turn")
            nudge = silent and self.NUDGE_AFTER_REJECT and not self.nudged and not self.queue
            self.nudged = nudge
            self.stop_reason = "permission_rejected" if silent and not nudge else None
            nxt = self.queue.pop(0) if self.queue and not nudge else None
        if nudge:  # ход кончился на отказе без ответа: попросить продолжить (один раз), это всё ещё тот же ход
            calls = ", ".join(f"«{t}»" for t, _ in rejects)
            reasons = "; ".join(r for _, r in rejects if r)
            self._event("note", "агент остановился после отказа — AI Limits попросил продолжить без этого действия")
            self._prompt(NUDGE.format(calls=calls, reason=f": {reasons}" if reasons else ""), "AI Limits")
            return
        if "error" in msg:
            self._event("error", str((msg["error"] or {}).get("message", msg["error"])))
            st = "error"
        else:
            reason = (msg.get("result") or {}).get("stopReason")
            if reason and reason != "end_turn":
                self._event("note", f"ход завершён: {reason}")
            st = "idle"
        if nxt:  # сообщение из очереди — сразу следующий ход, без промежуточного «ждёт»
            self._prompt(*nxt, queued=True)
        else:
            self._set_state(st)
            links = getattr(self.hub, "links", None)
            if links is not None:  # связка сессий: переслать ответ дальше (agent_links)
                try:
                    links.turn_ended(self, st)
                except Exception as e:  # noqa: BLE001 — сбой связки не роняет сессию
                    self._event("error", f"связка: {type(e).__name__}: {e}")

    def _link_stop(self, who, force=False):
        """Ручное сообщение / отмена / закрытие связанной сессии — связка останавливается (agent_links.manual)."""
        links = getattr(self.hub, "links", None)
        if links is not None and who != L.LINK_WHO:
            links.manual(self, who, force)

    # ---------------- действия
    def start(self, resume=False, configure=True):
        """Запуск процесса: initialize → session/new или session/load → модель, уровень, режим (configure)."""
        # «запускается» — сразу, до входа (сетевой запрос токена): иначе wait_sessions видел приостановленную сессию
        # связки, которую пересылка уже начала будить, и отпускал оркестратора раньше времени (ревью 13.12.2026)
        self._set_state("starting")
        try:  # сбой входа или запуска процесса — в ленту и «приостановлена», а не вечное «запускается»
            acc = S.find_account(self.info["email"])
            if self.home is None:  # продолжение: дом и вход заново (open_session с --session)
                info, self.home, _ = S.open_session(_ns(account=acc["email"], session=self.id), "acp")
                self.info.update(pid=info["pid"], ended=None)
            elif not os.path.exists(os.path.join(self.home, S.TOKEN_FILE)):
                # закрыта (или процесс вышел) в этом запуске окна: файл входа удалён при закрытии — без него
                # session/load отвечал «Authentication required» (тестировщик 29.11.2026); вход — заново
                S.write_token(self.home, acc, S.fetch_access_token(acc))
                self.info.update(pid=os.getpid(), ended=None)
            launched = time.time()
            proc = subprocess.Popen(S.agy_command() + ["acp"], cwd=self.spec["cwd"], env=S.agy_env(self.home),
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    creationflags=S.NO_WINDOW)
        except Exception as e:
            self._start_failed(e)
            raise
        with self.lock:
            self.proc = proc
        threading.Thread(target=self._reader, args=(proc,), name=f"acp-{self.id}", daemon=True).start()
        try:
            self._request("initialize", {"protocolVersion": 1, "clientCapabilities": {
                "fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}}, 60)
            mcp = acp_mcp(self.spec.get("mcp") or [])
            acp_sid = self.info.get("acp_session")
            if resume and acp_sid:
                self.loading = True
                try:
                    self._on_config(self._request("session/load", {"sessionId": acp_sid, "cwd": self.spec["cwd"],
                                                                   "mcpServers": mcp}, 120))
                finally:
                    self.loading = False
            else:
                res = self._request("session/new", {"cwd": self.spec["cwd"], "mcpServers": mcp}, 120)
                self.info["acp_session"] = acp_sid = res["sessionId"]
                self._on_config(res)
            model, effort, note = session_options(self.spec, self.info["email"])
            if note and configure and not resume:
                self._event("note", note)
            for cid, val in (("model", model), ("thought_level", effort), ("mode", self.spec.get("mode"))):
                if val and configure:
                    self._on_config(self._request("session/set_config_option",
                                                  {"sessionId": acp_sid, "configId": cid, "value": val}, 30))
            if configure:
                self._wait_mcp(launched)
        except Exception as e:
            self._start_failed(e)
            raise
        self.cfg_dirty = set()  # при запуске модель, уровень и режим взяты из набора
        self._set_state("idle")
        return self

    def _wait_mcp(self, since):
        """Дождаться, пока agy подключит MCP-серверы набора (их файлы в доме новее запуска процесса), — до MCP_WAIT с;
        не дождались — заметка в ленте, сессия всё равно работает."""
        names = [n for n in self.spec.get("mcp") or [] if n]
        if not names or not self.home:
            return
        base = os.path.join(self.home, S.CLI, "mcp")

        def ready(n):
            d = os.path.join(base, n)
            try:
                return any(os.path.getmtime(os.path.join(d, f)) >= since - 1 for f in os.listdir(d))
            except OSError:
                return False

        end = time.time() + MCP_WAIT
        while names:
            names = [n for n in names if not ready(n)]
            if not names or time.time() >= end:
                break
            time.sleep(0.25)
        if names:
            self._event("note", f"MCP не подключился за {MCP_WAIT} с: {', '.join(names)} — первый ход может пройти "
                                "без его инструментов")

    def _on_config(self, res):
        """Что выставлено в сессии (модель, уровень, режим) — в info; модели аккаунта — в models.json."""
        current, allowed, models = parse_config(res or {})
        if models and models["models"]:
            save_models(self.info["email"], models)
        with self.lock:
            if current:
                self.info["config"] = dict(self.info.get("config") or {}, **current)
            if allowed.get("thought_level"):
                self.info["thought_levels"] = allowed["thought_level"]

    def config(self):
        """Нынешние модель, уровень и режим сессии и уровни её модели (по списку аккаунта); пусто — agy не сообщил."""
        with self.lock:
            cfg = dict(self.info.get("config") or {})
            fallback = self.info.get("thought_levels")
        if not cfg:
            return {}
        out = {k: cfg.get(k) for k in ("model", "thought_level", "mode") if cfg.get(k) is not None}
        levels = model_levels(self.info["email"], cfg.get("model")) if cfg.get("model") else None
        out["thought_levels"] = levels if levels is not None else (fallback or [])
        return out

    def send(self, text, who):
        """Сообщение агенту (оркестратор или владелец); идёт ход — в очередь; сессия закрыта — продолжить."""
        text = (text or "").strip()
        if not text:
            raise S.SessionError("пустое сообщение")
        self._link_stop(who)
        if self.state in ("suspended", "closed") or not self.proc or self.proc.poll() is not None:
            self.start(resume=True)
        with self.lock:
            self.stop_reason = None
            busy = self.turn is not None or self.state == "permission"
            if busy:
                self.queue.append((text, who))
        if busy:
            self._event("user", text, who=who, queued=True)
        else:
            self._prompt(text, who)

    def _prompt(self, text, who, queued=False):
        if not queued:  # из очереди — в ленте оно уже есть (с пометкой queued), второй раз не писать (тестировщик)
            self._event("user", text, who=who)
        if self.cfg_dirty and threading.current_thread().name.startswith("acp-"):
            # ход из очереди — в потоке чтения ответов agy: ждать в нём ответа на set_config_option нельзя
            threading.Thread(target=self._prompt, args=(text, who, True), daemon=True).start()
            return
        self._apply_config()
        with self.lock:
            self.rid += 1
            self.turn = {"rid": self.rid, "who": who, "text": []}
            rid = self.rid
        self._set_state("working")
        self._send({"jsonrpc": "2.0", "id": rid, "method": "session/prompt", "params": {
            "sessionId": self.info["acp_session"], "prompt": [{"type": "text", "text": self._with_note(text)}]}})

    # ---------------- смена модели, уровня, режима и правил открытой сессии (владелец 30.11.2026)
    def _check_model(self, model, effort):
        """Есть ли у аккаунта модель и уровень (agy; у Codex и Claude Code — своё)."""
        check_model(self.info["email"], model, effort)

    def reconfigure(self, who, model=None, effort=None, mode=None, allow=None, rules=None):
        """Новые модель / уровень размышлений / режим разрешений / правила allow / инструкции (rules). Проверка — как
        при открытии сессии; набор (session.json) меняется сразу, правила allow действуют сразу, остальное агент
        получает перед следующим ходом — идущий ход не прерывается. Новая модель без уровня: прежний уровень остаётся,
        если он у неё есть. О новом режиме и новых инструкциях агенту говорит заметка в начале следующего сообщения
        (`_with_note`): сам он смену не видит (владелец 02.12.2026 — Codex после «Авто» держался прежнего «Ничего не
        меняй» и песочницы только для чтения). Инструкции: agy — GEMINI.md сразу, Codex и Claude Code — перезапуск с
        продолжением разговора перед следующим ходом."""
        ch = {k: v for k, v in (("model", model), ("effort", effort), ("mode", mode), ("allow", allow),
                                ("rules", rules)) if v is not None}
        if not ch:
            raise S.SessionError("нечего менять: укажите model, effort, mode, allow или rules")
        if "rules" in ch:
            ch["rules"] = str(ch["rules"]).strip()
        if "mode" in ch and ch["mode"] not in S.MODES:
            raise S.SessionError(f"режим — один из: {', '.join(S.MODES)}")
        if "allow" in ch:
            ch["allow"] = S.check_rules([str(r) for r in ch["allow"]])
        drop_effort = False
        if "model" in ch or "effort" in ch:
            cur = self.config() or {}
            new_model = ch.get("model") or self.spec.get("model") or cur.get("model")
            if "effort" in ch:
                self._check_model(new_model, ch["effort"])
            else:
                try:
                    self._check_model(new_model, self.spec.get("effort"))
                except S.SessionError:  # прежнего уровня у новой модели нет — уровень по умолчанию
                    self._check_model(new_model, None)
                    drop_effort = True
        with self.lock:
            self.spec.update(ch)
            if "rules" in ch and not ch["rules"]:
                self.spec.pop("rules", None)
            if drop_effort:
                self.spec.pop("effort", None)
            self.cfg_dirty |= set(ch) - {"allow"}
            note = dict(self.info.get("agent_note") or {})
            note.update({k: True for k in ("mode", "rules") if k in ch})
            if note:
                self.info["agent_note"] = note
            cfg = dict(self.info.get("config") or {})
            for key, name in (("model", "model"), ("effort", "thought_level"), ("mode", "mode")):
                if key in ch:
                    cfg[name] = ch[key]
            if drop_effort:
                cfg.pop("thought_level", None)
            self.info["config"] = cfg
        if "rules" in ch:
            self._write_rules()
        self._save()
        parts = [f"{k} {v}" for k, v in ch.items() if k not in ("allow", "rules")] + \
            (["allow: " + (", ".join(ch["allow"]) or "—")] if "allow" in ch else []) + \
            (["инструкции заменены" if ch["rules"] else "инструкции сняты"] if "rules" in ch else [])
        self._event("note", "настройки: " + "; ".join(parts) + ("" if ch.keys() == {"allow"} else
                                                                 " — со следующего сообщения"), who=who)
        return self.snapshot()

    def _rules_text(self):
        """Инструкции сессии: текст или содержимое файла, путь к которому указан в rules."""
        r = self.spec.get("rules") or ""
        if r and os.path.isfile(r):
            try:
                with open(r, encoding="utf-8-sig") as f:
                    return f.read()
            except OSError:
                return r
        return r

    def _write_rules(self):
        """agy: инструкции — GEMINI.md дома сессии (как при открытии: нет своих — GEMINI.md владельца)."""
        if not self.home:
            return
        md = os.path.join(self.home, ".gemini", "GEMINI.md")
        text = self._rules_text()
        try:
            os.makedirs(os.path.dirname(md), exist_ok=True)
            own = os.path.join(S.REAL_HOME, ".gemini", "GEMINI.md")
            if text:
                with open(md, "w", encoding="utf-8") as f:
                    f.write(text)
            elif os.path.isfile(own):
                with open(own, encoding="utf-8") as src, open(md, "w", encoding="utf-8") as f:
                    f.write(src.read())
            elif os.path.isfile(md):
                os.remove(md)
        except OSError as e:
            self._event("error", f"GEMINI.md: {e}")

    def _with_note(self, text):
        """Текст хода с заметкой о сменённых режиме и инструкциях (один раз, перед первым ходом после смены)."""
        with self.lock:
            note = self.info.pop("agent_note", None)
        if not note:
            return text
        parts = []
        if note.get("mode"):
            mode = self.spec.get("mode") or "default"
            parts.append(f"the permission mode is now '{mode}' — {self.MODE_TEXT.get(mode, '')}")
        if note.get("rules"):
            rules = self._rules_text()
            parts.append("your standing instructions are replaced with: \"" + rules + "\"" if rules else
                         "your earlier standing instructions are withdrawn")
        self._save()
        self._event("note", "агенту сообщено о новых настройках")
        return ("[AI Limits: the orchestrator changed this session's settings: " + "; ".join(parts) +
                ". This replaces what you were told before about the mode, the sandbox and your instructions.]\n\n"
                + text)

    def _apply_config(self):
        """agy: сменённые модель / уровень / режим — session/set_config_option по одному, с ожиданием ответа (как при
        открытии): отправленные разом, они у agy перебивали друг друга — смена модели сбрасывала уровень (вживую
        30.11.2026). Ответы обновляют config."""
        with self.lock:
            dirty, self.cfg_dirty = self.cfg_dirty, set()
        if not dirty or not self.proc or self.proc.poll() is not None:
            return
        model, effort, _ = session_options(self.spec, self.info["email"])
        for cid, val, keys in (("model", model, {"model"}), ("thought_level", effort, {"model", "effort"}),
                               ("mode", self.spec.get("mode"), {"mode"})):
            if val and dirty & keys:
                try:
                    self._on_config(self._request("session/set_config_option", {
                        "sessionId": self.info["acp_session"], "configId": cid, "value": val}, 30))
                except S.SessionError as e:
                    self._event("error", str(e))
        self._changed()

    def answer(self, allow, who, reason=None):
        """Решение по ожидающему разрешению (владелец или оркестратор — кто первый). reason — почему отказ: agy
        получает его, когда AI Limits просит продолжить после отказа."""
        p = self._take()
        want = "allow" if allow else "reject"
        opt = next((o for o in p["options"] if o.get("kind") == f"{want}_once"), None) or \
            next((o for o in p["options"] if str(o.get("kind", "")).startswith(want)), None)
        outcome = {"outcome": "selected", "optionId": opt["optionId"]} if opt else {"outcome": "cancelled"}
        self._send({"jsonrpc": "2.0", "id": p["rid"], "result": {"outcome": outcome}})
        self._answered(p, allow, who, reason)

    def cancel(self, who):
        if self.turn is None:
            raise S.SessionError("агент сейчас не работает")
        self._link_stop(who, force=True)
        with self.lock:
            self.queue.clear()
        for p in self._drop_asks():
            self._send({"jsonrpc": "2.0", "id": p["rid"], "result": {"outcome": {"outcome": "cancelled"}}})
        self._send({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": self.info["acp_session"]}})
        self._event("note", "ход прерван", who=who)

    def _start_failed(self, e):
        """Запуск не удался: ошибка в ленту, сессия приостановлена (её можно продолжить)."""
        self._event("error", str(e))
        self.stop(suspend=True)

    def stop(self, suspend=False):
        """Остановить процесс. suspend — сессию можно продолжить (выход из AI Limits); иначе — закрыта."""
        with self.lock:
            proc, self.proc = self.proc, None
            self.turn, self.pending, self.queue, self.asks = None, None, [], []
            self.rejects, self.nudged = [], False  # отказы и «подтолкнули» прежнего хода не переходят в следующий
        if proc and proc.poll() is None:
            try:
                proc.stdin.close()
                proc.wait(3)
            except Exception:
                pass
            if proc.poll() is None:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                               creationflags=S.NO_WINDOW)
        for slot in list(self.waiting.values()):
            slot.setdefault("error", {"message": "сессия остановлена"})
            slot["done"].set()
        self.waiting.clear()
        self._release()
        self.info.update(pid=None, ended=time.strftime("%Y-%m-%d %H:%M:%S"))
        self._set_state("suspended" if suspend else "closed")

    def _release(self):
        """Процесс остановлен: файл входа agy — удалить, в session.json — время конца."""
        S.close_session(self.info)

    def rename(self, title):
        """Название сессии от владельца (окно сессий): заголовки agy его больше не меняют."""
        title = " ".join((title or "").split())[:80]
        if not title:
            raise S.SessionError("пустое название")
        with self.lock:
            self.info.update(title=title, title_set=True)
        self._save()
        self._changed()

    def resume(self, who):
        """Снова запустить приостановленную или закрытую сессию (session/load — агент помнит разговор)."""
        if self.proc and self.proc.poll() is None and self.state not in ("suspended", "closed"):
            raise S.SessionError("сессия уже работает")
        self.start(resume=True)
        self._event("note", "сессия возобновлена", who=who)

    def move(self, who, acc, model=None, effort=None):
        """Перенести сессию на другой аккаунт того же агента, сохранив разговор (владелец 01.12.2026): процесс
        останавливается, сессия получает вход нового аккаунта и продолжается (agy — session/load, Codex —
        thread/resume, Claude Code — --resume; разговор у всех трёх хранится в папке сессии). acc — аккаунт из
        mcp_server._accounts(). Не запустилась под новым — прежний аккаунт возвращается."""
        kind = {"acp": "google"}.get(self.info.get("kind") or "acp", self.info.get("kind"))
        if acc.get("kind") != kind:
            raise S.SessionError("перенести можно только на аккаунт того же агента")
        if (acc.get("key") or acc["email"]).lower() == account_key(self.info):
            raise S.SessionError("сессия уже на этом аккаунте")
        if self.state in ("starting", "working", "permission"):
            raise S.SessionError("агент сейчас работает — дождитесь конца хода или прервите его (cancel_turn)")
        fields = ("email", "name", "key", "profile")
        with self.lock:
            old = {k: self.info.get(k) for k in fields}
            old_spec = dict(self.spec)
        was_open = self.state != "closed"
        if self.proc and self.proc.poll() is None:
            self.stop(suspend=True)
        else:
            self._release()

        def apply(src, spec):
            with self.lock:
                for k in fields:
                    if src.get(k) is not None or k in self.info:
                        self.info[k] = src.get(k)
                if self.info.get("kind") in (None, "acp"):
                    self.info.pop("key", None)  # у agy ключ — сам email
                self.spec.clear()
                self.spec.update(spec)
        spec = dict(old_spec)
        if model:
            spec["model"] = model
            spec.pop("effort", None)
        if effort:
            spec["effort"] = effort
        apply({"email": acc["email"], "name": acc["name"], "key": acc.get("key"), "profile": acc.get("profile")}, spec)
        try:
            # у нового аккаунта может не быть модели или уровня сессии: сказать заранее, со списком
            try:
                self._check_model(self.spec.get("model"), self.spec.get("effort"))
            except S.SessionError:
                if model or effort:
                    raise
                self.spec.pop("effort", None)
                self._check_model(self.spec.get("model"), None)
            self._save()
            self.start(resume=True)
        except Exception as e:
            apply(old, old_spec)
            self._save()
            if was_open:
                try:
                    self.start(resume=True)
                except Exception:
                    pass
            raise S.SessionError(f"не перенеслась на {acc['name']}: {e}") from None
        self._event("note", f"сессия перенесена на аккаунт {acc['name']} (был {old['name']})", who=who)
        self._save()
        return self.snapshot()

    def close(self, who):
        self._link_stop(who, force=True)
        self._seal()
        self._event("note", "сессия закрыта", who=who)
        self.stop()

    def wait(self, timeout):
        """Ждать конца хода, запроса разрешения или ошибки; вернуть снимок."""
        end = time.time() + max(0, timeout or 0)
        with self.changed:
            while self.state in ("starting", "working") and time.time() < end:
                self.changed.wait(min(1.0, end - time.time()))
        return self.snapshot()

    def snapshot(self, events=0):
        with self.lock:
            snap = {"session": self.id, "account": self.info["name"], "title": self.info.get("title") or "",
                    "owner": self.info.get("owner"), "state": self.state, "number": self.hub.number(self),
                    "started": self.info.get("started"), "cwd": self.spec.get("cwd"),
                    "skills": self.spec.get("skills"), "mcp": self.spec.get("mcp"), "allow": self.spec.get("allow"),
                    "last_response": self.last_response, "queued": len(self.queue), "agent": "agy"}
            cfg = self.config()
            if cfg:
                mode = self.spec.get("mode") or cfg.get("mode") or "default"
                if self.MODE_TEXT.get(mode):
                    cfg["mode_means"] = self.MODE_TEXT[mode]
                snap["config"] = cfg
            rules = self._rules_text()
            if rules:
                snap["rules"] = rules if len(rules) <= RULES_SHOWN else rules[:RULES_SHOWN] + "…"
            if self.pending:
                snap["pending_permission"] = {"title": self.pending["title"], "kind": self.pending["tool"].get("kind")}
                if self.asks:  # агент спросил о нескольких сразу — следующие придут после решения этого
                    snap["pending_permission"]["more"] = len(self.asks)
            if self.stop_reason and self.state == "idle":
                snap["stop_reason"] = self.stop_reason
            if events:
                snap["events"] = [{k: e[k] for k in ("t", "kind", "text", "who", "decision", "reason", "status", "exit",
                                                     "output", "output_file", "args") if k in e}
                                  for e in self.events[-events:]]
                snap["events_file"] = self._path("events.jsonl")
        links = getattr(self.hub, "links", None)
        link = links.info(self.id) if links is not None else None
        if link:
            snap["link"] = link
        wt = self.info.get("worktree")
        if wt:  # рабочая папка — git worktree (agent_worktree); состояние — в get_session / close_session
            snap["worktree"] = {"path": wt.get("path"), "branch": wt.get("branch"), "base": wt.get("base")}
        return snap


def remove_dir(path, tries=30, delay=1.0):
    """Удалить папку; занята (WinError 32: git Codex ещё держит файл) — повторять в фоне, пока не отпустит."""
    try:
        S.safe_rmtree(path)
        return True
    except OSError:
        pass

    def retry():
        for _ in range(tries):
            time.sleep(delay)
            try:
                if os.path.lexists(path):
                    S.safe_rmtree(path)
                return
            except OSError:
                continue
    threading.Thread(target=retry, name="remove-dir", daemon=True).start()
    return False


def account_key(info):
    """Ключ аккаунта сессии: email Google-аккаунта (agy), «codex:<email>» (Codex) или «claude:<email>» (Claude Code) —
    почта у них может совпадать."""
    return (info.get("key") or info["email"]).lower()


class Hub:
    """Все сессии окна. listeners — функции окна (вызываются из потоков; окно само переносит в свой цикл)."""

    def __init__(self):
        self.sessions, self.listeners, self.lock = {}, [], threading.RLock()
        self.loaded, self.purged = False, 0.0
        self.links = L.Links(self)  # связки сессий — цепочка без оркестратора (agent_links)

    def _notify(self, sess):
        for f in list(self.listeners):
            try:
                f(sess.id)
            except Exception:
                pass

    def load(self):
        """Сессии прошлых запусков окна (вид acp) — в список как приостановленные или закрытые."""
        with self.lock:
            if self.loaded:
                return
            self.loaded = True
            S.sweep()  # сессии закрытого окна: файлы входа — удалить
            self.purge()
            for info in S.all_sessions():
                if info.get("kind") in ("acp", "codex", "claude") and info["id"] not in self.sessions:
                    info.pop("live", None)
                    if info["kind"] == "codex":
                        import codex_sessions as C
                        self.sessions[info["id"]] = C.CodexSession(self, info)
                    elif info["kind"] == "claude":
                        import claude_sessions as CL
                        self.sessions[info["id"]] = CL.ClaudeSession(self, info)
                    else:
                        self.sessions[info["id"]] = AcpSession(self, info)

    def purge(self, days=KEEP_CLOSED_DAYS):
        """Удалить закрытые сессии, закрытые больше days дней назад (и сессии консольной версии — run / start), и
        папки опроса моделей, брошенные упавшим окном. Возвращает число удалённых."""
        self.purged = time.time()
        limit, removed = dt.datetime.now() - dt.timedelta(days=days), 0
        for info in S.all_sessions():
            closed = info.get("state") == "closed" if info.get("kind") in ("acp", "codex", "claude") \
                else bool(info.get("ended"))
            try:
                old = dt.datetime.strptime(info.get("ended") or "", "%Y-%m-%d %H:%M:%S") < limit
            except ValueError:
                old = False
            if not (closed and old) or info.get("live"):
                continue
            with self.lock:
                sess = self.sessions.get(info["id"])
                if sess is not None and sess.state != "closed":
                    continue
                self.sessions.pop(info["id"], None)
            try:
                S.safe_rmtree(S.session_dir(info["id"]))
                removed += 1
            except OSError:
                pass
        for d in os.listdir(S.DATA) if os.path.isdir(S.DATA) else []:
            if d.startswith("probe-"):
                try:
                    if time.time() - os.path.getmtime(os.path.join(S.DATA, d)) > 3600:
                        S.safe_rmtree(os.path.join(S.DATA, d))
                except OSError:
                    pass
        return removed

    def delete(self, sid, who="владелец"):
        """Закрыть (если открыта) и удалить сессию вместе с лентой и папкой — продолжить её будет нельзя."""
        sess = self.get(sid)
        if sess.state != "closed":
            sess.close(who)
        sess.deleted = True
        with self.lock:
            self.sessions.pop(sid, None)
        remove_dir(S.session_dir(sid))
        self._notify(sess)

    @staticmethod
    def _new_info(info, owner, title):
        """Общее для новых сессий: кто запустил, название; режим не задан ни оркестратором, ни профилем — «Авто»
        (`S.DEFAULT_MODE`, владелец 02.12.2026)."""
        info.update(owner=owner, title=title or "", title_set=bool(title))
        if not (info.get("spec") or {}).get("mode"):
            info["spec"]["mode"] = S.DEFAULT_MODE

    def start(self, args, owner=None, title=None):
        """Новая сессия: args — как у agent_sessions (account, skills, mcp, …, cwd)."""
        info, home, _ = S.open_session(args, "acp")
        self._new_info(info, owner, title)
        sess = AcpSession(self, info, home)
        with self.lock:
            self.sessions[sess.id] = sess
        sess.start()
        return sess

    def start_codex(self, acc, args, owner=None, title=None):
        """Новая сессия Codex под аккаунтом ChatGPT (codex_sessions.accounts())."""
        import codex_sessions as C
        info, home = C.open_session(acc, args)
        self._new_info(info, owner, title)
        sess = C.CodexSession(self, info, home)
        with self.lock:
            self.sessions[sess.id] = sess
        sess.start()
        return sess

    def start_claude(self, acc, args, owner=None, title=None):
        """Новая сессия Claude Code под аккаунтом Claude (claude_sessions.accounts())."""
        import claude_sessions as CL
        info, home = CL.open_session(acc, args)
        self._new_info(info, owner, title)
        sess = CL.ClaudeSession(self, info, home)
        with self.lock:
            self.sessions[sess.id] = sess
        sess.start()
        return sess

    def get(self, sid):
        self.load()
        with self.lock:
            sess = self.sessions.get(sid)
        if not sess:
            raise S.SessionError(f"сессии {sid} нет")
        return sess

    def all(self, include_closed=True):
        self.load()
        if time.time() - self.purged > PURGE_EVERY:
            self.purge()
        with self.lock:
            ss = list(self.sessions.values())
        ss.sort(key=lambda s: s.info.get("started") or "")
        return [s for s in ss if include_closed or s.state != "closed"]

    def number(self, sess):
        """Номер сессии у её аккаунта среди незакрытых (1, 2, 3 — значки на плитке); закрытая — 0."""
        if sess.state == "closed":
            return 0
        same = self.by_account(account_key(sess.info))
        return same.index(sess) + 1 if sess in same else 0

    def by_account(self, key):
        """Открытые сессии аккаунта: key — email Google-аккаунта или ключ ChatGPT «codex:<email>»."""
        return [s for s in self.all(False) if account_key(s.info) == key.lower()]

    def shutdown(self):
        """Выход из AI Limits: процессы остановить, сессии остаются приостановленными — их можно продолжить."""
        for s in self.all(False):
            if s.state in OPEN:
                s.stop(suspend=True)


HUB = Hub()
