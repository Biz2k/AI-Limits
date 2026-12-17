"""Проверка логики AI Limits на вымышленных данных.

Настоящие учётные данные не читаются и не меняются: папка данных — временная, диспетчер учётных данных Windows,
запросы в сеть, закрытие и запуск IDE подменены. Запуск: python tests\\test_backend.py
"""
import json
import os
import re
import socket
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
for _k in ("ANTIGRAVITY_OAUTH_CLIENT_ID", "ANTIGRAVITY_OAUTH_CLIENT_SECRET", "ANTIGRAVITY_USER_AGENT"):
    os.environ.pop(_k, None)

import claude_switch  # noqa: E402
import cloud  # noqa: E402
import codex_switch  # noqa: E402
import accounts  # noqa: E402
import history  # noqa: E402
import i18n  # noqa: E402
import ide_local  # noqa: E402
import ide_switch  # noqa: E402
import limits  # noqa: E402
import storage  # noqa: E402
import winapi  # noqa: E402

i18n.set_lang("ru")  # сообщения логики проверяются по русским исходным строкам
TMP = tempfile.mkdtemp(prefix="ailimits_test_")
storage.APPDIR = TMP
storage.ACCOUNTS_FILE = os.path.join(TMP, "accounts.json")
storage.KEYS_FILE = os.path.join(TMP, "keys.dat")
storage.IDE_BACKUP_DIR = os.path.join(TMP, "ide_backups")
storage.ANTIGRAVITY_APPDATA = os.path.join(TMP, "Antigravity")
storage.AGY_UNIFIED_FLAG = os.path.join(TMP, "gemini", "antigravity-unified-session")
storage.APP_LOG = os.path.join(TMP, "app.log")
ide_local.IDE_LOG = os.path.join(TMP, "ide_switch.log")
limits.CACHE_FILE = os.path.join(TMP, "cache.json")
os.makedirs(storage.ANTIGRAVITY_APPDATA)
os.makedirs(storage.IDE_BACKUP_DIR)
APP_STORAGE = os.path.join(storage.ANTIGRAVITY_APPDATA, "app_storage.json")

FAKE_R = "1//0fake-refresh-token-for-test"
FAKE_A = "ya29.fake-access-token-for-test"
WIN = os.name == "nt"
real_sleep = time.sleep


def plain_secrets():
    """Файлы временной папки данных, в которых секрет лежит открытым текстом."""
    bad = []
    for root, _, files in os.walk(TMP):
        if root.startswith(storage.ANTIGRAVITY_APPDATA):  # это «папка IDE», а не данные программы
            continue
        for n in files:
            with open(os.path.join(root, n), "rb") as f:
                d = f.read()
            # шифр DPAPI в base64 сам изредка содержит «1//» (05.12.2026: ложное «accounts.json») — его не смотрим
            if d.startswith(storage._DPAPI_MAGIC):
                continue
            d = re.sub(rb"dpapi:[A-Za-z0-9+/=]+", b"", d)
            if b"1//" in d or b"ya29." in d or b"GOCSPX-fake" in d:
                bad.append(n)
    return bad


def expect_error(kind, fn):
    try:
        fn()
    except kind as e:
        return str(e)
    raise AssertionError(f"ожидалась ошибка {kind.__name__}")


def step(text):
    print("  ok ", text)


# ------------------------------------------------------------------ шифрование
def test_dpapi():
    assert storage.unprotect_text(storage.protect_text(FAKE_R)) == FAKE_R
    assert storage.unprotect_bytes(storage.protect_bytes(b"abc")) == b"abc"
    assert storage.unprotect_bytes(b"plain") == b"plain" and storage.unprotect_text("plain") == "plain"
    if WIN:
        assert storage.protect_text(FAKE_R).startswith("dpapi:")
        assert storage.protect_bytes(b"abc").startswith(storage._DPAPI_MAGIC)
    step("DPAPI: строка и файл шифруются и расшифровываются")


def test_accounts_migration():
    with open(storage.ACCOUNTS_FILE, "w") as f:
        json.dump({"accounts": [{"email": "a@example.com", "refresh_token": FAKE_R, "project": "p"}]}, f)
    old_copy = os.path.join(storage.IDE_BACKUP_DIR, "gemini_antigravity_20260101_000000.json")
    with open(old_copy, "wb") as f:
        f.write(json.dumps({"token": {"access_token": FAKE_A, "refresh_token": FAKE_R}}).encode())
    assert plain_secrets()
    done = cloud.protect_stored_secrets()
    accs = cloud.load_accounts()
    assert accs[0]["refresh_token"] == FAKE_R and accs[0]["project"] == "p"
    if WIN:
        assert done == 2 and not plain_secrets(), plain_secrets()
        assert cloud.protect_stored_secrets() == 0
    step("данные прежней версии перешифровываются при запуске, повтор ничего не меняет")

    cloud.save_accounts(accs + [{"email": "b@example.com", "refresh_token": FAKE_R + "2", "project": None}])
    assert [a["refresh_token"] for a in cloud.load_accounts()] == [FAKE_R, FAKE_R + "2"]
    if WIN:
        assert not plain_secrets()
        with open(storage.ACCOUNTS_FILE) as f:
            raw = json.load(f)
        raw["accounts"][0]["refresh_token"] = "dpapi:AAAA"  # токен с «другого компьютера»
        with open(storage.ACCOUNTS_FILE, "w") as f:
            json.dump(raw, f)
        accs = cloud.load_accounts()
        assert accs[0]["refresh_token"] == ""
        cloud.save_accounts(accs)
        with open(storage.ACCOUNTS_FILE) as f:
            text = f.read()
        assert json.loads(text)["accounts"][0]["refresh_token"] == "dpapi:AAAA" and "_stored" not in text
        cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = "x"
        assert "не расшифрован" in expect_error(RuntimeError, lambda: cloud.g_access_token(accs[0]))
        cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = ""
    step("аккаунты: сохранение, чтение, не расшифровавшийся токен не теряется")
    return old_copy


def test_keys():
    assert not os.path.exists(storage.KEYS_FILE)
    assert "нужны оба" in expect_error(ValueError, lambda: cloud.set_google_keys("", "x"))
    src = cloud.set_google_keys(" fake-id.apps.example ", "GOCSPX-fake-secret")
    assert src == "зашифрованный файл" and cloud.G_CLIENT_ID == "fake-id.apps.example"
    assert not WIN or not plain_secrets(), plain_secrets()
    cloud.G_CLIENT_ID = ""
    assert cloud.load_google_keys() == "зашифрованный файл" and cloud.G_CLIENT_SECRET == "GOCSPX-fake-secret"
    os.environ["ANTIGRAVITY_OAUTH_CLIENT_ID"], os.environ["ANTIGRAVITY_OAUTH_CLIENT_SECRET"] = "env-id", "env-s"
    assert cloud.load_google_keys() == "переменные окружения" and cloud.G_CLIENT_ID == "env-id"
    del os.environ["ANTIGRAVITY_OAUTH_CLIENT_ID"], os.environ["ANTIGRAVITY_OAUTH_CLIENT_SECRET"]
    assert cloud.load_google_keys() == "зашифрованный файл"
    assert limits.G_KEYS_SOURCE == "зашифрованный файл"  # через limits видно текущее значение
    # автопоиск ключей из установленной IDE Antigravity и запасной вариант из keys.dat
    fake_res = os.path.join(TMP, "fake_ag", "resources")
    os.makedirs(os.path.join(fake_res, "bin"), exist_ok=True)
    cid1 = "1" * 12 + "-" + "a" * 20 + "1" * 12 + ".apps.googleusercontent.com"
    cid2 = "2" * 12 + "-" + "b" * 20 + "2" * 12 + ".apps.googleusercontent.com"
    sec1 = "GOCSPX-" + "1" * 28
    sec2 = "GOCSPX-" + "2" * 28
    with open(os.path.join(fake_res, "app.asar"), "wb") as f:
        f.write(f"clientId: '{cid1}', scopes: [...LS_GOOGLE_SCOPES, 'https://www.googleapis.com/auth/cloud-platform'] "
                f"clientId: '{cid2}'".encode())
    with open(os.path.join(fake_res, "bin", "language_server.exe"), "wb") as f:
        f.write(f"xxx{sec1}yyy{sec2}zzz".encode())
    real_res, real_probe, real_cli = cloud._antigravity_resources_dir, cloud._probe_google_oauth_pair, accounts.find_cli
    try:
        cloud._antigravity_resources_dir = lambda: fake_res
        cloud._probe_google_oauth_pair = lambda c, s: (c == cid1 and s == sec2)
        os.remove(storage.KEYS_FILE)
        cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = ""
        assert cloud.sync_program_keys("google") is True
        assert cloud.G_CLIENT_ID == cid1 and cloud.G_CLIENT_SECRET == sec2
        # программы нет — берём ключ из keys.dat
        cloud._antigravity_resources_dir = lambda: None
        cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = ""
        assert cloud.sync_program_keys("google") is True and cloud.G_CLIENT_ID == cid1
        # нет ни программы, ни ключа в keys.dat — False
        os.remove(storage.KEYS_FILE)
        cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = ""
        assert cloud.sync_program_keys("google") is False
        # Claude / Codex: есть программа -> True, нет -> False
        accounts.find_cli = lambda k: None
        assert cloud.sync_program_keys("claude") is False and cloud.sync_program_keys("chatgpt") is False
        accounts.find_cli = lambda k: f"C:\\fake\\{k}.exe"
        assert cloud.sync_program_keys("claude") is True and cloud.sync_program_keys("chatgpt") is True
    finally:
        cloud._antigravity_resources_dir, cloud._probe_google_oauth_pair, accounts.find_cli = real_res, real_probe, real_cli
        cloud.set_google_keys("fake-id.apps.example", "GOCSPX-fake-secret")
    step("OAuth-ключи: keys.dat зашифрован, переменные окружения важнее файла, автопоиск из IDE и запасной keys.dat")


