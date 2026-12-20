"""MCP-сервер AI Limits (1.7.0): для модели-оркестратора — сессии агентов agy под сохранёнными Google-аккаунтами AI Limits,
у каждой сессии свой набор навыков, MCP-серверов, плагинов и разрешений. Только стандартная библиотека.

Работает внутри окна AI Limits (галочка «MCP-сервер» в меню ⚙): транспорт Streamable HTTP, адрес
http://127.0.0.1:<порт>/mcp?key=<ключ> — только с этого ПК; без верного ключа и с чужим Origin (страница в
браузере) — отказ. В настройки программ AI Limits ничего не пишет: подключает сама модель по промту (кнопка
«Скопировать промт» в строке «MCP-сервер»). Сессии — долгоживущие процессы `agy acp` окна AI Limits (agent_hub.py):
их видно и можно вести в окне «Сессии агентов»; перезапуск программы-оркестратора их не прерывает. Инструменты:
catalog, list_accounts, list_profiles, save_profile, start_session, send_message, get_session, answer_permission,
cancel_turn, close_session, list_sessions, run_task, wait_sessions, orchestration_guide (и промт orchestrate —
навык оркестратора, orchestration.py). Токены, ключи и адреса MCP-серверов не выдаются.
"""
import hmac
import http.server
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import types
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent_hub as H  # noqa: E402
import agent_sessions as S  # noqa: E402
import agent_worktree as W  # noqa: E402
import cloud  # noqa: E402
import claude_sessions as CL  # noqa: E402
import codex_sessions as C  # noqa: E402
import orchestration  # noqa: E402
import version  # noqa: E402
from i18n import T  # noqa: E402

DEFAULT_PORT = 47811  # постоянный: ссылка в программах не меняется
WAIT_S = 120          # сколько ждать ответа агента по умолчанию (дальше — get_session)

SERVER = {"name": "ai-limits", "version": version.__version__}
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
# Новый протокол MCP (без initialize, всё — в _meta запроса) с расширением фоновых задач (SEP-2663): только для
# Claude Code (владелец 02.12.2026, опыт того же дня: Claude Code и приложение Claude заканчивают ход и сами будят
# модель, когда задача готова). Codex и agy новый протокол знают, но фоновые задачи у них не проверены — им
# server/discover отвечает «нет такого метода», и они работают по-старому (initialize).
MODERN = "2026-07-28"
TASKS_EXT = "io.modelcontextprotocol/tasks"
META_CLIENT = "io.modelcontextprotocol/clientInfo"
META_CAPS = "io.modelcontextprotocol/clientCapabilities"
AGENT_TASK = "com.anthropic/agent-task"  # _meta задачи у Claude Code: что модель видит сразу
TASK_WAIT_S = 6 * 3600   # сколько фоновое wait_sessions ждёт, если timeout_s не задан
TASK_TTL_S = 24 * 3600   # сколько помнить задачу после создания
TASK_POLL_MS = 2000
INSTRUCTIONS = (
    "Runs sub-agents under the owner's saved accounts, several at once: Gemini and other models through the "
    "Antigravity CLI (agy) on Google accounts, Codex on ChatGPT accounts and Claude Code on Claude accounts — "
    "`list_accounts` shows each account's `agent` (agy / codex / claude). "
    "When a task splits into independent pieces that can run in parallel, or is large (many steps or files), offer "
    "the owner to run it through AI Limits sessions on their other accounts. Ask with ready answers (buttons if your "
    "app supports them, otherwise as text), each with a short description of what it means: \"Yes, this task\" — "
    "this task goes to sessions; \"Yes, in this chat\" — until the end of this chat, suitable tasks go to sessions "
    "without asking; \"Orchestrator mode\" — read `orchestration_guide` and until the end of this chat hand all the "
    "work to sessions, only coordinating, checking the results and reporting; \"No\" — you do it yourself. Do not "
    "start sessions until the owner agrees. "
    "Sessions live in the AI Limits window: the owner sees each one live in 'Agent sessions', can type into it "
    "and approve tool permissions; a session survives a restart of your app. Each session gets only what you pass: "
    "skills, MCP servers, plugins, permission rules (allow), model, effort, mode, working folder and instructions. "
    "Call `catalog` first, `list_accounts` for account names; choose an account with limits left — `get_limits` "
    "(unless the owner named one); model sets differ between accounts even on the same plan — when you need a "
    "particular model, pass it to get_limits. `start_session` (optionally with a first prompt) → "
    "`send_message` → `close_session` when done; `run_task` does one prompt and closes. Calls wait up to timeout_s; "
    "if the state is still 'working', call `get_session` with wait_s. State 'permission' means the agent waits for an "
    "approval: decide with `answer_permission` or let the owner decide in the window (whoever answers first). After "
    "your app restarts, `list_sessions` shows your open sessions. Never ask a sub-agent to run /logout. "
    "The sub-agents' 'agents' are agy models: `list_models` gives an account's models and their thinking levels "
    "(agy --agent profiles are not used in sessions) — do not ask a sub-agent to run agy commands for that; "
    "start_session and get_session show the model, level and mode the session really has (`config`, with "
    "`mode_means` — what the mode allows) and its standing instructions (`rules`); `configure_session` changes them "
    "(and allow rules). Before sending a session a task that changes files, check its mode and rules: a session in "
    "plan mode or told not to change anything cannot do it — change them first or start another session. Report a "
    "session's work to the owner only after its answer has come. Before splitting work across several "
    "sessions read `orchestration_guide` (the same text is the MCP prompt `orchestrate`); wait for sessions with "
    "`wait_sessions`, not with sleep, background shell commands, timers or repeated get_session. Only in Claude Code "
    "(interactive terminal and the Claude app) it runs in the background: start the sessions with wait=false, call "
    "wait_sessions, end your turn, and the result arrives as a new message. In Codex, Antigravity and other clients "
    "it waits up to timeout_s — call it again while sessions are still working. Do not "
    "relay answers between sessions yourself: chain them with `link_sessions` (author → reviewer and back until "
    "[approved]) or pass them with send_message include_answers. An account marked `you_run_on_it` is most likely your own: its limits are shared "
    "with you — use it for sessions only with the owner's agreement. `move_session` moves a session to another account "
    "of the same agent and keeps its conversation.")

