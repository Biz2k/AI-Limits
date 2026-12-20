"""Поддельный `codex app-server` для проверок (JSON-RPC построчно, без поля "jsonrpc"), как Codex 0.164.0.

Сообщения: «PERM <команда>» — команда с запросом разрешения; «EDIT <файл>» — правка с запросом разрешения;
«SLOW» — долгий ход (до turn/interrupt); «REFRESH» — 401: Codex просит новый токен; иначе — размышление и ответ
«echo: <текст>» кусками. В FAKE_CODEX_OUT пишется, что пришло (вместо токена — его хвост)."""
import json
import os
import queue
import sys
import threading
import time

OUT = os.environ.get("FAKE_CODEX_OUT")
HOME = os.environ.get("CODEX_HOME", "")
inbox, lock = queue.Queue(), threading.Lock()
state = {"token": None, "thread": None, "turn": 0, "sid": 1000}
cancelled = threading.Event()
MODELS = [{"id": "gpt-6.1-terra", "displayName": "GPT-6.1 Terra", "isDefault": True, "hidden": False,
           "defaultReasoningEffort": "low",
           "supportedReasoningEfforts": [{"reasoningEffort": e} for e in ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")]},
          {"id": "gpt-6-luna", "displayName": "GPT-6-Luna", "isDefault": False, "hidden": False,
           "description": "Fast and affordable model for easier tasks.",
           "defaultReasoningEffort": "medium",
           "supportedReasoningEfforts": [{"reasoningEffort": e} for e in ("low", "medium", "high", "xhigh", "max")]},
          {"id": "codex-auto-review", "displayName": "Codex Auto Review", "hidden": True,
           "defaultReasoningEffort": "medium", "supportedReasoningEfforts": []}]


def report(**kw):
    if OUT:
        with lock, open(OUT, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(kw, home=HOME), ensure_ascii=False) + "\n")


def send(obj):
    assert "jsonrpc" not in obj
    with lock:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def note(method, **params):
    send({"method": method, "params": params})


def reader():
    for line in sys.stdin:
        if line.strip():
            m = json.loads(line)
            if "jsonrpc" in m:
                report(error="jsonrpc field")
            inbox.put(m)
    inbox.put(None)


def wait_answer(sid, sec=60):
    """Ответ клиента на наш запрос sid (остальное — обратно в очередь главного цикла)."""
    end, later = time.time() + sec, []
    try:
        while time.time() < end:
            try:
                m = inbox.get(timeout=0.1)
            except queue.Empty:
                continue
            if m is None:
                sys.exit(0)
            if m.get("id") == sid and "method" not in m:
                return m
            if m.get("method") == "turn/interrupt":
                cancelled.set()
                send({"id": m["id"], "result": {}})
                return None
            later.append(m)
    finally:
        for m in later:
            inbox.put(m)
    return None


def item(kind, typ, turn, **fields):
    note(f"item/{kind}", threadId=state["thread"], turnId=turn, item=dict(fields, type=typ), startedAtMs=0)


def run_turn(turn, text):
    cancelled.clear()
    tid = state["thread"]
    status, error = "completed", None
    if text.startswith("PERM ") or text.startswith("EDIT "):
        edit = text.startswith("EDIT ")
        arg = text[5:]
        iid = "item-" + str(state["turn"])
        if edit:
            item("started", "fileChange", turn, id=iid, status="inProgress",
                 changes=[{"path": arg, "kind": {"type": "update"}, "diff": "+x"}])
            method, params = "item/fileChange/requestApproval", {"itemId": iid, "threadId": tid, "turnId": turn,
                                                                 "reason": None, "startedAtMs": 0}
        else:
            cmd = f'"C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -Command {arg}'
            item("started", "commandExecution", turn, id=iid, command=cmd, status="inProgress")
            method, params = "item/commandExecution/requestApproval", {"itemId": iid, "threadId": tid, "turnId": turn,
                                                                       "command": cmd, "cwd": "x", "startedAtMs": 0}
        state["sid"] += 1
        send({"id": state["sid"], "method": method, "params": params})
        ans = wait_answer(state["sid"])
        if ans is None:
            note("turn/completed", threadId=tid, turn={"id": turn, "items": [], "status": "interrupted"})
            return
        dec = (ans.get("result") or {}).get("decision")
        report(method="approval", kind="edit" if edit else "command", decision=dec)
        ok = dec in ("accept", "acceptForSession")
        if edit:
            item("completed", "fileChange", turn, id=iid, status="completed" if ok else "declined", changes=[])
        else:
            code = 1 if "FAILCODE" in arg else 0
            item("completed", "commandExecution", turn, id=iid, command=cmd, status="completed" if ok else "declined",
                 exitCode=code if ok else None, aggregatedOutput=f"line A\nline B of {arg}\n" if ok else "")
        msg = "allowed" if ok else "denied"
        item("completed", "agentMessage", turn, id="m" + iid, text=msg)
    elif text == "SLOW":
        note("item/agentMessage/delta", threadId=tid, turnId=turn, itemId="slow", delta="working")
        if wait_answer(-1, 20) is None and cancelled.is_set():
            note("turn/completed", threadId=tid, turn={"id": turn, "items": [], "status": "interrupted"})
            return
    elif text == "REFRESH":
        state["sid"] += 1
        send({"id": state["sid"], "method": "account/chatgptAuthTokens/refresh",
              "params": {"reason": "unauthorized", "previousAccountId": "acc"}})
        ans = wait_answer(state["sid"])
        new = ((ans or {}).get("result") or {}).get("accessToken")
        report(method="refresh", got=(new or "")[-6:], changed=bool(new) and new != state["token"])
        state["token"] = new or state["token"]
        item("completed", "agentMessage", turn, id="mref", text="refreshed")
    elif text == "FAIL":
        status, error = "failed", {"message": "unexpected status 500"}
    else:
        note("item/reasoning/summaryTextDelta", threadId=tid, turnId=turn, itemId="r", delta="thinking",
             summaryIndex=0)
        for part in ("echo: ", text):
            note("item/agentMessage/delta", threadId=tid, turnId=turn, itemId="a" + turn, delta=part)
        item("completed", "agentMessage", turn, id="a" + turn, text="echo: " + text)
    note("turn/completed", threadId=tid, turn=dict({"id": turn, "items": [], "status": status},
                                                    **({"error": error} if error else {})))


def main():
    threading.Thread(target=reader, daemon=True).start()
    ready = False
    while True:
        m = inbox.get()
        if m is None:
            return
        method, mid, params = m.get("method"), m.get("id"), m.get("params") or {}
        if method == "initialize":
            ready = bool((params.get("capabilities") or {}).get("experimentalApi"))
            send({"id": mid, "result": {"userAgent": "fake", "codexHome": HOME}})
        elif method == "initialized":
            pass
        elif method == "account/login/start":
            if not ready:
                send({"id": mid, "error": {"code": -32600, "message": "requires experimentalApi capability"}})
                continue
            state["token"] = params.get("accessToken")
            report(method=method, type=params.get("type"), token=(params.get("accessToken") or "")[-6:],
                   account=params.get("chatgptAccountId"), keys=sorted(params))
            send({"id": mid, "result": {"type": "chatgptAuthTokens"}})
        elif method == "model/list":
            send({"id": mid, "result": {"data": MODELS, "nextCursor": None}})
        elif method in ("thread/start", "thread/resume"):
            if method == "thread/start":
                state["thread"] = "thread-" + os.path.basename(os.path.dirname(HOME))
            else:
                state["thread"] = params.get("threadId")
            report(method=method, **{k: params.get(k) for k in ("cwd", "approvalPolicy", "sandbox", "model",
                                                                "developerInstructions", "threadId")})
            send({"id": mid, "result": {"thread": {"id": state["thread"]}, "model": params.get("model") or "gpt-6.1-terra",
                                        "reasoningEffort": None, "approvalPolicy": params.get("approvalPolicy"),
                                        "sandbox": params.get("sandbox")}})
        elif method == "turn/start":
            state["turn"] += 1
            turn = f"turn-{state['turn']}"
            text = "".join(p.get("text", "") for p in params.get("input") or [])
            report(method=method, text=text, effort=params.get("effort"), model=params.get("model"),
                   sandbox=params.get("sandboxPolicy"))
            send({"id": mid, "result": {"turn": {"id": turn, "items": [], "status": "inProgress"}}})
            threading.Thread(target=run_turn, args=(turn, text), daemon=True).start()
        elif method == "thread/compact/start":  # как настоящий Codex: ответ {}, затем ход сжатия
            report(method=method, threadId=params.get("threadId"))
            send({"id": mid, "result": {}})
            state["turn"] += 1
            turn = f"turn-{state['turn']}"
            send({"method": "turn/started", "params": {"threadId": state["thread"], "turn": {"id": turn}}})
            send({"method": "item/completed", "params": {"item": {"type": "contextCompaction", "id": "cc-" + turn}}})
            send({"method": "turn/completed", "params": {"threadId": state["thread"],
                                                          "turn": {"id": turn, "status": "completed"}}})
        elif method == "turn/interrupt":
            cancelled.set()
            send({"id": mid, "result": {}})
        elif mid is not None and "method" not in m:
            inbox.put(m)  # ответ на наш запрос — его ждёт поток хода
            time.sleep(0.05)
        elif mid is not None:
            send({"id": mid, "error": {"code": -32601, "message": "unknown"}})


if __name__ == "__main__":
    main()