# ------------------------------------------------------------------ заголовок версии IDE
def test_user_agents():
    ide_local.ide_version = lambda: (2, 31, 2)
    cloud._CC_AGENTS, cloud._CC_AGENT_OK = None, {}
    agents = cloud.cc_user_agents()
    assert agents == ["antigravity/hub/2.31.2", "antigravity/hub/2.24.0", "antigravity"], agents
    calls = []

    def fake(url, data=None, headers=None, form=False, method=None):
        calls.append(headers["User-Agent"])
        if headers["User-Agent"] == agents[0]:
            raise RuntimeError("HTTP 403 отказ")
        return {"ok": 1}
    real, cloud.http_json = cloud.http_json, fake
    assert cloud.cc_post("/x", "t", {}) == {"ok": 1} and cloud.cc_post("/x", "t", {}) == {"ok": 1}
    assert calls == [agents[0], agents[1], agents[1]], calls
    # отказ одному аккаунту (403 «Verify your account») не переводит другие на прежний заголовок
    calls.clear()

    def one_bad(url, data=None, headers=None, form=False, method=None):
        calls.append((headers["Authorization"], headers["User-Agent"]))
        if headers["Authorization"] == "Bearer bad" and headers["User-Agent"] != agents[-1]:
            raise RuntimeError("HTTP 403: Verify your account to continue.")
        return {"ok": 1}
    cloud._CC_AGENT_OK, cloud._CC_VERIFY = {}, set()
    cloud.http_json = one_bad
    assert cloud.cc_post("/x", "bad", {}, "bad@example.com") == {"ok": 1}
    assert cloud.cc_post("/x", "good", {}, "good@example.com") == {"ok": 1}
    assert cloud.cc_post("/x", "bad", {}, "bad@example.com") == {"ok": 1}
    # «Verify your account» — аккаунт помечен, запасной заголовок не запоминается (в следующий раз — снова с версией)
    assert calls == [("Bearer bad", agents[0]), ("Bearer bad", agents[1]), ("Bearer bad", agents[2]),
                     ("Bearer good", agents[0]),
                     ("Bearer bad", agents[0]), ("Bearer bad", agents[1]), ("Bearer bad", agents[2])], calls
    assert cloud._CC_VERIFY == {"bad@example.com"}, cloud._CC_VERIFY
    cloud.http_json = lambda *a, **k: {"ok": 1}                          # подтвердили — пометка снимается
    assert cloud.cc_post("/x", "bad", {}, "bad@example.com") == {"ok": 1} and not cloud._CC_VERIFY
    cloud._CC_AGENT_OK = {}

    def fail(url, data=None, headers=None, form=False, method=None):
        calls.append("500")
        raise RuntimeError("HTTP 500 сбой")
    cloud.http_json = fail
    n = len(calls)
    expect_error(RuntimeError, lambda: cloud.cc_post("/x", "t", {}))
    assert len(calls) == n + 1  # при ошибке, отличной от 403, заголовок не меняется
    cloud.http_json, cloud._CC_AGENT_OK = real, {}
    step("заголовок версии IDE: при 403 берётся следующий и запоминается для аккаунта, при 500 повтора нет")


# ------------------------------------------------------------------ прямые вызовы Windows
def test_winapi():
    if not WIN:
        return step("прямые вызовы Windows — пропущено (не Windows)")
    me = os.getpid()
    assert me in [pid for pid, _ in winapi._win_processes()]
    assert "python" in winapi._win_process_text(me, "cmd").lower()
    assert winapi._win_process_text(me, "path").lower().endswith(".exe")
    assert winapi._file_version(winapi._win_process_text(me, "path"))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        assert s.getsockname()[1] in winapi._win_local_ports().get(me, [])
    assert isinstance(winapi._win_window_pids(), set)
    step("прямые вызовы Windows: процессы, командная строка, путь, версия файла, порты, окна")


# ------------------------------------------------------------------ учётные данные IDE (подменены)
STORE = {"blob": None, "user": "antigravity", "persist": 2}
UNI = {"blob": None, "user": "antigravity-unified", "persist": 2}  # новая запись входа (Antigravity 2.41+)
LOG = []
IDE = {"run": True}


def fake_ide():
    def slot(t):
        return {"gemini:antigravity": STORE, "gemini:antigravity-unified": UNI}[t]
    winapi._wincred_read = lambda t: dict(slot(t)) if slot(t).get("blob") else None

    def write(t, u, b, persist=2):
        slot(t).update(blob=b, user=u, persist=persist)
        LOG.append("write")
    winapi._wincred_write = write
    winapi._wincred_delete = lambda t: slot(t).update(blob=None)
    ide_local._ide_running = lambda: IDE["run"]
    ide_local.ide_server_hidden = lambda: IDE.get("hidden", False)  # настоящую IDE владельца не трогаем
    ide_local._ide_open = lambda: IDE["run"]
    ide_local.find_ide_executable = lambda: r"C:\fake\Antigravity.exe"
    ide_local.stop_ide = lambda timeout=10: (IDE.update(run=False), LOG.append("stop"))
    ide_local.start_ide = lambda exe=None: (IDE.update(run=True), LOG.append("start"))


def cred(email):
    return json.dumps({"id_token_email": email, "writer_id": "w1",
                       "token": {"access_token": FAKE_A, "refresh_token": FAKE_R}}).encode()


def set_app_storage(email):
    with open(APP_STORAGE, "w") as f:
        f.write(json.dumps({"agy.onboarding.lastLoginUsername": email, "k": "ya29.inside-app-storage"}))


def test_backup_restore(old_copy):
    STORE["blob"] = cred("old@example.com")
    set_app_storage("old@example.com")
    with open(APP_STORAGE, "rb") as f:
        original = f.read()
    meta = ide_switch.backup_ide_credentials()
    assert meta["previous_email"] == "old@example.com"
    os.remove(APP_STORAGE)
    kept, STORE["blob"] = STORE["blob"], b"changed"
    assert not WIN or not plain_secrets(), plain_secrets()
    ide_switch.restore_ide_credentials(meta)
    with open(APP_STORAGE, "rb") as f:
        assert f.read() == original
    assert STORE["blob"] == kept
    ide_switch.restore_ide_credentials({"files": {"cred": old_copy}})  # копия прежней версии, перешифрованная
    assert json.loads(STORE["blob"])["token"]["access_token"] == FAKE_A
    step("копии учётных данных IDE зашифрованы, возврат точный")


def test_restore_command():
    for n in os.listdir(storage.IDE_BACKUP_DIR):
        os.remove(os.path.join(storage.IDE_BACKUP_DIR, n))
    assert ide_switch.latest_ide_backup() is None
    assert "Резервных копий нет" in expect_error(RuntimeError, ide_switch.ide_restore_backup)
    STORE["blob"] = cred("old@example.com")
    set_app_storage("old@example.com")
    ide_switch.backup_ide_credentials()
    real_sleep(1.1)  # имена копий различаются по секундам
    STORE["blob"] = cred("new@example.com")
    set_app_storage("new@example.com")
    del LOG[:]
    meta = ide_switch.ide_restore_backup()
    assert meta["previous_email"] == "old@example.com" and b"old@example.com" in STORE["blob"]
    with open(APP_STORAGE) as f:
        assert "old@example.com" in f.read()
    assert LOG == ["stop", "write", "start"], LOG
    assert ide_switch.latest_ide_backup()["previous_email"] == "new@example.com"
    real_sleep(1.1)
    ide_switch.ide_restore_backup()
    assert b"new@example.com" in STORE["blob"]
    IDE["run"] = False
    del LOG[:]
    real_sleep(1.1)
    ide_switch.ide_restore_backup()
    assert LOG == ["stop", "write"], LOG  # закрытую IDE после возврата не запускаем
    IDE["run"] = True
    step("restore-ide: возврат, отмена возврата повтором, закрытая IDE не запускается")