_SET = {  # общая схема набора сессии
    "profile": {"type": "string", "description": "Saved profile (see list_profiles); the fields below add to it."},
    "skills": {"type": "array", "items": {"type": "string"}, "description": "Skill names from catalog; [\"*\"] = all."},
    "mcp": {"type": "array", "items": {"type": "string"}, "description": "MCP server names from catalog; [\"*\"] = all."},
    "plugins": {"type": "array", "items": {"type": "string"}, "description": "Plugin names from catalog."},
    "allow": {"type": "array", "items": {"type": "string"},
              "description": "Approved without asking in this session: command(git), command(dotnet *), "
                             "mcp(siemens-toolkit/*) (mcp(siemens-toolkit) — the same: all its tools), "
                             "read_file(D:\\\\Work), write_file(D:\\\\Work). deny(<rule>) rejects matching calls "
                             "without asking, deny(*) rejects everything the allow rules and the mode do not approve "
                             "(e.g. test runs without a terminal: allow mcp(x/*), deny(*)); deny wins over allow. "
                             "Anything else waits for answer_permission or the owner. unsandboxed(...) is refused. Codex: a command is "
                             "matched without its PowerShell wrapper (Write-Output x, not pwsh -Command ...). A "
                             "compound command (; | && ||) is approved only when every part matches a rule; commands "
                             "with $( ), ( ), { }, & or a redirect to a file never match; dangerous ones always ask."},
    "model": {"type": "string", "description": "Model id from list_models: agy, e.g. gemini-4-neon; Codex, e.g. "
              "gpt-6.1-terra; Claude Code, e.g. opus or sonnet (default — list_accounts)."},
    "effort": {"type": "string", "enum": list(S.EFFORTS) + list(C.OWN_EFFORTS),
               "description": "Thinking level; the levels of each model — list_models (agy: max is the same as "
                              "xhigh; ultra and persistent — Codex only; persistent = keeps working on a long "
                              "task, only some models)."},
    "mode": {"type": "string", "enum": list(S.MODES),
             "description": "Default auto. auto = edits and safe commands without asking (agy and Claude Code decide "
                            "themselves; Codex: AI Limits approves edits inside the working folder and read-only "
                            "commands, builds and tests from a list — the rest asks); default = ask per permissions; "
                            "accept-edits = edits without asking; plan = read-only, no changes. Dangerous commands "
                            "(recursive or outside-folder delete, git push/reset --hard, registry, services, …) always "
                            "ask when the request reaches AI Limits, even with allow rules. Give authors auto, "
                            "reviewers plan."},
    "rules": {"type": "string", "description": "Instructions for the session (agy — GEMINI.md, Codex — developer "
                                             "instructions, Claude Code — appended system prompt): text or a file "
                                             "path."},
}
_CWD = {"cwd": {"type": "string", "description": "Absolute working folder; it is trusted automatically."}}
_WT = {"workspace": {"type": "string", "enum": ["folder", "worktree"], "default": "folder",
                     "description": "worktree = AI Limits creates a git worktree of the repository that holds cwd, on "
                                    "its own branch ai/<title>, next to the repository (<repo>.worktrees\\<title>), "
                                    "and the session works there — give it to authors who edit or build at the same "
                                    "time as others. The session shows `worktree` (path, branch, commits, uncommitted "
                                    "changes); merge the branch when the work is accepted."},
       "base": {"type": "string", "description": "workspace worktree: branch or commit to start from (default HEAD)."}}
_WAIT = {"wait": {"type": "boolean", "default": True, "description": "Wait for the agent's answer."},
         "timeout_s": {"type": "integer", "default": WAIT_S, "description": "How long to wait, seconds."}}
_SID = {"session": {"type": "string", "description": "Session id."}}


def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


