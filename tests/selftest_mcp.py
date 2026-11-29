"""Проверка запущенного AI Limits.exe через его MCP-сервер — как оркестратор (agy и Codex; тратит немного лимита).
Аргумент: копия gui.json из папки данных (ключ доступа расшифровывается DPAPI, не печатается; email маскируются).
Запуск: python tests/selftest_mcp.py <копия gui.json>. В run_tests не входит."""
import json, os, re, sys, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import storage

gui = json.load(open(sys.argv[1], encoding="utf-8"))
KEY = storage.unprotect_text(gui["mcp_key"])
URL = f"http://127.0.0.1:{gui.get('mcp_port') or 47811}/mcp?key={KEY}"
WORK = os.path.join(__import__("tempfile").gettempdir(), "ai-limits-selftest")
os.makedirs(WORK, exist_ok=True)
MASK = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+|key=[\w-]+")
safe = lambda x: MASK.sub("…", x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))
SID = None
RID = [0]
RESULTS = []


def rpc(method, params=None):
    global SID
    RID[0] += 1
    body = json.dumps({"jsonrpc": "2.0", "id": RID[0], "method": method, "params": params or {}}).encode()
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if SID:
        h["Mcp-Session-Id"] = SID
    req = urllib.request.Request(URL, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=400) as r:
        SID = r.headers.get("Mcp-Session-Id") or SID
        return json.loads(r.read())


def tool(name, **args):
    r = rpc("tools/call", {"name": name, "arguments": args})["result"]
    text = r["content"][0]["text"]
    try:
        data = json.loads(text)
    except ValueError:
        data = text
    return bool(r.get("isError")), data


def check(ok, what, extra=""):
    RESULTS.append((ok, what))
    print(("  PASS " if ok else "  FAIL ") + what + (("  | " + safe(extra)[:300]) if extra else ""), flush=True)


def wait_idle(sid, sec=240):
    end = time.time() + sec
    while time.time() < end:
        err, s = tool("get_session", session=sid, wait_s=min(60, int(end - time.time())), events=40)
        if err or s["state"] not in ("starting", "working"):
            return s
    return s


