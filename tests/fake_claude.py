"""Поддельный `claude -p --input-format stream-json --output-format stream-json` для проверок (Claude Code 2.1.319).

Сообщения: «PERM <команда>» — Bash с запросом разрешения; «EDIT <файл>» — Write с запросом; «SLOW» — долгий ход (до
interrupt); «FAIL» — ход с ошибкой; «TOOLS <текст>» — команда без вопроса, затем ответ; иначе — размышление и
ответ «echo: <текст>» кусками. Токен из файла FAKE_CLAUDE_DEAD (по строке) — ход кончается ошибкой 401, как у
настоящего Claude Code 2.1.319 (новый токен он у хозяина не просит); у «TOOLS» — после команды. В FAKE_CLAUDE_OUT пишется, что пришло (вместо токена — его хвост)."""
import json
import os
import queue
import sys
import threading
import time

OUT = os.environ.get("FAKE_CLAUDE_OUT")
ARGV = sys.argv[1:]
inbox, lock = queue.Queue(), threading.Lock()
cancelled = threading.Event()
state = {"rid": 0, "token": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"), "first": True, "msg": 0}
SID = ARGV[ARGV.index("--resume") + 1] if "--resume" in ARGV else "fake-cc-" + os.path.basename(
    os.path.dirname(os.environ.get("CLAUDE_CONFIG_DIR", "x")))
MODELS = [{"value": "default", "resolvedModel": "claude-sonnet-5-5", "displayName": "Default (recommended)",
           "supportsEffort": True, "supportedEffortLevels": ["low", "medium", "high", "xhigh", "max"]},
          {"value": "opus", "resolvedModel": "claude-opus-5-5", "displayName": "Opus", "supportsEffort": True,
           "description": "Most capable for complex work",
           "supportedEffortLevels": ["low", "medium", "high", "xhigh", "max"]},
          {"value": "haiku", "resolvedModel": "claude-haiku-5-5", "displayName": "Haiku", "supportsEffort": True,
           "supportedEffortLevels": ["low", "medium", "high"]}]


def report(**kw):
    if OUT:
        with lock, open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def send(obj):
    with lock:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def reader():
    for line in sys.stdin:
        if line.strip():
            inbox.put(json.loads(line))
    inbox.put(None)


def ask(request):
    state["rid"] += 1
    rid = f"cli-{state['rid']}"
    send({"type": "control_request", "request_id": rid, "request": request})
    end, later = time.time() + 60, []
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
            if m.get("type") == "control_response" and (m.get("response") or {}).get("request_id") == rid:
                return m["response"]
            later.append(m)
            if cancelled.is_set():
                return None
    finally:
        for m in later:
            inbox.put(m)
    return None


def assistant(content, mid):
    send({"type": "assistant", "message": {"id": mid, "role": "assistant", "content": content}, "session_id": SID})


def result(text, subtype="success", is_error=False):
    send({"type": "result", "subtype": subtype, "is_error": is_error, "result": text, "session_id": SID,
          "stop_reason": "end_turn"})


def turn(text):
    cancelled.clear()
    if state["first"]:
        state["first"] = False
        send({"type": "system", "subtype": "init", "session_id": SID, "model": "claude-sonnet-5-5",
              "permissionMode": ARGV[ARGV.index("--permission-mode") + 1] if "--permission-mode" in ARGV else None})
    state["msg"] += 1
    mid = f"msg_{state['msg']}"
    dead = os.environ.get("FAKE_CLAUDE_DEAD")
    dead = set(open(dead, encoding="utf-8").read().split()) if dead and os.path.exists(dead) else set()
    if text.startswith("TOOLS "):
        assistant([{"type": "tool_use", "id": "tu_" + mid, "name": "Bash", "input": {"command": "echo hi"}}], mid)
        send({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu_" + mid, "is_error": False, "content": "hi"}]}})
        mid += "b"
    if state["token"] in dead:
        report(method="401", token=(state["token"] or "")[-6:])
        result("Failed to authenticate. API Error: 401 OAuth access token is invalid.", "success", True)
        return
    if text.startswith("PERM ") or text.startswith("EDIT "):
        edit = text.startswith("EDIT ")
        arg = text[5:]
        name, inp = ("Write", {"file_path": arg, "content": "x"}) if edit else ("Bash", {"command": arg})
        assistant([{"type": "tool_use", "id": "tu_" + mid, "name": name, "input": inp}], mid)
        r = ask({"subtype": "can_use_tool", "tool_name": name, "input": inp, "tool_use_id": "tu_" + mid})
        if r is None:
            result("interrupted", "error_during_execution", True)
            return
        beh = (r.get("response") or {}).get("behavior")
        report(method="can_use_tool", tool=name, behavior=beh, updated=(r.get("response") or {}).get("updatedInput"))
        ok = beh == "allow"
        send({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu_" + mid, "is_error": not ok,
             "content": f"line A\nline B of {arg}" if ok else "denied"}]}})
        mid2 = mid + "b"
        assistant([{"type": "text", "text": "allowed" if ok else "denied"}], mid2)
        result("allowed" if ok else "denied")
    elif text == "SLOW":
        send({"type": "stream_event", "event": {"type": "message_start", "message": {"id": mid}}})
        send({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta",
                                                                                         "text": "working"}}})
        cancelled.wait(20)
        result("", "error_during_execution", True)
        return
    elif text == "FAIL":
        result("API Error: 500", "error_during_execution", True)
    else:
        send({"type": "stream_event", "event": {"type": "message_start", "message": {"id": mid}}})
        send({"type": "stream_event", "event": {"type": "content_block_delta",
                                                "delta": {"type": "thinking_delta", "thinking": "thinking"}}})
        for part in ("echo: ", text):
            send({"type": "stream_event", "event": {"type": "content_block_delta",
                                                    "delta": {"type": "text_delta", "text": part}}})
        assistant([{"type": "text", "text": "echo: " + text}], mid)  # тот же текст целиком — в ленту второй раз нельзя
        result("echo: " + text)


def main():
    if "--mcp-config" in ARGV and not os.path.exists(ARGV[ARGV.index("--mcp-config") + 1]):
        sys.stderr.write("MCP config file not found\n")  # как настоящий Claude Code: выходит сразу
        sys.exit(1)
    report(method="start", argv=ARGV, token=(state["token"] or "")[-6:], home=os.environ.get("CLAUDE_CONFIG_DIR"),
           pwsh=os.environ.get("CLAUDE_CODE_USE_POWERSHELL_TOOL"), refresh=os.environ.get("CLAUDE_CODE_SDK_HAS_OAUTH_REFRESH"),
           leaked=sorted(k for k in os.environ if k.upper().startswith("ANTHROPIC") or k.upper() in ("CLAUDECODE",)))
    threading.Thread(target=reader, daemon=True).start()
    while True:
        m = inbox.get()
        if m is None:
            return
        if m.get("type") == "control_request":
            req = m.get("request") or {}
            if req.get("subtype") == "interrupt":
                cancelled.set()
            if req.get("subtype") == "initialize":
                send({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"],
                      "response": {"models": MODELS, "account": {"tokenSource": "CLAUDE_CODE_OAUTH_TOKEN"}}}})
            else:
                send({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"],
                                                               "response": {}}})
        elif m.get("type") == "user":
            text = (m.get("message") or {}).get("content")
            report(method="user", text=text)
            threading.Thread(target=turn, args=(text,), daemon=True).start()
        elif m.get("type") == "control_response":
            inbox.put(m)
            time.sleep(0.05)


if __name__ == "__main__":
    main()