def test_switch():
    cloud.load_accounts = lambda: [{"email": "new@example.com", "refresh_token": "r"}]
    cloud._need_google_keys = lambda: None
    real_http, cloud.http_json = cloud.http_json, lambda *a, **k: {"access_token": "a", "expires_in": 3599}
    time.sleep = lambda s: None

    class Srv:
        port = 1
    try:
        # сервер IDE отвечает, но входа нет -> откат
        STORE["blob"] = cred("old@example.com")

        def no_login(diag=None):
            if diag is not None:
                diag.append("процесс 1: 5000 — входа нет")
            return [(Srv(), None)]
        ide_local.find_ide_servers = no_login
        old_nlt, ide_switch.NO_LOGIN_TIMEOUT = ide_switch.NO_LOGIN_TIMEOUT, 0.05
        began = time.time()
        try:
            err = expect_error(RuntimeError, lambda: ide_switch.ide_switch_account("new@example.com", timeout=60,
                                                                                  bad_token=True))
        finally:
            ide_switch.NO_LOGIN_TIMEOUT = old_nlt
        assert time.time() - began < 5 and "возвращён" in err and b"old@example.com" in STORE["blob"], err

        # сервер молчит -> без отката, отдельная ошибка
        def silent(diag=None):
            if diag is not None:
                diag.append("процессов language_server нет")
            return []
        ide_local.find_ide_servers = silent
        try:
            ide_switch.ide_switch_account("new@example.com", timeout=0.05)
            raise AssertionError("ожидалась IdeSwitchUnverified")
        except ide_switch.IdeSwitchUnverified:
            pass
        assert b"new@example.com" in STORE["blob"]

        # сервер новой IDE (ключ скрыт) -> сразу «проверить нельзя», без 90 с ожидания и без отката
        IDE["hidden"], began = True, time.time()
        err = expect_error(ide_switch.IdeSwitchUnverified, lambda: ide_switch.ide_switch_account("new@example.com",
                                                                                               timeout=60))
        assert time.time() - began < 10 and "новая версия Antigravity" in err and b"new@example.com" in STORE["blob"], err
        IDE["hidden"] = False

        # Google требует подтвердить аккаунт -> отказ до закрытия IDE, запись входа не тронута
        STORE["blob"], IDE["run"] = cred("old@example.com"), True
        real_problem = cloud.account_problem
        cloud.account_problem = lambda tok, email: "Google просит подтвердить аккаунт " + email
        del LOG[:]
        err = expect_error(RuntimeError, lambda: ide_switch.ide_switch_account("new@example.com", timeout=5))
        assert "подтвердить" in err and "stop" not in LOG and b"old@example.com" in STORE["blob"], (err, LOG)
        cloud.account_problem = real_problem

        # Antigravity 2.41+: у токена нет права aicode -> отказ до закрытия IDE; старой версии оно не нужно
        real_ver, plain_http = ide_local.ide_version, cloud.http_json
        granted = {"scope": "https://www.googleapis.com/auth/cloud-platform"}
        cloud.http_json = lambda *a, **k: dict({"access_token": "a", "expires_in": 3599}, **granted)
        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": json.loads(STORE["blob"])["id_token_email"]})]
        try:
            ide_local.ide_version = lambda: (2, 41, 1)
            del LOG[:]
            err = expect_error(RuntimeError, lambda: ide_switch.ide_switch_account("new@example.com", timeout=5))
            assert "новый вход в new@example.com" in err and LOG == [] and b"old@example.com" in STORE["blob"], (err, LOG)
            ide_local.ide_version = lambda: (2, 31, 2)
            assert ide_switch.ide_switch_account("new@example.com", timeout=5) == "new@example.com"
            STORE["blob"], ide_local.ide_version = cred("old@example.com"), lambda: (2, 41, 1)
            granted["scope"] += " " + cloud.G_SCOPE_AICODE
            assert ide_switch.ide_switch_account("new@example.com", timeout=5) == "new@example.com"
        finally:
            ide_local.ide_version, cloud.http_json = real_ver, plain_http
        assert cloud.G_SCOPE_AICODE in cloud.G_SCOPES.split() and not cloud.lacks_aicode({"access_token": "a"})
        step("Antigravity 2.41+: вход без права aicode — отказ до закрытия IDE, с ним — смена")

        # IDE показала другой аккаунт -> откат
        STORE["blob"] = cred("old@example.com")
        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": "third@example.com"})]
        err = expect_error(RuntimeError, lambda: ide_switch.ide_switch_account("new@example.com", timeout=0.05))
        assert "third@example.com" in err and b"old@example.com" in STORE["blob"]

        # нужный аккаунт -> успех (IDE открыта: закрыть, записать, запустить, проверить)
        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": "new@example.com" if "start" in LOG
                                                                  else "old@example.com"})]
        STORE["blob"], IDE["run"] = cred("old@example.com"), True
        del LOG[:]
        assert ide_switch.ide_switch_account("new@example.com", timeout=5) == "new@example.com"
        assert json.loads(STORE["blob"])["id_token_email"] == "new@example.com" and LOG == ["stop", "write", "start"], LOG

        # IDE закрыта -> тихая смена: вход записан, IDE не запускается и не проверяется (владелец 01.12.2026)
        STORE["blob"], IDE["run"] = cred("old@example.com"), False
        del LOG[:]
        assert ide_switch.ide_switch_account("new@example.com", timeout=5) == "new@example.com"
        assert json.loads(STORE["blob"])["id_token_email"] == "new@example.com" and LOG == ["stop", "write"], LOG

        # Antigravity 2.41+: действует новая запись (unified) и её флажок -> смена убирает их, откат возвращает
        flag = storage.AGY_UNIFIED_FLAG

        def unified(email):
            os.makedirs(os.path.dirname(flag), exist_ok=True)
            open(flag, "w").close()
            UNI["blob"] = cred(email)
        shown = lambda: json.loads((UNI if os.path.exists(flag) else STORE)["blob"])["id_token_email"]  # noqa: E731
        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": shown()})]
        STORE["blob"], IDE["run"] = cred("new@example.com"), True  # в прежней записи — уже нужный аккаунт, но он не действует
        unified("uni@example.com")
        assert ide_switch.stored_ide_account() == "uni@example.com"
        assert ide_switch.stored_ide_login() == ("uni@example.com", None)
        assert ide_switch.ide_switch_account("new@example.com", timeout=5) == "new@example.com"
        assert UNI["blob"] is None and not os.path.exists(flag) and ide_switch.stored_ide_account() == "new@example.com"
        unified("uni@example.com")
        IDE["run"] = False  # закрытая Antigravity — тихая смена, а не «уже нужный аккаунт»
        assert ide_switch.ide_switch_account("new@example.com") == "new@example.com"
        assert UNI["blob"] is None and not os.path.exists(flag)
        unified("uni@example.com")
        IDE["run"] = True
        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": "third@example.com"})]
        err = expect_error(RuntimeError, lambda: ide_switch.ide_switch_account("new@example.com", timeout=0.05))
        assert "uni@example.com" in err and shown() == "uni@example.com" and os.path.exists(flag), err
        assert not WIN or not plain_secrets(), plain_secrets()
        UNI["blob"] = None
        os.remove(flag)
        step("Antigravity 2.41+: смена убирает новую запись входа и флажок, откат их возвращает")

        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": "new@example.com"})]
        # IDE закрыта, а в ней и так нужный аккаунт -> ничего не делаем
        IDE["run"] = False
        del LOG[:]
        assert ide_switch.ide_switch_account("new@example.com") == "new@example.com"
        assert LOG == [], LOG

        # IDE не установлена -> вход для консольной agy.exe записан (учётные данные те же), agy не запускается
        keep_exe, ide_local.find_ide_executable = ide_local.find_ide_executable, lambda: None
        ide_local.find_cli_executable = lambda: r"C:\fake\agy.exe"
        ide_local.start_cli = lambda path: LOG.append("cli")
        ide_local.find_ide_servers = lambda diag=None: []
        try:
            IDE["run"] = False
            STORE["blob"] = cred("old@example.com")
            del LOG[:]
            assert ide_switch.ide_switch_account("new@example.com", timeout=0.05) == "new@example.com"
            assert LOG == ["stop", "write"] and b"new@example.com" in STORE["blob"], LOG
            del LOG[:]
            assert ide_switch.ide_switch_account("new@example.com") == "new@example.com" and LOG == [], LOG
        finally:
            ide_local.find_ide_executable = keep_exe

        # IDE не закрылась -> отмена, учётные данные не тронуты
        IDE["run"] = True
        ide_local.find_ide_servers = lambda diag=None: [(Srv(), {"email": "old@example.com"})]
        STORE["blob"] = cred("old@example.com")

        def stuck(timeout=10):
            raise RuntimeError("Antigravity не закрылся за 10 с")
        keep, ide_local.stop_ide = ide_local.stop_ide, stuck
        assert "не закрылся" in expect_error(RuntimeError, lambda: ide_switch.ide_switch_account("new@example.com"))
        assert b"old@example.com" in STORE["blob"]
        ide_local.stop_ide = keep
    finally:
        time.sleep = real_sleep
        cloud.http_json = real_http
    with open(ide_local.IDE_LOG, encoding="utf-8") as f:
        log = f.read()
    assert "Ожидание 0 с" in log and "ПРОВЕРКА ОТКАТА" in log and "Откат выполнен" in log
    step("смена аккаунта: успех, откат при «входа нет» и чужом аккаунте, без отката при молчании, отказ закрытия")


# ------------------------------------------------------------------ Codex (подписка ChatGPT)
def test_codex():
    storage.CODEX_AUTH = os.path.join(storage.APPDIR, "codex_auth.json")
    assert not cloud.codex_installed()
    assert "не установлен" in expect_error(RuntimeError, cloud.codex_fetch)
    with open(storage.CODEX_AUTH, "w", encoding="utf-8") as f:
        json.dump({"auth_mode": "chatgpt", "tokens": {"access_token": "eyJfake-codex-access", "account_id": "acc-1",
                                                      "refresh_token": "fake-codex-refresh"}}, f)
    seen = {}

    def fake_http(url, data=None, headers=None, **k):
        seen.update(url=url, headers=headers)
        return {"plan_type": "plus", "rate_limit": {
            "primary_window": {"used_percent": 7, "limit_window_seconds": 18000, "reset_at": 1_800_000_000},
            "secondary_window": {"used_percent": 31.5, "limit_window_seconds": 604800, "reset_at": 1_800_500_000}}}
    real_http, cloud.http_json = cloud.http_json, fake_http
    try:
        assert cloud.codex_installed()
        res = cloud.codex_fetch()
        assert res["plan"] == "plus" and [(r["name"], r["used"]) for r in res["limits"]] == [("Неделя", 31.5), ("5 часов", 7.0)]
        assert res["limits"][0]["resets_at"] == history._iso(1_800_500_000), res
        assert seen["url"].endswith("/wham/usage") and seen["headers"]["Authorization"] == "Bearer eyJfake-codex-access"
        assert seen["headers"]["ChatGPT-Account-Id"] == "acc-1"
        with open(storage.CODEX_AUTH, encoding="utf-8") as f:
            assert "fake-codex-refresh" in f.read()                # файл Codex только читаем, токен не обновляем

        def expired(*a, **k):
            raise RuntimeError("HTTP 401: {}")
        cloud.http_json = expired
        assert "запустите Codex" in expect_error(RuntimeError, cloud.codex_fetch)
        with open(storage.CODEX_AUTH, "w", encoding="utf-8") as f:
            json.dump({"auth_mode": "apikey", "OPENAI_API_KEY": "sk-fake"}, f)
        assert "не через аккаунт ChatGPT" in expect_error(RuntimeError, cloud.codex_fetch)
    finally:
        cloud.http_json = real_http
    step("Codex: лимиты недели и 5 часов из входа Codex, файл только читается, устаревший вход — понятная ошибка")


# ------------------------------------------------------------------ аккаунты 1.5.0
def fake_jwt(claims):
    import base64
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return "eyJhbGciOiJub25lIn0." + enc(claims) + ".sig"