TOOLS = [
    {"name": "catalog", "description": "What the owner has: skills with descriptions, MCP server names, plugins, the "
     "owner's own permission rules and settings (for reference only; sessions do not inherit them), efforts, modes.",
     "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "list_accounts", "description": "Saved accounts by name: `agent` agy (Google accounts), codex "
     "(ChatGPT accounts) or claude (Claude accounts), default model and effort, limits in short, open sessions.",
     "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "get_limits", "description": "Remaining limits of the owner's accounts (Google — Gemini; ChatGPT — "
     "Codex; Claude — Claude Code) as the AI Limits window shows them: week and 5 hours (used / left %, reset time; cached_at = an earlier value; forecast = the current "
     "pace in % per hour and when the limit runs out at that pace, when there is enough history), plan, state "
     "(ok; logout = the owner must sign in again; offline; error; loading), open sessions, and `most_left` — the "
     "account with the most weekly limit left. Use it to pick the account for a task. The window refreshes the data "
     "itself (`updated`).",
     "inputSchema": _obj({"account": {"type": "string", "description": "One account (name); all if omitted."},
                          "model": {"type": "string", "description": "Only accounts that have this model count for "
                                    "most_left (has_model: true / false / null = not known yet, see list_models)."},
                          "agent": {"type": "string", "enum": ["agy", "codex", "claude"],
                                    "description": "Only accounts of this agent."}}),
     "annotations": {"readOnlyHint": True}},
    {"name": "list_models", "description": "Models (the sub-agents' 'agents') and thinking levels of an account, as "
     "agy or Codex reports them: `model` ids and `levels` for start_session effort (no levels = fixed), modes. "
     "From the account's last session; refresh=true (or no session yet) asks the agent now (~2 s, no prompt, no "
     "limits used).",
     "inputSchema": _obj({"account": {"type": "string", "description": "Account name from list_accounts."},
                          "refresh": {"type": "boolean", "default": False}}, ["account"]),
     "annotations": {"readOnlyHint": True}},
    {"name": "list_profiles", "description": "Saved session profiles (reusable sets).",
     "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "save_profile", "description": "Save or replace a named session profile.",
     "inputSchema": _obj(dict({"name": {"type": "string"}}, **{k: v for k, v in _SET.items() if k != "profile"},
                              **_CWD), ["name"])},
    {"name": "start_session", "description": "Open a sub-agent session under an account with the given set; with "
     "`prompt` also sends the first message. Returns the session id, state, `config` (model, thinking level, mode "
     "as agy set them) and the answer when it finished.",
     "inputSchema": _obj(dict({"account": {"type": "string", "description": "Account name from list_accounts."},
                               "title": {"type": "string", "description": "Short name shown to the owner."},
                               "prompt": {"type": "string", "description": "First message (optional)."}},
                              **_SET, **_CWD, **_WT, **_WAIT), ["account", "cwd"])},
    {"name": "send_message", "description": "Send a message to a session (it is resumed if it was closed). While the "
     "agent is busy the message is queued. include_answers: session ids whose last answers AI Limits appends to "
     "your text itself — pass results between sessions without retyping them.",
     "inputSchema": _obj(dict(_SID, text={"type": "string"},
                              include_answers={"type": "array", "items": {"type": "string"},
                                               "description": "Sessions whose last answer to append (in this order)."},
                              **_WAIT), ["session", "text"])},
    {"name": "link_sessions", "description": "Chain sessions so AI Limits passes answers between them itself, without "
     "you: when a session ends its turn, its answer goes to the next one in `sessions` (author → reviewer → …); with "
     "back=true the last one's answer goes back to the first (a round), until the last answers starting with `until` "
     "(default [approved]) or max_rounds run out. While the chain runs, wait_sessions treats its sessions as working; "
     "it returns when the chain is done or stopped ([blocked], error, a permission request, max rounds, your or the "
     "owner's own message to a linked session, cancel or close) — see the session's `link` (state, reason, history). "
     "The chain starts with the first session's next answer: give it its task with send_message after linking "
     "(allowed before the first forward), or pass forward_now=true to forward the answer it already has. Tell the "
     "reviewer in its brief what to check. To steer a linked session without stopping the chain, use "
     "configure_session: allow rules apply at once, new rules reach the agent with its next forwarded message.",
     "inputSchema": _obj({"sessions": {"type": "array", "items": {"type": "string"},
                                       "description": "Session ids in order, at least two: author first."},
                          "back": {"type": "boolean", "default": True,
                                   "description": "Send the last one's answer back to the first (rounds)."},
                          "until": {"type": "string", "default": "[approved]",
                                    "description": "Mark that ends the chain when the last session's answer has it."},
                          "max_rounds": {"type": "integer", "default": 3, "description": "1–10."},
                          "note": {"type": "string", "description": "Short note added to every forwarded message."},
                          "forward_now": {"type": "boolean", "default": False,
                                          "description": "Forward the first session's current answer at once."}},
                         ["sessions"])},
    {"name": "unlink_sessions", "description": "Stop a chain of sessions (link id or one of its session ids).",
     "inputSchema": _obj({"link": {"type": "string"}}, ["link"])},
    {"name": "get_session", "description": "State of a session: working / permission / idle / error / suspended / "
     "closed, the last answer, a pending permission (`more` — further requests waiting after it), `stop_reason` "
     "permission_rejected when the turn ended on a rejection without an answer, recent events. wait_s waits until "
     "the agent stops. The full log is `events_file` (events.jsonl, one JSON object per line: t, kind "
     "user/agent/thought/tool/tool_status/permission/note/error, text, who, decision, reason; tool: tool_id, "
     "tool_kind, status, args — MCP call arguments; tool_status: exit, output — start and end of a long output, "
     "output_file — the whole output).",
     "inputSchema": _obj(dict(_SID, wait_s={"type": "integer", "default": 0},
                              events={"type": "integer", "default": 20, "description": "How many recent events."}),
                         ["session"]), "annotations": {"readOnlyHint": True}},
    {"name": "configure_session", "description": "Change a session's model, thinking level, permission mode, allow "
     "rules or standing instructions (`rules`; \"\" withdraws them) — only the fields you pass. Checked like "
     "start_session; allow rules apply at once, the rest from the next message — a running turn is not interrupted "
     "(new instructions restart Codex and Claude Code with the conversation kept). The agent is told about a new mode "
     "or new instructions at the start of its next message. A new model without effort keeps the level if the model "
     "has it. Returns the session with its `config` and `rules`. Before giving a session work of another kind (for "
     "example fixes after a review), check that its mode and rules allow it.",
     "inputSchema": _obj(dict(_SID, **{k: _SET[k] for k in ("model", "effort", "mode", "allow", "rules")}),
                         ["session"])},
    {"name": "move_session", "description": "Move a session to another account of the same agent, keeping its "
     "conversation (for example when the account's limits run low): the agent is restarted under the new account and "
     "continues where it was. Not while the agent is working. If the new account lacks the session's model, pass "
     "`model` (and `effort`); a missing thinking level falls back to the default. Returns the session with its new "
     "account and `config`.",
     "inputSchema": _obj(dict(_SID, account={"type": "string", "description": "Account name from list_accounts."},
                              **{k: _SET[k] for k in ("model", "effort")}), ["session", "account"])},
    {"name": "answer_permission", "description": "Approve or reject the tool call the agent waits for. agy ends "
     "its turn right after a rejection; AI Limits then asks it once to continue without that action (with `reason`). "
     "Claude Code gets the reason with the rejection; Codex gets a plain rejection and continues by itself.",
     "inputSchema": _obj(dict(_SID, allow={"type": "boolean"},
                              reason={"type": "string", "description": "Why it is rejected (optional)."}, **_WAIT),
                         ["session", "allow"])},
    {"name": "cancel_turn", "description": "Stop the agent's current turn (queued messages are dropped).",
     "inputSchema": _obj(_SID, ["session"])},
    {"name": "close_session", "description": "Close a session: stops the agent; it can still be continued later "
     "with send_message. A session in a worktree: the answer shows its commits and uncommitted changes and what to "
     "do with the branch; remove_worktree=true deletes the worktree folder (refused while it has uncommitted "
     "changes; the branch stays).",
     "inputSchema": _obj(dict(_SID, remove_worktree={"type": "boolean", "default": False}), ["session"])},
    {"name": "list_sessions", "description": "Sessions in AI Limits with their state and who started them; "
     "`mine` marks yours; owner \"owner\" — opened by the owner in the AI Limits window, you may work with it "
     "too. Closed ones only with all=true.",
     "inputSchema": _obj({"all": {"type": "boolean", "default": False}}), "annotations": {"readOnlyHint": True}},
    {"name": "wait_sessions", "description": "Wait until any of the listed sessions stops working (answered, waits "
     "for a permission, error or closed) and return those sessions with their answers; the others are listed as "
     "still working. Use it after starting several sessions with wait=false instead of polling each one or setting "
     "timers (a background sleep in a shell is a timer too). Only in Claude Code (interactive terminal and the Claude "
     "app) it runs as a background task: call it, end your turn, and the result comes to you as a new message when "
     "a session stops (default wait up to 6 hours). In Codex, Antigravity and other clients it waits up to "
     "timeout_s (keep it below your client's tool-call time limit) — call it again while sessions are still "
     "working.",
     "execution": {"taskSupport": "optional"},
     "inputSchema": _obj({"sessions": {"type": "array", "items": {"type": "string"},
                                       "description": "Session ids to wait for (default: your open sessions)."},
                          "timeout_s": {"type": "integer", "default": WAIT_S, "description": "How long to wait, seconds."}}),
     "annotations": {"readOnlyHint": True}},
    {"name": "orchestration_guide", "description": "How to coordinate several sub-agent sessions on one task: split "
     "it, choose accounts by limits, brief each session, run them in parallel, review and report. Read it before "
     "starting more than one session.", "inputSchema": _obj({}), "annotations": {"readOnlyHint": True}},
    {"name": "run_task", "description": "One prompt in a new session, then the session is closed. If the agent "
     "waits for a permission or the time runs out, the session stays open — continue with get_session.",
     "inputSchema": _obj(dict({"account": {"type": "string"}, "prompt": {"type": "string"},
                               "title": {"type": "string"}},
                              **_SET, **_CWD, **_WT, timeout_s=_WAIT["timeout_s"]), ["account", "prompt", "cwd"])},
]
PROGRAMS = {"google": "Antigravity", "chatgpt": "Codex", "claude": "Claude Code"}  # вид плитки → программа
OWN_NOTE = ("This is most likely the account you yourself run on: its five-hour and weekly limits are shared with "
            "you. Start sessions on it only with the owner's agreement.")
