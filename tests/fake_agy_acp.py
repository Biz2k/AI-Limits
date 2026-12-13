"""Поддельный `agy acp` для проверок (протокол ACP по stdio, JSON-RPC построчно).

Сообщения: «PERM <команда>» — вызов инструмента с запросом разрешения; «SLOW» — долгий ход (до session/cancel);
пересланное связкой «[AI Limits: … forwarded …]» — автор отвечает «fixed N», проверяющий: «please fix X», после
«fixed» — «[approved] looks good», при BLOCKME — «[blocked] …», при NEVERFIX не одобряет никогда;
иначе — размышление и ответ «echo: <текст>» двумя кусками. В FAKE_AGY_OUT пишется, что пришло (без токенов)."""
import json
import os
import queue
import sys
import threading
import time

OUT = os.environ.get("FAKE_AGY_OUT")
fixes = [0]  # связка: сколько пересланных сообщений пришло этой сессии
never = [False]  # связка: автору приходило NEVERFIX — «исправляет» не до конца
inbox = queue.Queue()
lock = threading.Lock()
home = os.environ.get("USERPROFILE", "")


def report(**kw):
    if OUT:
        with open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(kw, acp=True, home=home), ensure_ascii=False) + "\n")


def send(obj):
    with lock:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def update(sid, **u):
    send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": u}})


def chunk(sid, kind, text):
    update(sid, sessionUpdate=kind, content={"type": "text", "text": text})


def reader():
    for line in sys.stdin:
        if line.strip():
            inbox.put(json.loads(line))
    inbox.put(None)


pending_answers = {}
# модели и настройки, как их присылает agy 1.5.19 (уровень — в имени модели; у Orchestrator уровня нет)
CONFIG = {"model": "gemini-4-neon", "thought_level": "high", "mode": "default"}
MODEL_OPTS = [("gemini-4-neon", "Gemini 4 Neon"), ("gemini-4-carbon", "Gemini 4 Carbon"),
              ("gemini-pro-orchestrator", "Orchestrator (Carbon)"), ("gpt-oss-120b-medium", "GPT-OSS 120B")]
AVAILABLE = ["gemini-4-neon-high", "gemini-4-neon-xhigh", "gemini-4-neon-medium", "gemini-4-neon-low",
             "gemini-4-carbon-medium", "gemini-4-carbon-high", "gemini-4-carbon-low", "gemini-pro-orchestrator",
             "gpt-oss-120b-medium"]
if os.environ.get("FAKE_AGY_SET") == "work":  # другой набор моделей при той же подписке (как у аккаунта Work)
    CONFIG["model"] = "gemini-4-hydrogen"
    MODEL_OPTS = [("gemini-4-hydrogen", "Gemini 4 Hydrogen"), ("gemini-3.8-flash", "Gemini 3.8 Flash")]
    AVAILABLE = ["gemini-4-hydrogen-" + x for x in ("low", "medium", "high", "xhigh")] + \
                ["gemini-3.8-flash-" + x for x in ("low", "medium", "high")]


def config_options():
    def opt(cid, values):
        return {"id": cid, "name": cid, "category": cid, "type": "select", "currentValue": CONFIG[cid],
                "options": [{"value": v, "name": n, **({"description": "d-" + v}
                                                       if cid == "mode" or v == "gemini-4-carbon" else {})}
                            for v, n in values]}
    return [opt("model", MODEL_OPTS),
            opt("thought_level", [(v, v.title()) for v in ("low", "medium", "high", "xhigh")]),
            opt("mode", [(v, v) for v in ("default", "accept-edits", "auto", "plan")])]
cancelled = threading.Event()


def wait_for(pred, sec=30):
    """Следующее сообщение, подходящее под pred (остальные откладываются — главный цикл их обработает)."""
    end, later = time.time() + sec, []
    try:
        while time.time() < end:
            if cancelled.is_set():
                return None
            try:
                m = inbox.get(timeout=0.1)
            except queue.Empty:
                continue
            if m is None:
                sys.exit(0)
            if pred(m):
                return m
            if m.get("method") == "session/cancel":
                cancelled.set()
                return None
            later.append(m)
    finally:
        for m in later:
            inbox.put(m)
    return None


def mcp_ready(servers):
    """Как настоящий agy: подключённый MCP-сервер — файлы описаний в доме, не сразу (сервер «NEVER…» — никогда)."""
    def go():
        time.sleep(0.7)
        for s in servers or []:
            n = s.get("name") if isinstance(s, dict) else None
            if n and "NEVER" not in n:
                d = os.path.join(home, ".gemini", "antigravity-cli", "mcp", n)
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "tool.json"), "w", encoding="utf-8") as f:
                    f.write("{}")
    threading.Thread(target=go, daemon=True).start()