def test_accounts():
    # имена: уникальны (без учёта регистра и пробелов), не пустые, не длиннее 32, не названия программ
    taken = ["alex", "Работа"]
    assert accounts.name_error("", taken) and accounts.name_error("  ", taken)
    assert accounts.name_error("ALEX", taken) and accounts.name_error(" работа ", taken)
    assert accounts.name_error("Claude Code", []) and accounts.name_error("x" * 40, [])
    assert accounts.name_error("Новое имя", taken) is None
    assert accounts.suggest_name("chatgpt", "alex@example.com", taken) == "Codex alex"
    assert accounts.suggest_name("claude", "alex@example.com", taken + ["Claude alex"]) == "Claude alex 2"
    assert accounts.suggest_name("google", "new@example.com", taken) == "new"
    assert accounts.suggest_product_name("google", []) == "Antigravity"
    assert accounts.suggest_product_name("google", ["Antigravity"]) == "Antigravity1"
    assert accounts.suggest_product_name("google", ["Antigravity", "Antigravity1"]) == "Antigravity2"
    assert accounts.suggest_product_name("claude", ["Claude Code"]) == "Claude Code1"
    assert accounts.suggest_product_name("chatgpt", ["Codex", "Codex1"]) == "Codex2"
    assert accounts.ident("google", "A@Example.com") == "a@example.com"
    assert accounts.ident("chatgpt", "A@x") == "codex:a@x" and accounts.ident("claude", "A@x") == "claude:a@x"
    step("имена аккаунтов: дубликат не применяется, при совпадении — приставка сервиса; автоимена программ с номером; ключи аккаунтов")

    # автосохранение обнаруженного аккаунта IDE в accounts.json (переживает logout, уважает ignored)
    real_login, real_load, real_save = ide_switch.stored_ide_login, cloud.load_accounts, cloud.save_accounts
    mem_accs = []
    cloud.load_accounts = lambda: list(mem_accs)
    cloud.save_accounts = lambda xs: (mem_accs.clear(), mem_accs.extend(xs))
    try:
        ide_switch.stored_ide_login = lambda: ("auto-ag@example.com", "1//fake-auto-rt")
        got = ide_switch.adopt_ide_account()
        assert got and got["email"] == "auto-ag@example.com"
        assert ide_switch.adopt_ide_account() is None  # повторно не дублируется
        ide_switch.stored_ide_login = lambda: None     # logout в IDE — запись в accounts.json остаётся
        assert any(a["email"] == "auto-ag@example.com" for a in cloud.load_accounts())
        ide_switch.stored_ide_login = lambda: ("ignored-ag@example.com", "1//fake-ign-rt")
        assert ide_switch.adopt_ide_account(ignored=["ignored-ag@example.com"]) is None
    finally:
        ide_switch.stored_ide_login, cloud.load_accounts, cloud.save_accounts = real_login, real_load, real_save

    # вход в профиль: программа записала файл — он шифруется, открытая копия удаляется, email известен
    pc = {"kind": "claude", "dir": "claude-test"}
    home = os.path.join(accounts.profiles_dir(), pc["dir"])
    os.makedirs(home, exist_ok=True)
    with open(os.path.join(home, ".credentials.json"), "w") as f:
        json.dump({"claudeAiOauth": {"accessToken": "sk-ant-oat-fake", "refreshToken": "sk-ant-ort-fake",
                                     "expiresAt": 0, "subscriptionType": "pro"}}, f)
    with open(os.path.join(home, ".claude.json"), "w") as f:
        json.dump({"oauthAccount": {"emailAddress": "c@example.com", "organizationUuid": "org-1"}}, f)
    pc = accounts.add_profile(accounts.finish_login(pc, timeout=5))
    assert pc["email"] == "c@example.com" and pc["org"] == "org-1"
    assert not os.path.exists(os.path.join(home, ".credentials.json"))
    with open(os.path.join(home, "creds.dat"), "rb") as f:
        assert b"sk-ant" not in f.read() or not WIN
    px = {"kind": "chatgpt", "dir": "chatgpt-test"}
    hx = os.path.join(accounts.profiles_dir(), px["dir"])
    os.makedirs(hx, exist_ok=True)
    access = fake_jwt({"exp": time.time() + 3600, "client_id": "app_fake"})
    with open(os.path.join(hx, "auth.json"), "w") as f:
        json.dump({"auth_mode": "chatgpt", "tokens": {"id_token": fake_jwt({"email": "x@example.com"}),
                   "access_token": access, "refresh_token": "rt-old", "account_id": "acc-x",
                   "oauth_provenance": {"client_id": "app_fake"}}}, f)
    px = accounts.add_profile(accounts.finish_login(px, timeout=5))
    assert px["email"] == "x@example.com" and px["account_id"] == "acc-x"
    assert [q["dir"] for q in accounts.load_profiles()] == ["claude-test", "chatgpt-test"]
    dup = {"kind": "chatgpt", "dir": "chatgpt-dup", "email": "X@example.com"}
    os.makedirs(os.path.join(accounts.profiles_dir(), dup["dir"]), exist_ok=True)
    assert "уже добавлен" in expect_error(RuntimeError, lambda: accounts.add_profile(dup))
    assert not os.path.exists(os.path.join(accounts.profiles_dir(), "chatgpt-dup"))
    empty = {"kind": "claude", "dir": "claude-empty"}
    os.makedirs(os.path.join(accounts.profiles_dir(), empty["dir"]), exist_ok=True)
    assert "время ожидания" in expect_error(RuntimeError, lambda: accounts.finish_login(empty, timeout=0))
    assert not os.path.exists(os.path.join(accounts.profiles_dir(), "claude-empty"))
    # вход идёт без окна; отмена останавливает программу входа и убирает папку; программа завершилась без входа —
    # в сообщении её последняя строка (без адресов)
    import subprocess as sp
    slow = {"kind": "chatgpt", "dir": "chatgpt-slow", "_out": [],
            "_proc": sp.Popen([sys.executable, "-c", "import time; time.sleep(30)"], creationflags=0x08000000)}
    os.makedirs(os.path.join(accounts.profiles_dir(), slow["dir"]), exist_ok=True)
    accounts.cancel_login(slow)
    assert "отменено" in expect_error(RuntimeError, lambda: accounts.finish_login(slow, timeout=20))
    assert slow["_proc"].poll() is not None and not os.path.exists(os.path.join(accounts.profiles_dir(), "chatgpt-slow"))
    quit_ = {"kind": "claude", "dir": "claude-quit", "_out": ["Opening browser", "https://x/authorize?a", "Login failed: denied"],
             "_proc": sp.Popen([sys.executable, "-c", "pass"], creationflags=0x08000000)}
    os.makedirs(os.path.join(accounts.profiles_dir(), quit_["dir"]), exist_ok=True)
    assert expect_error(RuntimeError, lambda: accounts.finish_login(quit_, timeout=20)) == "Login failed: denied"
    step("профиль: вход программы шифруется, открытая копия удаляется; повтор, отмена и несостоявшийся вход"
         " не сохраняются, причина — понятная")

    # лимиты по профилю: просроченные токены обновляет AI Limits и сохраняет зашифрованными
    calls = []

    def fake_http(url, data=None, headers=None, **k):
        calls.append((url, data, headers))
        if url == cloud.CLAUDE_TOKEN_URL:
            return {"access_token": "sk-ant-oat-new", "refresh_token": "sk-ant-ort-new", "expires_in": 3600}
        if url == cloud.CLAUDE_USAGE_URL:
            return {"seven_day": {"utilization": 12, "resets_at": None}}
        if url == cloud.OPENAI_TOKEN_URL:
            return {"access_token": fake_jwt({"exp": time.time() + 9 * 86400}), "refresh_token": "rt-new",
                    "id_token": fake_jwt({"email": "x@example.com"})}
        return {"plan_type": "pro", "rate_limit": {"secondary_window": {"used_percent": 4,
                                                                         "limit_window_seconds": 604800}}}
    real_http, cloud.http_json = cloud.http_json, fake_http
    try:
        res = cloud.claude_fetch(pc)
        assert res["plan"] == "pro" and res["limits"][0]["used"] == 12.0
        assert accounts.read_secret(pc)["claudeAiOauth"]["refreshToken"] == "sk-ant-ort-new"
        res = cloud.codex_fetch(px)  # токен истекает меньше чем через сутки — обновляется заранее
        ref = next(c for c in calls if c[0] == cloud.OPENAI_TOKEN_URL)
        assert ref[1]["client_id"] == "app_fake" and ref[1]["refresh_token"] == "rt-old", ref
        assert res["plan"] == "pro" and accounts.read_secret(px)["tokens"]["refresh_token"] == "rt-new"
        assert calls[-1][2]["ChatGPT-Account-Id"] == "acc-x"
        del calls[:]
        cloud.codex_fetch(px)  # свежий токен — без обновления
        assert not any(c[0] == cloud.OPENAI_TOKEN_URL for c in calls)

        def no_org(url, data=None, headers=None, **k):  # подписка не оплачена — понятное сообщение
            if url == cloud.CLAUDE_USAGE_URL:
                e = RuntimeError("HTTP 403: OAuth authentication is currently not allowed for this organization.")
                e.code = 403
                raise e
            return fake_http(url, data, headers, **k)
        cloud.http_json = no_org
        msg = expect_error(RuntimeError, lambda: cloud.claude_fetch(pc))
        assert msg.startswith("Подписка не активна") and "HTTP" not in msg, msg
    finally:
        cloud.http_json = real_http
    accounts.remove_profile(px)
    assert not os.path.exists(hx) and [q["dir"] for q in accounts.load_profiles()] == ["claude-test"]
    step("профили: лимиты Claude и ChatGPT, обновление их токенов (с сохранением), удаление вместе с папкой")

    STORE["blob"] = cred("old@example.com")
    assert ide_switch.stored_ide_login() == ("old@example.com", FAKE_R)
    history._series = None
    history.record(None, [], items=[("claude", {"limits": [{"name": "Неделя", "used": 5, "resets_at": None}]})])
    assert history.rename_key("claude", "claude:me@example.com") == 1
    history._series = None
    assert history.series("claude:me@example.com", "Неделя", 0) and not history.series("claude", "Неделя", 0)
    step("вход IDE Antigravity для закрытой IDE; перенос истории Claude/Codex на ключи аккаунтов")


# ------------------------------------------------------------------ вывод без токенов


def test_codex_switch():
    """«→ в Codex»: копия входа, закрытие приложения, прежний вход — в профиль, запись, проверка, запуск; откат."""
    storage.CODEX_AUTH = os.path.join(storage.APPDIR, "codex_home", "auth.json")
    os.makedirs(os.path.dirname(storage.CODEX_AUTH), exist_ok=True)

    def auth(email):
        return {"auth_mode": "chatgpt", "tokens": {"id_token": fake_jwt({"email": email}), "access_token": "at-" + email,
                                                    "refresh_token": "rt-" + email, "account_id": "acc-" + email}}
    with open(storage.CODEX_AUTH, "w", encoding="utf-8") as f:
        json.dump(auth("main@example.com"), f)
    target = {"kind": "chatgpt", "dir": "chatgpt-target", "email": "two@example.com", "account_id": "acc-two"}
    os.makedirs(os.path.join(accounts.profiles_dir(), target["dir"]), exist_ok=True)
    accounts.write_secret(target, auth("two@example.com"))
    accounts.save_profiles([q for q in accounts.load_profiles() if q["kind"] != "chatgpt"] + [target])

    app = "C:\\Program Files\\WindowsApps\\OpenAI.Codex_26.1.0_x64__pubid\\app\\ChatGPT.exe"
    procs = {}

    def launch():
        procs.update({11: ("ChatGPT.exe", app), 12: ("codex.exe", app.replace("ChatGPT.exe", "resources\\codex.exe"))})
    launch()
    calls, started = [], []
    real = (winapi._win_processes, winapi._win_process_text, winapi._run_hidden, winapi._win_window_pids,
            codex_switch.start_app)
    winapi._win_processes = lambda: [(pid, n) for pid, (n, _) in procs.items()]
    winapi._win_process_text = lambda pid, what: procs.get(pid, (None, None))[1]

    def run(args, timeout=8):
        calls.append(args)
        for pid in [p for p, (_, path) in procs.items() if "OpenAI.Codex_" in path]:
            procs.pop(pid)  # приложение закрылось
    winapi._run_hidden = run
    winapi._win_window_pids = lambda: set(procs)
    codex_switch.start_app = started.append
    try:
        assert codex_switch.app_family() == "OpenAI.Codex_pubid" and not codex_switch.cli_running()
        # ревью 13.12.2026: консольная Codex из npm (родной exe) — тоже «в терминале»; помощник песочницы — нет
        procs[90] = ("codex-x86_64-pc-windows-msvc.exe", "C:\\npm\\node_modules\\@openai\\codex\\codex-x86_64-pc-windows-msvc.exe")
        procs[91] = ("codex-command-runner.exe", "C:\\x\\home\\.sandbox-bin\\codex-command-runner.exe")
        npm_seen = codex_switch.cli_running()
        procs.pop(90)
        assert npm_seen and not codex_switch.cli_running()
        procs.pop(91)
        r = codex_switch.switch(target)
        assert r["email"] == "two@example.com" and r["created"] and r["restarted"], r
        assert accounts.codex_ide_email() == "two@example.com" and started == ["OpenAI.Codex_pubid"]
        assert calls and "/F" not in calls[0]                             # сначала — штатное закрытие
        kept = r["kept"]
        assert kept["email"] == "main@example.com" and kept in accounts.load_profiles()
        assert accounts.read_secret(kept)["tokens"]["refresh_token"] == "rt-main@example.com"  # прежний вход сохранён
        bdir = codex_switch.backups_dir()
        names = os.listdir(bdir)
        assert len(names) == 1 and b"rt-main" not in open(os.path.join(bdir, names[0]), "rb").read()  # зашифрована
        assert codex_switch.switch(target)["kept"] is None                # уже в нём — ничего не делаем

        r = codex_switch.switch(kept)                                      # обратно (приложение закрыто)
        assert accounts.codex_ide_email() == "main@example.com" and not r["created"] and not r["restarted"]
        assert accounts.read_secret(target)["tokens"]["access_token"] == "at-two@example.com"  # свежий вход — в профиль

        procs[20] = ("codex.exe", "C:\\Tools\\codex\\codex.exe")            # Codex в терминале — не трогаем
        expect_error(RuntimeError, lambda: codex_switch.switch(target))
        assert accounts.codex_ide_email() == "main@example.com"
        procs.clear()

        launch()                                                           # Codex в трее (окна нет) — смена тихая
        started.clear()
        winapi._win_window_pids = lambda: set()
        r = codex_switch.switch(target)
        assert accounts.codex_ide_email() == "two@example.com" and not r["restarted"] and started == [], (r, started)
        assert not codex_switch.app_pids()                                 # приложение закрыто (держало вход в памяти)
        codex_switch.switch(kept)
        winapi._win_window_pids = lambda: set(procs)

        launch()
        started.clear()
        real_write = codex_switch._write_auth
        codex_switch._write_auth = lambda raw: real_write(
            json.dumps(auth("bad@example.com")).encode() if b"at-two@" in raw else raw)
        err = expect_error(RuntimeError, lambda: codex_switch.switch(target))  # записалось не то — откат
        codex_switch._write_auth = real_write
        assert "записался" in err and accounts.codex_ide_email() == "main@example.com", err
        assert started == ["OpenAI.Codex_pubid"]                          # приложение запущено снова
        assert len(os.listdir(bdir)) <= codex_switch.KEEP_BACKUPS
    finally:
        (winapi._win_processes, winapi._win_process_text, winapi._run_hidden, winapi._win_window_pids,
         codex_switch.start_app) = real
        for q in accounts.load_profiles():  # следующим проверкам — прежний набор профилей
            if q["kind"] == "chatgpt":
                accounts.remove_profile(q)
    step("«→ в Codex»: копия входа, штатное закрытие приложения, прежний вход — в профиль (новый, если не добавлен),"
         " запуск снова; Codex в терминале — отказ; не тот аккаунт после записи — откат")