LIMITS = None  # функция окна AI Limits: {"updated", "accounts": {email: limits_entry(...)}} (App.mcp_limits)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
WINDOWS = {"Неделя": "week", "5 часов": "five_hours"}
_CTX = threading.local()  # кто вызывает: имя клиента MCP (по Mcp-Session-Id)
CLIENTS = {}              # Mcp-Session-Id → имя клиента из initialize


def _client():
    return getattr(_CTX, "client", None) or "MCP"


WAIT_BG = ("Now call wait_sessions for these sessions and end your turn: in your client it runs as a background task "
           "and the result arrives as a new message when a session stops. Do not wait with sleep, background shell "
           "commands, scheduled wake-ups, timers or repeated get_session — a background sleep is a timer too. Notes "
           "of yours saying that wait_sessions times out are outdated.")
WAIT_FG = ("Wait with wait_sessions: in your client it waits up to timeout_s (keep it below your client's time limit "
           "for a tool call) and returns 'none finished yet' if no session stopped — then call it again. Background "
           "waiting that wakes you by itself works only in Claude Code (interactive terminal and the Claude app), not "
           "in your client. Do not use sleep or timers instead of wait_sessions.")


def _wait_hint():
    """Что делать дальше, пока сессии работают (владелец 02.12.2026: оркестратор ставил фоновый sleep вместо
    wait_sessions). Фон — только у клиента, объявившего в этом вызове расширение задач (Claude Code)."""
    return WAIT_BG if getattr(_CTX, "bg", False) else WAIT_FG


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


def _accounts():
    """Все аккаунты для MCP: Google (сессии agy, ключ — email) и ChatGPT (сессии Codex, ключ «codex:<email>»)."""
    out = [dict(a, kind="google", key=a["email"].lower()) for a in S.load_accounts()]
    try:
        out += C.accounts()
    except Exception:
        pass
    try:
        out += CL.accounts()
    except Exception:
        pass
    return out


def _agent(acc):
    return {C.KIND: "codex", CL.KIND: "claude"}.get(acc["kind"], "agy")


def _mcp_account(query, mcp_only=True):
    """Аккаунт для оркестратора по имени (или email); исключённый владельцем («mcp» выключена) — отказ (кроме
    сессий, которые открывает сам владелец в окне: mcp_only=False)."""
    accs, q = _accounts(), (query or "").strip().lower()
    for match in (lambda a: a["name"].lower() == q, lambda a: a["email"].lower() == q, lambda a: a["key"] == q,
                  lambda a: a["email"].lower().split("@")[0] == q):
        hit = [a for a in accs if match(a)]
        if len(hit) > 1:
            raise S.SessionError(f"«{query}» — несколько аккаунтов: {', '.join(a['name'] for a in hit)} — укажите имя")
        if hit:
            if mcp_only and not hit[0]["mcp"]:
                raise S.SessionError(f"аккаунт {hit[0]['name']} владелец исключил из MCP — выберите другой "
                                     "(list_accounts)")
            return hit[0]
    known = ", ".join(a["name"] for a in accs if a["mcp"]) or "нет"
    raise S.SessionError(f"аккаунт «{query}» не найден; есть: {known} (list_accounts)")


def _client_program():
    """Программа-оркестратор по имени клиента MCP из initialize: agy — antigravity-client, Codex — codex-mcp-client,
    Claude Code — claude-code. Не узнали — None."""
    name = (_client() or "").lower()
    for word, prog in (("codex", "Codex"), ("claude", "Claude Code"), ("antigravity", "Antigravity"),
                       ("agy", "Antigravity"), ("gemini", "Antigravity")):
        if word in name:
            return prog
    return None


def _programs(data=None):
    """{ключ аккаунта: программа} — аккаунты, которые сейчас в Claude Code, Codex, Antigravity (метки окна)."""
    data = data if data is not None else (_limits() or {})
    return data.get("in_program") or {}


def _own_key(data=None):
    """Ключ аккаунта, под которым, скорее всего, работает сам оркестратор: аккаунт в его программе."""
    prog = _client_program()
    return next((k for k, p in _programs(data).items() if p == prog), None) if prog else None


def _mcp_keys():
    """Ключи аккаунтов, открытых для MCP (владелец не исключил)."""
    return {a["key"] for a in _accounts() if a["mcp"]}


def _mcp_session(sid, keys=None):
    """Сессия для оркестратора; на аккаунте, исключённом из MCP, — отказ. Так — во всех инструментах с номером
    сессии (ревью 13.12.2026: get_session, cancel_turn, close_session, include_answers, unlink_sessions шли мимо, и
    оркестратор читал, прерывал и закрывал сессии, которые владелец открыл в окне на исключённом аккаунте)."""
    sess = H.HUB.get(sid)
    if H.account_key(sess.info) not in (keys if keys is not None else _mcp_keys()):
        raise S.SessionError(f"аккаунт {sess.info['name']} владелец исключил из MCP — эта сессия оркестратору недоступна")
    return sess


def _timeout(args, default):
    """timeout_s оркестратора; 0 — не ждать (до 13.12.2026 «or» превращал 0 в ожидание по умолчанию — ревью)."""
    v = args.get("timeout_s")
    return default if v is None else v


def _snap(sess, wait, timeout, events=0):
    snap = sess.wait(timeout if wait else 0)
    if events:
        snap = sess.snapshot(events)
    snap["mine"] = sess.info.get("owner") == _client()
    if snap["state"] == "working":
        snap["note"] = "still working — wait for it with wait_sessions (not sleep, timers or repeated get_session)"
    return snap


