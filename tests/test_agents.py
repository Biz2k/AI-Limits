"""Проверки агентов (1.6.3): сессии agy под аккаунтами AI Limits (agent_sessions) и MCP-сервер по ссылке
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
import agent_sessions as S  # noqa: E402
import mcp_server as M  # noqa: E402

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
        "ai-limits": {"command": "AI Limits.exe", "args": ["--mcp"]}}}))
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
    check(S.model_for("a@example.com") == ["--model", "gemini-4-neon", "--effort", "high"], "по умолчанию Neon high")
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


def test_mcp_protocol_and_tools():
    r = call("initialize", {"protocolVersion": "2025-03-26"})["result"]
    check(r["protocolVersion"] == "2025-03-26" and r["serverInfo"]["name"] == "ai-limits", "initialize")
    check(M.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None, "уведомление — без ответа")
    names = [t["name"] for t in call("tools/list")["result"]["tools"]]
    check(names == ["catalog", "list_accounts", "list_profiles", "save_profile", "run_task", "get_task",
                    "list_sessions", "open_window"], "tools/list: 8 инструментов")
    check(call("tools/call", {"name": "nope"})["error"]["code"] == -32602, "неизвестный инструмент — ошибка")
    _, acc = tool("list_accounts")
    check([a["name"] for a in acc["accounts"]] == ["Alpha", "b"], "list_accounts: имена без email")
    _, res = tool("run_task", account="Alpha", prompt="hi", cwd=WORK, skills=["s1"], mcp=["srv1"], effort="low")
    check(res["status"] == "SUCCESS" and last()["skills"] == ["s1"], "run_task: ответ и набор")
    _, bg = tool("run_task", account="b", prompt="bg", cwd=WORK, wait=False)
    for _ in range(100):
        _, st = tool("get_task", session=bg["session"])
        if st["status"] != "RUNNING":
            break
        time.sleep(0.1)
    check(bg["status"] == "RUNNING" and st["status"] == "SUCCESS", "run_task wait=false и get_task")
    r, err = tool("run_task", account="Alpha", prompt="x")
    check(r["isError"] and "cwd" in err, "нет обязательного cwd — ошибка инструмента")
    r, err = tool("run_task", account="Alpha", prompt="x", cwd=WORK, skills=["nope"])
    check(r["isError"] and "s1" in err, "неизвестный навык — ошибка с подсказкой")


def post(url, body, origin=None, raw=None):
    req = urllib.request.Request(url, data=raw if raw is not None else json.dumps(body).encode(),
                                 headers=dict({"Content-Type": "application/json"}, **({"Origin": origin} if origin else {})))
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
            return r.status, (json.loads(data) if data else None)
    except urllib.error.HTTPError as e:
        return e.code, None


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
        try:
            urllib.request.urlopen(url, timeout=10)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check(code == 405, "GET (потока событий нет) — 405")
        code, r = post(url, {"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                             "params": {"name": "run_task", "arguments": {"account": "b", "prompt": "via http",
                                                                         "cwd": WORK, "skills": ["s2"]}}})
        res = json.loads(r["result"]["content"][0]["text"])
        check(res["status"] == "SUCCESS" and last()["skills"] == ["s2"], "задача по ссылке")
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
    text = M.prompt("http://127.0.0.1:1/mcp?key=k")
    check("http://127.0.0.1:1/mcp?key=k" in text and "--scope user" in text and "codex mcp add" in text
          and "agy mcp add" in text, "промт: ссылка и команды трёх программ")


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


if __name__ == "__main__":
    setup()
    try:
        for t in (test_accounts_and_models, test_catalog, test_run_set, test_profiles_resume_clean, test_token_errors,
                  test_mcp_protocol_and_tools, test_mcp_http, test_window_and_sweep):
            print(t.__name__)
            t()
        print("все проверки агентов прошли")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