r = rpc("initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "ai-limits-selftest", "version": "1"}})
print("сервер:", r["result"]["serverInfo"])
tools = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
check(len(tools) == 14 and "get_limits" in tools and "list_models" in tools, f"tools/list: {len(tools)} инструментов")

err, acc = tool("list_accounts")
accs = acc["accounts"]
print("аккаунты:", [(a["name"], a["agent"], a.get("model"), a.get("effort"), a.get("limits")) for a in accs])
agy = next((a["name"] for a in accs if a["name"].lower() == "biz2"), None)
codex_names = [a["name"] for a in accs if a["agent"] == "codex"]
check(bool(agy) and bool(codex_names), "list_accounts: есть Biz2 (agy) и аккаунты Codex", codex_names)
err, lim = tool("get_limits", agent="codex")
check(not err and lim["most_left"] in codex_names, "get_limits agent=codex", {"most_left": lim.get("most_left"),
      "states": [(a["name"], a["state"], (a.get("week") or {}).get("left_percent")) for a in lim["accounts"]]})
cx = lim["most_left"] or codex_names[0]
err, lim = tool("get_limits", agent="agy")
check(not err and lim["most_left"], "get_limits agent=agy", {"most_left": lim.get("most_left")})

err, lm = tool("list_models", account=agy, refresh=True)
check(not err and len(lm["models"]) > 3, "list_models Biz2 refresh (agy)", {"n": len(lm["models"]) if not err else lm,
      "default": None if err else lm["default"]})
err, lm = tool("list_models", account=cx, refresh=True)
check(not err and len(lm["models"]) > 3, f"list_models {cx} refresh (Codex) — без WinError 32",
      lm if err else {"n": len(lm["models"]), "default": lm["default"], "source": lm["source"]})

# ---------------- agy
print("--- agy:", agy)
err, st = tool("start_session", account=agy, cwd=WORK, title="selftest agy", prompt="Reply with exactly: A1", effort="low")
sid = st["session"] if not err else None
check(not err and "A1" in (st.get("last_response") or ""), "agy: новая сессия отвечает", st if err else st.get("config"))
if sid:
    err, st = tool("send_message", session=sid, wait=False,
                   text="Run exactly this shell command once: Write-Output PERM_OK . Then reply with its output only.")
    s = wait_idle(sid, 120)
    if s["state"] == "permission":
        err, q = tool("send_message", session=sid, wait=False, text="Reply with exactly: Q2")
        check(q.get("queued", 0) >= 1, "agy: сообщение во время запроса разрешения — в очередь", {"queued": q.get("queued")})
        err, st = tool("answer_permission", session=sid, allow=True, wait=False)
        s = wait_idle(sid, 240)
        for _ in range(3):
            if "Q2" in (s.get("last_response") or ""):
                break
            s = wait_idle(sid, 120)
        ev = s.get("events") or []
        users = [e for e in ev if e.get("kind") == "user" and e.get("text") == "Reply with exactly: Q2"]
        check(any("PERM_OK" in (e.get("output") or "") for e in ev if e.get("kind") == "tool"),
              "agy: команда выполнена после разрешения")
        check(len(users) == 1 and "Q2" in (s.get("last_response") or ""), "agy: сообщение из очереди — один раз в ленте",
              {"users": len(users), "last": s.get("last_response")})
    else:
        check(False, "agy: ждали запрос разрешения", {"state": s["state"], "last": s.get("last_response")})
    err, st = tool("close_session", session=sid)
    check(not err and st["state"] == "closed", "agy: close_session")
    err, st = tool("send_message", session=sid, text="What did you reply to my first message? Answer with that word only.",
                   timeout_s=240)
    check(not err and st["state"] == "idle" and "A1" in (st.get("last_response") or ""),
          "agy: send_message после close_session — продолжает и помнит разговор", st if err else
          {"state": st["state"], "last": st.get("last_response")})
    tool("close_session", session=sid)

# ---------------- Codex
print("--- Codex:", cx)
err, cat = tool("catalog")
cskills = [s["name"] for s in cat["codex"]["skills"]]
want_skill = "tia-portal-mcp-plc" if "tia-portal-mcp-plc" in cskills else (cskills[0] if cskills else None)
err, st = tool("start_session", account=cx, cwd=WORK, title="selftest codex auto", mode="auto", effort="low",
               skills=[want_skill] if want_skill else [],
               prompt=f"1) Run exactly this shell command once: Write-Output AUTO_OK . 2) Is the skill '{want_skill}' "
                      "available to you (yes/no)? Reply in one line: <command output>; <yes/no>.", timeout_s=240)
csid = st["session"] if not err else None
check(not err and "AUTO_OK" in (st.get("last_response") or ""), "Codex auto: команда выполнена без вопроса",
      st if err else {"state": st["state"], "last": st.get("last_response")})
check(not err and "yes" in (st.get("last_response") or "").lower(), f"Codex: навык {want_skill} виден (BOM снят)",
      None if err else st.get("last_response"))
if csid:
    err, s = tool("get_session", session=csid, events=30)
    check(any(e.get("kind") == "permission" and e.get("who") == "режим" for e in s.get("events") or []),
          "Codex auto: в ленте «разрешил: режим»")
    tool("close_session", session=csid)
    err, st = tool("send_message", session=csid, text="What was the command output you reported? Answer with it only.",
                   timeout_s=240)
    check(not err and "AUTO_OK" in (st.get("last_response") or ""), "Codex: send_message после close_session — продолжает",
          st if err else st.get("last_response"))
    tool("close_session", session=csid)
err, st = tool("start_session", account=cx, cwd=WORK, title="selftest codex rule", effort="low",
               allow=["command(Write-Output *)"],
               prompt="Run exactly this shell command once: Write-Output RULE_OK . Reply with its output only.", timeout_s=240)
check(not err and "RULE_OK" in (st.get("last_response") or "") and st["state"] == "idle",
      "Codex default + allow command(Write-Output *): выполнено правилом", st if err else
      {"state": st["state"], "last": st.get("last_response")})
if not err:
    tool("close_session", session=st["session"])

err, ls = tool("list_sessions")
mine = [s for s in ls["sessions"] if s.get("mine")]
check(not mine, "все мои сессии закрыты", [s["session"] for s in mine])
print("ИТОГ:", sum(1 for ok, _ in RESULTS if ok), "из", len(RESULTS))
