"""Подключение MCP-сервера AI Limits (`AI Limits.exe --mcp`, имя «ai-limits») к программам — 1.6.3.

  Claude Code  — его командой: claude mcp add --scope user ai-limits -- <exe> --mcp (удаление: claude mcp remove);
  Codex        — раздел [mcp_servers.ai-limits] в %CODEX_HOME%\\config.toml (или ~\\.codex\\config.toml);
  Antigravity  — запись "ai-limits" в ~\\.gemini\\config\\mcp_config.json (её читают и приложение, и agy).

Меняется только запись «ai-limits»; остальное содержимое файлов не трогается. Включает и выключает — галочка
«MCP-сервер» в меню ⚙ (ui_popups); при запуске окна с включённой галочкой путь к exe обновляется (exe перенесли).
"""
import json
import os
import re
import sys

import accounts
import storage
import winapi

NAME = "ai-limits"
TARGETS = ("claude", "codex", "antigravity")
LABELS = {"claude": "Claude Code", "codex": "Codex", "antigravity": "Antigravity"}
GUI_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")


def server_command():
    """(команда, аргументы) запуска сервера: собранный exe с --mcp или Python с mcp_server.py."""
    if getattr(sys, "frozen", False):
        return sys.executable, ["--mcp"]
    return sys.executable, [GUI_SCRIPT]


def _home():
    return os.path.expanduser("~")


def codex_config():
    return os.path.join(os.environ.get("CODEX_HOME") or os.path.join(_home(), ".codex"), "config.toml")


def gemini_config():
    return os.path.join(_home(), ".gemini", "config", "mcp_config.json")


def claude_config():
    return os.path.join(_home(), ".claude.json")


def installed(target):
    if target == "claude":
        return bool(accounts.find_cli("claude"))
    if target == "codex":
        return os.path.isdir(os.path.dirname(codex_config())) or bool(accounts.find_cli("codex"))
    return os.path.isdir(os.path.dirname(gemini_config()))


def _entry(target):
    """Нынешняя запись «ai-limits» программы: {"command", "args"} или None."""
    try:
        if target == "claude":
            with open(claude_config(), encoding="utf-8") as f:
                e = (json.load(f).get("mcpServers") or {}).get(NAME)
        elif target == "codex":
            import tomllib
            with open(codex_config(), "rb") as f:
                e = (tomllib.load(f).get("mcp_servers") or {}).get(NAME)
        else:
            with open(gemini_config(), encoding="utf-8") as f:
                e = (json.load(f).get("mcpServers") or {}).get(NAME)
    except (OSError, ValueError):
        return None
    return e if isinstance(e, dict) else None


def status():
    """{программа: {"installed", "registered", "current"}}; current — запись ведёт на нынешний exe."""
    cmd, args = server_command()
    out = {}
    for t in TARGETS:
        e = _entry(t)
        out[t] = {"installed": installed(t), "registered": e is not None,
                  "current": bool(e) and os.path.normcase(str(e.get("command", ""))) == os.path.normcase(cmd)
                  and list(e.get("args") or []) == args}
    return out


# ---------- Codex: правка раздела в config.toml без сторонних пакетов ----------

_HEADER = re.compile(r"^\s*\[\s*([^\]]+?)\s*\]\s*(#.*)?$")


def _is_ours(table):
    key = table.replace('"', "").replace("'", "").replace(" ", "")
    return key == f"mcp_servers.{NAME}" or key.startswith(f"mcp_servers.{NAME}.")


def toml_without(text):
    """Текст config.toml без раздела [mcp_servers.ai-limits] и его подразделов."""
    out, skip = [], False
    for line in text.splitlines(keepends=True):
        m = _HEADER.match(line)
        if m and not line.lstrip().startswith("[["):
            skip = _is_ours(m.group(1))
        if not skip:
            out.append(line)
    return "".join(out)


def _toml_str(s):
    return "'" + s + "'" if "'" not in s else json.dumps(s)  # буквальная строка: обратные косые как есть


def toml_with(text, cmd, args):
    base = toml_without(text).rstrip("\r\n")
    nl = "\r\n" if "\r\n" in text else "\n"
    block = [f"[mcp_servers.{NAME}]", f"command = {_toml_str(cmd)}",
             "args = [" + ", ".join(_toml_str(a) for a in args) + "]"]
    return (base + nl + nl if base else "") + nl.join(block) + nl


def _write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".ai-limits.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def _codex(enable):
    import tomllib
    path = codex_config()
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    tomllib.loads(text)  # файл и так не читается — не трогаем
    new = toml_with(text, *server_command()) if enable else toml_without(text)
    tomllib.loads(new)  # то, что запишем, должно читаться
    if new != text:
        _write_text(path, new)


# ---------- Antigravity и Claude Code ----------

def _gemini(enable):
    path = gemini_config()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    servers = data.setdefault("mcpServers", {})
    if enable:
        cmd, args = server_command()
        servers[NAME] = {"command": cmd, "args": args}
    elif NAME in servers:
        del servers[NAME]
    else:
        return
    storage.atomic_write_json(path, data)


def _claude(enable):
    exe = accounts.find_cli("claude")
    if not exe:
        raise RuntimeError("не найден claude")
    winapi._run_hidden([exe, "mcp", "remove", "--scope", "user", NAME], timeout=60)  # прежний путь — убрать
    if enable:
        cmd, args = server_command()
        r = winapi._run_hidden([exe, "mcp", "add", "--scope", "user", NAME, "--", cmd] + args, timeout=60)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout or "").strip()[-200:] or f"код {r.returncode}")


_DO = {"claude": _claude, "codex": _codex, "antigravity": _gemini}


def apply(enable, only=None):
    """Подключить (enable=True) или отключить сервер во всех установленных программах.
    Возвращает {программа: "ok" | "нет программы" | текст ошибки}."""
    out = {}
    for t in only or TARGETS:
        if not installed(t):
            out[t] = "нет программы"
            continue
        try:
            _DO[t](enable)
            out[t] = "ok"
        except Exception as e:
            out[t] = str(e) or type(e).__name__
    return out


def refresh():
    """При запуске окна с включённой галочкой: поправить записи, которые ведут не на нынешний exe."""
    st = status()
    stale = [t for t, s in st.items() if s["installed"] and not s["current"]]
    return apply(True, stale) if stale else {}