def test_claude_switch():
    """«→ в Claude»: копия входа, прежний вход — в профиль, запись токенов и аккаунта без потери остального, откат."""
    home = os.path.join(storage.APPDIR, "claude_home")
    os.makedirs(home, exist_ok=True)
    real_cfg, real_creds, real_ddir = claude_switch.config_path, storage.CLAUDE_CREDS, claude_switch.desktop_data_dir
    claude_switch.desktop_data_dir = lambda: None
    claude_switch.config_path = lambda: os.path.join(home, ".claude.json")
    storage.CLAUDE_CREDS = os.path.join(home, ".claude", ".credentials.json")

    def oauth(email):
        return {"accessToken": "sk-ant-oat-" + email, "refreshToken": "sk-ant-ort-" + email, "expiresAt": 1}
    storage.atomic_write_json(storage.CLAUDE_CREDS, {"claudeAiOauth": oauth("main@example.com"), "mcpOAuth": {"m": 1}})
    storage.atomic_write_json(claude_switch.config_path(), {
        "projects": {"x": 1}, "oauthAccount": {"emailAddress": "main@example.com", "organizationUuid": "org-main"}})
    target = {"kind": "claude", "dir": "claude-target", "email": "two@example.com", "org": "org-two"}
    os.makedirs(os.path.join(accounts.profiles_dir(), target["dir"]), exist_ok=True)
    accounts.write_secret(target, {"claudeAiOauth": oauth("two@example.com")})
    storage.atomic_write_json(accounts.profile_path(target, ".claude.json"),
                              {"oauthAccount": {"emailAddress": "two@example.com", "organizationUuid": "org-two",
                                                "displayName": "Two"}})
    before = accounts.load_profiles()
    accounts.save_profiles(before + [target])
    try:
        # ревью 13.12.2026: профиль, добавленный через окно, — UUID только в .claude.json его папки
        p2 = {"kind": "claude", "dir": "claude-uuid", "email": "u@example.com"}
        os.makedirs(os.path.join(accounts.profiles_dir(), p2["dir"]), exist_ok=True)
        accounts.write_secret(p2, {"claudeAiOauth": oauth("u@example.com")})
        storage.atomic_write_json(accounts.profile_path(p2, ".claude.json"),
                                  {"oauthAccount": {"emailAddress": "u@example.com", "accountUuid": "u-dot"}})
        accounts.save_profiles(accounts.load_profiles() + [p2])
        assert (claude_switch._find_profile_by_uuid("u-dot") or {}).get("dir") == "claude-uuid"
        accounts.remove_profile(p2)
        r = claude_switch.switch(target)
        cfg = json.load(open(claude_switch.config_path(), encoding="utf-8"))
        creds = json.load(open(storage.CLAUDE_CREDS, encoding="utf-8"))
        assert r["email"] == "two@example.com" and r["created"], r
        assert cfg["oauthAccount"]["displayName"] == "Two" and cfg["projects"] == {"x": 1}   # остальное не тронуто
        assert creds["claudeAiOauth"]["accessToken"] == "sk-ant-oat-two@example.com" and creds["mcpOAuth"] == {"m": 1}
        kept = r["kept"]
        assert kept["email"] == "main@example.com" and kept["org"] == "org-main"
        saved = accounts.read_secret(kept)
        assert saved["claudeAiOauth"]["refreshToken"] == "sk-ant-ort-main@example.com"
        assert saved["oauthAccount"]["organizationUuid"] == "org-main"
        names = os.listdir(claude_switch.backups_dir())
        assert len(names) == 1 and b"sk-ant" not in open(os.path.join(claude_switch.backups_dir(), names[0]), "rb").read()
        assert claude_switch.switch(target)["kept"] is None                # уже в нём — ничего не делаем

        r = claude_switch.switch(kept)                                     # обратно — аккаунт и токены прежние
        cfg = json.load(open(claude_switch.config_path(), encoding="utf-8"))
        assert cfg["oauthAccount"]["emailAddress"] == "main@example.com" and not r["created"]
        assert accounts.read_secret(target)["claudeAiOauth"]["accessToken"] == "sk-ant-oat-two@example.com"

        real_write = claude_switch._write
        claude_switch._write = lambda o, a: real_write(o, dict(a, emailAddress="bad@example.com")) \
            if (a or {}).get("emailAddress") == "two@example.com" else real_write(o, a)
        err = expect_error(RuntimeError, lambda: claude_switch.switch(target))  # записалось не то — откат
        claude_switch._write = real_write
        cfg = json.load(open(claude_switch.config_path(), encoding="utf-8"))
        creds = json.load(open(storage.CLAUDE_CREDS, encoding="utf-8"))
        assert "записался" in err and cfg["oauthAccount"]["emailAddress"] == "main@example.com", err
        assert creds["claudeAiOauth"]["accessToken"] == "sk-ant-oat-main@example.com"

        # после logout (claudeAiOauth удалён, mcpOAuth и oauthAccount остались): claude_installed=False,
        # claude_ide_email=None, и switch() для того же email всё равно записывает токен обратно
        storage.atomic_write_json(storage.CLAUDE_CREDS, {"mcpOAuth": {"m": 1}})
        assert not cloud.claude_installed() and accounts.claude_ide_email() is None
        claude_switch.switch(kept)
        creds = json.load(open(storage.CLAUDE_CREDS, encoding="utf-8"))
        assert cloud.claude_installed() and creds["claudeAiOauth"]["accessToken"] == "sk-ant-oat-main@example.com"

        # Claude for Windows (Desktop): после выхода нет кэша токена и UUID -> claude_ide_email=None
        # (флаг размера окна windowSizeWasSignedIn=True не считается входом);
        # переключение сохраняет Desktop-сессию прежнего аккаунта и восстанавливает целевую
        ddir = os.path.join(TMP, "claude_pzs8test")
        os.makedirs(os.path.join(ddir, "Network"), exist_ok=True)
        with open(os.path.join(ddir, "Network", "Cookies"), "wb") as f:
            f.write(b"cookies-main")
        storage.atomic_write_json(os.path.join(ddir, "config.json"), {
            "windowSizeWasSignedIn": True, "other": 42,
        })
        real_procs, real_pids, real_stop, real_start = (
            claude_switch._desktop_procs, claude_switch.desktop_pids, claude_switch.stop_desktop, claude_switch.start_desktop
        )
        started = []
        claude_switch.desktop_data_dir = lambda: ddir
        claude_switch._desktop_procs = lambda: []
        claude_switch.desktop_pids = lambda: []
        real_wp, claude_switch.LAUNCH_WAIT = winapi._win_window_pids, 0.2
        claude_switch.stop_desktop = lambda timeout=10: None
        claude_switch.start_desktop = lambda fam=None, exe=None: started.append(fam)
        try:
            assert not cloud.claude_installed() and accounts.claude_ide_email() is None  # Desktop разлогинен -> нет плитки и метки
            assert claude_switch.desktop_state(ddir) == {"signed_in": False, "account_uuid": ""}
            assert not claude_switch.has_desktop_session(target)
            # сохраняем целевую Desktop-сессию для target (two@example.com)
            claude_switch.save_desktop_session(target, {
                "signed_in": True, "account_uuid": "u-two",
                "cfg": {"windowSizeWasSignedIn": True, "lastKnownAccountUuid": "u-two", "oauth:tokenCache": "tc-two"},
                "cookies": __import__("base64").b64encode(b"cookies-two").decode("ascii"),
            })
            claude_switch.switch(target)
            assert open(os.path.join(ddir, "Network", "Cookies"), "rb").read() == b"cookies-two"
            dcfg = json.load(open(os.path.join(ddir, "config.json"), encoding="utf-8"))
            assert dcfg["windowSizeWasSignedIn"] is True and dcfg["oauth:tokenCache"] == "tc-two" and dcfg["other"] == 42
            assert started == [], started                                 # приложение закрыто — без запуска
            assert claude_switch.desktop_state(ddir) == {"signed_in": True, "account_uuid": "u-two"}
            assert claude_switch.has_desktop_session(target)

            # приложение открыто: после смены запускается снова; окно не появилось — второй запуск и «не открылось»
            claude_switch.desktop_pids = lambda: [1]
            winapi._win_window_pids = lambda: {1}
            r = claude_switch.switch(kept)
            assert started == ["Claude_pzs8test"] and r["restarted"] and not r["not_started"], (started, r)
            # ревью 13.12.2026: у kept нет входа приложения — смена его очистила; плитка и метка — по Claude Code
            assert claude_switch.desktop_state(ddir)["signed_in"] is False and claude_switch.cleared_by_switch()
            assert cloud.claude_installed() and accounts.claude_ide_email() == "main@example.com"
            win = {"n": 0}
            def wins():  # окно есть до закрытия (проверка «открыто»), после запуска — нет
                win["n"] += 1
                return {1} if win["n"] == 1 else set()
            winapi._win_window_pids = wins
            started.clear()
            r = claude_switch.switch(target)
            assert started == ["Claude_pzs8test"] and r["not_started"], (started, r)  # одна попытка
            assert not claude_switch.cleared_by_switch()                   # у target вход приложения есть
            # ручной выход в приложении (отметки нет) — плитки по-прежнему нет
            storage.atomic_write_json(os.path.join(ddir, "config.json"), {"windowSizeWasSignedIn": True})
            assert not cloud.claude_installed() and accounts.claude_ide_email() is None
            # обычная установка (не Store): семейства пакета нет — запуск тем exe, что работал
            launched, real_popen = [], claude_switch.subprocess.Popen
            claude_switch.desktop_data_dir = lambda: os.path.join(TMP, "Claude")
            exe = os.path.join(TMP, "AnthropicClaude", "app-1.0", "claude.exe")
            os.makedirs(os.path.dirname(exe), exist_ok=True)
            open(exe, "wb").close()
            claude_switch.subprocess.Popen = lambda args, **kw: launched.append(args)
            try:
                real_start(None, exe)
            finally:
                claude_switch.subprocess.Popen = real_popen
            assert launched == [[exe]], launched
        finally:
            claude_switch._desktop_procs, claude_switch.desktop_pids, claude_switch.stop_desktop, claude_switch.start_desktop = (
                real_procs, real_pids, real_stop, real_start
            )
            winapi._win_window_pids, claude_switch.LAUNCH_WAIT = real_wp, 15
    finally:
        claude_switch.config_path, storage.CLAUDE_CREDS, claude_switch.desktop_data_dir = real_cfg, real_creds, real_ddir
        for q in accounts.load_profiles():
            if q["dir"] not in {b["dir"] for b in before}:
                accounts.remove_profile(q)
    step("«→ в Claude»: копия входа, прежний вход — в профиль (новый, если не добавлен), токены и аккаунт"
         " записаны без потери настроек и mcpOAuth; не тот аккаунт после записи — откат")