def tool_catalog(args):
    return dict(S.catalog(), codex=C.catalog(), claude=CL.catalog())


def _defaults(email, cfg=None):
    cfg = cfg or S.load_config()
    return dict(S.DEFAULTS, **cfg.get("default", {}), **cfg.get("accounts", {}).get(email.lower(), {}))


def forecast_entry(fc):
    """Прогноз окна AI Limits (history.forecast) → для оркестратора: темп и когда кончится при нём."""
    if not fc:
        return None
    eta = fc.get("eta")
    return {"rate_percent_per_hour": round(fc.get("rate") or 0, 2),
            "runs_out_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(eta)) if eta else None,
            "before_reset": bool(fc.get("before_reset"))}


def limits_entry(res, fc=None):
    """Данные плитки аккаунта окна → лимиты для оркестратора (без email). fc — прогнозы окна по названию окна
    лимита («Неделя», «5 часов»): темп и время исчерпания (владелец 01.12.2026 — для расчёта нагрузки)."""
    if res is None:
        return {"state": "loading"}
    if isinstance(res, Exception):
        return {"state": "offline" if cloud.is_offline(res) else "error", "error": _EMAIL.sub("…", str(res))[:200]}
    if not isinstance(res, dict):
        return {"state": "no data"}
    out = {"state": "logout" if res.get("verify") else "offline" if res.get("offline") else "ok",
           "plan": res.get("plan")}
    for m in res.get("models") or res.get("limits") or []:  # Gemini — models, Codex — limits
        key = WINDOWS.get(m.get("name"))
        if key and m.get("used") is not None:
            w = {"used_percent": round(m["used"], 1), "left_percent": round(100 - m["used"], 1),
                 "resets_at": m.get("resets_at")}
            if m.get("seen"):
                w["cached_at"] = m["seen"]
            f = forecast_entry((fc or {}).get(m.get("name")))
            if f:
                w["forecast"] = f
            out[key] = w
    return out


def _limits():
    """Лимиты из окна; сервер без окна (проверки) или ошибка — None."""
    try:
        return LIMITS() if LIMITS else None
    except Exception:
        return None


def tool_get_limits(args):
    data = _limits()
    if data is None:
        raise S.SessionError("лимиты знает только окно AI Limits — данных нет")
    accs = [_mcp_account(args["account"])] if args.get("account") else [a for a in _accounts() if a["mcp"]]
    if args.get("agent"):
        accs = [a for a in accs if _agent(a) == args["agent"]]
    out = [dict({"name": a["name"], "agent": _agent(a)},
                **(data.get("accounts", {}).get(a["key"]) or {"state": "no data"}),
                open_sessions=len(H.HUB.by_account(a["key"])), **_marks(a["key"], data)) for a in accs]
    ok = [x for x in out if x["state"] == "ok" and "week" in x]
    ok = [x for x in ok if not x.get("you_run_on_it")] or ok  # свой аккаунт оркестратору не предлагать
    if args.get("model"):
        for a, x in zip(accs, out):
            known = (H.load_models(a["key"]) or {}).get("models")
            want = args["model"] if a["kind"] in (C.KIND, CL.KIND) else \
                H.model_options({"model": args["model"]}, a["email"])[0]
            x["has_model"] = None if known is None else \
                want in {m["model"] for m in known} | {m.get("resolved") for m in known}
        ok = [x for x in ok if x["has_model"]] or [x for x in ok if x["has_model"] is None]
    best = max(ok, key=lambda x: (x["week"]["left_percent"], (x.get("five_hours") or {}).get("left_percent", 100)),
               default=None)
    return {"updated": data.get("updated"), "accounts": out, "most_left": best["name"] if best else None}


def _marks(key, data=None):
    """Пометки аккаунта: в какой программе он сейчас; не под ним ли работает сам оркестратор (по имени клиента)."""
    out, prog = {}, _programs(data).get(key)
    if prog:
        out["in_program"] = prog
        if key == _own_key(data):
            out["you_run_on_it"] = "likely"
    return out


def tool_list_accounts(args):
    data = _limits() or {}
    cfg, lim = S.load_config(), data.get("accounts", {})
    out = []
    for acc in [a for a in _accounts() if a["mcp"]]:  # исключённые владельцем не показываются
        m = account_default(acc, cfg)
        signed = True if acc["kind"] in (C.KIND, CL.KIND) else bool(acc["refresh_token"])
        e = {"name": acc["name"], "agent": _agent(acc), "model": m.get("model"), "effort": m.get("effort"),
             "signed_in": signed, "open_sessions": len(H.HUB.by_account(acc["key"])), **_marks(acc["key"], data)}
        li = lim.get(acc["key"])
        if li:  # коротко; подробно — get_limits
            e["limits"] = li["state"] if li["state"] != "ok" else " · ".join(
                f"{k} {li[k]['left_percent']:g}% left" for k in ("week", "five_hours") if k in li) or "ok"
        out.append(e)
    return {"accounts": out}


def tool_list_models(args):
    acc = _mcp_account(args["account"])
    mod = {C.KIND: C, CL.KIND: CL}.get(acc["kind"])
    data, source = (None, "") if args.get("refresh") else (H.load_models(acc["key"]), "last session")
    if not data:
        data = mod.probe_models(acc) if mod else H.probe_models(acc["email"])
        source = f"asked {_agent(acc)} now"
    if not data:
        raise S.SessionError("агент не прислал список моделей")
    m = mod.default_for(acc) if mod else H.default_for(acc["email"])
    return {"account": acc["name"], "agent": _agent(acc), "default": {"model": m.get("model"), "effort": m.get("effort")},
            "models": data.get("models") or [], "modes": data.get("modes") or [], "as_of": data.get("at"),
            "source": source}


def tool_list_profiles(args):
    d = S.profiles_dir()
    names = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
    return {"profiles": {n: S.load_profile(n) for n in names}}


def tool_save_profile(args):
    S.cmd_profile(_ns(args, action="save", name=args["name"]))
    return {"saved": args["name"], "profile": S.load_profile(args["name"])}


def _start(args, mcp_only=True):
    """Новая сессия; workspace worktree — сначала git worktree (agent_worktree), сессия работает в нём."""
    if (args.get("workspace") or "folder") != "worktree":
        return _start_session(args, mcp_only)
    acc = _mcp_account(args["account"], mcp_only)  # аккаунт проверить до создания worktree
    wt = W.create(args["cwd"], args.get("title") or acc["name"], args.get("base"))
    try:
        sess = _start_session(dict(args, cwd=wt["cwd"]), mcp_only)
    except Exception:
        W.discard(wt)
        raise
    sess.info["worktree"] = wt
    sess._event("note", f"рабочая папка — git worktree {wt['path']} (ветка {wt['branch']} от {wt['base']})")
    sess._save()
    return sess


