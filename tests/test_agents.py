"""Проверки агентов (1.7.0): сессии agy под аккаунтами AI Limits (agent_sessions) и MCP-сервер по ссылке
(mcp_server: протокол, HTTP, ключ, Origin, окно agy, уборка). Вымышленные данные, без сети и настоящего agy.

    python tests\\test_agents.py

Временные папки — в tests\\_tmp_agents (не в AppData: Python из Microsoft Store перенаправляет AppData, а
дочерние процессы — cmd для ссылок — нет)."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import types
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
TMP = os.path.join(HERE, "_tmp_agents")
shutil.rmtree(TMP, ignore_errors=True)
os.environ["AGY_SESSIONS_DATA"] = os.path.join(TMP, "agents")
for _k in ("ANTIGRAVITY_OAUTH_CLIENT_ID", "ANTIGRAVITY_OAUTH_CLIENT_SECRET", "CODEX_HOME"):
    os.environ.pop(_k, None)

import storage  # noqa: E402

storage.APPDIR = os.path.join(TMP, "ai-limits")
storage.ACCOUNTS_FILE = os.path.join(storage.APPDIR, "accounts.json")
storage.KEYS_FILE = os.path.join(storage.APPDIR, "keys.dat")
import i18n  # noqa: E402

i18n.set_lang("ru")
storage.CODEX_AUTH = os.path.join(TMP, "codexhome", "auth.json")  # не настоящий вход Codex владельца
storage.CLAUDE_CREDS = os.path.join(TMP, "claudehome", ".claude", ".credentials.json")  # и не Claude Code
import agent_sessions as S  # noqa: E402
import mcp_server as M  # noqa: E402
import agent_hub as H  # noqa: E402

FAKE_RT = {"a@example.com": "1//fake-refresh-aaaa", "b@example.com": "1//fake-refresh-bbbb"}
MCP_SECRET = "ha-secret-token-xyz"
SECRETS = list(FAKE_RT.values()) + ["ya29.fake", MCP_SECRET, "srv.exe", "@example.com"]
WORK = os.path.join(TMP, "work")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def skill(d, name, desc):
    write(os.path.join(d, name, "SKILL.md"), f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n")


def setup():
    real, ext = os.path.join(TMP, "realhome"), os.path.join(TMP, "ext_skills")
    cli, cfg = os.path.join(real, ".gemini", "antigravity-cli"), os.path.join(real, ".gemini", "config")
    write(os.path.join(cli, "settings.json"), json.dumps({
        "model": "x", "trustedWorkspaces": ["C:\\Users\\Someone"],
        "permissions": {"allow": ["command(git)", "unsandboxed(git)"]}}))
    write(os.path.join(cli, "cache", "onboarding.json"), '{"onboardingComplete": true}')
    write(os.path.join(real, ".gemini", "GEMINI.md"), "owner rules")
    skill(os.path.join(cfg, "skills"), "s1", "first skill")
    skill(os.path.join(cfg, "skills"), "s2", "second skill")
    write(os.path.join(cfg, "skills", "s4", "SKILL.md"), "\ufeff---\nname: s4\ndescription: >\n  folded\n  text\n---\n")
    skill(ext, "s3", "external skill")
    write(os.path.join(cfg, "skills.json"), json.dumps({"entries": [{"path": ext}]}))
    write(os.path.join(cfg, "mcp_config.json"), json.dumps({"mcpServers": {
        "srv1": {"command": "srv.exe", "args": ["--x"], "env": {"TOKEN": MCP_SECRET}},
        "srv2": {"url": f"http://10.0.0.1/mcp/{MCP_SECRET}"},
        "ai-limits": {"command": "AI Limits.exe", "args": ["--mcp"]},
        "srv-off": {"command": "off.exe", "disabled": True}}}))  # выключен владельцем — нигде не виден
    write(os.path.join(cfg, "config.json"), json.dumps({"userSettings": {
        "themeMode": "X", "globalPermissionGrants": {"allow": ["command(git *)"]}}}))
    for d in ("plugins\\p1", "node_modules\\m", "projects\\proj1"):
        os.makedirs(os.path.join(cfg, d))
    write(storage.ACCOUNTS_FILE, json.dumps({"accounts": [{"email": e, "refresh_token": storage.protect_text(t)}
                                                          for e, t in FAKE_RT.items()]}))
    write(os.path.join(storage.APPDIR, "gui.json"), json.dumps({"names": {"a@example.com": "Alpha"}}))
    os.makedirs(WORK)
    S.DATA, S.REAL_HOME = os.environ["AGY_SESSIONS_DATA"], real
    os.environ.update(AGY_EXE=os.path.join(HERE, "fake_agy.py"), FAKE_AGY_OUT=os.path.join(TMP, "agy.jsonl"),
                      ANTIGRAVITY_OAUTH_CLIENT_ID="fake-id", ANTIGRAVITY_OAUTH_CLIENT_SECRET="fake-secret",
                      HOME=real)
    S.fetch_access_token = lambda acc: {"access_token": "ya29.fake-" + acc["email"][0], "expires_in": 3599}


def check(cond, what):
    if not cond:
        raise AssertionError(what)
    print("  ok:", what)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = S.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def last():
    return json.loads(open(os.environ["FAKE_AGY_OUT"], encoding="utf-8").read().splitlines()[-1])


def n_reports():
    p = os.environ["FAKE_AGY_OUT"]
    return len(open(p, encoding="utf-8").read().splitlines()) if os.path.exists(p) else 0


def settings_arg(r):
    return json.loads(r["argv"][r["argv"].index("--settings") + 1])


def real_digest():
    h = hashlib.sha256()
    for root, dirs, files in sorted(os.walk(os.path.join(S.REAL_HOME, ".gemini"))):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(root, f)
            h.update(p.encode() + open(p, "rb").read())
    return h.hexdigest()


# ---------------------------------------------------------------- сессии

def test_accounts_and_models():
    accs = S.load_accounts()
    check([a["name"] for a in accs] == ["Alpha", "b"], "аккаунты AI Limits: имена из gui.json, иначе часть email")
    check(accs[0]["refresh_token"] == FAKE_RT["a@example.com"], "refresh-токен расшифрован (DPAPI)")
    check(S.find_account("B@Example.com", accs)["email"] == "b@example.com", "поиск по email")
    check(S.model_for("a@example.com") == ["--model", "gemini-4-neon", "--effort", "medium"], "по умолчанию Neon medium")
    try:
        S.model_args("gemini-4-neon-medium", "low")
        check(False, "двойной уровень — ошибка")
    except S.SessionError:
        check(True, "двойной уровень — ошибка, как у agy")
    cloud = sys.modules["cloud"]
    cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = ""
    check(S.google_keys() == ("fake-id", "fake-secret"), "ключи OAuth — как у программы")


def test_catalog():
    before = real_digest()
    code, out, _ = run("catalog", "--json")
    c = json.loads(out)
    check([s["name"] for s in c["skills"]] == ["s1", "s2", "s4", "s3"], "навыки из config\\skills и skills.json")
    check(c["skills"][2]["description"] == "folded text", "SKILL.md с BOM и описанием в несколько строк")
    check([m["name"] for m in c["mcp"]] == ["srv1", "srv2"], "MCP по именам, без самого ai-limits")
    check(c["owner_config"] == {"themeMode": "X"} and c["plugins"] == ["p1"], "настройки и плагины владельца")
    check(MCP_SECRET not in out and "srv.exe" not in out, "адреса, команды и env MCP не выводятся")
    check(real_digest() == before, "настоящая .gemini не изменена")


def test_run_set():
    before = real_digest()
    code, out, err = run("run", "alpha", "say pong", "--cwd", WORK, "--effort", "low", "--skill", "s1",
                         "--skill", "s3", "--mcp", "srv1", "--allow", "command(git)", "--mode", "plan",
                         "--rules", "Be brief", "--json")
    res, r = json.loads(out), last()
    check(code == 0 and res["status"] == "SUCCESS" and res["session"], "run --json: ответ и номер сессии")
    check(r["home"] == os.path.join(S.session_dir(res["session"]), "home"), "дом — у сессии")
    check(r["argv"][2:8] == ["--model", "gemini-4-neon", "--effort", "low", "--mode", "plan"], "модель, уровень, режим")
    check(settings_arg(r) == {"permissions": {"allow": ["command(git)"]}}, "разрешения — только --allow")
    check(r["skills"] == ["s1", "s3"] and r["skill_s1_md"], "навыки — копии только выбранных")
    check(r["skills_json"] == {"entries": []} and list(r["mcp"]["mcpServers"]) == ["srv1"], "MCP — только выбранный")
    check(r["config_json"] == {"userSettings": {"themeMode": "X"}} and "permissions" not in r["settings"],
          "разрешения владельца не перенесены")
    check(r["settings"]["trustedWorkspaces"][-1] == WORK and r["onboarded"] is True, "папка доверена, настройка пройдена")
    check(r["gemini_md"] == "Be brief" and not r["projects"] and r["node_modules"], "GEMINI.md сессии, без projects")
    check(r["flag"] == "1" and r["HOME"] == S.REAL_HOME and r["token_email"] == "a@example.com"
          and r["auth_method"] == "consumer" and r["refresh"] == FAKE_RT["a@example.com"], "вход из файла аккаунта")
    check(not os.path.exists(os.path.join(r["home"], S.TOKEN_FILE)), "после run файл входа удалён")
    check(not any(t in out + err for t in list(FAKE_RT.values()) + ["ya29.fake"]), "токены не выведены")
    check(real_digest() == before, "настоящая .gemini не изменена")
    n = n_reports()
    for args, what, word in ((["--skill", "nope"], "неизвестный навык", "s1, s2, s4, s3"),
                             (["--mcp", "ai-limits"], "сам ai-limits субагенту", "srv1"),
                             (["--allow", "unsandboxed(git)"], "unsandboxed", "command("),
                             (["--", "--settings", "{}"], "свой --settings", "--allow")):
        code, _, err = run("run", "alpha", "x", "--cwd", WORK, *args)
        check(code == 2 and word in err, f"{what} — отказ")
    check(n_reports() == n, "при отказе agy не запускался")


def test_profiles_resume_clean():
    check(run("profile", "save", "rev", "--skill", "s2", "--mcp", "srv2", "--allow", "command(git)")[0] == 0,
          "profile save")
    _, out, _ = run("run", "b", "x", "--cwd", WORK, "--profile", "rev", "--allow", "command(dotnet)", "--json")
    sid, r = json.loads(out)["session"], last()
    check(r["skills"] == ["s2"] and settings_arg(r)["permissions"]["allow"] == ["command(git)", "command(dotnet)"],
          "заготовка + параметры")
    _, out, _ = run("run", "b", "next", "--session", sid, "--json")
    check(json.loads(out)["session"] == sid and "--continue" in last()["argv"] and last()["home"] == r["home"],
          "--session — тот же дом и agy --continue")
    check(run("run", "alpha", "x", "--session", sid)[0] == 2, "чужая сессия — отказ")
    before = real_digest()
    check(run("clean", sid)[0] == 0 and not os.path.exists(S.session_dir(sid)), "clean удаляет сессию")
    check(real_digest() == before and os.path.isdir(os.path.join(S.REAL_HOME, S.CONFIG, "node_modules", "m")),
          "clean не трогает папки владельца, на которые ведут ссылки")


def test_token_errors():
    import importlib
    fresh = importlib.reload(S)

    def fake(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(b'{"error":"invalid_grant"}'))
    real = fresh.urllib.request.urlopen
    fresh.urllib.request.urlopen = fake
    try:
        fresh.fetch_access_token({"email": "a@example.com", "refresh_token": "1//x"})
        check(False, "invalid_grant — ошибка")
    except fresh.SessionError as e:
        check("войдите заново в AI Limits" in str(e), "invalid_grant — понятное сообщение")
    finally:
        fresh.urllib.request.urlopen = real
        fresh.DATA, fresh.REAL_HOME = os.environ["AGY_SESSIONS_DATA"], os.path.join(TMP, "realhome")
        fresh.fetch_access_token = lambda acc: {"access_token": "ya29.fake-" + acc["email"][0], "expires_in": 3599}


# ---------------------------------------------------------------- MCP-сервер

_id = [0]


def call(method, params=None):
    _id[0] += 1
    return M.handle({"jsonrpc": "2.0", "id": _id[0], "method": method, "params": params or {}})


def tool(tool_name, **args):
    r = call("tools/call", {"name": tool_name, "arguments": args})["result"]
    text = r["content"][0]["text"]
    check(not any(s in text for s in SECRETS), f"{tool_name}: в ответе нет токенов, email и адресов MCP")
    return r, (json.loads(text) if not r["isError"] else text)


def acp_reports(method=None):
    p = os.environ["FAKE_AGY_OUT"]
    rows = [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.exists(p) else []
    return [r for r in rows if r.get("acp") and (method is None or r.get("method") == method)]


def skills_of(sid):
    d = os.path.join(S.session_dir(sid), "home", S.CONFIG, "skills")
    return sorted(os.listdir(d)) if os.path.isdir(d) else None


def test_hub():
    """agent_hub: сессия agy acp — набор, ход, лента, разрешения (правило / решение), очередь, прерывание,
    закрытие, продолжение после «перезапуска окна»."""
    H.HUB = hub = H.Hub()
    seen = []
    hub.listeners.append(seen.append)
    a = H._ns(account="alpha", cwd=WORK, skills=["s1"], mcp=["srv1", "srv2"], allow=["command(git)"],
              model="gemini-4-neon", effort="low", mode="plan")
    sess = hub.start(a, owner="Orch", title="My task")
    check(sess.state == "idle" and sess.info["acp_session"] == "fake-acp-1", "сессия запущена (acp), ждёт сообщения")
    new = acp_reports("session/new")[-1]
    check(new["cwd"] == WORK and new["token_email"] == "a@example.com" and new["auth_method"] == "consumer",
          "session/new: папка и вход аккаунта из файла")
    check(new["mcp"] == [{"name": "srv1", "command": "srv.exe", "args": ["--x"], "env": [{"name": "TOKEN", "value": MCP_SECRET}]},
                         {"type": "http", "name": "srv2", "url": f"http://10.0.0.1/mcp/{MCP_SECRET}", "headers": []}],
          "MCP набора — в session/new (stdio и http)")
    conf = {r["config"]: r["value"] for r in acp_reports("session/set_config_option")}
    check(conf == {"model": "gemini-4-neon", "thought_level": "low", "mode": "plan"}, "модель, уровень, режим")
    check(sess.snapshot()["config"] == {"model": "gemini-4-neon", "thought_level": "low", "mode": "plan",
                                        "thought_levels": ["low", "medium", "high", "xhigh"],
                                        "mode_means": H.MODE_TEXT["plan"]},
          "config: что agy выставил в сессии и уровни её модели")
    ms = H.load_models("a@example.com")
    check([m["model"] for m in ms["models"]] == ["gemini-4-neon", "gemini-4-carbon", "gemini-pro-orchestrator",
                                                 "gpt-oss-120b-medium"]
          and ms["models"][3] == {"model": "gpt-oss-120b-medium", "name": "GPT-OSS 120B", "levels": [],
                                  "note": "fixed thinking level (medium)"}
          and H.model_options({"model": "gpt-oss-120b-medium"}, "a@example.com") == ("gpt-oss-120b-medium", None)
          and H.model_options({"model": "gemini-4-neon-low"}, "a@example.com") == ("gemini-4-neon", "low")
          and ms["models"][1]["levels"] == ["low", "medium", "high"] and ms["models"][2]["levels"] == []
          and ms["modes"][0] == {"mode": "default", "description": "d-default"},
          "модели аккаунта (уровни — из имён agy, без уровня — фиксированный, модель agy с уровнем в имени — "
          "одна, не дробится) — в models.json")
    check(skills_of(sess.id) == ["s1"], "навыки — только выбранные")
    sess.send("hello", "Orch")
    snap = sess.wait(10)
    check(snap["state"] == "idle" and snap["last_response"] == "echo: hello", "ход: ответ кусками собран")
    kinds = [e["kind"] for e in sess.events]
    check(kinds == ["user", "thought", "agent"] and sess.events[0]["who"] == "Orch", "лента: сообщение, размышление, ответ")
    check(sess.info["title"] == "My task", "название, заданное оркестратором, agy не меняет")
    check(seen, "окно получает уведомления об изменениях")
    sess.send("PERM git status", "Orch")
    snap = sess.wait(10)
    check(snap["last_response"] == "allowed" and "pending_permission" not in snap, "правило command(git) — разрешено само")
    tool_ev = next(e for e in reversed(sess.events) if e["kind"] == "tool")
    check(tool_ev.get("status") == "completed" and tool_ev.get("exit") == 0 and tool_ev.get("output") == "line A\nline B of git status",
          "итог команды: статус, код, вывод после «Command output:»")
    check(H.tool_result({"rawOutput": {"output": "Command exited with code 3.\n\nCommand output:\n" +
                                       "\n".join(f"l{i}" for i in range(20)), "exit_code": 3}})
          == (3, "l0\nl1\n…\nl17\nl18\nl19"), "итог команды: начало и конец (6 строк), код")
    check(any(e["kind"] == "permission" and e.get("who") == "правило" for e in sess.events), "в ленте — кто разрешил")
    sess.send("PERM Remove-Item x", "Orch")
    snap = sess.wait(10)
    check(snap["state"] == "permission" and snap["pending_permission"]["title"] == "Remove-Item x",
          "нет правила — ждёт решения")
    sess.send("after", "владелец")
    check(sess.queue and sess.events[-1].get("queued"), "сообщение во время ожидания — в очередь")
    sess.answer(False, "владелец")
    snap = sess.wait(10)
    for _ in range(100):
        if sess.last_response == "echo: after" and sess.state == "idle":
            break
        time.sleep(0.1)
    check(acp_reports("permission_answer")[-1]["outcome"] == {"outcome": "selected", "optionId": "deny"},
          "отказ владельца дошёл до agy")
    check(sess.last_response == "echo: after", "после хода — сообщение из очереди")
    check(len([e for e in sess.events if e["kind"] == "user" and e["text"] == "after"]) == 1,
          "сообщение из очереди — в ленте один раз")
    try:
        sess.answer(True, "Orch")
        check(False, "второй ответ — ошибка")
    except S.SessionError:
        check(True, "ответить можно только раз (кто первый)")
    test_feedback_1205(sess)
    # MCP-серверы набора: первый ход — только после их подключения (agy сам ждёт лишь 5 с)
    mcp_dir = os.path.join(sess.home, S.CLI, "mcp")
    check(all(os.path.isfile(os.path.join(mcp_dir, n, "tool.json")) for n in ("srv1", "srv2"))
          and not any(e["kind"] == "note" and "MCP не подключился" in e["text"] for e in sess.events),
          "запуск дождался подключения MCP-серверов")
    keep_mcp, keep_wait = list(sess.spec["mcp"]), H.MCP_WAIT
    try:
        sess.spec["mcp"], H.MCP_WAIT = ["NEVERUP"], 1
        t0 = time.time()
        sess._wait_mcp(time.time())
        check(1 <= time.time() - t0 < 3 and any(e["kind"] == "note" and "NEVERUP" in e["text"] for e in sess.events),
              "MCP не подключился — ждём до MCP_WAIT, заметка в ленте")
        old = os.path.join(mcp_dir, "srv1", "tool.json")
        sess.spec["mcp"] = ["srv1"]
        os.utime(old, (time.time() - 100, time.time() - 100))
        t0 = time.time()
        sess._wait_mcp(time.time())
        check(time.time() - t0 >= 1, "файлы прежнего запуска — не признак подключения")
    finally:
        sess.spec["mcp"], H.MCP_WAIT = keep_mcp, keep_wait
    sess.send("SLOW", "Orch")
    time.sleep(0.5)
    sess.cancel("владелец")
    snap = sess.wait(10)
    check(snap["state"] == "idle" and any(e["kind"] == "note" and "ходом" not in e["text"] for e in sess.events),
          "прерывание хода")
    tok = os.path.join(S.session_dir(sess.id), "home", S.TOKEN_FILE)
    check(os.path.exists(tok), "пока сессия открыта — файл входа есть")
    hub.shutdown()  # выход из AI Limits
    check(sess.state == "suspended" and not os.path.exists(tok), "выход: сессия приостановлена, файла входа нет")
    H.HUB = hub2 = H.Hub()  # новый запуск окна
    again = hub2.get(sess.id)
    check(again.state == "suspended" and [e["kind"] for e in again.events][:3] == ["user", "thought", "agent"],
          "после перезапуска: сессия и её лента — с диска")
    saved = [e for e in again.events if e["kind"] == "tool"]
    check(saved and saved[0].get("exit") == 0 and saved[0].get("output") and
          not any(e["kind"] == "tool_status" for e in again.events), "после перезапуска: ✓/✕, код и вывод команд — на месте")
    again.send("resume", "Orch")
    snap = again.wait(10)
    check(acp_reports("session/load")[-1]["session"] == "fake-acp-1" and snap["last_response"] == "echo: resume",
          "продолжение: session/load той же сессии agy")
    check(not any("REPLAY" in e["text"] for e in again.events), "повтор истории при load в ленту не попал")
    check(hub2.number(again) == 1 and hub2.by_account("a@example.com") == [again], "номер сессии у аккаунта")
    again.close("Orch")
    check(again.state == "closed" and hub2.number(again) == 0 and not os.path.exists(tok), "закрытие")
    again.rename("  Новое   название ")
    with open(os.path.join(S.session_dir(again.id), "session.json"), encoding="utf-8") as f:
        saved_title = json.load(f)["title"]
    check(again.info["title"] == "Новое название" and again.info["title_set"] and saved_title == "Новое название",
          "переименование владельцем: сохраняется в session.json")
    again.resume("владелец")
    check(again.state == "idle" and acp_reports("session/load")[-1]["session"] == "fake-acp-1"
          and acp_reports("session/load")[-1]["token_email"] == "a@example.com"
          and again.events[-1]["text"] == "сессия возобновлена",
          "«Возобновить» в том же запуске окна: вход записан заново, session/load без «Authentication required»")
    try:
        again.resume("владелец")
        check(False, "повторное «Возобновить» работающей сессии")
    except S.SessionError:
        check(True, "повторное «Возобновить» работающей сессии — отказ")
    again.close("Orch")
    again.send("after close", "Orch")  # как у тестировщика: close_session → send_message
    snap = again.wait(10)
    check(snap["state"] == "idle" and snap["last_response"] == "echo: after close"
          and acp_reports("session/load")[-1]["token_email"] == "a@example.com",
          "send_message после close_session — продолжает сессию (вход записан заново)")
    again.close("Orch")
    ex = lambda c: {"kind": "execute", "rawInput": {"command": c}}
    check(H.rule_allows(["command(git *)", "command(Get-Content *)"], ex("git status; Get-Content a | rg x")) is False
          and H.rule_allows(["command(git *)", "command(Get-Content *)", "command(rg *)"], ex("git status; Get-Content a | rg x"))
          and not H.rule_allows(["command(git *)"], ex("git status; Remove-Item -Recurse D:\\x"))
          and not H.rule_allows(["command(git *)"], ex("git push origin main"))
          and not H.rule_allows(["command(Get-Content *)"], ex("Get-Content $(Remove-Item x)"))
          and not H.rule_allows(["command(Remove-Item *)"], ex("Remove-Item D:\\other\\f.txt"), "D:\\work")
          and H.rule_allows(["command(Remove-Item *)"], ex("Remove-Item D:\\work\\f.txt"), "D:\\work"),
          "правила allow: составная — каждая часть под правило; опасное и скрытый код — никогда; удаление вне папки — нет")
    check(H.safe_command("git log --oneline -3; Get-Content a.txt | Select-String 'x|y' 2>&1")
          and H.safe_command("$c = Get-Content f; $c[3]") and H.safe_command("dotnet test -c Release")
          and not H.safe_command("Get-Content a > b") and not H.safe_command("rg --pre cat x")
          and not H.safe_command("git -c core.pager=x log") and not H.safe_command("for($i=0;$i -lt 3;$i++){ $c[$i] }")
          and not H.safe_command("git commit -m x") and not H.safe_command("Set-Content a b")
          and H.split_command("rg -n \"a;b|c\" f") == ["rg -n \"a;b|c\" f"]
          and H.inside(["x\\y.txt", "D:\\work\\z"], "D:\\work") and not H.inside(["..\\y"], "D:\\work")
          and H.dangerous("Stop-Service x") and H.dangerous("reg add HKCU\\x") and not H.dangerous("git status"),
          "безопасные команды (только чтение) и стоп-список")
    # кусок файла по строкам, как читает Codex (замечание оркестратора 02.12.2026): чтение, а не «скобки»
    check(H.safe_command("(Get-Content src\\Big.cs)[2280..2540]")
          and H.safe_command('(Get-Content -Encoding UTF8 "D:\\x y\\F.cs")[10..80] | Select-String foo')
          and H.safe_command("(gc a.txt)[5]")
          and H.rule_allows(["command(Get-Content *)"], ex("(Get-Content src\\Big.cs)[1..50]"))
          and not H.safe_command("(Get-Content $(Remove-Item x))[1..2]")
          and not H.safe_command("(Get-Content a.cs; Remove-Item b)[1..2]")
          and not H.safe_command("(Remove-Item a)[1..2]") and not H.safe_command("(Get-Content a.cs)[$i..3]")
          and not H.safe_command("(Get-Content a.cs)[1..2]; Set-Content b x"),
          "(Get-Content файл)[a..b] — чтение: «Авто» и правило Get-Content; подстановки и другие команды — нет")
    check(H.rule_allows(["command(dotnet *)"], {"kind": "execute", "rawInput": {"CommandLine": "dotnet build"}})
          and not H.rule_allows(["command(git)"], {"kind": "execute", "rawInput": {"CommandLine": "gitx"}})
          and H.rule_allows(["mcp(siemens-toolkit/*)"], {"name": "siemens-toolkit__tia_read"})
          and not H.rule_allows(["read_file(D:\\Work)"], {"kind": "read", "rawInput": {"AbsolutePath": "C:\\x"}}),
          "правила: команда со звёздочкой, точное начало, MCP, папка")
    # ревью 13.12.2026: разбор команд и границы папок
    import codex_sessions as C_
    import claude_sessions as CL_
    t0 = time.time()
    H.unwrap_reads("(Get-Content D:\\dir\\file" + "x" * 300 + ".py | Select-Object -First 10)")
    check(time.time() - t0 < 1 and H.unwrap_reads("$x = (gc 'a b.txt')[0]; $x") == "$x = gc 'a b.txt'; $x"
          and H.split_command("Remove-Item tmp\\a (Get-Content targets.txt)[0]") is None
          and not H.rule_allows(["command(Remove-Item tmp\\*)"], ex("Remove-Item tmp\\a (Get-Content targets.txt)[0]")),
          "(Get-Content …)[a..b]: без экспоненциального разбора; только в начале части команды")
    check(H.split_command('echo "`"" ; Set-Content pwn.txt 1 # "') is None
          and not H.rule_allows(["command(echo *)"], ex('echo hi # "\nSet-Content pwn.txt 1 # "'))
          and not H.safe_command('echo \\" ; Set-Content pwn.txt 1 ; echo \\"')
          and H.split_command('echo "a\\"" ; Set-Content x 1') is None
          and H.split_command("Write-Output data >$null.txt") is None
          and H.split_command("git status 2>&1 >$null") == ["git status 2>&1 >$null"]
          and H.split_command("git log --grep=fix#5") == ["git log --grep=fix#5"]
          and C_.inner_command('"echo" ; Set-Content pwn.txt 1 ; "echo"') == '"echo" ; Set-Content pwn.txt 1 ; "echo"'
          and C_.inner_command('"git status"') == "git status",
          "кавычки с `\" и \\\", комментарий #, >$null.txt, крайние кавычки разных частей — не одна безопасная команда")
    check(H.dangerous("Remove-Item D:\\repo_secret\\x", "D:\\repo") and H.dangerous("Remove-Item -Path:D:\\o\\x", "D:\\repo")
          and H.dangerous("Remove-Item \\Users\\x", "D:\\repo") and H.dangerous("Remove-Item $env:TEMP\\x", "D:\\repo")
          and not H.dangerous("Remove-Item tmp\\x.txt -Force", "D:\\repo")
          and not H.rule_allows(["read_file(D:\\repo)"], {"kind": "read", "rawInput": {"path": "D:\\repo_secret\\a"}})
          and H.rule_allows(["read_file(D:\\repo)"], {"kind": "read", "rawInput": {"path": "a.txt"}}, "D:\\repo")
          and not H.rule_allows(["read_file(D:\\repo)"], {"kind": "read", "rawInput": {"path": "..\\x\\a"}}, "D:\\repo")
          and H.rule_allows(["read_file(D:\\repo)"], CL_.tool_view("Glob", {"pattern": "**/*.py"})[1], "D:\\repo")
          and not H.rule_allows(["read_file(D:\\repo)"], CL_.tool_view("Glob", {"pattern": "D:/other/**"})[1], "D:\\repo")
          and not H.rule_allows(["read_file(D:\\repo)"], CL_.tool_view("Glob", {"pattern": "../x/*"})[1], "D:\\repo")
          and H.rule_allows(["read_file(D:\\repo)"], CL_.tool_view("Grep", {"pattern": "def x"})[1], "D:\\repo"),
          "границы папок: соседняя папка, -Path:, путь от корня, переменные; относительное — от папки сессии; Glob/Grep")
    # ревью 13.12.2026: сбой до запуска процесса — ошибка в ленте и «приостановлена», а не вечное «запускается»
    s3 = hub.start(H._ns(account="alpha", cwd=WORK), owner="Orch")
    s3.stop(suspend=True)
    real_cmd = S.agy_command

    def no_agy():
        raise S.SessionError("agy не найден (проверка)")
    S.agy_command = no_agy
    try:
        try:
            s3.send("hello", "Orch")
            failed = False
        except S.SessionError:
            failed = True
    finally:
        S.agy_command = real_cmd
    check(failed and s3.state == "suspended" and s3.events[-1]["kind"] == "error"
          and "проверка" in s3.events[-1]["text"], f"запуск не удался — ошибка в ленте, сессия приостановлена ({s3.state})")
    s3.close("Orch")
    # связка: пока пересылка будит проверяющего, wait_sessions не отпускает оркестратора
    import agent_links as LK
    st = {"a": "idle", "b": "suspended"}
    lk = LK.Links(types.SimpleNamespace(get=lambda sid: types.SimpleNamespace(id=sid, state=st[sid])))
    lk.loaded, lk.items = True, {"link-t": {"id": "link-t", "sessions": ["a", "b"], "state": "active", "expect": "b"}}
    a_ = types.SimpleNamespace(id="a")
    free = lk.busy(a_)
    lk.sending.add("link-t")
    held = lk.busy(a_)
    check(not free and held, "связка: пересылка ещё будит сессию — «работает»; без пересылки приостановленная — остановка")


def test_mcp_tools():
    H.HUB = H.Hub()
    r = call("initialize", {"protocolVersion": "2025-03-26"})["result"]
    check(r["protocolVersion"] == "2025-03-26" and r["serverInfo"]["name"] == "ai-limits", "initialize")
    check(M.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None, "уведомление — без ответа")
    names = [t["name"] for t in call("tools/list")["result"]["tools"]]
    check(names == ["catalog", "list_accounts", "get_limits", "list_models", "list_profiles", "save_profile",
                    "start_session", "send_message", "link_sessions", "unlink_sessions", "get_session",
                    "configure_session", "move_session", "answer_permission",
                    "cancel_turn", "close_session", "list_sessions", "wait_sessions", "orchestration_guide", "run_task"],
          "tools/list: 20 инструментов")
    # навык оркестратора (01.12.2026): промт orchestrate и инструмент orchestration_guide
    check("prompts" in r["capabilities"], "initialize: сервер объявляет промты")
    pr = call("prompts/list")["result"]["prompts"]
    check([x["name"] for x in pr] == ["orchestrate"] and pr[0]["arguments"][0]["name"] == "task", "prompts/list: orchestrate")
    msg = call("prompts/get", {"name": "orchestrate", "arguments": {"task": "Сверить README"}})["result"]["messages"]
    text = msg[0]["content"]["text"]
    check(msg[0]["role"] == "user" and "wait_sessions" in text and "get_limits" in text and text.endswith("Сверить README"),
          "prompts/get: правила координатора и задача")
    check("Ask the owner" in call("prompts/get", {"name": "orchestrate"})["result"]["messages"][0]["content"]["text"],
          "prompts/get без задачи")
    check(call("prompts/get", {"name": "nope"})["error"]["code"] == -32602, "неизвестный промт — ошибка")
    r_, guide = call("tools/call", {"name": "orchestration_guide", "arguments": {}})["result"], None
    check(not r_["isError"] and r_["content"][0]["text"].startswith("# Coordinating sub-agents"), "orchestration_guide")
    check("orchestration_guide" in r["instructions"] and "wait_sessions" in r["instructions"], "инструкции сервера — о навыке")
    M.LIMITS = None
    r, err = tool("get_limits")
    check(r["isError"] and "окно" in err, "get_limits без окна — ошибка")
    week = lambda used, seen=None: dict({"name": "Неделя", "used": used, "resets_at": "2026-12-01T10:00:00Z"},
                                        **({"seen": seen} if seen else {}))
    M.LIMITS = lambda: {"updated": "2026-11-29 12:00", "accounts": {
        "a@example.com": M.limits_entry({"plan": "PRO", "models": [week(70.0), {"name": "5 часов", "used": 10.0,
                                                                                 "resets_at": "x"}]}),
        "b@example.com": M.limits_entry({"plan": "PRO", "models": [week(20.0, "29.11 09:00")]})}}
    _, lim = tool("get_limits")
    check(lim["updated"] == "2026-11-29 12:00" and lim["most_left"] == "b"
          and lim["accounts"][0] == {"name": "Alpha", "agent": "agy", "state": "ok", "plan": "PRO",
                                     "week": {"used_percent": 70.0, "left_percent": 30.0,
                                              "resets_at": "2026-12-01T10:00:00Z"},
                                     "five_hours": {"used_percent": 10.0, "left_percent": 90.0, "resets_at": "x"},
                                     "open_sessions": 0}
          and lim["accounts"][1]["week"]["cached_at"] == "29.11 09:00", "get_limits: лимиты из окна, больше всего — b")
    check("@" not in json.dumps(lim), "get_limits: без email")
    _, lim = tool("get_limits", account="Alpha")
    check([a["name"] for a in lim["accounts"]] == ["Alpha"], "get_limits одного аккаунта")
    _, acc = tool("list_accounts")
    check(acc["accounts"][0]["limits"] == "week 30% left · five_hours 90% left", "list_accounts: остаток коротко")
    # аккаунт самого оркестратора (владелец 01.12.2026): аккаунт в его программе — пометка, не в most_left,
    # сессия на нём открывается с предупреждением
    base_limits = M.LIMITS
    M.LIMITS = lambda: dict(base_limits(), in_program={"b@example.com": "Antigravity"})

    def as_client(client, name, **args):
        r = M.handle({"jsonrpc": "2.0", "id": 999, "method": "tools/call",
                      "params": {"name": name, "arguments": args}}, client=client)["result"]
        return json.loads(r["content"][0]["text"])
    lim = as_client("antigravity-client", "get_limits")
    b_ = next(a for a in lim["accounts"] if a["name"] == "b")
    check(b_["in_program"] == "Antigravity" and b_["you_run_on_it"] == "likely" and lim["most_left"] == "Alpha"
          and "you_run_on_it" not in lim["accounts"][0], "get_limits: свой аккаунт помечен и не предложен")
    lim = as_client("codex-mcp-client", "get_limits")
    b_ = next(a for a in lim["accounts"] if a["name"] == "b")
    check(b_["in_program"] == "Antigravity" and "you_run_on_it" not in b_ and lim["most_left"] == "b",
          "get_limits: другой программе-клиенту — аккаунт agy не свой")
    acc = as_client("antigravity-client", "list_accounts")
    check(next(a for a in acc["accounts"] if a["name"] == "b").get("you_run_on_it") == "likely",
          "list_accounts: свой аккаунт помечен")
    st = as_client("antigravity-client", "start_session", account="b", cwd=WORK, title="own")
    check("shared" in st.get("warning", ""), "start_session на своём аккаунте — открыта с предупреждением")
    as_client("antigravity-client", "close_session", session=st["session"])
    st = as_client("antigravity-client", "start_session", account="Alpha", cwd=WORK, title="other")
    check("warning" not in st, "start_session на другом аккаунте — без предупреждения")
    as_client("antigravity-client", "close_session", session=st["session"])
    M.LIMITS = base_limits
    import orchestration as O_
    check("you_run_on_it" in O_.GUIDE and "agreement" in O_.GUIDE, "навык: свой аккаунт — только с согласия владельца")
    check(M.limits_entry(None) == {"state": "loading"}
          and M.limits_entry({"plan": "PRO", "verify": True, "models": []})["state"] == "logout"
          and M.limits_entry(RuntimeError("bad x@example.com token")) == {"state": "error", "error": "bad … token"}
          and M.limits_entry(S.cloud.Offline("net"))["state"] == "offline", "состояния: загрузка, LOGOUT, ошибка без email, офлайн")
    fe = M.limits_entry({"plan": "PRO", "models": [week(40.0)]}, {"Неделя": {"eta": 1796126400, "rate": 2.5, "before_reset": False}})
    check(fe["week"]["forecast"] == {"rate_percent_per_hour": 2.5, "runs_out_at": "2026-12-01T12:00:00Z", "before_reset": False}
          and "forecast" not in M.limits_entry({"plan": "PRO", "models": [week(40.0)]})["week"], "get_limits: прогноз окна")
    import orchestration as O
    check("list_models" in O.GUIDE and "forecast" in O.GUIDE and "before a piece of work and after" in O.GUIDE
          and "do not mix models" not in O.GUIDE, "навык: модель под задачу, прогноз, свои замеры расхода")
    m3 = O.GUIDE.split("## 3.", 1)[1]
    check(m3.index("First find out what you can choose from") < m3.index("artificialanalysis.ai")
          < m3.index("By default take a middle model on a medium level")
          < m3.index("Go lower") < m3.index("Go higher"),
          "навык: сначала узнать модели аккаунтов, по умолчанию — средняя модель на среднем уровне")
    _, cat = tool("catalog")
    check("max" not in cat["efforts"] and "list_models" in cat["models"], "catalog: уровни без max, модели — list_models")
    root = S.sessions_root()
    dirs = set(os.listdir(root)) if os.path.isdir(root) else set()
    n_new, n_hub = len(acp_reports("session/new")), len(H.HUB.all())
    _, lm = tool("list_models", account="b", refresh=True)
    check(lm["source"] == "asked agy now" and lm["account"] == "b" and len(acp_reports("session/new")) == n_new + 1
          and lm["models"][0] == {"model": "gemini-4-neon", "name": "Gemini 4 Neon",
                                  "levels": ["low", "medium", "high", "xhigh"]}
          and lm["models"][2]["note"] == "fixed thinking level", "list_models refresh: спросил agy (session/new)")
    check(lm["models"][1]["description"] == "d-gemini-4-carbon", "list_models agy: описание модели, если agy прислал")
    check(set(os.listdir(root)) == dirs and len(H.HUB.all()) == n_hub, "после опроса нет ни сессии, ни её папки с входом")
    _, lm = tool("list_models", account="b")
    check(lm["source"] == "last session" and lm["default"]["model"], "list_models: из запомненного, модель по умолчанию")
    r, err = tool("start_session", account="b", cwd=WORK, model="gemini-4-carbon", effort="xhigh")
    check(r["isError"] and "low, medium, high" in err, "уровня нет у модели — ошибка до открытия сессии")
    r, err = tool("run_task", account="b", cwd=WORK, prompt="x", model="gemini-9")
    check(r["isError"] and "gemini-4-neon" in err, "неизвестная модель — ошибка со списком моделей")
    check(len(H.HUB.all()) == n_hub, "после отказов сессий нет")
    os.environ["FAKE_AGY_SET"] = "work"  # у аккаунта b — другой набор моделей, gemini-4-neon нет
    try:
        n_conf = len(acp_reports("session/set_config_option"))
        _, lm = tool("list_models", account="b", refresh=True)
        check([m["model"] for m in lm["models"]] == ["gemini-4-hydrogen", "gemini-3.8-flash"]
              and lm["default"] == {"model": "gemini-4-hydrogen", "effort": "medium"}
              and len(acp_reports("session/set_config_option")) == n_conf,
              "опрос моделей без выбора модели; по умолчанию — модель agy, если своей у аккаунта нет")
        _, st = tool("start_session", account="b", cwd=WORK, title="W")
        check(st["state"] == "idle" and st["config"]["model"] == "gemini-4-hydrogen"
              and st["config"]["thought_level"] == "medium", "сессия без модели по умолчанию — на модели agy")
        check(any("оставлена модель agy gemini-4-hydrogen" in e["text"] for e in H.HUB.get(st["session"]).events),
              "в ленте — заметка о модели")
        tool("close_session", session=st["session"])
        r, err = tool("start_session", account="b", cwd=WORK, model="gemini-3.8-flash", effort="xhigh")
        check(r["isError"] and "low, medium, high" in err, "уровня нет у модели этого аккаунта — ошибка")
        _, lim = tool("get_limits", model="gemini-4-neon")
        check(lim["most_left"] == "Alpha" and [a["has_model"] for a in lim["accounts"]] == [True, False],
              "get_limits с моделью: больше всего — среди аккаунтов, где она есть")
        _, acc = tool("list_accounts")
        check(acc["accounts"][1]["model"] == "gemini-4-hydrogen", "list_accounts: модель, с которой откроется сессия")
    finally:
        os.environ.pop("FAKE_AGY_SET", None)
    check(call("tools/call", {"name": "nope"})["error"]["code"] == -32602, "неизвестный инструмент — ошибка")
    _, acc = tool("list_accounts")
    check([a["name"] for a in acc["accounts"]] == ["Alpha", "b"], "list_accounts: имена без email")
    _, st = tool("start_session", account="Alpha", cwd=WORK, title="T", prompt="hi", skills=["s1"])
    check(st["state"] == "idle" and st["last_response"] == "echo: hi" and st["number"] == 1, "start_session с первым сообщением")
    check(st["config"]["model"] == "gemini-4-neon" and st["config"]["thought_levels"], "start_session: config сессии")
    sid = st["session"]
    _, st = tool("send_message", session=sid, text="PERM Remove-Item x")
    check(st["state"] == "permission" and st["pending_permission"]["kind"] == "execute", "send_message: ждёт разрешения")
    _, st = tool("answer_permission", session=sid, allow=True)
    check(st["state"] == "idle" and st["last_response"] == "allowed", "answer_permission: разрешено оркестратором")
    _, st = tool("get_session", session=sid, events=3)
    check(len(st["events"]) == 3 and st["events"][-1]["kind"] == "agent", "get_session: последние события")
    # wait_sessions: ждать первую освободившуюся из нескольких (01.12.2026)
    _, slow = tool("start_session", account="Alpha", cwd=WORK, title="slow", prompt="SLOW", wait=False)
    _, fast = tool("start_session", account="b", cwd=WORK, title="fast", prompt="hi", wait=False)
    t0 = time.time()
    _, ws = tool("wait_sessions", sessions=[slow["session"], fast["session"]], timeout_s=20)
    check([x["session"] for x in ws["ready"]] == [fast["session"]] and ws["working"] == [slow["session"]]
          and ws["ready"][0]["last_response"] == "echo: hi" and time.time() - t0 < 10,
          "wait_sessions: вернулась ответившая, долгая — в working")
    t0 = time.time()
    _, ws = tool("wait_sessions", sessions=[slow["session"]], timeout_s=1)
    check(not ws["ready"] and "again" in ws["note"] and 0.9 < time.time() - t0 < 5, "wait_sessions: срок вышел — пусто")
    tool("cancel_turn", session=slow["session"])
    _, ws = tool("wait_sessions", sessions=[slow["session"]], timeout_s=10)
    check(ws["ready"] and ws["ready"][0]["state"] != "working", "wait_sessions: после прерывания — готова")
    r, err = tool("wait_sessions", sessions=["nope"])
    check(r["isError"], "wait_sessions: неизвестная сессия — ошибка")
    # рабочая папка на git worktree (владелец 02.12.2026)
    import subprocess as sp
    repo = os.path.join(TMP, "wtrepo")
    os.makedirs(os.path.join(repo, "sub"), exist_ok=True)
    g = lambda *a, cwd=repo: sp.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=cwd,
                                    capture_output=True, text=True).stdout.strip()
    g("init", "-q")
    write(os.path.join(repo, "sub", "a.txt"), "a")
    g("add", ".")
    g("commit", "-qm", "init")
    _, ws1 = tool("start_session", account="Alpha", cwd=os.path.join(repo, "sub"), title="Author One",
                  workspace="worktree", prompt="hi")
    wt = ws1["worktree"]
    s1 = H.HUB.get(ws1["session"])
    check(wt["branch"] == "ai/author-one" and wt["path"] == repo + ".worktrees" + os.sep + "author-one"
          and os.path.isfile(os.path.join(wt["path"], "sub", "a.txt")) and s1.spec["cwd"] == os.path.join(wt["path"], "sub")
          and wt["commits"] == 0 and wt["uncommitted"] == 0 and ws1["last_response"] == "echo: hi"
          and acp_reports("session/new")[-1]["cwd"] == os.path.join(wt["path"], "sub"),
          "workspace worktree: ветка ai/<название>, папка рядом с репозиторием, сессия — в той же подпапке")
    write(os.path.join(wt["path"], "sub", "b.txt"), "b")
    g("add", ".", cwd=wt["path"])
    g("commit", "-qm", "b", cwd=wt["path"])
    write(os.path.join(wt["path"], "sub", "c.txt"), "c")
    _, gs = tool("get_session", session=ws1["session"])
    check(gs["worktree"]["commits"] == 1 and gs["worktree"]["uncommitted"] == 1, "get_session: коммиты и несохранённые правки worktree")
    _, cl = tool("close_session", session=ws1["session"])
    check(cl["state"] == "closed" and "1 commit" in cl["worktree_note"] and "uncommitted" in cl["worktree_note"]
          and "ai/author-one" in cl["worktree_note"], "close_session: напоминание — что осталось в worktree и ветка")
    r, err = tool("close_session", session=ws1["session"], remove_worktree=True)
    check(r["isError"] and "несохранённых" in err and os.path.isdir(wt["path"]), "удалить worktree с несохранёнными правками — отказ")
    os.remove(os.path.join(wt["path"], "sub", "c.txt"))
    _, cl = tool("close_session", session=ws1["session"], remove_worktree=True)
    check(cl["worktree"]["removed"] and not os.path.isdir(wt["path"]) and "ai/author-one" in g("branch", "--list", "ai/*"),
          "remove_worktree: папка удалена, ветка осталась")
    _, ws2 = tool("start_session", account="Alpha", cwd=repo, title="Author One", workspace="worktree", base="HEAD")
    check(ws2["worktree"]["branch"] == "ai/author-one-2" and H.HUB.get(ws2["session"]).spec["cwd"] == ws2["worktree"]["path"],
          "второй worktree с тем же названием — ветка с номером")
    tool("close_session", session=ws2["session"], remove_worktree=True)
    # ревью 13.12.2026: кириллица в названии — транслитом; коммиты в detached HEAD не теряются при удалении
    import agent_worktree as W_
    _, ws3 = tool("start_session", account="Alpha", cwd=repo, title="Соня: сборка", workspace="worktree")
    p3, b3 = ws3["worktree"]["path"], ws3["worktree"]["branch"]
    g("checkout", "-q", "--detach", cwd=p3)
    write(os.path.join(p3, "d.txt"), "d")
    g("add", ".", cwd=p3)
    g("commit", "-qm", "d", cwd=p3)
    r, err = tool("close_session", session=ws3["session"], remove_worktree=True)
    kept = r["isError"] and "detached" in err and os.path.isdir(p3)
    g("checkout", "-q", "-B", b3, cwd=p3)
    _, cl3 = tool("close_session", session=ws3["session"], remove_worktree=True)
    check(b3 == "ai/sonya-sborka" and W_._slug("Збірка ґ") == "zbirka-g" and kept and cl3["worktree"]["removed"],
          f"worktree: транслит ({b3}); коммиты detached HEAD — отказ удалить, на ветке — удаляется")
    import tempfile
    nogit = tempfile.mkdtemp(prefix="ail-nogit-")  # вне репозитория AI Limits (TMP проверок лежит внутри него)
    n_sess = len(H.HUB.all())
    res = call("tools/call", {"name": "start_session", "arguments": {"account": "Alpha", "cwd": nogit,
                                                                     "workspace": "worktree"}})
    check("result" in res and res["result"]["isError"] and "git" in res["result"]["content"][0]["text"]
          and len(H.HUB.all()) == n_sess and not os.path.exists(nogit + ".worktrees"),
          f"workspace worktree вне git-репозитория — отказ, сессии нет ({res})")
    shutil.rmtree(nogit, ignore_errors=True)
    # связки сессий — цепочка без оркестратора (владелец 02.12.2026)
    _, au = tool("start_session", account="Alpha", cwd=WORK, title="author", prompt="write code")
    _, rv = tool("start_session", account="b", cwd=WORK, title="reviewer")
    pair = [au["session"], rv["session"]]
    _, lk = tool("link_sessions", sessions=pair, max_rounds=3, forward_now=True)
    check(lk["state"] == "active" and lk["sessions"] == pair and lk["until"] == "[approved]"
          and "wait_sessions" in lk["next"], "link_sessions: связка создана, в next — ждать через wait_sessions")
    _, ws = tool("wait_sessions", sessions=pair, timeout_s=30)
    ra, rr = H.HUB.get(pair[0]), H.HUB.get(pair[1])
    li = rr.snapshot()["link"]
    check(li["state"] == "done" and "[approved]" in li["reason"] and li["round"] == 2 and li["forwarded"] == 3
          and [(h["from"], h["to"]) for h in li["history"]] == [(pair[0], pair[1]), (pair[1], pair[0]), (pair[0], pair[1])]
          and rr.last_response == "[approved] looks good" and ra.last_response == "fixed 1" and len(ws["ready"]) == 2,
          f"связка: автор → проверяющий → автор → проверяющий, [approved] на 2-м круге, оркестратор разбужен один раз ({li})")
    fw = [e for e in rr.events if e["kind"] == "user" and e.get("who") == "связка"]
    check(len(fw) == 2 and fw[0]["text"].startswith("[AI Limits: the answer of session «author»")
          and "echo: write code" in fw[0]["text"] and "[approved]" in fw[0]["text"],
          "пересланное сообщение: шапка, ответ автора, подсказка про [approved]; в ленте — от «связка»")
    _, st = tool("send_message", session=pair[1], text="compare", include_answers=[pair[0]])
    check("--- Answer of session «author»" in st["last_response"] and "fixed 1" in st["last_response"],
          "send_message include_answers: ответ другой сессии вставил сервер")
    tool("link_sessions", sessions=pair)
    tool("send_message", session=pair[0], text="BLOCKME please", wait=False)  # задание до первой пересылки — можно
    tool("wait_sessions", sessions=pair, timeout_s=30)
    li = ra.snapshot()["link"]
    check(li["state"] == "stopped" and "[blocked]" in li["reason"], f"связка: [blocked] — остановлена ({li['reason']})")
    tool("link_sessions", sessions=pair, max_rounds=2)
    tool("send_message", session=pair[0], text="NEVERFIX task", wait=False)
    tool("wait_sessions", sessions=pair, timeout_s=30)
    li = ra.snapshot()["link"]
    check(li["state"] == "stopped" and "круги" in li["reason"] and li["round"] == 2,
          f"связка: кончились круги — остановлена, нужен оркестратор ({li['reason']})")
    tool("link_sessions", sessions=pair)
    tool("send_message", session=pair[0], text="SLOW", wait=False)
    _, ul = tool("unlink_sessions", link=pair[1])
    check(ul["state"] == "stopped" and "снята" in ul["reason"], "unlink_sessions: связка снята")
    tool("cancel_turn", session=pair[0])
    tool("link_sessions", sessions=pair)
    tool("send_message", session=pair[0], text="SLOW", wait=False)
    tool("cancel_turn", session=pair[0])
    li = ra.snapshot()["link"]
    check(li["state"] == "stopped" and "отмена" in li["reason"], "отмена хода в связке — связка остановлена")
    r, err = tool("link_sessions", sessions=[pair[0]])
    check(r["isError"] and "две" in err, "связка из одной сессии — отказ")
    tool("send_message", session=pair[1], text="SLOW", wait=False)  # проверяющий занят — пересланное ждёт в очереди
    tool("link_sessions", sessions=pair, forward_now=True)
    r, err = tool("link_sessions", sessions=pair)
    check(r["isError"] and "уже в связке" in err, "сессия уже в связке — отказ")
    for _ in range(50):
        if H.HUB.links.info(pair[0])["forwarded"]:
            break
        time.sleep(0.1)
    tool("send_message", session=pair[0], text="manual", wait=False)
    li = ra.snapshot()["link"]
    check(li["state"] == "stopped" and "ручное" in li["reason"],
          "своё сообщение в связанную сессию после пересылок — связка остановлена")
    tool("cancel_turn", session=pair[1])
    # проверяющий без процесса (suspended — перезапуск AI Limits) до первой пересылки — связка всё равно «работает»
    # (замечание оркестратора 02.12.2026), пересылка его возобновляет; без процесса тот, чьего ответа ждут, — будит
    tool("link_sessions", sessions=pair)
    tool("configure_session", session=pair[1], rules="read files with rg -n", allow=["command(rg *)"])
    check(rr.snapshot()["link"]["state"] == "active",
          "configure_session у связанной сессии (правила, allow) связку не останавливает")
    rr.stop(suspend=True)
    tool("send_message", session=pair[0], text="SLOW", wait=False)
    _, ws = tool("wait_sessions", sessions=pair, timeout_s=2)
    check(rr.state == "suspended" and not ws["ready"] and sorted(ws["working"]) == sorted(pair),
          f"связка: проверяющий suspended до первой пересылки — wait_sessions считает обе работающими ({ws})")
    ra.stop(suspend=True)
    _, ws = tool("wait_sessions", sessions=pair, timeout_s=5)
    check(pair[0] in [x["session"] for x in ws["ready"]] and ra.snapshot()["link"]["state"] == "active",
          f"связка: без процесса автор, чьего ответа ждут, — wait_sessions будит оркестратора ({ws})")
    tool("unlink_sessions", link=pair[0])
    tool("link_sessions", sessions=pair)
    rr.stop(suspend=True)
    tool("send_message", session=pair[0], text="write code", wait=False)
    _, ws = tool("wait_sessions", sessions=pair, timeout_s=30)
    li = rr.snapshot()["link"]
    check(li["state"] == "done" and "[approved]" in li["reason"] and rr.state == "idle",
          f"связка: пересылка возобновила проверяющего без процесса, связка дошла до [approved] ({li['reason']})")
    for s in pair:
        tool("close_session", session=s)
    # фоновые задачи MCP (новый протокол, только Claude Code; владелец 02.12.2026)
    meta = {M.META_CLIENT: {"name": "claude-code"}, M.META_CAPS: {"extensions": {M.TASKS_EXT: {}}}}
    d = M.handle({"jsonrpc": "2.0", "id": "d1", "method": "server/discover", "params": {"_meta": meta}})["result"]
    check(d["supportedVersions"] == [M.MODERN] and M.TASKS_EXT in d["capabilities"]["extensions"]
          and "wait_sessions" in d["instructions"], "server/discover от Claude Code: новый протокол и фоновые задачи")
    d = M.handle({"jsonrpc": "2.0", "id": "d2", "method": "server/discover",
                  "params": {"_meta": {M.META_CLIENT: {"name": "codex-mcp-client"}}}})
    check(d["error"]["code"] == -32601, "server/discover от Codex — «нет метода»: прежний протокол")
    wt = next(t for t in call("tools/list")["result"]["tools"] if t["name"] == "wait_sessions")
    check(wt["execution"] == {"taskSupport": "optional"}, "wait_sessions: объявлен как фоновая задача")
    _, slow2 = tool("start_session", account="Alpha", cwd=WORK, title="slow2", prompt="SLOW", wait=False)
    r = M.handle({"jsonrpc": "2.0", "id": 77, "method": "tools/call", "params": {
        "name": "wait_sessions", "arguments": {"sessions": [slow2["session"]]}, "_meta": meta}})["result"]
    tid = r["taskId"]
    check(r["resultType"] == "task" and r["status"] == "working" and r["pollIntervalMs"] > 0
          and "End your turn" in r["_meta"][M.AGENT_TASK]["modelImmediateResponse"],
          "wait_sessions с расширением tasks: сразу ответ-задача, модели — «закончи ход»")
    g = call("tasks/get", {"taskId": tid})["result"]
    check(g["status"] == "working" and "result" not in g, "tasks/get: пока работает — без результата")
    tool("cancel_turn", session=slow2["session"])
    for _ in range(50):
        g = call("tasks/get", {"taskId": tid})["result"]
        if g["status"] != "working":
            break
        time.sleep(0.2)
    body = json.loads(g["result"]["content"][0]["text"])
    check(g["status"] == "completed" and body["ready"][0]["session"] == slow2["session"]
          and body["ready"][0]["owner"] == "MCP" and not g["result"]["isError"],
          "tasks/get: сессия остановилась — completed с результатом wait_sessions")
    check(call("tasks/result", {"taskId": tid})["result"]["structuredContent"]["ready"]
          and tid in [t["taskId"] for t in call("tasks/list")["result"]["tasks"]], "tasks/result и tasks/list")
    tool("send_message", session=slow2["session"], text="SLOW", wait=False)
    r2 = M.handle({"jsonrpc": "2.0", "id": 78, "method": "tools/call", "params": {
        "name": "wait_sessions", "arguments": {"sessions": [slow2["session"]]}, "_meta": meta}})["result"]
    c = call("tasks/cancel", {"taskId": r2["taskId"]})["result"]
    check(c["status"] == "cancelled" and call("tasks/get", {"taskId": "nope"})["error"]["code"] == -32602,
          "tasks/cancel; неизвестная задача — ошибка")
    r3 = M.handle({"jsonrpc": "2.0", "id": 79, "method": "tools/call", "params": {
        "name": "wait_sessions", "arguments": {"sessions": ["nope"]}, "_meta": meta}})["result"]
    check(r3.get("isError") and "resultType" not in r3, "фоновое wait_sessions с неверной сессией — ошибка сразу")
    r4 = M.handle({"jsonrpc": "2.0", "id": 80, "method": "tools/call", "params": {
        "name": "wait_sessions", "arguments": {"sessions": [slow2["session"]], "timeout_s": 1},
        "_meta": {M.META_CLIENT: {"name": "claude-code"}}}})["result"]
    check("resultType" not in r4 and "again" in json.loads(r4["content"][0]["text"])["note"],
          "без расширения tasks в вызове (claude -p, SDK) — обычное ожидание")
    # подсказка, как ждать (владелец 02.12.2026: оркестратор ставил фоновый sleep): фон — только Claude Code
    r5 = M.handle({"jsonrpc": "2.0", "id": 81, "method": "tools/call", "params": {
        "name": "send_message", "arguments": {"session": slow2["session"], "text": "more", "wait": False},
        "_meta": meta}})["result"]["structuredContent"]
    _, r6 = tool("send_message", session=slow2["session"], text="more", wait=False)
    _, r7 = tool("get_session", session=slow2["session"])
    check(r5["next"] == M.WAIT_BG and "end your turn" in r5["next"] and "sleep" in r5["next"]
          and r6["next"] == M.WAIT_FG and "only in Claude Code" in r6["next"] and "note" not in r5
          and "next" not in r7 and "wait_sessions" in r7["note"],
          "send_message wait=false: в next — как ждать; фон — только с расширением tasks (Claude Code), иначе — "
          "повторять wait_sessions")
    check("Only in Claude Code" in M.INSTRUCTIONS and "Codex, Antigravity" in M.INSTRUCTIONS
          and "Claude Code only" in M.orchestration.GUIDE and "a background sleep in a shell is a timer too" in wt["description"],
          "инструкции, навык и описание wait_sessions: фон — только Claude Code, sleep — тоже таймер")
    tool("cancel_turn", session=slow2["session"])
    tool("close_session", session=slow2["session"])
    for x in (slow, fast):
        tool("close_session", session=x["session"])
    # move_session (владелец 01.12.2026): на другой аккаунт того же агента, разговор сохраняется (session/load)
    n_load = len(acp_reports("session/load"))
    acp_id = H.HUB.get(sid).info["acp_session"]
    _, mv = tool("move_session", session=sid, account="b")
    loads = acp_reports("session/load")[n_load:]
    check(mv["account"] == "b" and mv["state"] == "idle" and H.HUB.get(sid).info["email"] == "b@example.com"
          and [(x.get("session"), x.get("token_email")) for x in loads] == [(acp_id, "b@example.com")]
          and any("перенесена на аккаунт b" in e["text"] for e in H.HUB.get(sid).events),
          "move_session (agy): вход аккаунта b, разговор продолжен (session/load той же сессии)")
    _, st = tool("send_message", session=sid, text="after move")
    check(st["last_response"] == "echo: after move", "после переноса сессия отвечает")
    r, err = tool("move_session", session=sid, account="b")
    check(r["isError"] and "уже" in err, "move_session на тот же аккаунт — отказ")
    tool("send_message", session=sid, text="SLOW", wait=False)
    r, err = tool("move_session", session=sid, account="Alpha")
    check(r["isError"] and "работает" in err, "move_session, пока агент работает, — отказ")
    tool("cancel_turn", session=sid)
    tool("get_session", session=sid, wait_s=10)
    _, mv = tool("move_session", session=sid, account="Alpha")
    check(mv["account"] == "Alpha" and mv["state"] == "idle", "move_session обратно на Alpha")
    n_cfg = len(acp_reports("session/set_config_option"))
    _, st = tool("configure_session", session=sid, model="gemini-4-carbon", mode="plan", allow=["command(git *)"])
    check(st["config"]["model"] == "gemini-4-carbon" and st["config"]["mode"] == "plan"
          and H.HUB.get(sid).spec["allow"] == ["command(git *)"] and len(acp_reports("session/set_config_option")) == n_cfg
          and "со следующего" in H.HUB.get(sid).events[-1]["text"],
          "configure_session (agy): набор сохранён, агенту — со следующего сообщения")
    _, st = tool("send_message", session=sid, text="after cfg")
    time.sleep(0.3)
    rep = [(x["config"], x["value"]) for x in acp_reports("session/set_config_option")[n_cfg:]]
    check(rep == [("model", "gemini-4-carbon"), ("mode", "plan")] and st["last_response"].startswith("echo: [AI Limits")
          and "'plan' — read-only" in st["last_response"] and st["last_response"].endswith("after cfg")
          and H.HUB.get(sid).config()["model"] == "gemini-4-carbon" and H.HUB.get(sid).config()["thought_level"] == "medium",
          "agy: set_config_option перед ходом — модель и режим; уровень agy оставил свой (medium); агенту — заметка о режиме")
    check(st["config"]["mode_means"].startswith("read-only"), "снимок: config.mode_means — что значит режим")
    _, st = tool("send_message", session=sid, text="after note")
    check(st["last_response"] == "echo: after note", "заметка — один раз")
    _, st = tool("configure_session", session=sid, rules="Только чтение, ничего не меняй.")
    md = os.path.join(H.HUB.get(sid).home, ".gemini", "GEMINI.md")
    check(open(md, encoding="utf-8").read() == "Только чтение, ничего не меняй." and st["rules"].startswith("Только чтение")
          and "инструкции заменены" in H.HUB.get(sid).events[-1]["text"], "configure_session rules (agy): GEMINI.md сразу, rules в снимке")
    _, st = tool("send_message", session=sid, text="after rules")
    check('replaced with: "Только чтение, ничего не меняй."' in st["last_response"] and st["last_response"].endswith("after rules"),
          "agy: агенту — заметка с новыми инструкциями")
    _, st = tool("configure_session", session=sid, rules="")
    check("rules" not in st and "rules" not in H.HUB.get(sid).spec, "rules \"\" — инструкции сняты")
    _, st = tool("send_message", session=sid, text="after drop")
    check("withdrawn" in st["last_response"], "агенту — заметка: инструкции сняты")
    n_cfg = len(acp_reports("session/set_config_option"))
    tool("configure_session", session=sid, model="gemini-4-neon", effort="low")
    _, st = tool("send_message", session=sid, text="after cfg 2")
    rep = [(x["config"], x["value"]) for x in acp_reports("session/set_config_option")[n_cfg:]]
    check(rep == [("model", "gemini-4-neon"), ("thought_level", "low")] and st["config"]["thought_level"] == "low"
          and st["config"]["model"] == "gemini-4-neon", "agy: модель и уровень — по очереди, уровень после модели")
    for bad, words in (({"model": "gemini-4-carbon", "effort": "xhigh"}, "low, medium, high"), ({"model": "gemini-9"}, "gemini-4-neon"),
                       ({"effort": "ultra"}, "Codex"), ({"allow": ["unsandboxed(x)"]}, "unsandboxed"),
                       ({"mode": "yolo"}, "plan"), ({}, "нечего")):
        r, err = tool("configure_session", session=sid, **bad)
        check(r["isError"] and words in err, f"configure_session: отказ {bad or 'без полей'} — {err}")
    _, ls = tool("list_sessions")
    check([s["session"] for s in ls["sessions"]] == [sid],
          f"list_sessions: открытые ({[(s['title'], s['state']) for s in ls['sessions']]})")
    _, st = tool("close_session", session=sid)
    check(st["state"] == "closed" and tool("list_sessions")[1]["sessions"] == [], "close_session")
    check(len(tool("list_sessions", all=True)[1]["sessions"]) >= 1, "list_sessions all — и закрытые")
    _, res = tool("run_task", account="b", prompt="one shot", cwd=WORK)
    check(res["state"] == "closed" and res["response"] == "echo: one shot", "run_task: ответ, сессия закрыта")
    _, res = tool("run_task", account="b", prompt="PERM Remove-Item y", cwd=WORK, timeout_s=5)
    check(res["state"] == "permission", "run_task: ждёт разрешения — сессия остаётся открытой")
    tool("answer_permission", session=res["session"], allow=False)
    tool("close_session", session=res["session"])
    r, err = tool("start_session", account="Alpha")
    check(r["isError"] and "cwd" in err, "нет обязательного cwd — ошибка инструмента")
    r, err = tool("start_session", account="Alpha", cwd=WORK, skills=["nope"])
    check(r["isError"] and "s1" in err, "неизвестный навык — ошибка с подсказкой")
    r, err = tool("send_message", session="19990101-000000-0000", text="x")
    check(r["isError"], "неизвестная сессия — ошибка")
    gp = os.path.join(storage.APPDIR, "gui.json")
    gui = json.load(open(gp, encoding="utf-8"))
    json.dump(dict(gui, mcp_off=["b@example.com"]), open(gp, "w", encoding="utf-8"))
    try:
        _, acc = tool("list_accounts")
        check([a["name"] for a in acc["accounts"]] == ["Alpha"], "исключённый из MCP аккаунт оркестратору не виден")
        r, err = tool("start_session", account="b", cwd=WORK)
        check(r["isError"] and "исключил из MCP" in err, "на исключённом аккаунте сессию не открыть")
        r, err = tool("run_task", account="b@example.com", prompt="x", cwd=WORK)
        check(r["isError"] and "исключил из MCP" in err, "run_task — тоже")
        r, err = tool("list_models", account="b")
        check(r["isError"] and "исключил из MCP" in err, "list_models — тоже")
        _, lim = tool("get_limits")
        check([a["name"] for a in lim["accounts"]] == ["Alpha"] and lim["most_left"] == "Alpha",
              "get_limits: исключённого аккаунта нет")
        # «Новая сессия» владельцем в окне (03.12.2026): исключённый из MCP аккаунт владельцу доступен
        own = M.owner_start({"account": "b@example.com", "cwd": WORK, "title": "От владельца"}, "hello")
        snap = own.wait(10)
        check(own.info["owner"] == M.OWNER and snap["title"] == "От владельца" and snap["state"] == "idle"
              and snap["last_response"] == "echo: hello", f"owner_start: сессия владельца с заданием ({snap})")
        r, err = tool("send_message", session=own.id, text="x")
        check(r["isError"] and "исключил из MCP" in err, "сессия владельца на исключённом аккаунте оркестратору недоступна")
        # ревью 13.12.2026: и остальные инструменты с номером сессии
        bad = []
        for name, kw in (("get_session", {}), ("cancel_turn", {}), ("close_session", {}),
                         ("wait_sessions", {"sessions": [own.id], "timeout_s": 1})):
            r, err = tool(name, **dict({"session": own.id} if name != "wait_sessions" else {}, **kw))
            if not (r["isError"] and "исключил из MCP" in err):
                bad.append(name)
        _, lst = tool("list_sessions", all=True)
        if own.id in [s["session"] for s in lst["sessions"]]:
            bad.append("list_sessions")
        alpha = M.owner_start({"account": "Alpha", "cwd": WORK}, None)
        r, err = tool("send_message", session=alpha.id, text="x", include_answers=[own.id], wait=False)
        if not (r["isError"] and "исключил из MCP" in err):
            bad.append("include_answers")
        alpha.close(M.OWNER)
        check(not bad and own.state != "closed",
              f"get_session, cancel_turn, close_session, wait_sessions, list_sessions, include_answers — без "
              f"исключённых сессий (мимо: {bad})")
        own.close(M.OWNER)
    finally:
        json.dump(gui, open(gp, "w", encoding="utf-8"))
    own = M.owner_start({"account": "Alpha", "cwd": WORK}, None)
    _, ls = tool("list_sessions")
    mine = [s for s in ls["sessions"] if s["session"] == own.id]
    check(mine and mine[0]["owner"] == "owner" and mine[0]["mine"] is False,
          f"list_sessions: сессия владельца — owner «owner», не своя ({mine})")
    _, st = tool("send_message", session=own.id, text="from orchestrator", timeout_s=10)
    check(st.get("last_response") == "echo: from orchestrator", f"оркестратор ведёт сессию владельца ({st})")
    tool("close_session", session=own.id)
    check(own.info["owner"] == M.OWNER, "хозяин сессии не меняется, когда ею управляет оркестратор")


def post(url, body, origin=None, raw=None, headers=None, want_headers=False):
    req = urllib.request.Request(url, data=raw if raw is not None else json.dumps(body).encode(),
                                 headers=dict({"Content-Type": "application/json"}, **({"Origin": origin} if origin else {}),
                                              **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
            out = r.status, (json.loads(data) if data else None)
            return out + (dict(r.headers),) if want_headers else out
    except urllib.error.HTTPError as e:
        return (e.code, None, {}) if want_headers else (e.code, None)


def test_mcp_http():
    srv = M.McpHttpServer(0, "test-key").start()
    try:
        url = srv.url
        check(url.startswith("http://127.0.0.1:") and url.endswith("/mcp?key=test-key"), "ссылка: 127.0.0.1, /mcp, ключ")
        code, r = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        check(code == 200 and r["result"]["serverInfo"]["name"] == "ai-limits", "HTTP: initialize")
        check(post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"})[0] == 202, "уведомление — 202 без тела")
        code, r = post(url, [{"jsonrpc": "2.0", "id": 2, "method": "ping"}, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}])
        check(code == 200 and len(r) == 2, "пакет запросов")
        base = url.split("?")[0]
        check(post(base, {"jsonrpc": "2.0", "id": 4, "method": "ping"})[0] == 401, "без ключа — 401")
        check(post(base + "?key=wrong", {"jsonrpc": "2.0", "id": 4, "method": "ping"})[0] == 401, "неверный ключ — 401")
        req = urllib.request.Request(base, data=b'{"jsonrpc":"2.0","id":5,"method":"ping"}',
                                     headers={"Authorization": "Bearer test-key", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            check(resp.status == 200, "ключ в заголовке Authorization: Bearer")
        check(post(url, {"jsonrpc": "2.0", "id": 6, "method": "ping"}, origin="https://evil.example")[0] == 403,
              "страница с чужого сайта (Origin) — 403")
        check(post(url, {"jsonrpc": "2.0", "id": 7, "method": "ping"}, origin="http://localhost:3000")[0] == 200,
              "локальный Origin — можно")
        check(post(url.replace("/mcp", "/other"), {})[0] == 404, "другой путь — 404")
        check(post(url, None, raw=b"not json")[0] == 400, "не JSON — 400")
        # ревью 13.12.2026: JSON не-объект, отрицательная длина, соединение, открытое до остановки
        code, r = post(url, None, raw=b"123")
        check(code == 200 and r["error"]["code"] == -32600, f"JSON не объект — ошибка запроса, сервер жив ({code})")
        import http.client
        u = urllib.parse.urlsplit(url)
        hc = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
        hc.putrequest("POST", u.path + "?" + u.query)
        hc.putheader("Content-Length", "-5")
        hc.endheaders()
        neg = hc.getresponse().status
        hc.close()
        check(neg == 400, f"отрицательный Content-Length — 400, без зависания ({neg})")
        keep = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
        keep.request("POST", u.path + "?" + u.query, body=b'{"jsonrpc":"2.0","id":1,"method":"ping"}',
                     headers={"Content-Type": "application/json"})
        keep_first = keep.getresponse()
        keep_first.read()
        check(M._timeout({"timeout_s": 0}, 120) == 0 and M._timeout({}, 120) == 120, "timeout_s=0 — не ждать")
        try:
            urllib.request.urlopen(url, timeout=10)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check(code == 405, "GET (потока событий нет) — 405")
        code, r, hd = post(url, {"jsonrpc": "2.0", "id": 8, "method": "initialize",
                                 "params": {"clientInfo": {"name": "Orch-A"}}}, want_headers=True)
        msid = hd.get("Mcp-Session-Id")
        check(code == 200 and msid, "initialize выдаёт Mcp-Session-Id")
        code, r = post(url, {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                             "params": {"name": "run_task", "arguments": {"account": "b", "prompt": "via http",
                                                                         "cwd": WORK, "skills": ["s2"]}}},
                       headers={"Mcp-Session-Id": msid})
        res = json.loads(r["result"]["content"][0]["text"])
        check(res["response"] == "echo: via http" and skills_of(res["session"]) == ["s2"], "задача по ссылке")
        check(H.HUB.get(res["session"]).info["owner"] == "Orch-A", "кто запустил — имя клиента MCP")
        busy = M.McpHttpServer(srv.port, "other")
        try:
            busy.start()
            check(False, "занятый порт — ошибка")
        except OSError:
            check(True, "порт занят другим — OSError, чужой сервер не перехвачен")
    finally:
        srv.stop()
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=b"{}"), timeout=3)
        stopped = False
    except (urllib.error.URLError, ConnectionError):
        stopped = True
    check(stopped, "stop() — сервер больше не отвечает")
    try:  # соединение, открытое до остановки (keep-alive), — тоже отказ
        keep.request("POST", u.path + "?" + u.query, body=b'{"jsonrpc":"2.0","id":2,"method":"ping"}',
                     headers={"Content-Type": "application/json"})
        after = keep.getresponse().status
    except (OSError, http.client.HTTPException):
        after = "closed"
    keep.close()
    check(after in (503, "closed"), f"stop(): открытое соединение больше не обслуживается ({after})")
    i18n.set_lang("en")  # промт — на языке программы (владелец просил проверить)
    en = M.prompt("http://127.0.0.1:1/mcp?key=k")
    i18n.set_lang("uk")
    uk = M.prompt("http://127.0.0.1:1/mcp?key=k")
    i18n.set_lang("ru")
    check(en.startswith("Connect the MCP server") and uk.startswith("Підключи собі") and "http://127.0.0.1:1/mcp?key=k" in en + uk,
          "промт — на английском и украинском, если такой язык выбран")
    text = M.prompt("http://127.0.0.1:1/mcp?key=k")
    check(text.startswith("Подключи себе"), "промт — на русском, если выбран русский")
    check("http://127.0.0.1:1/mcp?key=k" in text and "--scope user" in text and "codex mcp add" in text
          and "agy mcp add" in text, "промт: ссылка и команды трёх программ")
    skill = text.split("```markdown\n", 1)[-1]
    check(all(p in text for p in ("~\\.claude\\skills\\ai-limits\\SKILL.md", "~\\.codex\\skills\\ai-limits\\SKILL.md",
                                  "~\\.gemini\\config\\skills\\ai-limits\\SKILL.md"))
          and skill.startswith("---\nname: ai-limits\ndescription: ") and "orchestration_guide" in skill
          and skill.rstrip().endswith("```") and "key=" not in skill and "```markdown" in en + uk
          and all("```" not in t.split("\n\n")[1] for t in (text, en, uk)),
          "промт: навык ai-limits — три папки, текст ссылкой на orchestration_guide, без ключа, на всех языках")


def test_window_and_sweep():
    info = S.start_window(S.parse(["start", "alpha", "--cwd", WORK, "--skill", "s1"]))
    for _ in range(100):
        if S.load_session(info["id"]).get("ended"):
            break
        time.sleep(0.1)
    st = S.load_session(info["id"])
    check(st["ended"] and not os.path.exists(os.path.join(S.session_dir(info["id"]), "home", S.TOKEN_FILE)),
          "окно agy: сессию закрыл поток, когда agy вышел; файла входа нет")
    check(last()["skills"] == ["s1"] and "-p" not in last()["argv"], "окно agy — интерактивный запуск с набором")
    prepared = S.open_session(S.parse(["run", "b", "x", "--cwd", WORK]), "run")
    sid = prepared[0]["id"]
    S._write_json(os.path.join(S.session_dir(sid), "session.json"), dict(prepared[0], pid=999999))  # процесс умер
    check(os.path.exists(os.path.join(prepared[1], S.TOKEN_FILE)), "брошенная сессия: файл входа остался")
    S.sweep()
    check(S.load_session(sid)["ended"] and not os.path.exists(os.path.join(prepared[1], S.TOKEN_FILE)),
          "sweep: брошенная сессия закрыта, файл входа удалён")


def jwt(**claims):
    import base64
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return enc({"alg": "none"}) + "." + enc(claims) + ".sig"


CX_RT = {"p": "rt_profile_secret_1234", "m": "rt_main_secret_5678"}


def cx_reports(method=None):
    p = os.environ["FAKE_CODEX_OUT"]
    rows = [json.loads(x) for x in open(p, encoding="utf-8").read().splitlines()] if os.path.exists(p) else []
    return [r for r in rows if method is None or r.get("method") == method]


def _until(pred, sec=10):
    for _ in range(int(sec * 10)):
        if pred():
            return True
        time.sleep(0.1)
    return False


def test_feedback_1205(sess):
    """Отзыв тулкита 05.12.2026: правила mcp у agy, аргументы и полный вывод в ленте, продолжение agy после отказа,
    stop_reason, deny(…)."""
    # правила mcp(...): имя agy «mcp_<сервер>_<инструмент>» и заголовок «Run …»; Claude Code — «сервер__инструмент»
    agy_t = {"kind": "other", "title": "Run mcp_siemens-toolkit_tia_read", "name": "mcp_siemens-toolkit_tia_read"}
    agy_title = {"kind": "other", "title": "Run mcp_siemens-toolkit_tia_read"}
    cc = {"kind": "mcp", "name": "siemens-toolkit__tia_read"}
    check(all(H.rule_allows([r], t) for r in ("mcp(siemens-toolkit/*)", "mcp(siemens-toolkit)", "mcp(siemens-toolkit/tia_*)",
                                              "mcp(*)") for t in (agy_t, agy_title, cc))
          and not any(H.rule_allows(["mcp(other/*)"], t) for t in (agy_t, agy_title, cc))
          and not H.rule_allows(["mcp(siemens-toolkit/plcsim_*)"], agy_t)
          and not H.rule_allows(["mcp(*)"], {"kind": "execute", "title": "Run mcp_x_y", "rawInput": {"command": "mcp_x_y"}}),
          "mcp(сервер/*) и mcp(сервер) — у agy, Claude Code; чужой сервер и команда — нет")
    # agy с 08.12.2026: call_mcp_tool, kind execute, rawInput {ServerName, ToolName, Arguments}
    new = {"name": "call_mcp_tool", "kind": "execute", "title": "MCP Tool tia_read",
           "rawInput": {"ServerName": "siemens-toolkit", "ToolName": "tia_read", "Arguments": {"tool": "x"}}}
    check(all(H.rule_allows([r], new) for r in ("mcp(siemens-toolkit/*)", "mcp(siemens-toolkit)",
                                                "mcp(siemens-toolkit/tia_*)", "mcp(*)"))
          and not H.rule_allows(["mcp(other/*)"], new) and not H.rule_allows(["mcp(siemens-toolkit/plcsim_*)"], new)
          and not H.rule_allows(["command(*)"], new)
          and H.rule_denies(["deny(mcp(siemens-toolkit/tia_*))"], new)
          and H.mcp_call(new) == ("siemens-toolkit", "tia_read", {"tool": "x"}),
          "mcp(...) — и для call_mcp_tool нового agy (kind execute)")
    # deny(...)
    rm = {"kind": "execute", "rawInput": {"command": "Remove-Item x"}}
    sub = {"kind": "execute", "rawInput": {"command": "Write-Output $(Get-Date)"}}
    check(H.rule_denies(["deny(command(Remove-Item *))"], rm) and H.rule_denies(["deny(command(*))"], sub)
          and not H.rule_allows(["command(Remove-Item *)", "deny(command(Remove-Item *))"], rm)
          and not H.rule_denies(["deny(*)"], rm) and H.deny_rest(["mcp(x/*)", "deny(*)"]) and not H.deny_rest(["mcp(x/*)"]),
          "deny(правило) — и для неразбираемых команд, сильнее allow; deny(*) — отдельно (после правил и режима)")
    for bad in ("deny(rm -rf)", "deny()"):
        try:
            S.check_rules([bad])
            check(False, f"{bad} — ошибка")
        except S.SessionError:
            pass
    S.check_rules(["deny(*)", "deny(command(*))"])
    check(True, "deny(…): внутри правило или *")

    keep = list(sess.spec.get("allow") or [])
    try:
        # вызов MCP: правило mcp(srv-x/*), аргументы в ленте, длинный вывод — начало и конец, полный — файлом
        sess.spec["allow"] = ["mcp(srv-x/*)"]
        sess.send("MCPCALL", "Orch")
        _until(lambda: sess.state == "idle" and sess.last_response == "allowed")
        ev = next(e for e in reversed(sess.events) if e["kind"] == "tool")
        perm = next(e for e in reversed(sess.events) if e["kind"] == "permission")
        full = open(ev.get("output_file") or "nul", encoding="utf-8").read() if ev.get("output_file") else ""
        check(perm.get("who") == "правило" and '"tool": "t1"' in (ev.get("args") or "")
              and ev.get("output") == "m0\nm1\n…\nm27\nm28\nm29" and full == "\n".join(f"m{i}" for i in range(30)),
              "MCP agy: правило сработало, аргументы в ленте, полный вывод — файлом")
        snap = sess.snapshot(events=3)
        check(snap["events_file"].endswith("events.jsonl") and any("output_file" in e for e in snap["events"]),
              "get_session: путь журнала и output_file в событиях")

        # отказ без ответа (как настоящий agy): AI Limits просит продолжить с причиной, один раз
        sess.spec["allow"] = []
        sess.send("PERM QUIET Get-Date", "Orch")
        _until(lambda: sess.state == "permission")
        sess.answer(False, "Orch", "no terminal in this run")
        _until(lambda: sess.state == "idle" and sess.last_response.startswith("echo: [AI Limits]"))
        nudge = [e for e in sess.events if e["kind"] == "user" and e.get("who") == "AI Limits"]
        rej = next(e for e in reversed(sess.events) if e["kind"] == "permission" and e.get("decision") == "reject")
        check(nudge and "no terminal in this run" in nudge[-1]["text"] and "Get-Date" in nudge[-1]["text"]
              and rej.get("reason") == "no terminal in this run" and "stop_reason" not in sess.snapshot()
              and any(e["kind"] == "note" and "после отказа" in e["text"] for e in sess.events),
              "agy остановился после отказа — AI Limits попросил продолжить (с причиной)")

        # ревью 13.12.2026: вступление до отказа («Let me check.») — не ответ, подтолкнуть всё равно
        n_before = len([e for e in sess.events if e["kind"] == "user" and e.get("who") == "AI Limits"])
        sess.send("PERM QUIET PREAMBLE Get-Date", "Orch")
        _until(lambda: sess.state == "permission")
        sess.answer(False, "Orch", "no")
        _until(lambda: sess.state == "idle" and sess.last_response.startswith("echo: [AI Limits]"))
        check(len([e for e in sess.events if e["kind"] == "user" and e.get("who") == "AI Limits"]) == n_before + 1,
              "текст до отказа — не ответ: AI Limits всё равно попросил продолжить")

        # подталкивание выключено — ход кончился на отказе: stop_reason
        sess.NUDGE_AFTER_REJECT = False
        n0 = len([e for e in sess.events if e["kind"] == "user" and e.get("who") == "AI Limits"])
        sess.send("PERM QUIET Get-Date", "Orch")
        _until(lambda: sess.state == "permission")
        sess.answer(False, "владелец")
        _until(lambda: sess.state == "idle")
        snap = sess.snapshot()
        check(snap.get("stop_reason") == "permission_rejected" and snap["last_response"] == ""
              and len([e for e in sess.events if e["kind"] == "user" and e.get("who") == "AI Limits"]) == n0,
              f"ход кончился на отказе без ответа — stop_reason permission_rejected "
              f"({snap.get('stop_reason')}, {snap['last_response']!r})")
        sess.send("hello again", "Orch")
        _until(lambda: sess.state == "idle" and sess.last_response == "echo: hello again")
        check("stop_reason" not in sess.snapshot(), "новое сообщение — stop_reason снят")
        del sess.NUDGE_AFTER_REJECT

        # deny(...) — отказ без вопроса; deny(*) — всё, что не разрешено
        sess.spec["allow"] = ["deny(command(Remove-Item *))"]
        sess.send("PERM Remove-Item x", "Orch")
        _until(lambda: sess.state == "idle" and sess.last_response == "denied")
        perm = next(e for e in reversed(sess.events) if e["kind"] == "permission")
        check(perm.get("decision") == "reject" and perm.get("who") == "правило"
              and acp_reports("permission_answer")[-1]["outcome"] == {"outcome": "selected", "optionId": "deny"},
              "deny(command(Remove-Item *)) — отклонено без вопроса")
        sess.spec["allow"] = ["command(git *)", "deny(*)"]
        sess.send("PERM git status", "Orch")
        _until(lambda: sess.state == "idle" and sess.last_response == "allowed")
        ok_git = sess.last_response == "allowed"
        sess.send("PERM Get-Date", "Orch")
        _until(lambda: sess.state == "idle" and sess.last_response == "denied")
        check(ok_git and sess.last_response == "denied" and sess.state == "idle",
              "deny(*): разрешённое правилом — да, остальное — отказ без вопроса")
    finally:
        sess.spec["allow"] = keep
        sess.__dict__.pop("NUDGE_AFTER_REJECT", None)


def test_codex():
    """Сессии Codex (codex app-server): аккаунты ChatGPT, вход только access-токеном, набор, ход, разрешения,
    прерывание, новый токен по просьбе Codex, аккаунт самого Codex, модели, продолжение после «перезапуска»."""
    import accounts as A
    import cloud
    import codex_sessions as C
    exp = int(time.time()) + 9 * 86400
    plan = {"https://api.openai.com/auth": {"chatgpt_plan_type": "plus"}}
    main_tok = jwt(exp=exp, n="main", **plan)
    write(storage.CODEX_AUTH, json.dumps({"tokens": {"access_token": main_tok, "account_id": "acc-main",
                                                     "id_token": jwt(email="m@example.com"),
                                                     "refresh_token": CX_RT["m"]}}))
    main_before = open(storage.CODEX_AUTH, "rb").read()
    prof = {"kind": "chatgpt", "email": "p@example.com", "dir": "chatgpt-test"}
    A.save_profiles([prof])
    os.makedirs(os.path.join(A.profiles_dir(), "chatgpt-test"), exist_ok=True)
    prof_tok = jwt(exp=exp, n="prof", **plan)
    A.write_secret(prof, {"tokens": {"access_token": prof_tok, "account_id": "acc-prof",
                                     "id_token": jwt(email="p@example.com"), "refresh_token": CX_RT["p"]}})
    real_codex = os.path.dirname(storage.CODEX_AUTH)
    write(os.path.join(real_codex, "config.toml"),
          '[mcp_servers.cx1]\ncommand = "cx.exe"\nargs = ["-a"]\nenv = { "K" = "%s" }\nstartup_timeout_sec = 20\n\n'
          '[mcp_servers.ai-limits]\nurl = "http://127.0.0.1:1/mcp"\n' % MCP_SECRET)
    skill(os.path.join(real_codex, "skills"), "cs1", "codex skill")
    write(os.path.join(real_codex, "skills", "cs2", "SKILL.md"), "\ufeff---\nname: cs2\ndescription: with BOM\n---\n")
    os.makedirs(os.path.join(real_codex, "skills", ".system", "x"))
    os.environ.update(CODEX_EXE=os.path.join(HERE, "fake_codex_app.py"), FAKE_CODEX_OUT=os.path.join(TMP, "codex.jsonl"))
    H.HUB = H.Hub()
    M.LIMITS = None

    accs = {a["name"]: a for a in C.accounts()}
    check(set(accs) == {"p", "m"} and accs["p"]["key"] == "codex:p@example.com" and accs["p"]["profile"]
          and accs["m"]["in_codex"] and accs["m"]["profile"] is None, "аккаунты ChatGPT: профиль и аккаунт Codex")
    _, cat = tool("catalog")
    check([s["name"] for s in cat["codex"]["skills"]] == ["cs1", "cs2"] and [m["name"] for m in cat["codex"]["mcp"]] == ["cx1"]
          and "ultra" in cat["codex"]["efforts"], "catalog: навыки и MCP Codex владельца (без ai-limits)")
    _, acc = tool("list_accounts")
    check([(a["name"], a["agent"]) for a in acc["accounts"]] == [("Alpha", "agy"), ("b", "agy"), ("p", "codex"),
                                                                 ("m", "codex")], "list_accounts: agy и codex")

    _, st = tool("start_session", account="p", cwd=WORK, title="CX", prompt="hi", skills=["cs1"], mcp=["cx1"],
                 allow=["command(git)"], rules="be brief")
    sid = st["session"]
    check(st["state"] == "idle" and st["last_response"] == "echo: hi" and st["agent"] == "codex" and st["number"] == 1
          and st["config"] == {"model": "gpt-6.1-terra", "thought_level": "medium", "mode": "auto",
                               "thought_levels": ["low", "medium", "high", "xhigh", "max", "ultra", "persistent"],
                               "mode_means": C.MODE_TEXT["auto"]} and st["rules"] == "be brief",
          "сессия Codex: ответ, модель по умолчанию, уровень medium, режим по умолчанию auto; rules в снимке")
    login = cx_reports("account/login/start")[-1]
    check(login["type"] == "chatgptAuthTokens" and login["token"] == prof_tok[-6:] and login["account"] == "acc-prof"
          and "refreshToken" not in " ".join(login["keys"]) and not cx_reports() == [] and
          not any(r.get("error") for r in cx_reports()), "вход только access-токеном профиля; без поля jsonrpc")
    ts = cx_reports("thread/start")[-1]
    check(ts["approvalPolicy"] == "untrusted" and ts["sandbox"] == "workspace-write" and ts["cwd"] == WORK
          and ts["developerInstructions"] == "be brief" and cx_reports("turn/start")[-1]["effort"] == "medium",
          "thread/start: папка, режим, инструкции; ход — уровень medium")
    home = os.path.join(S.session_dir(sid), "home")
    conf = open(os.path.join(home, "config.toml"), encoding="utf-8").read()
    check('[mcp_servers."cx1"]' in conf and "ai-limits" not in conf and os.path.isfile(os.path.join(home, "skills", "cs1", "SKILL.md"))
          and not os.path.exists(os.path.join(home, "auth.json")), "CODEX_HOME: выбранные MCP и навык, файла входа нет")
    import tomllib
    check(tomllib.loads(conf)["mcp_servers"]["cx1"] == {"command": "cx.exe", "args": ["-a"], "env": {"K": MCP_SECRET},
                                                        "startup_timeout_sec": 20}, "config.toml читается как TOML")
    dump = "".join(open(os.path.join(r, f), encoding="utf-8", errors="ignore").read()
                   for r, _, fs in os.walk(S.session_dir(sid)) for f in fs)
    check(CX_RT["p"] not in dump and prof_tok not in dump, "в папке сессии нет ни refresh-, ни access-токена")
    sess = H.HUB.get(sid)
    check([e["kind"] for e in sess.events] == ["user", "thought", "agent"], "лента: сообщение, размышление, ответ")

    _, st = tool("send_message", session=sid, text="PERM git status")
    ev = next(e for e in reversed(sess.events) if e["kind"] == "tool")
    check(st["last_response"] == "allowed" and ev["text"] == "git status" and ev["exit"] == 0
          and ev["output"] == "line A\nline B of git status" and cx_reports("approval")[-1]["decision"] == "accept",
          "правило command(git) — разрешено само (команда без pwsh); код и вывод")
    _, st = tool("send_message", session=sid, text="PERM Remove-Item x")
    check(st["state"] == "permission" and st["pending_permission"]["title"] == "Remove-Item x", "нет правила — ждёт решения")
    _, st = tool("answer_permission", session=sid, allow=False)
    check(st["last_response"] == "denied" and cx_reports("approval")[-1]["decision"] == "decline", "отказ дошёл до Codex")
    keep_allow = list(sess.spec.get("allow") or [])
    sess.spec["allow"] = keep_allow + ["deny(command(Remove-Item *))"]
    _, st = tool("send_message", session=sid, text="PERM Remove-Item x")
    perm = next(e for e in reversed(sess.events) if e["kind"] == "permission")
    check(st["last_response"] == "denied" and cx_reports("approval")[-1]["decision"] == "decline"
          and perm.get("who") == "правило" and perm.get("decision") == "reject", "Codex: deny(…) — отказ без вопроса")
    sess.spec["allow"] = keep_allow
    _, st = tool("send_message", session=sid, text="EDIT D:\\x.txt")
    check(st["state"] == "permission" and "x.txt" in st["pending_permission"]["title"], "правка файла — ждёт решения")
    sess.answer(True, "владелец")
    sess.wait(10)
    check(cx_reports("approval")[-1] == dict(cx_reports("approval")[-1], kind="edit", decision="accept")
          and sess.last_response == "allowed", "разрешение владельца на правку")
    # два запроса разрешения сразу (Codex запускает команды параллельно): второй ждёт в очереди, а не затирает первый
    sent, real_send = [], sess._send
    sess._send = sent.append
    sess.turn = {"rid": -1, "who": "t", "text": [], "id": None}
    try:
        for rid, c in ((901, "Remove-Item a"), (902, "Remove-Item b")):
            sess._on_request(rid, "item/commandExecution/requestApproval", {"command": c})
        st = sess.snapshot()
        check(st["state"] == "permission" and st["pending_permission"]["title"] == "Remove-Item a"
              and st["pending_permission"].get("more") == 1 and not sent, "два запроса сразу: первый ждёт, второй в очереди")
        sess.answer(True, "Orch")
        st = sess.snapshot()
        check(st["state"] == "permission" and st["pending_permission"]["title"] == "Remove-Item b"
              and "more" not in st["pending_permission"] and [m["id"] for m in sent] == [901],
              "ответ на первый — второй стал ожидающим")
        sess.answer(False, "владелец")
        check(sess.snapshot()["state"] == "working" and [m["id"] for m in sent] == [901, 902]
              and sent[1]["result"]["decision"] == "decline", "ответ на второй — агент снова работает")
        for rid, c in ((903, "Remove-Item c"), (904, "Remove-Item d")):
            sess._on_request(rid, "item/commandExecution/requestApproval", {"command": c})
        del sent[:]
        ps = sess._drop_asks()
        check([p["rid"] for p in ps] == [903, 904] and sess.pending is None and not sess.asks,
              "прерывание хода забирает и ожидающий, и очередь")
        # ревью 13.12.2026: агент прислал следующий запрос, пока ответ на прежний ещё отправлялся
        sess._set_state("working")
        sess._on_request(905, "item/commandExecution/requestApproval", {"command": "Remove-Item e"})

        def send_and_ask(m):
            sent.append(m)
            if m.get("id") == 905:
                sess._on_request(906, "item/commandExecution/requestApproval", {"command": "Remove-Item f"})
        sess._send = send_and_ask
        sess.answer(True, "Orch")
        st = sess.snapshot()
        check(st["state"] == "permission" and st["pending_permission"]["title"] == "Remove-Item f"
              and [m["id"] for m in sent if "id" in m] == [905], f"запрос во время ответа — ждёт решения ({st['state']})")
        try:
            sess.answer(True, "Orch")
            sess.answer(True, "владелец")
            twice = True
        except S.SessionError:
            twice = False
        check(not twice and [m["id"] for m in sent if "id" in m] == [905, 906], "второй ответ на тот же запрос — ошибка")
    finally:
        sess._send, sess.turn = real_send, None
        sess.pending, sess.asks = None, []
        sess._set_state("idle")
    sess.send("SLOW", "Orch")
    for _ in range(50):
        if sess.turn and sess.turn.get("id"):
            break
        time.sleep(0.1)
    tool("cancel_turn", session=sid)
    check(sess.wait(10)["state"] == "idle" and any(e["kind"] == "note" and e["text"] == "ход прерван" for e in sess.events),
          "прерывание хода (turn/interrupt)")
    new_tok = jwt(exp=exp + 99, n="prof2", **plan)
    calls = []

    def fake_refresh(profile, data):
        calls.append(profile["email"])
        t = dict(data["tokens"], access_token=new_tok, refresh_token="rt_profile_secret_new")
        A.write_secret(profile, dict(data, tokens=t))
        return t
    real_refresh, cloud._codex_refresh = cloud._codex_refresh, fake_refresh
    try:
        _, st = tool("send_message", session=sid, text="REFRESH")
    finally:
        cloud._codex_refresh = real_refresh
    rf = cx_reports("refresh")[-1]
    check(st["last_response"] == "refreshed" and rf["changed"] and rf["got"] == new_tok[-6:] and calls == ["p@example.com"]
          and any(e["kind"] == "note" and "токен" in e["text"] for e in sess.events),
          "401 → Codex просит токен: AI Limits обновляет вход профиля и отдаёт новый access-токен")
    _, st = tool("send_message", session=sid, text="FAIL")
    check(st["state"] == "error" and "500" in sess.events[-1]["text"], "ход не удался — ошибка в ленте")
    n_ts = len(cx_reports("turn/start"))
    _, st = tool("configure_session", session=sid, model="gpt-6-luna", effort="high", mode="plan")
    check(st["config"]["model"] == "gpt-6-luna" and st["config"]["thought_level"] == "high"
          and len(cx_reports("turn/start")) == n_ts, "configure_session (Codex): сохранено, без хода")
    _, st = tool("send_message", session=sid, text="cfg")
    ts = cx_reports("turn/start")[-1]
    check(ts["model"] == "gpt-6-luna" and ts["effort"] == "high" and ts["sandbox"] == {"type": "readOnly"}
          and "'plan' — read-only sandbox" in st["last_response"] and st["last_response"].endswith("cfg"),
          "Codex: модель, уровень и песочница plan — в следующем ходе; агенту — заметка о режиме")
    _, st = tool("send_message", session=sid, text="cfg2")
    ts = cx_reports("turn/start")[-1]
    check(ts["model"] == "gpt-6-luna" and ts["effort"] == "high" and ts["sandbox"] is None, "и дальше — те же (песочница — один раз)")
    r, err = tool("configure_session", session=sid, effort="ultra")
    check(r["isError"] and "ultra" in err, f"у gpt-6-luna нет ultra — отказ ({err})")
    tool("configure_session", session=sid, mode="default")
    tool("send_message", session=sid, text="cfg3")
    check(cx_reports("turn/start")[-1]["sandbox"] == {"type": "workspaceWrite"}, "режим default — песочница снова на запись")
    n_res = len(cx_reports("thread/resume"))
    _, st = tool("configure_session", session=sid, rules="Исправь находки сам.")
    check(len(cx_reports("thread/resume")) == n_res and st["rules"] == "Исправь находки сам.",
          "configure_session rules (Codex): без перезапуска до сообщения")
    _, st = tool("send_message", session=sid, text="fix")
    res = cx_reports("thread/resume")
    check(len(res) == n_res + 1 and res[-1]["developerInstructions"] == "Исправь находки сам."
          and res[-1]["sandbox"] == "workspace-write" and 'replaced with: "Исправь находки сам."' in st["last_response"]
          and st["last_response"].endswith("fix") and any(e["kind"] == "note" and "новыми инструкциями" in e["text"]
                                                          for e in sess.events),
          "Codex: новые инструкции — перезапуск с thread/resume, агенту — заметка")
    _, st = tool("send_message", session=sid, text="fix2")
    check(len(cx_reports("thread/resume")) == n_res + 1 and st["last_response"] == "echo: fix2", "дальше без перезапуска и заметки")
    n_ts = len(cx_reports("turn/start"))
    _, st = tool("send_message", session=sid, text="/compact")
    check(st["state"] == "idle" and len(cx_reports("thread/compact/start")) == 1
          and len(cx_reports("turn/start")) == n_ts and any(e["kind"] == "note" and "сжат" in e["text"] for e in sess.events),
          "Codex: «/compact» — запрос thread/compact/start, ход сжатия, заметка в ленте")

    _, st2 = tool("start_session", account="m", cwd=WORK, prompt="hello")
    check(st2["last_response"] == "echo: hello" and cx_reports("account/login/start")[-1]["token"] == main_tok[-6:]
          and open(storage.CODEX_AUTH, "rb").read() == main_before, "аккаунт Codex: его вход только читается")
    _, st3 = tool("start_session", account="p", cwd=WORK, prompt="two")
    check(st3["number"] == 2 and H.HUB.number(H.HUB.get(st2["session"])) == 1, "номера сессий — по аккаунту ChatGPT")
    thread = H.HUB.get(st3["session"]).info["thread"]
    n_res = len(cx_reports("thread/resume"))
    _, mv = tool("move_session", session=st3["session"], account="m")
    res = cx_reports("thread/resume")[n_res:]
    check(mv["account"] == "m" and [x.get("threadId") for x in res] == [thread]
          and cx_reports("account/login/start")[-1]["token"] == main_tok[-6:],
          "move_session (Codex): вход аккаунта m, тот же разговор (thread/resume)")
    _, st = tool("send_message", session=st3["session"], text="moved")
    check(st["last_response"] == "echo: moved", "Codex после переноса отвечает")
    r, err = tool("move_session", session=st3["session"], account="Alpha")
    check(r["isError"] and "того же агента" in err, "move_session на аккаунт другого агента — отказ")
    _, mv = tool("move_session", session=st3["session"], account="p")
    check(mv["account"] == "p", "move_session (Codex) обратно на p")

    _, lm = tool("list_models", account="m")
    check(len({m["description"] for m in lm["modes"]}) == 4 and "AI Limits" in lm["modes"][2]["description"],
          "режимы Codex — у каждого своё описание (тестировщик)")
    check(lm["agent"] == "codex" and lm["source"] == "last session" and [m["model"] for m in lm["models"]] == [
        "gpt-6.1-terra", "gpt-6-luna"] and lm["default"] == {"model": "gpt-6.1-terra", "effort": "medium"},
          "list_models Codex: из сессии, скрытые модели не показаны")
    check(lm["models"][1].get("description") == "Fast and affordable model for easier tasks."
          and "description" not in lm["models"][0], "list_models Codex: описание модели от Codex, нет — нет поля")
    root, n_login = S.sessions_root(), len(cx_reports("account/login/start"))
    dirs = set(os.listdir(root))
    _, lm = tool("list_models", account="p", refresh=True)
    check(lm["source"] == "asked codex now" and len(cx_reports("account/login/start")) == n_login + 1
          and set(os.listdir(root)) == dirs and not [d for d in os.listdir(S.DATA) if d.startswith("probe-")],
          "list_models refresh: спросил Codex без сессии и папки")
    _, sa = tool("start_session", account="p", cwd=WORK, mode="auto", skills=["cs2"],
                 prompt="PERM git log --oneline -3; Get-Content a.txt | Select-String x")
    sauto = H.HUB.get(sa["session"])
    md = open(os.path.join(S.session_dir(sa["session"]), "home", "skills", "cs2", "SKILL.md"), "rb").read()
    check(md.startswith(b"---") and cx_reports("thread/start")[-1]["approvalPolicy"] == "untrusted"
          and sa["last_response"] == "allowed" and cx_reports("approval")[-1]["decision"] == "accept"
          and any(e["kind"] == "permission" and e.get("who") == "режим" for e in sauto.events),
          "режим auto: составная команда только для чтения — AI Limits разрешает сам; навык — без BOM")
    for cmd, why in (("Remove-Item z", "изменяющая команда"), ("git push origin main", "опасная (стоп-список)"),
                     ("Get-Content a.txt > b.txt", "перенаправление в файл"),
                     ("git status; Remove-Item -Recurse src", "составная с опасной частью")):
        _, st4 = tool("send_message", session=sa["session"], text="PERM " + cmd)
        check(st4["state"] == "permission", f"режим auto: {why} — ждёт решения")
        tool("answer_permission", session=sa["session"], allow=False)
    _, st4 = tool("send_message", session=sa["session"], text="EDIT " + os.path.join(WORK, "y.txt"))
    check(st4["last_response"] == "allowed", "режим auto: правка внутри рабочей папки — сама")
    _, st4 = tool("send_message", session=sa["session"], text="EDIT D:\\y.txt")
    check(st4["state"] == "permission", "режим auto: правка вне рабочей папки — ждёт решения")
    tool("answer_permission", session=sa["session"], allow=False)
    tool("close_session", session=sa["session"])
    _, se = tool("start_session", account="p", cwd=WORK, mode="accept-edits", prompt="EDIT sub\\z.txt")
    check(se["last_response"] == "allowed", "accept-edits: правка в рабочей папке (относительный путь) разрешена сама")
    _, se = tool("send_message", session=se["session"], text="PERM Remove-Item q")
    check(se["state"] == "permission", "accept-edits: команда — ждёт решения")
    tool("answer_permission", session=se["session"], allow=False)
    tool("close_session", session=se["session"])
    locked = os.path.join(TMP, "locked_dir")
    write(os.path.join(locked, ".git", "FETCH_HEAD"), "x")
    fh = open(os.path.join(locked, ".git", "FETCH_HEAD"), "rb")
    try:
        first = H.remove_dir(locked, tries=40, delay=0.1)
    finally:
        fh.close()
    for _ in range(60):
        if not os.path.exists(locked):
            break
        time.sleep(0.1)
    check(first is False and not os.path.exists(locked), "занятая папка (WinError 32) удаляется в фоне, когда отпустят")
    r, err = tool("start_session", account="p", cwd=WORK, model="gpt-6-luna", effort="ultra")
    check(r["isError"] and "low, medium, high, xhigh, max" in err, "у модели нет уровня — ошибка до открытия")
    r, err = tool("start_session", account="b", cwd=WORK, effort="ultra")
    check(r["isError"] and "Codex" in err, "ultra у agy — ошибка")
    r, err = tool("start_session", account="b", cwd=WORK, effort="persistent")
    check(r["isError"] and "persistent" in err and "Codex" in err, "persistent у agy — ошибка")
    r, err = tool("start_session", account="p", cwd=WORK, model="gpt-6-luna", effort="persistent")
    check(r["isError"] and "persistent" in err and "low, medium, high, xhigh, max" in err,
          "persistent у модели без него — ошибка до открытия")
    r, st = tool("start_session", account="p", cwd=WORK, model="gpt-6.1-terra", effort="persistent", prompt="persist",
                 wait=True, timeout_s=20)
    check(not r.get("isError") and any(t.get("effort") == "persistent" for t in cx_reports("turn/start")),
          "persistent у модели с ним — уходит в Codex")
    if not r.get("isError"):
        tool("close_session", session=st["session"])
    r, err = tool("start_session", account="p", cwd=WORK, allow=["unsandboxed(git)"])
    check(r["isError"] and "command(" in err and "agy" not in err, "unsandboxed у Codex — ошибка без упоминания agy")
    r, err = tool("start_session", account="p", cwd=WORK, plugins=["p1"])
    check(r["isError"] and "плагины" in err, "плагины в сессию Codex не передаются")

    M.LIMITS = lambda: {"updated": "x", "accounts": {
        "codex:p@example.com": M.limits_entry({"plan": "plus", "limits": [{"name": "Неделя", "used": 10.0, "resets_at": "r"}]}),
        "codex:m@example.com": M.limits_entry({"plan": "plus", "limits": [{"name": "Неделя", "used": 50.0, "resets_at": "r"}]}),
        "a@example.com": M.limits_entry({"plan": "PRO", "models": [{"name": "Неделя", "used": 0.0, "resets_at": "r"}]})}}
    _, lim = tool("get_limits", agent="codex")
    check([a["name"] for a in lim["accounts"]] == ["p", "m"] and lim["most_left"] == "p"
          and lim["accounts"][0]["week"]["left_percent"] == 90.0 and lim["accounts"][0]["open_sessions"] == 2,
          "get_limits agent=codex: лимиты Codex-аккаунтов, больше всего — p")
    _, lim = tool("get_limits", model="gpt-6-luna")
    check(lim["most_left"] == "p" and [a.get("has_model") for a in lim["accounts"]][2:] == [True, True],
          "get_limits model: модели Codex по списку аккаунта")
    M.LIMITS = None

    tmp = os.path.join(S.session_dir(st2["session"]), "home", ".tmp", "plugins", ".git")
    os.makedirs(tmp)
    for s in (st2["session"], st3["session"]):
        tool("close_session", session=s)
    check(not os.path.exists(os.path.dirname(os.path.dirname(tmp))), "закрытие: служебная копия плагинов Codex удалена")
    H.HUB.shutdown()  # выход из AI Limits — сессия приостановлена
    check(H.HUB.get(sid).state == "suspended", "выход из окна — сессия Codex приостановлена")
    H.HUB = H.Hub()  # новое окно
    again = H.HUB.get(sid)
    check(isinstance(again, C.CodexSession) and again.state == "suspended", "после перезапуска — та же сессия Codex")
    _, st = tool("send_message", session=sid, text="after restart")
    check(st["last_response"] == "echo: after restart" and cx_reports("thread/resume")[-1]["threadId"] == again.info["thread"],
          "продолжение: thread/resume той же беседы")
    tool("close_session", session=sid)
    gp = os.path.join(storage.APPDIR, "gui.json")
    gui = json.load(open(gp, encoding="utf-8"))
    json.dump(dict(gui, mcp_off=["codex:m@example.com"]), open(gp, "w", encoding="utf-8"))
    try:
        _, acc = tool("list_accounts")
        r, err = tool("start_session", account="m", cwd=WORK)
        check("m" not in [a["name"] for a in acc["accounts"]] and r["isError"] and "исключил" in err,
              "исключённый из MCP аккаунт ChatGPT — не виден и недоступен")
    finally:
        json.dump(gui, open(gp, "w", encoding="utf-8"))
    os.remove(A.profiles_file())
    os.remove(storage.CODEX_AUTH)


def cc_reports(method=None):
    p = os.environ["FAKE_CLAUDE_OUT"]
    rows = [json.loads(x) for x in open(p, encoding="utf-8").read().splitlines()] if os.path.exists(p) else []
    return [r for r in rows if method is None or r.get("method") == method]


def test_claude():
    """Сессии Claude Code (claude -p, потоковый JSON): аккаунты Claude, вход только access-токеном в окружении,
    набор, ход, разрешения, правило, прерывание, новый токен, ошибка хода, аккаунт Claude Code, модели, продолжение."""
    import accounts as A
    import cloud
    import claude_sessions as CL
    exp_ms = int((time.time() + 8 * 3600) * 1000)
    main_tok = "sk-ant-oat01-main-token-aaaa"
    write(storage.CLAUDE_CREDS, json.dumps({"claudeAiOauth": {"accessToken": main_tok, "refreshToken": "sk-ant-ort01-main-rt",
                                                               "expiresAt": exp_ms}}))
    main_before = open(storage.CLAUDE_CREDS, "rb").read()
    prof = {"kind": "claude", "email": "q@example.com", "dir": "claude-test"}
    A.save_profiles([prof])
    os.makedirs(os.path.join(A.profiles_dir(), "claude-test"), exist_ok=True)
    prof_tok = "sk-ant-oat01-prof-token-bbbb"
    A.write_secret(prof, {"claudeAiOauth": {"accessToken": prof_tok, "refreshToken": "sk-ant-ort01-prof-rt",
                                            "expiresAt": exp_ms}})
    real_claude = os.path.dirname(storage.CLAUDE_CREDS)
    write(os.path.join(os.path.dirname(real_claude), ".claude.json"), json.dumps({"mcpServers": {
        "ccx": {"command": "ccx.exe", "args": ["-a"], "env": {"K": MCP_SECRET}},
        "ai-limits": {"type": "http", "url": "http://127.0.0.1:1/mcp"}}}))
    write(os.path.join(real_claude, "skills", "ccs", "SKILL.md"), "\ufeff---\nname: ccs\ndescription: claude skill\n---\n")
    os.environ.update(CLAUDE_EXE=os.path.join(HERE, "fake_claude.py"), FAKE_CLAUDE_OUT=os.path.join(TMP, "claude.jsonl"), FAKE_CLAUDE_DEAD=os.path.join(TMP, "claude_dead.txt"),
                      ANTHROPIC_API_KEY="must-not-leak", CLAUDECODE="1")
    real_ide = A.claude_ide_email
    A.claude_ide_email = lambda: "c@example.com"
    H.HUB = H.Hub()
    M.LIMITS = None
    try:
        accs = {a["name"]: a for a in CL.accounts()}
        check(set(accs) == {"q", "c"} and accs["q"]["key"] == "claude:q@example.com" and accs["q"]["profile"]
              and accs["c"]["profile"] is None, "аккаунты Claude: профиль и аккаунт Claude Code")
        _, cat = tool("catalog")
        check([s["name"] for s in cat["claude"]["skills"]] == ["ccs"] and [m["name"] for m in cat["claude"]["mcp"]] == ["ccx"],
              "catalog: навыки и MCP Claude Code владельца (без ai-limits)")
        _, acc = tool("list_accounts")
        check([(a["name"], a["agent"]) for a in acc["accounts"] if a["agent"] == "claude"] == [("q", "claude"), ("c", "claude")],
              "list_accounts: аккаунты claude")
        _, st = tool("start_session", account="q", cwd=WORK, title="CC", prompt="hi", skills=["ccs"], mcp=["ccx"],
                     allow=["command(git *)"], rules="be brief", mode="accept-edits")
        sid = st["session"]
        check(st["state"] == "idle" and st["last_response"] == "echo: hi" and st["agent"] == "claude"
              and st["config"]["model"] == "default" and st["config"]["thought_level"] == "medium",
              "сессия Claude Code: ответ, модель по умолчанию, уровень medium")
        sess = H.HUB.get(sid)
        check([e["kind"] for e in sess.events] == ["user", "thought", "agent"] and sess.events[2]["text"] == "echo: hi",
              "лента: сообщение, размышление, ответ (полный текст не задвоен)")
        start = cc_reports("start")[-1]
        argv = start["argv"]
        home = os.path.join(S.session_dir(sid), "home")
        check(start["token"] == prof_tok[-6:] and start["home"] == home and start["pwsh"] == "1" and start["refresh"] == "1"
              and start["leaked"] == [] and "--permission-prompt-tool" in argv and argv[argv.index("--permission-mode") + 1] == "acceptEdits"
              and argv[argv.index("--effort") + 1] == "medium" and argv[argv.index("--append-system-prompt") + 1] == "be brief",
              "запуск: токен профиля в окружении, свой дом, PowerShell вкл., разрешения — хозяину, режим, уровень, правила")
        title, ptool = CL.tool_view("PowerShell", {"command": "Write-Output x"})
        check(title == "Write-Output x" and ptool["kind"] == "execute" and H.rule_allows(["command(Write-Output *)"], ptool),
              "инструмент PowerShell — команда в ленте и запросе, правила command(…) применяются")
        conf = json.load(open(os.path.join(home, "mcp.json"), encoding="utf-8"))
        check(list(conf["mcpServers"]) == ["ccx"] and open(os.path.join(home, "skills", "ccs", "SKILL.md"), "rb").read().startswith(b"---")
              and not os.path.exists(os.path.join(home, ".credentials.json")), "дом: выбранные MCP и навык без BOM, файла входа нет")
        dump = "".join(open(os.path.join(r, f), encoding="utf-8", errors="ignore").read()
                       for r, _, fs in os.walk(S.session_dir(sid)) for f in fs)
        check(prof_tok not in dump and "sk-ant-ort01" not in dump, "в папке сессии нет токенов")
        _, st = tool("send_message", session=sid, text="PERM git status")
        ev = next(e for e in reversed(sess.events) if e["kind"] == "tool")
        check(st["last_response"] == "allowed" and ev["text"] == "git status" and ev.get("output") == "line A\nline B of git status"
              and cc_reports("can_use_tool")[-1]["behavior"] == "allow", "правило command(git *) — разрешено само; вывод")
        _, st = tool("send_message", session=sid, text="PERM rm -rf x")
        check(st["state"] == "permission" and st["pending_permission"]["title"] == "rm -rf x", "нет правила — ждёт решения")
        _, st = tool("answer_permission", session=sid, allow=False)
        check(st["last_response"] == "denied" and cc_reports("can_use_tool")[-1]["behavior"] == "deny", "отказ дошёл")
        _, st = tool("send_message", session=sid, text="EDIT D:\\\\x.txt")
        check(st["state"] == "permission" and "x.txt" in st["pending_permission"]["title"], "правка — ждёт решения")
        _, st = tool("answer_permission", session=sid, allow=True)
        check(st["last_response"] == "allowed" and cc_reports("can_use_tool")[-1]["updated"]["file_path"].endswith("x.txt"),
              "разрешение: Claude Code получил вход инструмента обратно")
        sess.send("SLOW", "Orch")
        time.sleep(0.5)
        tool("cancel_turn", session=sid)
        check(sess.wait(10)["state"] == "idle" and any(e["kind"] == "note" and e["text"] == "ход прерван" for e in sess.events),
              "прерывание хода (interrupt)")
        calls, dead = [], os.environ["FAKE_CLAUDE_DEAD"]

        def kill(*toks):
            with open(dead, "w", encoding="utf-8") as f:
                f.write(chr(10).join(toks))

        def fake_refresh(o, save):
            calls.append(1)
            o["accessToken"] = f"sk-ant-oat01-prof-token-NEW{len(calls)}"
            o["expiresAt"] = int(time.time() + 8 * 3600) * 1000
            save(o)
        real_refresh, cloud._claude_refresh = cloud._claude_refresh, fake_refresh
        try:
            kill(sess.token)  # токен сессии истёк
            n = len(cc_reports("start"))
            _, st = tool("send_message", session=sid, text="again after 401")
            starts = cc_reports("start")[n:]
            check(st["state"] == "idle" and st["last_response"] == "echo: again after 401" and calls == [1]
                  and [s["token"] for s in starts] == ["n-NEW1"[-6:]] and starts[0]["argv"][-2:] == ["--resume", sess.info["claude_session"]]
                  and [e["text"] for e in sess.events if e["kind"] == "user"].count("again after 401") == 1,
                  "401 → AI Limits обновил вход профиля, перезапустил Claude Code с --resume и повторил ход")
            kill(sess.token)
            _, st = tool("send_message", session=sid, text="TOOLS ls")
            check(st["state"] == "idle" and st["last_response"] == "echo: " + CL.CONTINUE_TEXT and calls == [1, 1],
                  "401 после команды — сообщение не повторяется, агент продолжает")
            kill(sess.token, "sk-ant-oat01-prof-token-NEW3")  # и новый токен не принят
            _, st = tool("send_message", session=sid, text="still dead")
            check(st["state"] == "error" and "401" in sess.events[-1]["text"] and calls == [1, 1, 1],
                  "второй 401 в том же ходе — ошибка, без круга")
            kill()
        finally:
            cloud._claude_refresh = real_refresh
        _, st = tool("send_message", session=sid, text="FAIL")
        check(st["state"] == "error" and "500" in sess.events[-1]["text"], "ход не удался — ошибка в ленте")
        n = len(cc_reports("start"))
        _, st = tool("configure_session", session=sid, model="opus", effort="high", mode="plan")
        check(len(cc_reports("start")) == n and st["config"]["model"] == "opus", "configure_session (Claude): без перезапуска до сообщения")
        _, st = tool("send_message", session=sid, text="cfg")
        a = cc_reports("start")[-1]["argv"]
        check(len(cc_reports("start")) == n + 1 and a[a.index("--model") + 1] == "opus" and a[a.index("--effort") + 1] == "high"
              and a[a.index("--permission-mode") + 1] == "plan" and "--resume" in a
              and "'plan' — plans only" in st["last_response"] and st["last_response"].endswith("cfg")
              and any(e["kind"] == "note" and "перезапущен" in e["text"] for e in sess.events),
              "Claude Code: перезапуск с --resume и новыми флагами перед сообщением; агенту — заметка о режиме")
        _, st = tool("send_message", session=sid, text="cfg2")
        check(len(cc_reports("start")) == n + 1 and st["last_response"] == "echo: cfg2", "дальше без перезапуска и заметки")
        tool("configure_session", session=sid, rules="Пиши тесты.")
        _, st = tool("send_message", session=sid, text="go")
        a = cc_reports("start")[-1]["argv"]
        check(len(cc_reports("start")) == n + 2 and a[a.index("--append-system-prompt") + 1] == "Пиши тесты."
              and "--resume" in a and 'replaced with: "Пиши тесты."' in st["last_response"],
              "Claude Code: новые инструкции — перезапуск с --append-system-prompt, агенту — заметка")
        r, err = tool("configure_session", session=sid, model="haiku", effort="max")
        check(r["isError"] and "low, medium, high" in err, f"у haiku нет max — отказ ({err})")
        tool("configure_session", session=sid, effort="max")
        _, st = tool("configure_session", session=sid, model="haiku")
        check(st["config"]["model"] == "haiku" and "effort" not in sess.spec and "thought_level" not in st["config"],
              "новая модель без прежнего уровня (max) — уровень по умолчанию")
        _, st2 = tool("start_session", account="c", cwd=WORK, prompt="hello")
        check(st2["last_response"] == "echo: hello" and cc_reports("start")[-1]["token"] == main_tok[-6:]
              and open(storage.CLAUDE_CREDS, "rb").read() == main_before, "аккаунт Claude Code: его вход только читается")
        n = len(cc_reports("start"))
        _, mv = tool("move_session", session=st2["session"], account="q")
        last = cc_reports("start")[-1]
        check(mv["account"] == "q" and len(cc_reports("start")) == n + 1 and "--resume" in last["argv"]
              and last["token"] != main_tok[-6:], "move_session (Claude Code): перезапуск с --resume под токеном аккаунта q")
        _, st = tool("send_message", session=st2["session"], text="moved")
        check(st["last_response"] == "echo: moved", "Claude Code после переноса отвечает")
        _, lm = tool("list_models", account="c")
        check(len({m["description"] for m in lm["modes"]}) == 4, "режимы Claude — у каждого своё описание")
        check(lm["agent"] == "claude" and [m["model"] for m in lm["models"]] == ["default", "opus", "haiku"]
              and lm["default"] == {"model": "default", "effort": "medium"}, "list_models Claude: из сессии")
        check(lm["models"][1].get("description") == "Most capable for complex work"
              and "description" not in lm["models"][0], "list_models Claude: описание модели от Claude Code")
        n = len(cc_reports("start"))
        _, lm = tool("list_models", account="q", refresh=True)
        check(lm["source"] == "asked claude now" and len(cc_reports("start")) == n + 1
              and not [d for d in os.listdir(S.DATA) if d.startswith("probe-")], "list_models refresh: спросил без сессии")
        r, err = tool("start_session", account="q", cwd=WORK, model="haiku", effort="max")
        check(r["isError"] and "low, medium, high" in err, "у модели нет уровня — ошибка до открытия")
        r, err = tool("start_session", account="q", cwd=WORK, effort="ultra")
        check(r["isError"] and "Codex" in err, "ultra у Claude — ошибка")
        _, lim = tool("get_limits", model="opus")
        tool("close_session", session=st2["session"])
        tool("close_session", session=sid)
        _, st = tool("send_message", session=sid, text="after close")
        check(st["last_response"] == "echo: after close" and cc_reports("start")[-1]["argv"][-2:] == ["--resume", sess.info["claude_session"]],
              "send_message после close_session — продолжение (--resume той же беседы)")
        tool("close_session", session=sid)
        H.HUB.shutdown()
        H.HUB = H.Hub()
        check(isinstance(H.HUB.get(sid), CL.ClaudeSession), "после перезапуска окна — та же сессия Claude Code")
    finally:
        A.claude_ide_email = real_ide
        for k in ("ANTHROPIC_API_KEY", "CLAUDECODE"):
            os.environ.pop(k, None)
        os.remove(A.profiles_file())
        os.remove(storage.CLAUDE_CREDS)


def test_palette():
    """Цвета состояний в окне сессий — как у квадратиков на плитке (владелец 29.11.2026)."""
    import ui_cards
    import ui_sessions
    import ui_theme as Th
    tile = {"green": Th.GREEN, "yellow": Th.YELLOW, "muted": Th.MUTED, "red": Th.RED}
    for state in ("starting", "working", "permission", "idle", "error"):
        check(ui_sessions.state_text(state)[1] == tile[ui_cards.CardView.MARK_STATES[state][1]],
              f"окно сессий: «{state}» — цвет плитки")
    check(ui_sessions.state_text("suspended")[1] == ui_sessions.state_text("closed")[1] == Th.FAINT,
          "приостановлена и закрыта — бледно-серым (то же «ожидание», агент не запущен)")


def test_purge_delete():
    """Закрытые сессии старше 7 дней удаляются сами; «Удалить» — закрыть и удалить сразу (владелец 29.11.2026)."""
    import datetime as dt
    H.HUB = hub = H.Hub()
    old = (dt.datetime.now() - dt.timedelta(days=8)).strftime("%Y-%m-%d %H:%M:%S")
    new = (dt.datetime.now() - dt.timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    made = {}
    for name, kind, state, ended in (("old", "acp", "closed", old), ("fresh", "acp", "closed", new),
                                     ("paused", "codex", "suspended", old), ("cli", "run", None, old)):
        sid = f"19990101-00000{len(made)}-{name[:4]}"
        S._write_json(os.path.join(S.session_dir(sid), "session.json"),
                      {"id": sid, "email": "a@example.com", "name": "Alpha", "kind": kind, "state": state, "pid": None,
                       "spec": {"cwd": WORK, "skills": [], "mcp": [], "plugins": [], "allow": []}, "ended": ended,
                       **({"key": "codex:a@example.com"} if kind == "codex" else {})})
        made[name] = sid
    os.makedirs(os.path.join(S.DATA, "probe-dead"))
    os.utime(os.path.join(S.DATA, "probe-dead"), (time.time() - 7200, time.time() - 7200))
    ids = {s.id for s in hub.all()}
    exists = {n: os.path.isdir(S.session_dir(sid)) for n, sid in made.items()}
    check(exists == {"old": False, "fresh": True, "paused": True, "cli": False}
          and made["old"] not in ids and made["fresh"] in ids and made["paused"] in ids
          and not os.path.exists(os.path.join(S.DATA, "probe-dead")),
          "автоочистка: закрытые старше 7 дней и старые консольные — удалены; свежие и приостановленные — нет")
    hub.purged = 0
    hub.all()
    check(hub.purged > 0, "автоочистка повторяется и при долгой работе окна (раз в час)")
    sess = hub.start(H._ns(account="alpha", cwd=WORK), owner="Orch", title="del")
    sess.send("SLOW", "Orch")
    proc = sess.proc
    seen = []
    hub.listeners.append(seen.append)
    hub.delete(sess.id)
    check(not os.path.exists(S.session_dir(sess.id)) and sess.id not in {s.id for s in hub.all()}
          and proc.poll() is not None and sess.id in seen, "«Удалить»: работающая сессия остановлена, папка удалена, окно узнало")
    time.sleep(0.5)
    check(not os.path.exists(S.session_dir(sess.id)), "удалённая сессия не создаёт папку заново")
    r, err = tool("get_session", session=sess.id)
    check(r["isError"], "удалённой сессии больше нет и для оркестратора")


if __name__ == "__main__":
    setup()
    try:
        for t in (test_accounts_and_models, test_catalog, test_run_set, test_profiles_resume_clean, test_token_errors,
                  test_hub, test_mcp_tools, test_codex, test_claude, test_palette, test_purge_delete, test_mcp_http, test_window_and_sweep):
            print(t.__name__)
            t()
        print("все проверки агентов прошли")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