def prompt(mid, sid, text, first):
    cancelled.clear()
    if "NEVERFIX" in text and not text.startswith("[AI Limits:"):
        never[0] = True
    if text.startswith("PERM ") or text.startswith("MCPCALL"):
        # MCPCALL — вызов MCP, как его называет agy (mcp_<сервер>_<инструмент>, «Run …»), с длинным выводом;
        # QUIET в тексте — после отказа ни слова (как настоящий agy: ход кончается сам)
        cmd = text[5:] if text.startswith("PERM ") else text
        tool = {"toolCallId": "call_1", "name": "run_command", "kind": "execute", "title": cmd,
                "status": "pending", "rawInput": {"CommandLine": cmd}} if text.startswith("PERM ") else \
            {"toolCallId": "call_1", "name": "mcp_srv-x_do_it", "kind": "other", "title": "Run mcp_srv-x_do_it",
             "status": "pending", "rawInput": {"tool": "t1", "arguments": {"a": 1}}}
        if "PREAMBLE" in cmd:  # вступление до вызова («Сейчас проверю…»), как у настоящих моделей
            chunk(sid, "agent_message_chunk", "Let me check. ")
        update(sid, sessionUpdate="tool_call", **dict(tool, status="in_progress"))
        send({"jsonrpc": "2.0", "id": 900, "method": "session/request_permission", "params": {
            "sessionId": sid, "toolCall": tool, "options": [
                {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                {"optionId": "always", "name": "Always", "kind": "allow_always"},
                {"optionId": "deny", "name": "Deny", "kind": "reject_once"}]}})
        ans = wait_for(lambda m: m.get("id") == 900 and "method" not in m, 60)
        if ans is None:
            send({"jsonrpc": "2.0", "id": mid, "result": {"stopReason": "cancelled"}})
            return
        out = (ans.get("result") or {}).get("outcome") or {}
        ok = out.get("optionId") in ("allow", "always")
        report(method="permission_answer", outcome=out)
        code = 1 if "FAILCODE" in cmd else 0
        out = f"Created At: x\nCommand exited with code {code}.\n\nCommand output:\nline A\nline B of {cmd}\n"
        if text.startswith("MCPCALL"):
            out = "\n".join(f"m{i}" for i in range(30))
        update(sid, sessionUpdate="tool_call_update", toolCallId="call_1", status="completed" if ok else "failed",
               **({"rawOutput": {"output": out, "exit_code": code}} if ok else {}))
        if ok or "QUIET" not in cmd:
            chunk(sid, "agent_message_chunk", "allowed" if ok else "denied")
    elif text.startswith("[AI Limits:") and "forwarded" in text:  # связка сессий: автор исправляет, проверяющий судит
        body = text.split("]", 1)[1]
        fixes[0] += 1
        if "found things to fix" in text:  # автор получил замечания
            ans = f"fixed {fixes[0]}" + (" NEVERFIX" if never[0] else "")
        elif "BLOCKME" in body:
            ans = "[blocked] need access"
        elif "fixed" in body and "NEVERFIX" not in body:
            ans = "[approved] looks good"
        else:
            ans = "please fix X"
        chunk(sid, "agent_message_chunk", ans)
    elif text == "SLOW":
        chunk(sid, "agent_message_chunk", "working")
        if wait_for(lambda m: False, 20) is None and cancelled.is_set():
            send({"jsonrpc": "2.0", "id": mid, "result": {"stopReason": "cancelled"}})
            return
    else:
        chunk(sid, "agent_thought_chunk", "thinking")
        chunk(sid, "agent_message_chunk", "echo: ")
        chunk(sid, "agent_message_chunk", text)
        if first:
            update(sid, sessionUpdate="session_info_update", title="Fake title")
    send({"jsonrpc": "2.0", "id": mid, "result": {"stopReason": "end_turn"}})


def main():
    threading.Thread(target=reader, daemon=True).start()
    prompts = 0
    while True:
        m = inbox.get()
        if m is None:
            return
        method, mid, params = m.get("method"), m.get("id"), m.get("params") or {}
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": 1}})
        elif method == "session/new":
            tok = os.path.join(home, ".gemini", "antigravity-cli", "antigravity-oauth-token")
            t = json.load(open(tok, encoding="utf-8")) if os.path.exists(tok) else {}
            report(method=method, cwd=params.get("cwd"), mcp=params.get("mcpServers"),
                   token_email=t.get("id_token_email"), auth_method=t.get("auth_method"))
            mcp_ready(params.get("mcpServers"))
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "sessionId": "fake-acp-1", "configOptions": config_options(),
                "models": {"currentModelId": "gemini-4-neon-high",
                           "availableModels": [{"modelId": m, "name": m} for m in AVAILABLE]}}})
        elif method == "session/load":
            tok = os.path.join(home, ".gemini", "antigravity-cli", "antigravity-oauth-token")
            t = json.load(open(tok, encoding="utf-8")) if os.path.exists(tok) else {}
            report(method=method, session=params.get("sessionId"), mcp=params.get("mcpServers"),
                   token_email=t.get("id_token_email"))
            mcp_ready(params.get("mcpServers"))
            if not t:
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": "Authentication required"}})
                continue
            chunk(params.get("sessionId"), "agent_message_chunk", "REPLAY")  # история — её писать не надо
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
        elif method == "session/set_config_option":
            report(method=method, config=params.get("configId"), value=params.get("value"))
            if params.get("configId") == "model" and params.get("value") not in dict(MODEL_OPTS):
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32602,
                                                              "message": f"Unknown model ID: {params.get('value')}"}})
                continue
            CONFIG[params.get("configId")] = params.get("value")
            send({"jsonrpc": "2.0", "id": mid, "result": {"configOptions": config_options()}})
        elif method == "session/prompt":
            text = "".join(p.get("text", "") for p in params.get("prompt") or [])
            report(method=method, text=text)
            prompts += 1
            threading.Thread(target=prompt, args=(mid, params.get("sessionId"), text, prompts == 1),
                             daemon=True).start()
        elif method == "session/cancel":
            cancelled.set()
        elif mid is not None and "method" not in m:
            inbox.put(m)  # ответ на запрос разрешения — его ждёт поток хода
            time.sleep(0.05)
        elif mid is not None:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "unknown"}})


if __name__ == "__main__":
    main()