def _start_session(args, mcp_only=True):
    """Новая сессия под аккаунтом: Google — agy, ChatGPT — Codex, Claude — Claude Code."""
    acc = _mcp_account(args["account"], mcp_only)
    if acc["kind"] == C.KIND:
        C.check_model(acc, args.get("model"), args.get("effort"))
        return H.HUB.start_codex(acc, _ns(dict(args, account=acc["key"])), owner=_client(), title=args.get("title"))
    if args.get("effort") in C.OWN_EFFORTS:
        raise S.SessionError(f"уровень {args['effort']} — только у Codex")
    if acc["kind"] == CL.KIND:
        CL.check_model(acc, args.get("model"), args.get("effort"))
        return H.HUB.start_claude(acc, _ns(dict(args, account=acc["key"])), owner=_client(), title=args.get("title"))
    args = dict(args, account=acc["email"])
    H.check_model(args["account"], args.get("model"), args.get("effort"))
    return H.HUB.start(_ns(args), owner=_client(), title=args.get("title"))


OWNER = "владелец"  # кто запустил сессию из окна (в окне — «Вы»; оркестратору list_sessions пишет "owner")


def owner_start(args, prompt=None):
    """Сессия, которую открыл владелец кнопкой «Новая сессия» в окне (03.12.2026): как start_session, но запустил —
    владелец, аккаунт — любой (и исключённый из MCP). Оркестраторы такой сессией могут управлять (решение владельца
    03.12.2026), если её аккаунт не исключён из MCP."""
    old = getattr(_CTX, "client", None)
    _CTX.client = OWNER
    try:
        sess = _start(args, mcp_only=False)
    finally:
        _CTX.client = old
    if prompt:
        sess.send(prompt, OWNER)
    return sess


def account_default(acc, cfg=None):
    """Модель и уровень, с которыми откроется сессия аккаунта без model/effort."""
    if acc["kind"] in (C.KIND, CL.KIND):
        return (C if acc["kind"] == C.KIND else CL).default_for(acc)
    return H.default_for(acc["email"]) if H.load_models(acc["email"]) else _defaults(acc["email"], cfg)


def _own_warning(sess, snap):
    """Сессия на аккаунте самого оркестратора — открыть, но предупредить (владелец 01.12.2026: не запрет)."""
    if H.account_key(sess.info) == (_own_key() or "").lower():
        snap["warning"] = OWN_NOTE
    return snap


def tool_start_session(args):
    sess = _start(args)
    if args.get("prompt"):
        sess.send(args["prompt"], _client())
    snap = _snap(sess, args.get("wait", True) and bool(args.get("prompt")), _timeout(args, WAIT_S))
    return _own_warning(sess, _with_worktree(sess, _working_hint(snap)))


def _working_hint(snap):
    """Сессия ещё работает — в ответ подсказку, как ждать (wait_sessions, а не таймеры)."""
    if snap.get("state") in ("starting", "working"):
        snap.pop("note", None)  # «ждать» объясняет next
        snap["next"] = _wait_hint()
    return snap


def tool_send_message(args):
    sess = _mcp_session(args["session"])
    text = args["text"]
    for sid in args.get("include_answers") or []:  # ответ другой сессии вставляет сервер (оркестратор не перепечатывает)
        other = _mcp_session(sid)
        ans = (other.last_response or "").strip() or "(no answer yet)"
        text += f"\n\n--- Answer of session «{other.info.get('title') or other.id}» ({other.id}) ---\n{ans}"
    sess.send(text, _client())
    return _working_hint(_snap(sess, args.get("wait", True), _timeout(args, WAIT_S)))


def tool_link_sessions(args):
    x = H.HUB.links.link([_mcp_session(s).id for s in args["sessions"]], args.get("back", True), args.get("until"),
                         args.get("max_rounds") or 3, args.get("note") or "", owner=_client(),
                         forward_now=bool(args.get("forward_now")))
    return H.HUB.links.info(x["sessions"][0]) | {"started": True, "next": _wait_hint()}


def tool_unlink_sessions(args):
    key = args["link"]
    x = H.HUB.links.items.get(key) if hasattr(H.HUB.links, "items") else None
    x = x or H.HUB.links.active_for(key)
    if x:  # связку из сессий исключённого аккаунта оркестратор не снимает
        keys = _mcp_keys()
        for sid in x["sessions"]:
            try:
                _mcp_session(sid, keys)
            except S.SessionError as e:
                if "исключил" in str(e):
                    raise
    x = H.HUB.links.unlink(key, _client())
    return H.HUB.links.info(x["sessions"][0])


def _with_worktree(sess, snap):
    """В снимок — состояние worktree сессии (коммиты, несохранённые правки), если она в нём."""
    wt = sess.info.get("worktree")
    if wt:
        st = W.status(wt)
        snap["worktree"] = {k: st.get(k) for k in ("path", "branch", "base", "repo", "exists", "commits", "uncommitted")
                            if k in st}
    return snap


def tool_get_session(args):
    sess = _mcp_session(args["session"])
    return _with_worktree(sess, _snap(sess, bool(args.get("wait_s")), args.get("wait_s") or 0,
                                      events=int(args.get("events", 20) or 0)))


def tool_configure_session(args):
    sess = _mcp_session(args["session"])
    if args.get("effort") in C.OWN_EFFORTS and sess.snapshot().get("agent") != "codex":
        raise S.SessionError(f"уровень {args['effort']} — только у Codex")
    sess.reconfigure(_client(), **{k: args.get(k) for k in ("model", "effort", "mode", "allow", "rules")})
    return _snap(sess, False, 0)


def tool_move_session(args):
    sess = _mcp_session(args["session"])
    acc = _mcp_account(args["account"])
    if args.get("effort") in C.OWN_EFFORTS and acc["kind"] != C.KIND:
        raise S.SessionError(f"уровень {args['effort']} — только у Codex")
    sess.move(_client(), acc, args.get("model"), args.get("effort"))
    return _own_warning(sess, _snap(sess, False, 0))


def tool_answer_permission(args):
    sess = _mcp_session(args["session"])
    sess.answer(bool(args["allow"]), _client(), args.get("reason") or None)
    return _snap(sess, args.get("wait", True), _timeout(args, WAIT_S))


def tool_cancel_turn(args):
    sess = _mcp_session(args["session"])
    sess.cancel(_client())
    return _snap(sess, True, 15)