def test_no_tokens_in_output():
    cloud.load_accounts = lambda: [{"email": "a@example.com", "refresh_token": FAKE_R}]
    cloud.claude_fetch = lambda: {"plan": "pro", "limits": []}
    cloud.codex_installed = lambda: True
    cloud.codex_fetch = lambda profile=None: {"plan": "plus", "limits": [{"name": "Неделя", "used": 12.0, "resets_at": None}]}
    cloud.claude_fetch = lambda profile=None: {"plan": "pro", "limits": []}
    ide_local.local_ide_quota = lambda: {}
    cloud.ag_fetch = lambda acc, all_models=False, local=None: {"plan": "Pro", "models": [], "credits": None,
                                                                 "source": "облако"}
    claude, ag, codex, profiles = limits.collect(False)
    assert [p["email"] for p, _ in profiles] == ["c@example.com"]      # профиль Claude из test_accounts
    out = json.dumps(limits.to_jsonable(claude, ag, codex, profiles), ensure_ascii=False)
    assert '"claude:c@example.com"' in out and "Claude · c@example.com" in limits.render(claude, ag, 80, codex, profiles)
    assert "a@example.com" in out and '"codex": {"plan": "plus"' in out, out
    assert "Codex" in limits.render(claude, ag, 80, codex)
    assert not any(x in out for x in ("1//", "ya29.", "dpapi:", "refresh_token")), out
    ide_local._ide_log("проверка", {"access_token": FAKE_A + "x" * 80, "t": FAKE_R + "y" * 80})
    with open(ide_local.IDE_LOG, encoding="utf-8") as f:
        assert "ya29." not in f.read()
    try:
        raise RuntimeError("сбой с токеном " + FAKE_A + "z" * 40)
    except RuntimeError:
        storage.log_exception("проверка", *sys.exc_info())
    with open(storage.APP_LOG, encoding="utf-8") as f:
        text = f.read()
    assert limits.__version__ in text and "ya29.fake" not in text, text[-300:]
    step("вывод --json, журнал смены аккаунта и журнал ошибок без токенов")


# ------------------------------------------------------------------ история и прогноз
def test_desktop_sessions():
    """Перенос сессий вкладки Code приложения Claude между папками аккаунтов (01.12.2026)."""
    import desktop_sessions as DS
    import shutil
    base = os.path.join(TMP, "claude_sessions_test")
    shutil.rmtree(base, ignore_errors=True)
    a, b = os.path.join(base, "accA", "orgA"), os.path.join(base, "accB", "orgB")
    os.makedirs(a); os.makedirs(b)

    def put(fold, sid, title, last=1000, archived=False):
        with open(os.path.join(fold, sid + ".json"), "w", encoding="utf-8") as f:
            json.dump({"sessionId": sid, "title": title, "lastActivityAt": last, "isArchived": archived}, f)
    put(a, "local_1111", "one", 3000)
    put(a, "local_2222", "two", 2000)
    put(a, "local_3333", "arch", 1000, archived=True)
    put(a, "local_4444", "gone")
    open(os.path.join(a, "deleted_4444"), "w").write("1")                # удалённая — в списке не видна
    put(b, "local_2222", "two-b", 500)                                   # совпадение
    put(b, "local_9999", "own-b")                                        # своя сессия цели
    open(os.path.join(b, "deleted_5555"), "w").write("1")
    put(a, "local_5555", "deleted-at-b")
    with open(os.path.join(a, "local_6666.json"), "w", encoding="utf-8") as f:   # боковой чат сессии local_1111
        json.dump({"title": "side", "lastActivityAt": 100,
                   "spawnedFrom": {"sessionId": "local_1111", "sideSession": True}}, f)
    with open(os.path.join(a, "local_7777.json"), "w", encoding="utf-8") as f:   # форк local_1111 — свой разговор
        json.dump({"title": "fork", "lastActivityAt": 90,
                   "spawnedFrom": {"sessionId": "local_1111", "sideSession": True, "userFork": True}}, f)
    assert DS.with_side_chats(a, ["local_1111"]) == ["local_1111", "local_6666"]  # форк — своей галочкой
    assert [(s["id"], s["fork"]) for s in DS.list_sessions(a) if s["parent"]] == [("local_6666", False),
                                                                                  ("local_7777", True)]
    os.remove(os.path.join(a, "local_6666.json"))
    os.remove(os.path.join(a, "local_7777.json"))
    ss = DS.list_sessions(a)
    assert [s["id"] for s in ss] == ["local_1111", "local_2222", "local_3333", "local_5555"], ss
    assert [s["archived"] for s in ss] == [False, False, True, False]
    assert DS.conflicts(["local_1111", "local_2222", "local_5555"], b) == {"local_2222": "same", "local_5555": "deleted"}
    real_backups = DS.backups_dir
    DS.backups_dir = lambda: os.path.join(base, "backups")
    try:
        # совпадение «Пропустить», удалённая у цели — пропуск; своя сессия цели не тронута
        r = DS.move({a: ["local_1111", "local_2222", "local_5555"]}, b)
        assert r["moved"] == ["local_1111"] and sorted(r["skipped"]) == ["local_2222", "local_5555"] and not r["failed"], r
        assert not os.path.exists(os.path.join(a, "local_1111.json")) and os.path.exists(os.path.join(b, "local_1111.json"))
        assert json.load(open(os.path.join(b, "local_2222.json")))["title"] == "two-b"
        assert os.path.exists(os.path.join(b, "local_9999.json"))
        # «Заменить»; затем работа после переноса и отмена: перенесённое — обратно в нынешнем виде, заменённое — прежним
        r = DS.move({a: ["local_2222"]}, b, replace=["local_2222"])
        assert r["moved"] == ["local_2222"] and json.load(open(os.path.join(b, "local_2222.json")))["title"] == "two"
        put(b, "local_2222", "two-after-work", 9000)
        put(b, "local_7777", "new-after")                                # новая сессия после переноса
        assert DS.undo() == 1
        assert json.load(open(os.path.join(a, "local_2222.json")))["title"] == "two-after-work"
        assert json.load(open(os.path.join(b, "local_2222.json")))["title"] == "two-b"
        assert os.path.exists(os.path.join(b, "local_7777.json")) and os.path.exists(os.path.join(b, "local_1111.json"))
        assert DS.last_journal() is None and DS.undo() == 0              # отменить можно только последний
        # ревью 13.12.2026: пометка архива у цели относилась к заменённой; отмена, когда перенесённую у цели удалили
        with open(os.path.join(b, DS.ARCHIVE), "w", encoding="utf-8") as f:
            json.dump({"archived": ["local_2222"], "v": 1}, f)
        r = DS.move({a: ["local_2222"]}, b, replace=["local_2222"])
        assert r["moved"] == ["local_2222"] and "local_2222" not in DS._archived(b)
        assert json.load(open(os.path.join(b, DS.ARCHIVE), encoding="utf-8"))["v"] == 1   # прочее в индексе — как было
        os.remove(os.path.join(b, "local_2222.json"))                     # перенесённую у цели удалили
        assert DS.undo() == 0
        assert json.load(open(os.path.join(b, "local_2222.json")))["title"] == "two-b" and "local_2222" in DS._archived(b)
        os.remove(os.path.join(b, DS.ARCHIVE))
        put(a, "local_2222", "two-after-work", 9000)                      # следующим шагам — как было
        # сбой посреди переноса — всё возвращается из копии
        put(a, "local_8888", "eight")
        real_remove, calls = os.remove, []

        def bad_remove(path):
            calls.append(path)
            if len(calls) == 2:
                raise OSError("занято")
            real_remove(path)
        DS.os.remove = bad_remove
        try:
            r = DS.move({a: ["local_2222", "local_8888"]}, b, replace=["local_2222"])
        finally:
            DS.os.remove = real_remove
        assert r["failed"] and not r["moved"], r
        assert os.path.exists(os.path.join(a, "local_2222.json")) and os.path.exists(os.path.join(a, "local_8888.json"))
        assert json.load(open(os.path.join(b, "local_2222.json")))["title"] == "two-b"
        assert not os.path.exists(os.path.join(b, "local_8888.json"))
        assert len([x for x in os.listdir(DS.backups_dir()) if x.startswith("sessions_")]) <= DS.KEEP
    finally:
        DS.backups_dir = real_backups
        shutil.rmtree(base, ignore_errors=True)
    step("сессии приложения Claude: перенос, «Заменить»/«Пропустить», удалённые у цели, отмена по журналу, возврат при сбое")