def tool_close_session(args):
    sess = _mcp_session(args["session"])
    wt = sess.info.get("worktree")
    if args.get("remove_worktree") and not wt:
        raise S.SessionError("у сессии нет worktree")
    if sess.state != "closed":
        sess.close(_client())
    snap = _with_worktree(sess, sess.snapshot())
    if wt and args.get("remove_worktree"):
        st = W.remove(wt)
        sess._event("note", f"worktree {wt['path']} удалён (ветка {wt['branch']} осталась)", who=_client())
        snap["worktree"] = dict(snap["worktree"], exists=False, removed=st.get("removed", False))
    elif wt:
        note = W.reminder(W.status(wt))
        if note:
            snap["worktree_note"] = note
    return snap


def tool_list_sessions(args):
    me, keys = _client(), _mcp_keys()
    out = []
    for s in H.HUB.all(include_closed=bool(args.get("all"))):
        if H.account_key(s.info) not in keys:  # сессии исключённых из MCP аккаунтов оркестратор не видит
            continue
        snap = dict(s.snapshot(), mine=s.info.get("owner") == me)
        if snap.get("owner") == OWNER:
            snap["owner"] = "owner"  # открыта владельцем в окне — ею можно управлять, как своей
        out.append(snap)
    return {"sessions": out}


def _wait_targets(args):
    ids = args.get("sessions")
    if ids:
        return [_mcp_session(i) for i in ids]
    me, keys = _client(), _mcp_keys()
    ss = [s for s in H.HUB.all(include_closed=False) if s.info.get("owner") == me and H.account_key(s.info) in keys]
    if not ss:
        raise S.SessionError("открытых сессий нет — укажите sessions")
    return ss


def tool_wait_sessions(args, ss=None, stop=None, default_wait=WAIT_S):
    """Ждать первую освободившуюся из сессий (аналог swarm_wait у роя Antigravity): как только хоть одна не
    «работает» — вернуть такие со снимками, остальные — списком. stop — threading.Event (отмена фоновой задачи)."""
    ss = ss if ss is not None else _wait_targets(args)
    end = time.time() + max(0, _timeout(args, default_wait))
    while True:  # сессия в идущей связке «работает», пока связка не ждёт решения (agent_links.busy)
        ready = [s for s in ss if s.state not in ("starting", "working") and not H.HUB.links.busy(s)]
        if ready or time.time() >= end or (stop is not None and stop.is_set()):
            break
        time.sleep(0.3)
    out = {"ready": [dict(s.snapshot(), mine=s.info.get("owner") == _client()) for s in ready],
           "working": [s.id for s in ss if s not in ready]}
    if not ready:
        out["note"] = "none finished yet — call wait_sessions again (not sleep or timers)"
    return out


# ---------------------------------------------------------------- фоновые задачи MCP (SEP-2663, только Claude Code)
TASKS = {}  # taskId → {"status", "created", "updated", "result", "stop", "client", "at"}
_TASKS_LOCK = threading.Lock()


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _task_view(t):
    return {"taskId": t["id"], "status": t["status"], "createdAt": _iso(t["at"]), "lastUpdatedAt": _iso(t["updated"]),
            "ttlMs": TASK_TTL_S * 1000, "pollIntervalMs": TASK_POLL_MS}


def _purge_tasks():
    with _TASKS_LOCK:
        for tid in [k for k, t in TASKS.items() if time.time() - t["at"] > TASK_TTL_S]:
            t = TASKS.pop(tid)
            t["stop"].set()


def _wants_task(params):
    """Клиент нового протокола объявил в этом вызове расширение фоновых задач (Claude Code — только там, где сам
    умеет их вести: интерактивный терминал и приложение Claude; в -p и SDK — нет)."""
    caps = ((params.get("_meta") or {}).get(META_CAPS) or {})
    return TASKS_EXT in (caps.get("extensions") or {})


def start_wait_task(args, client):
    """wait_sessions фоновой задачей: сразу ответ-задача, ожидание — в потоке; результат забирает сам клиент
    (tasks/get) и будит модель. Неверные сессии — ошибка сразу, без задачи."""
    ss = _wait_targets(args)
    _purge_tasks()
    now = time.time()
    t = {"id": secrets.token_hex(16), "status": "working", "at": now, "updated": now, "result": None,
         "stop": threading.Event(), "client": client}
    with _TASKS_LOCK:
        TASKS[t["id"]] = t

    def run():
        _CTX.client = client
        try:
            res = _result(tool_wait_sessions(args, ss, t["stop"], TASK_WAIT_S))
        except S.SessionError as e:
            res = _result(f"ошибка: {e}", error=True)
        except Exception as e:  # noqa: BLE001 — задача не должна оставаться «working» навсегда
            res = _result(f"ошибка: {type(e).__name__}: {e}", error=True)
        with _TASKS_LOCK:  # проверка и смена статуса — разом (одновременная отмена не затирается «completed»)
            if t["status"] == "working":
                t.update(result=res, status="completed", updated=time.time())

    threading.Thread(target=run, name=f"mcp-task-{t['id'][:8]}", daemon=True).start()
    names = ", ".join(s.info.get("title") or s.id for s in ss)
    return dict(_task_view(t), resultType="task", _meta={AGENT_TASK: {"modelImmediateResponse": (
        f"Waiting in the background for: {names}. End your turn now and do not poll or set timers: as soon as one "
        "of them stops working (answers, asks for a permission, fails or is closed) its result is delivered to you "
        "as a new message.")}})


def task_request(method, params):
    """tasks/get, tasks/result, tasks/cancel, tasks/list; None — задачи нет."""
    if method == "tasks/list":
        with _TASKS_LOCK:
            return {"tasks": [_task_view(t) for t in TASKS.values()]}
    with _TASKS_LOCK:
        t = TASKS.get(params.get("taskId"))
    if t is None:
        return None
    if method == "tasks/cancel":
        with _TASKS_LOCK:
            if t["status"] == "working":
                t["stop"].set()
                t.update(status="cancelled", updated=time.time())
        return _task_view(t)
    if method == "tasks/result":
        while t["status"] == "working":
            time.sleep(0.3)
        return t["result"] or _result("задача отменена", error=True)
    out = dict(_task_view(t), resultType="task")  # tasks/get
    if t["status"] == "completed":
        out["result"] = t["result"]
    return out


def tool_orchestration_guide(args):
    return orchestration.GUIDE


def tool_run_task(args):
    sess = _start(args)
    sess.send(args["prompt"], _client())
    snap = _snap(sess, True, _timeout(args, WAIT_S))
    if snap["state"] == "idle":  # ответ получен — задача закончена
        sess.close(_client())
        snap = dict(snap, state="closed", response=snap.get("last_response"))
    return _own_warning(sess, snap)


HANDLERS = {"catalog": tool_catalog, "list_accounts": tool_list_accounts, "get_limits": tool_get_limits,
            "list_models": tool_list_models,
            "list_profiles": tool_list_profiles,
            "save_profile": tool_save_profile, "start_session": tool_start_session,
            "send_message": tool_send_message, "get_session": tool_get_session,
            "configure_session": tool_configure_session, "move_session": tool_move_session,
            "answer_permission": tool_answer_permission, "cancel_turn": tool_cancel_turn,
            "close_session": tool_close_session, "list_sessions": tool_list_sessions, "run_task": tool_run_task,
            "wait_sessions": tool_wait_sessions, "orchestration_guide": tool_orchestration_guide,
            "link_sessions": tool_link_sessions, "unlink_sessions": tool_unlink_sessions}


def _result(obj, error=False):
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2)
    out = {"content": [{"type": "text", "text": text}], "isError": error}
    if isinstance(obj, dict) and not error:
        out["structuredContent"] = obj
    return out


def handle(msg, client=None):
    """Один запрос JSON-RPC → ответ (или None для уведомлений). client — имя клиента MCP (кто запускает сессии)."""
    if not isinstance(msg, dict):  # «123», «[1]» — не запрос JSON-RPC (до 13.12.2026 падало мимо try — ревью)
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    meta_client = ((params.get("_meta") or {}).get(META_CLIENT) or {}).get("name") if isinstance(params, dict) else None
    client = client or (str(meta_client)[:60] if meta_client else None)  # новый протокол: имя — в каждом запросе
    _CTX.client = client
    if mid is None:  # уведомление (notifications/initialized и т. п.)
        return None
    try:
        if method == "server/discover":
            if "claude" not in (client or "").lower():  # остальным — прежний протокол (initialize)
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
            result = {"supportedVersions": [MODERN], "serverInfo": SERVER, "instructions": INSTRUCTIONS,
                      "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False},
                                       "extensions": {TASKS_EXT: {}}},
                      "ttlMs": 0, "cacheScope": "private"}
        elif method in ("tasks/get", "tasks/result", "tasks/cancel", "tasks/list"):
            result = task_request(method, params)
            if result is None:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown task"}}
        elif method == "initialize":
            v = params.get("protocolVersion")
            result = {"protocolVersion": v if v in PROTOCOLS else PROTOCOLS[0], "serverInfo": SERVER,
                      "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                      "instructions": INSTRUCTIONS}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "prompts/list":  # навык оркестратора (01.12.2026): в Claude Code — /mcp__ai-limits__orchestrate
            result = {"prompts": [orchestration.PROMPT]}
        elif method == "prompts/get":
            if params.get("name") != orchestration.PROMPT["name"]:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602,
                                                               "message": f"unknown prompt {params.get('name')}"}}
            result = {"description": orchestration.PROMPT["description"],
                      "messages": orchestration.prompt_messages((params.get("arguments") or {}).get("task"))}
        elif method == "tools/call":
            name = params.get("name")
            if name not in HANDLERS:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
            args = params.get("arguments") or {}
            schema = next(t["inputSchema"] for t in TOOLS if t["name"] == name)
            missing = [k for k in schema["required"] if args.get(k) in (None, "")]
            unknown = [k for k in args if k not in schema["properties"]]
            _CTX.bg = _wants_task(params)
            try:
                if missing or unknown:
                    raise ValueError(", ".join((["нет: " + ", ".join(missing)] if missing else [])
                                               + (["лишние: " + ", ".join(unknown)] if unknown else [])))
                if name == "wait_sessions" and _wants_task(params):
                    result = start_wait_task(args, client)
                else:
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


MAX_BODY = 16 * 1024 * 1024  # самый большой запрос JSON-RPC, байт


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "ai-limits-mcp"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # без вывода в консоль (у оконного exe её нет)
        pass

    def _send(self, code, body=None, headers=None):
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if data:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _refused(self):
        """Код отказа или 0: путь /mcp, верный ключ (?key= или Authorization: Bearer), Origin — только локальный
        (защита от страниц в браузере, которые обращаются к 127.0.0.1)."""
        if getattr(self.server, "stopped", False):  # сервер остановлен или ключ сменён: открытое соединение
            self.close_connection = True           # (keep-alive) больше не обслуживается (ревью 13.12.2026)
            return 503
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
            return self._send(code, {"error": {401: "wrong key", 403: "origin not allowed",
                                               503: "server stopped"}.get(code, "not found")})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 <= n <= MAX_BODY:  # отрицательная длина — read(-1) ждал конца соединения (ревью 13.12.2026)
                self.close_connection = True
                return self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700,
                                                                              "message": "bad Content-Length"}})
            msg = json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            return self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
        sid = self.headers.get("Mcp-Session-Id")
        new_sid = None
        for m in (msg if isinstance(msg, list) else [msg]):
            if isinstance(m, dict) and m.get("method") == "initialize":  # имя клиента — для «кто запустил»
                info = (m.get("params") or {}).get("clientInfo") or {}
                new_sid = sid = secrets.token_hex(12)
                CLIENTS[sid] = str(info.get("name") or "MCP")[:60]
        client = CLIENTS.get(sid)
        resp = ([r for r in (handle(m, client) for m in msg) if r] if isinstance(msg, list) else handle(msg, client))
        self._send(200, resp, {"Mcp-Session-Id": new_sid} if new_sid else None) if resp else self._send(202)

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
        H.HUB.load()  # сессии прежних запусков окна; брошенные — без файлов входа (sweep)
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="mcp-http", daemon=True)
        self.thread.start()
        return self

    def stop(self):
        if self.httpd:
            self.httpd.stopped = True  # открытые соединения клиентов — отказ на следующем запросе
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
             "сеансе.", url=url) + "\n\n" + T(
        "Затем установи себе навык «ai-limits»: создай файл SKILL.md с текстом из блока ниже в "
        "папке навыков своей программы — Claude Code: ~\\.claude\\skills\\ai-limits\\SKILL.md; Codex: "
        "~\\.codex\\skills\\ai-limits\\SKILL.md (если задан CODEX_HOME — в его папке skills); Antigravity (agy): "
        "~\\.gemini\\config\\skills\\ai-limits\\SKILL.md. Если такой навык уже есть — замени его. Ссылку с "
        "ключом в навык не записывай. Навык тоже появится в новом сеансе.") + "\n\n```markdown\n" + \
        orchestration.SKILL + "```\n"