def test_history():
    history._series = None
    t0 = 1_800_000_000.0  # условное «сейчас»
    H = 3600
    iso = history._iso

    def claude(week, five, reset):
        return {"plan": "pro", "limits": [
            {"name": "Неделя", "used": week, "resets_at": iso(reset)},
            {"name": "5 часов", "used": five, "resets_at": iso(t0 + 4 * H)}]}

    reset = t0 + 5 * 24 * H
    week = "Неделя"
    assert history.record(claude(40, 1, reset), [], now=t0) == 2
    assert history.record(claude(40, 1, reset), [], now=t0 + 60) == 0    # то же значение через минуту
    assert history.record(claude(40, 1, reset), [], now=t0 + 700) == 2   # то же значение через 10+ минут
    cached = [("a@example.com", {"models": [{"name": "Неделя", "used": 50, "resets_at": iso(reset), "seen": "x"},
                                            {"name": "5 часов", "used": None, "resets_at": None}]})]
    assert history.record(None, cached, now=t0 + 800) == 0               # значения из кэша и пустые не пишем
    assert history.forecast("claude", week, 40.2, iso(reset), now=t0 + 1800) is None  # мало данных
    step("история: запись, пропуск повторов и значений из кэша")

    # недельный лимит: 20 % за двухчасовую сессию — не темп на круглые сутки, а средний с начала периода за отрезок
    # не короче 6 часов (30.11.2026; сутки сами по себе дали бы 20 % в сутки): 20 / 6 % в час, 40 % — на 12 часов
    now = t0 + 2 * H
    fc = history.forecast("claude", week, 60, iso(reset), now=now)
    assert fc and fc["before_reset"] and abs(fc["rate"] - 20 / 6) < 0.01 and abs(fc["left"] - 12 * H) < 5, fc
    assert fc["line"].startswith("хватит на 12 часов, до ") and fc["when"] == history.when_text(now + 12 * H, now), fc["line"]
    far = history.forecast("claude", week, 60, iso(now + 10 * H), now=now)
    assert far and not far["before_reset"] and far["line"] is None       # сброс наступит раньше исчерпания
    assert history.forecast("claude", week, 40, iso(reset), now=now) is None    # расход не растёт
    assert history.forecast("claude", week, 100, iso(reset), now=now) is None
    assert history.forecast("claude", "Другое окно", 60, iso(reset), now=now) is None
    # 5-часовой лимит: темп текущей сессии — 30 % за час, остаток 69 % -> 2 часа 18 минут
    five = history.forecast("claude", "5 часов", 31, iso(t0 + 4 * H), now=t0 + H)
    assert five and five["before_reset"] and abs(five["rate"] - 30) < 0.01, five
    assert five["line"].startswith("хватит на 2 часа 18 минут, до "), five["line"]
    assert set(history.forecasts(claude(60, 1, reset), [], now=now)) == {("claude", week)}
    step("прогноз: суточный расход для недели, темп сессии для 5 часов, «хватит на …, до …»")

    def acc(used, ts):  # сброс лимита: темп считается только по точкам после падения
        return history.record(None, [("B@example.com", {"models": [
            {"name": "Неделя", "used": used, "resets_at": iso(ts + 100 * H)}]})], now=ts)
    acc(90, t0), acc(95, t0 + H), acc(2, t0 + 2 * H), acc(3, t0 + 3 * H)
    fc = history.forecast("b@example.com", "Неделя", 4, iso(t0 + 104 * H), now=t0 + 4 * H)
    assert fc and abs(fc["rate"] - 2 / 6) < 0.01, fc                     # после сброса: 2 -> 4 за 2 ч — за 6 ч
    assert len(history.series("B@example.com", "Неделя", t0)) == 4
    step("прогноз после сброса лимита считается заново")
    def wk(key, used, ts, rs):
        return history.record(None, [(key, {"models": [{"name": "Неделя", "used": used, "resets_at": iso(rs)}]})], now=ts)
    rs = t0 + 150 * H                                                     # период начался за 18 ч до t0
    for i in range(13):                                                  # постоянная нагрузка: 2 % в час 12 часов
        wk("c@example.com", 2 * i, t0 + i * H, rs)
    fc = history.forecast("c@example.com", "Неделя", 24, iso(rs), now=t0 + 12 * H)
    assert fc and abs(fc["rate"] - 2) < 0.01, fc                          # средний за период, а не 24 % в сутки
    wk("d@example.com", 0, t0 - 17 * H, rs)                              # 2 % в начале периода, затем простой,
    wk("d@example.com", 2, t0 - 16 * H, rs)                              # сегодня 10 % за час
    wk("d@example.com", 2, t0 + 30 * H, rs)
    fc = history.forecast("d@example.com", "Неделя", 12, iso(rs), now=t0 + 31 * H)
    assert fc and abs(fc["rate"] - 10 / 24) < 0.01, fc                    # сутки: 10 % в сутки (средний — 12 / 48 ч)
    step("прогноз недели: не медленнее среднего с начала периода (отрезок не короче 6 ч)")

    now = t0 + 5 * H  # хранение 60 дней: старые строки убираются из файла при загрузке
    with open(history.history_file(), "a", encoding="utf-8", newline="") as f:
        f.write(iso(now - 61 * 86400) + ",claude,5 часов,7,\nиспорченная строка\n")
        f.write(iso(now - 60) + ",claude,Неделя (все модели),77,\n")  # прежнее название окна
    history._series = None
    data = history.load(now)
    assert all(ts >= now - 60 * 86400 for pts in data.values() for ts, _, _ in pts)
    with open(history.history_file(), encoding="utf-8") as f:
        text = f.read()
    assert "испорченная" not in text and iso(now - 61 * 86400) not in text and iso(t0) in text
    history._series = None
    assert sum(len(p) for p in history.load(now).values()) == sum(len(p) for p in data.values())
    assert history.series("claude", "Неделя", now - 120)[-1][1] == 77 and ("claude", "Неделя (все модели)") not in data
    assert ":" in history.when_text(now, now) and len(history.when_text(now + 3 * 86400, now).split()) == 2
    step("история хранится 60 дней: устаревшие и испорченные строки убираются")

    # график: простой между сессиями — значение держится до сброса, падает до нуля, лежит на нуле до новой точки
    pts = [(0, 10, 9000), (600, 40, 9000), (40000, 2, 58000), (40600, 5, 58000)]
    assert history.graph_path(pts) == [
        (False, [(0, 10), (600, 40), (9000, 40)]),
        (True, [(9000, 40), (9000, 0.0), (40000, 0.0), (40000, 2)]),
        (False, [(40000, 2), (40600, 5)])], history.graph_path(pts)
    # сброс без известного времени: вертикальный спуск у следующей точки, дальше нули — тонко
    pts = [(0, 90, None), (600, 100, None), (1200, 0, None), (1800, 0, None), (2400, 7, None)]
    assert history.graph_path(pts) == [
        (False, [(0, 90), (600, 100), (1200, 100)]),
        (True, [(1200, 100), (1200, 0), (1800, 0)]),
        (False, [(1800, 0), (2400, 7)])], history.graph_path(pts)
    step("график: без косой линии через простой; сбросы и нули отдельно (тонкой линией)")


# ------------------------------------------------------------------ переводы
def test_translations():
    import ast
    import re
    src_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
    used = {}
    for name in sorted(os.listdir(src_dir)):
        if not name.endswith((".py", ".pyw")) or name == "i18n.py":
            continue
        with open(os.path.join(src_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "T" and n.args \
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                used.setdefault(n.args[0].value, []).append((name, n.lineno, {k.arg for k in n.keywords}))
    assert len(used) > 100, len(used)
    fields = lambda s: set(re.findall(r"\{(\w+)\}", s))
    for text, places in used.items():
        assert text in i18n.TEXTS, ("нет перевода", text, places[0][:2])
        for name, line, given in places:  # все подстановки строки переданы при вызове
            assert fields(text) <= given, ("не переданы подстановки", text, name, line)
    for text, pair in i18n.TEXTS.items():
        assert len(pair) == 2 and all(pair), text
        for tr in pair:
            assert fields(tr) == fields(text), ("подстановки перевода не совпадают", text, tr)
    for name in ("Неделя", "5 часов", "облако", "данные Antigravity", "1 мин", "выкл"):
        assert name in i18n.TEXTS, name  # строки, которые переводятся при показе, а не в месте появления
    assert i18n.set_lang("xx") == "en" and i18n.T("Неделя") == "Week" and i18n.day(0) == "Mon"
    assert i18n.set_lang("uk") == "uk" and i18n.T("Добавлен {email}", email="a@b") == "Додано a@b"
    assert i18n.duration(2 * 86400 + 5 * 3600) == "2 дні 5 годин" and i18n.duration(3600) == "1 годину"
    i18n.set_lang("en")
    assert i18n.duration(86400) == "1 day" and i18n.duration(2 * 86400 + 3600) == "2 days 1 hour"
    i18n.set_lang("ru")
    assert [i18n.duration(s) for s in (60, 21 * 60, 2 * 3600, 5 * 3600 + 120, 11 * 86400, 86400 + 3600)] == \
        ["1 минуту", "21 минуту", "2 часа", "5 часов 2 минуты", "11 дней", "1 день 1 час"]
    i18n.set_lang("en")
    assert i18n.T("сеть: {reason}", reason="x") == "network: x"
    assert i18n.set_lang("ru") == "ru" and i18n.T("Неделя") == "Неделя"
    # немецкий, французский, китайский (1.7.2): перевод каждой строки, те же подстановки; порядок языков (владелец)
    import i18n_extra
    assert [c for c, _ in i18n.LANGS] == ["en", "de", "fr", "uk", "zh", "ru"], i18n.LANGS
    assert [n for _, n in i18n.LANGS] == ["EN", "DE", "FR", "UA", "ZH", "RU"]
    for text, pair in i18n.TEXTS.items():
        row = i18n_extra.ROWS.get(pair[0])
        assert row and len(row) == 3 and all(row), ("нет перевода DE/FR/ZH", pair[0])
        for tr in row:
            assert fields(tr) == fields(text), ("подстановки перевода не совпадают", pair[0], tr)
    for code, week, day0, dur in (("de", "Woche", "Mo", "2 Tage 1 Stunde"), ("fr", "Semaine", "lun", "2 jours 1 heure"),
                                  ("zh", "每周", "周一", "2天1小时")):
        assert i18n.set_lang(code) == code and i18n.T("Неделя") == week and i18n.day(0) == day0, code
        assert i18n.duration(2 * 86400 + 3600) == dur, (code, i18n.duration(2 * 86400 + 3600))
        assert i18n.T("Добавлен {email}", email="a@b").count("a@b") == 1
    i18n.set_lang("ru")
    step(f"переводы: {len(used)} строк интерфейса, у каждой есть перевод на EN, DE, FR, UA, ZH")


# ------------------------------------------------------------------ вход Google: страница «Готово» — только после токена
def test_google_login_page():
    import threading
    import urllib.parse
    import urllib.request
    T = i18n.T
    pages, threads, mode = [], [], {}
    import urllib.error

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None
    no_redirect = urllib.request.build_opener(NoRedirect)

    def fake_open(url):  # «браузер»: Google сразу возвращает его на 127.0.0.1 с кодом
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        mode["hint"] = q.get("login_hint", [None])[0]
        cb = q["redirect_uri"][0] + "?" + urllib.parse.urlencode({"code": "c1", "state": q["state"][0]})
        def get():  # переадресацию не выполняем — запоминаем её адрес
            try:
                pages.append(no_redirect.open(cb, timeout=20).read().decode())
            except urllib.error.HTTPError as e:
                pages.append(f"{e.code} {e.headers.get('Location')}")
        th = threading.Thread(target=get)
        th.start()
        threads.append(th)

    def fake_http(url, data=None, headers=None, form=False, method=None):
        if url == cloud.G_TOKEN_URL:
            if mode.get("no_refresh"):
                return {"access_token": "a"}
            return {"access_token": "a", "refresh_token": "1//fake-login-refresh"}
        if "userinfo" in url:
            return {"email": "v@example.com"}
        if "loadCodeAssist" in url:
            return {"cloudaicompanionProject": "proj"}
        if mode.get("verify"):
            err = RuntimeError("HTTP 403: Verify your account to continue.")
            err.body = json.dumps({"error": {"code": 403, "details": [{"reason": "VALIDATION_REQUIRED", "metadata": {
                "validation_url": "https://accounts.google.com/v3/signin/continue?plt=fake&x=1",
                "validation_learn_more_url": "https://support.google.com/accounts?p=al_alert"}}]}})
            raise err
        return {"groups": []}

    real = (cloud.webbrowser.open, cloud.http_json, cloud.G_CLIENT_ID, cloud.G_CLIENT_SECRET)
    cloud.webbrowser.open, cloud.http_json = fake_open, fake_http
    cloud.G_CLIENT_ID = cloud.G_CLIENT_SECRET = "x"

    def run(**kw):
        del pages[:], threads[:]
        try:
            return cloud.ag_login(**kw)
        finally:
            [th.join(10) for th in threads]
    try:
        acc = run()
        assert acc == {"email": "v@example.com", "refresh_token": "1//fake-login-refresh", "project": "proj"}, acc
        assert T("Готово") in pages[0] and "v@example.com" in pages[0] and "class='card'" in pages[0], pages
        mode["verify"] = True                                              # Google требует подтвердить аккаунт
        acc = run(login_hint="v@example.com", expect="v@example.com")
        assert mode["hint"] == "v@example.com" and acc["verify_url"].startswith("https://accounts.google.com/")
        # своей страницы нет — браузер сразу уходит на страницу подтверждения Google
        assert pages[0] == "302 https://accounts.google.com/v3/signin/continue?plt=fake&x=1", pages
        mode["verify"] = False
        msg = expect_error(RuntimeError, lambda: run(expect="other@example.com"))  # выбран другой аккаунт
        assert "other@example.com" in msg and "не обновлён" in msg or "not updated" in msg, msg
        assert T("Вход не выполнен") in pages[0] and "other@example.com" in pages[0]
        mode["no_refresh"] = True                                          # токена нет — и «Готово» нет
        expect_error(RuntimeError, lambda: run())
        assert T("Вход не выполнен") in pages[0], pages[0]
        mode["no_refresh"] = False
        i18n.set_lang("en")                                                # страница — на языке программы
        run()
        assert "<html lang='en'>" in pages[0] and "Signed in to" in pages[0] and "You can close this tab" in pages[0]
        i18n.set_lang("ru")
    finally:
        cloud.webbrowser.open, cloud.http_json, cloud.G_CLIENT_ID, cloud.G_CLIENT_SECRET = real
    step("вход Google: «Готово» в браузере — только после получения токена и email; требует подтверждения — "
         "ссылка Google на странице; другой аккаунт или нет токена — ошибка на странице")


# ------------------------------------------------------------------ ошибки HTTP: коротко, с кодом и Retry-After
def test_http_errors():
    import email.message
    import io
    import urllib.error
    real = cloud.urllib.request.urlopen

    def fail(body, code=429, retry=None):
        def urlopen(req, timeout=None):
            h = email.message.Message()
            if retry:
                h["Retry-After"] = retry
            raise urllib.error.HTTPError(req.full_url, code, "x", h, io.BytesIO(body.encode()))
        return urlopen
    try:
        cloud.urllib.request.urlopen = fail(json.dumps({"type": "error", "error": {
            "type": "rate_limit_error", "message": "Rate limited. Please try again later."}}), retry="120")
        e = expect_error(RuntimeError, lambda: cloud.http_json("https://example.com/x"))
        assert e == "HTTP 429: Rate limited. Please try again later.", e
        try:
            cloud.http_json("https://example.com/x")
        except RuntimeError as err:
            assert err.code == 429 and err.retry_after == 120 and "rate_limit_error" in err.body
        cloud.urllib.request.urlopen = fail("plain text", code=500)
        assert expect_error(RuntimeError, lambda: cloud.http_json("https://example.com/x")) == "HTTP 500: plain text"
        try:
            cloud.http_json("https://example.com/x")
        except RuntimeError as err:
            assert not cloud.is_offline(err)                                # ответ сервера — не «нет связи»
        for code in (502, 503, 504):
            cloud.urllib.request.urlopen = fail("upstream timeout", code=code)
            expect_error(cloud.Offline, lambda: cloud.http_json("https://example.com/x"))
        for exc in (urllib.error.URLError("[Errno 11001] getaddrinfo failed"), TimeoutError("timed out"),
                    ConnectionResetError("reset")):                         # нет связи (1.5.6)
            def down(req, timeout=None, exc=exc):
                raise exc
            cloud.urllib.request.urlopen = down
            try:
                cloud.http_json("https://example.com/x")
                raise AssertionError("нет ошибки")
            except RuntimeError as err:
                assert cloud.is_offline(err), (exc, err)
        real_rj, real_ws = cloud.accounts.jwt_claims, cloud.accounts.write_secret
        try:  # обновление входа профиля ChatGPT без связи — «нет связи», а не «вход устарел»
            msg = expect_error(cloud.Offline, lambda: cloud._codex_refresh("p", {"tokens": {
                "refresh_token": "r", "oauth_provenance": {"client_id": "c"}}}))
            assert "устарел" not in msg, msg
        finally:
            cloud.accounts.jwt_claims, cloud.accounts.write_secret = real_rj, real_ws
    finally:
        cloud.urllib.request.urlopen = real
    step("ошибка HTTP: в тексте только сообщение сервера (без JSON), код и Retry-After — в полях ошибки; "
         "нет связи — Offline")


# ------------------------------------------------------------------ новая IDE: ключ сервера — из hub_<порт>.json
def test_ide_hub():
    hub = os.path.join(TMP, "daemon")
    os.makedirs(hub, exist_ok=True)
    with open(os.path.join(hub, "hub_2222.json"), "w", encoding="utf-8") as f:
        json.dump({"pid": 4242, "httpsPort": 1111, "httpPort": 2222, "lsVersion": "2.34.0", "csrfToken": "tok-fake"}, f)
    with open(os.path.join(hub, "hub_3333.json"), "w", encoding="utf-8") as f:   # другой (старый) процесс
        json.dump({"pid": 9999, "httpsPort": 3331, "httpPort": 3333, "csrfToken": "other"}, f)
    real = (ide_local.hub_dir, ide_local._ide_ls_processes, ide_local.IdeServer.status, winapi._win_local_ports)
    asked = []

    def status(self):
        asked.append((self.port, self.scheme, self.csrf))
        if (self.port, self.scheme, self.csrf) == (1111, "https", "tok-fake"):
            return {"userStatus": {"email": "n@example.com"}}
        raise RuntimeError("401")
    ide_local.hub_dir = lambda: hub
    ide_local._ide_ls_processes = lambda: [{"id": 4242, "cmd": "language_server.exe --standalone --override_ide_name "
                                            "antigravity --read_host_bridge_token_from_stdin"}]
    ide_local.IdeServer.status = status
    winapi._win_local_ports = lambda: (_ for _ in ()).throw(AssertionError("таблица соединений не нужна"))
    try:
        ide_local._IDE_PORTS.clear()
        found = ide_local.find_ide_servers()
        assert [(s.port, us) for s, us in found] == [(1111, {"email": "n@example.com"})], found
        assert not ide_local.ide_server_hidden()
        os.remove(os.path.join(hub, "hub_2222.json"))                      # файла нет — спросить нельзя
        ide_local._IDE_PORTS.clear()
        diag = []
        assert ide_local.find_ide_servers(diag) == [] and ide_local.ide_server_hidden(), diag
    finally:
        ide_local.hub_dir, ide_local._ide_ls_processes, ide_local.IdeServer.status, winapi._win_local_ports = real
        ide_local._IDE_PORTS.clear()
    step("новая IDE: ключ и порт сервера — из hub_<порт>.json по PID; без файла — «спросить нельзя»")


def test_updater():
    import hashlib
    import io
    import updater
    assert updater.parse_version("v1.5.10") > updater.parse_version("1.5.8")
    assert updater.parse_version("v1.5.8") == (1, 5, 8)
    fake_sha = hashlib.sha256(b"fake-exe-bytes").hexdigest()
    body = (
        f"## What's New (EN)\n- **Feature A**\n\n"
        f"## Что нового (RU)\n- **Функция А**\n\n"
        f"## Що нового (UK)\n- **Функція А**\n\n"
        f"**SHA-256:**\n```\n{fake_sha}\n```"
    )
    assert updater.extract_sha256(body) == fake_sha
    assert updater.clean_notes(body, "en") == "• Feature A", updater.clean_notes(body, "en")
    assert updater.clean_notes(body, "ru") == "• Функция А", updater.clean_notes(body, "ru")
    assert updater.clean_notes(body, "uk") == "• Функція А", updater.clean_notes(body, "uk")

    real_fetch = updater._fetch_latest_json
    updater._fetch_latest_json = lambda timeout=12: {
        "tag_name": "v9.9.9",
        "html_url": "https://github.com/Biz2k/AI-Limits/releases/tag/v9.9.9",
        "body": body,
        "assets": [{"name": "AI.Limits.exe", "browser_download_url": "https://example.com/AI.Limits.exe"}],
    }
    try:
        info = updater.check_latest()
        assert info["available"] and info["latest"] == "9.9.9" and info["sha256"] == fake_sha, info
    finally:
        updater._fetch_latest_json = real_fetch

    class FakeResp(io.BytesIO):
        headers = {"Content-Length": str(len(b"fake-exe-bytes"))}
        def __enter__(self): return self
        def __exit__(self, *a): pass

    real_open = updater.urllib.request.urlopen
    updater.urllib.request.urlopen = lambda req, timeout=60: FakeResp(b"fake-exe-bytes")
    try:
        out = os.path.join(TMP, "upd_ok.exe")
        got = updater.download_and_verify("https://example.com/AI.Limits.exe", fake_sha, dest_path=out)
        assert got == out and os.path.exists(out)
        bad = os.path.join(TMP, "upd_bad.exe")
        err = expect_error(RuntimeError, lambda: updater.download_and_verify(
            "https://example.com/AI.Limits.exe", "0" * 64, dest_path=bad))
        assert "SHA-256" in err and not os.path.exists(bad), err
    finally:
        updater.urllib.request.urlopen = real_open
    # ревью 13.12.2026: пути не из cp866 (ґ, ä, 中) — переменными окружения, файл .cmd — только латиница
    new = os.path.join(TMP, "нове ґ中.exe")
    open(new, "wb").close()
    tgt = os.path.join(TMP, "Pfad ä", "AI Limits.exe")
    calls, real_popen = [], updater.subprocess.Popen
    updater.subprocess.Popen = lambda args, **kw: calls.append((args, kw))
    try:
        bat = updater.apply_exe_update(new, tgt)
    finally:
        updater.subprocess.Popen = real_popen
    text = open(bat, "rb").read()
    os.remove(bat)
    env = calls[0][1]["env"]
    assert env["AIL_SRC"] == new and env["AIL_DST"] == tgt and b"%AIL_SRC%" in text and text.isascii(), text
    step("обновления GitHub: сравнение версий, разбор SHA-256 и заметок, проверка суммы при загрузке; пути — Юникодом")


def main():
    print("Проверка логики (вымышленные данные, папка", TMP + ")")
    test_dpapi()
    old_copy = test_accounts_migration()
    test_keys()
    test_user_agents()
    test_winapi()
    test_ide_hub()
    fake_ide()
    test_backup_restore(old_copy)
    test_restore_command()
    test_switch()
    test_codex()
    test_google_login_page()
    test_http_errors()
    test_accounts()
    test_codex_switch()
    test_claude_switch()
    test_desktop_sessions()
    test_no_tokens_in_output()
    test_history()
    test_updater()
    test_translations()
    left = plain_secrets() if WIN else []
    assert not left, left
    print("Все проверки логики пройдены.")


if __name__ == "__main__":
    main()
