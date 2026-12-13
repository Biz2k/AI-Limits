"""Смена аккаунта Claude Code (1.5.3): вход выбранного профиля Claude подставляется в вход самого Claude Code.

Вход Claude Code — два файла: ~/.claude/.credentials.json (поле claudeAiOauth — токены; рядом mcpOAuth и другое —
не трогаем) и ~/.claude.json (поле oauthAccount — email, организация; остальное — настройки и проекты — не трогаем).
Порядок: копия обоих (зашифрована) → нынешний вход — в профиль его аккаунта (аккаунт не добавлен — профиль создаётся,
на него можно вернуться) → запись входа профиля → проверка → при сбое прежний вход обратно.
Claude Code **не закрываем** (решение владельца 19.11.2026: в нём идут рабочие сеансы, в том числе с самим Claude).
Новые сеансы работают под выбранным аккаунтом, открытые — под прежним до перезапуска; открытый сеанс, обновляя
токен, может записать прежний вход обратно — об этом предупреждает окно подтверждения.
"""
import base64
import glob
import json
import os
import subprocess
import time
import uuid

import accounts
import storage
import winapi
from i18n import T

KEEP_BACKUPS = 5
_DESKTOP_CFG_KEYS = ("oauth:tokenCache", "oauth:tokenCacheV2", "lastKnownAccountUuid", "windowSizeWasSignedIn")


def desktop_data_dir():
    """Папка данных Claude for Windows (Store MSIX или классическая установка) или None."""
    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")
    cands = sorted(glob.glob(os.path.join(local, "Claude-Data", "claude_*")),
                   key=os.path.getmtime, reverse=True)
    if roaming:
        cands.append(os.path.join(roaming, "Claude"))
    for d in cands:
        if os.path.isfile(os.path.join(d, "config.json")):
            return d
    return None


def _signed_in(cfg):
    """Вошло ли приложение: есть кэш токена входа (после выхода приложение его удаляет вместе с UUID аккаунта).
    windowSizeWasSignedIn — флаг размера окна, по нему вход не определяется."""
    return bool(cfg.get("oauth:tokenCacheV2") or cfg.get("oauth:tokenCache"))


def desktop_state(data_dir=None):
    """Состояние входа Claude for Windows: {"signed_in", "account_uuid"} или None, если не установлен."""
    d = data_dir or desktop_data_dir()
    if not d:
        return None
    cfg = _load(os.path.join(d, "config.json")) or {}
    signed = _signed_in(cfg)
    return {"signed_in": signed,
            "account_uuid": (cfg.get("lastKnownAccountUuid") or "").strip() if signed else ""}


def _desktop_procs():
    """[(pid, path)] процессов приложения Claude for Windows (не консольного claude.exe)."""
    out = []
    for pid, name in winapi._win_processes():
        if name.lower() != "claude.exe":
            continue
        path = winapi._win_process_text(pid, "path") or ""
        low = path.lower()
        if "\\windowsapps\\claude_" in low or "\\anthropicclaude\\" in low or "\\claude\\claude.exe" in low:
            out.append((pid, path))
    return out


def desktop_pids():
    return [pid for pid, _ in _desktop_procs()]


def desktop_family(data_dir=None):
    """Имя семейства пакета Store (Claude_<id>) для запуска shell:AppsFolder\\<family>!Claude или None."""
    for _, path in _desktop_procs():
        i = path.lower().find("\\claude_")
        if i >= 0:
            folder = path[i + 1:].split("\\")[0]
            return folder.split("_")[0] + "_" + folder.rsplit("__", 1)[-1]
    d = data_dir or desktop_data_dir()
    if d:
        base = os.path.basename(d)
        if base.lower().startswith("claude_"):
            return "Claude_" + base.split("_", 1)[1]
    return None


def stop_desktop(timeout=10):
    """Закрывает Claude for Windows: сначала штатно, без окон — оставшиеся процессы принудительно."""
    pids = desktop_pids()
    if not pids:
        return
    for pid in pids:
        try:
            winapi._run_hidden(["taskkill", "/PID", str(pid)], timeout=10)
        except Exception:
            pass
    deadline = time.time() + timeout
    while True:
        left = set(desktop_pids())
        if not left:
            break
        if not (left & winapi._win_window_pids()):
            for pid in left:
                try:
                    winapi._run_hidden(["taskkill", "/F", "/T", "/PID", str(pid)], timeout=10)
                except Exception:
                    pass
            time.sleep(0.7)
            if desktop_pids():
                raise RuntimeError(T("Claude не закрылся за {timeout} с", timeout=timeout))
            break
        if time.time() > deadline:
            raise RuntimeError(T("Claude не закрылся за {timeout} с", timeout=timeout))
        time.sleep(0.5)
    time.sleep(0.8)


def desktop_exe():
    """Путь к exe запущенного приложения — для обычной (не Store) установки, где семейства пакета нет."""
    procs = _desktop_procs()
    return procs[0][1] if procs else None


def start_desktop(family=None, exe=None):
    """Запуск приложения: из Store — через семейство пакета; обычная установка (%LOCALAPPDATA%\\AnthropicClaude) —
    тем exe, что работал до закрытия (ревью 13.12.2026: её закрывали, а запустить обратно не могли)."""
    fam = family or desktop_family()
    if fam:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{fam}!Claude"], creationflags=0x08000000)
    elif exe and os.path.isfile(exe):
        subprocess.Popen([exe], cwd=os.path.dirname(exe), creationflags=0x00000008 | 0x00000200)  # DETACHED, NEW_GROUP


def desktop_window():
    """Открыто ли окно приложения Claude for Windows (не только значок в трее)."""
    return bool(set(desktop_pids()) & set(winapi._win_window_pids()))


LAUNCH_WAIT = 10  # с: ждать окна приложения после запуска (владелец 01.12.2026: одна попытка, 10 с)


def ensure_desktop_started(family=None, tries=1, exe=None):
    """Запустить приложение и дождаться его окна LAUNCH_WAIT секунд (01.12.2026: первый запуск после закрытия
    однажды пропал). True — окно есть; нет — окно AI Limits просит запустить приложение самому."""
    for _ in range(tries):
        start_desktop(family, exe)
        end = time.time() + LAUNCH_WAIT
        while time.time() < end:
            time.sleep(0.5)
            if desktop_window():
                return True
    return False


def capture_desktop_session(data_dir=None):
    """Снимок сессии Claude for Windows (Network/Cookies + ключи config.json) или None при недоступности."""
    d = data_dir or desktop_data_dir()
    if not d:
        return None
    cfg = _load(os.path.join(d, "config.json")) or {}
    snap_cfg = {k: cfg[k] for k in _DESKTOP_CFG_KEYS if k in cfg}
    cookies_b64 = None
    cpath = os.path.join(d, "Network", "Cookies")
    if os.path.isfile(cpath):
        try:
            with open(cpath, "rb") as f:
                cookies_b64 = base64.b64encode(f.read()).decode("ascii")
        except OSError:
            return None  # файл заблокирован запущенным Electron — снимем при закрытии
    return {
        "signed_in": _signed_in(cfg),
        "account_uuid": (cfg.get("lastKnownAccountUuid") or "").strip(),
        "cfg": snap_cfg,
        "cookies": cookies_b64,
    }


def save_desktop_session(profile, snap):
    path = accounts.profile_path(profile, "desktop.dat")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(storage.protect_bytes(json.dumps(snap).encode("utf-8")))
    os.replace(path + ".tmp", path)


def load_desktop_session(profile):
    path = accounts.profile_path(profile, "desktop.dat")
    try:
        with open(path, "rb") as f:
            return json.loads(storage.unprotect_bytes(f.read()).decode("utf-8"))
    except (OSError, ValueError):
        return None


def backup_desktop(snap):
    if not snap:
        return None
    d = backups_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, time.strftime("desktop_%Y%m%d_%H%M%S.dat"))
    with open(path, "wb") as f:
        f.write(storage.protect_bytes(json.dumps(snap).encode("utf-8")))
    for old in sorted(n for n in os.listdir(d) if n.startswith("desktop_"))[:-KEEP_BACKUPS]:
        os.remove(os.path.join(d, old))
    return path


def _write_desktop_session(data_dir, snap):
    """Записать снимок сессии в папку Claude for Windows (или очистить вход, если snap is None)."""
    net_dir = os.path.join(data_dir, "Network")
    os.makedirs(net_dir, exist_ok=True)
    cpath = os.path.join(net_dir, "Cookies")
    for suffix in ("-journal", "-wal", "-shm"):
        try:
            os.remove(cpath + suffix)
        except OSError:
            pass
    if snap and snap.get("cookies"):
        with open(cpath + ".tmp", "wb") as f:
            f.write(base64.b64decode(snap["cookies"]))
        os.replace(cpath + ".tmp", cpath)
    else:
        try:
            os.remove(cpath)
        except OSError:
            pass
    cfg_path = os.path.join(data_dir, "config.json")
    cfg = _load(cfg_path) or {}
    for k in _DESKTOP_CFG_KEYS:
        cfg.pop(k, None)
    if snap and snap.get("cfg"):
        cfg.update(snap["cfg"])
    else:
        cfg["windowSizeWasSignedIn"] = False
    storage.atomic_write_json(cfg_path, cfg)


CLEARED_FILE = "desktop_cleared.json"


def _cleared_path():
    return os.path.join(backups_dir(), CLEARED_FILE)


def _mark_cleared(email):
    """Вход приложения очистил сам AI Limits (у профиля нет сохранённого входа приложения) — запомнить, для какого
    аккаунта Claude Code; None — отметку снять (приложение получило настоящий вход)."""
    try:
        if email:
            os.makedirs(backups_dir(), exist_ok=True)
            storage.atomic_write_json(_cleared_path(), {"email": email})
        elif os.path.exists(_cleared_path()):
            os.remove(_cleared_path())
    except OSError:
        pass


def cleared_by_switch():
    """Приложение без входа, потому что его очистила смена аккаунта, а Claude Code вошёл в тот же аккаунт: плитка и
    метка — по входу Claude Code (ревью 13.12.2026: после тихой смены на профиль без входа приложения пропадала
    метка «● Claude»). Выход самого владельца в приложении (отметки нет) по-прежнему убирает плитку."""
    mark = (_load(_cleared_path()) or {}).get("email") if os.path.exists(_cleared_path()) else None
    if not mark:
        return False
    cur = ((_load(config_path()) or {}).get("oauthAccount") or {}).get("emailAddress") or ""
    return cur.lower() == mark.lower()


def _find_profile_by_uuid(account_uuid):
    """Профиль Claude по UUID аккаунта: из входа профиля, иначе из .claude.json в его папке (так у профилей,
    добавленных через окно: finish_login сохраняет только токены — ревью 13.12.2026)."""
    if not account_uuid:
        return None
    for p in accounts.load_profiles():
        if p["kind"] != "claude":
            continue
        try:
            oa = _profile_account(p, accounts.read_secret(p))
        except Exception:
            continue
        if (oa.get("accountUuid") or "").strip() == account_uuid:
            return p
    return None


def has_desktop_session(profile):
    """Есть ли сохранённый вход приложения Claude for Windows у профиля."""
    return os.path.isfile(accounts.profile_path(profile, "desktop.dat"))


def adopt_desktop_session():
    """Если Claude for Windows залогинен под известным профилем — сохраняет его desktop.dat (если доступен)."""
    d = desktop_data_dir()
    if not d:
        return False
    st = desktop_state(d)
    if not st or not st["signed_in"] or not st["account_uuid"]:
        return False
    prof = _find_profile_by_uuid(st["account_uuid"])
    if not prof:
        return False
    snap = capture_desktop_session(d)
    if not snap or not snap.get("cookies"):
        return False
    save_desktop_session(prof, snap)
    return True


def config_path():
    return os.path.join(os.path.expanduser("~"), ".claude.json")


def backups_dir():
    return os.path.join(storage.APPDIR, "claude_backups")


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def _profile_account(profile, data):
    """oauthAccount профиля: из его входа, иначе из .claude.json в его папке, иначе — только email и организация."""
    if data.get("oauthAccount"):
        return data["oauthAccount"]
    try:
        oa = (_load(accounts.profile_path(profile, ".claude.json")) or {}).get("oauthAccount")
        if oa:
            return oa
    except (OSError, ValueError):
        pass
    return {"emailAddress": profile["email"], "organizationUuid": profile.get("org")}


def backup(creds, config_account):
    d = backups_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, time.strftime("claude_%Y%m%d_%H%M%S.dat"))
    with open(path, "wb") as f:
        f.write(storage.protect_bytes(json.dumps({"credentials": creds, "oauthAccount": config_account}).encode()))
    for old in sorted(n for n in os.listdir(d) if n.startswith("claude_"))[:-KEEP_BACKUPS]:
        os.remove(os.path.join(d, old))
    return path


def _keep_current(oauth, account):
    """Нынешний вход Claude Code — в профиль его аккаунта. Возвращает (профиль, создан ли)."""
    email = (account or {}).get("emailAddress")
    if not email or not (oauth or {}).get("accessToken"):
        return None, False
    data = {"claudeAiOauth": oauth, "oauthAccount": account}
    key = accounts.ident("claude", email)
    for p in accounts.load_profiles():
        if p["kind"] == "claude" and accounts.ident("claude", p["email"]) == key:
            accounts.write_secret(p, data)
            return p, False
    p = {"kind": "claude", "dir": f"claude-{uuid.uuid4().hex[:8]}", "email": email,
         "org": account.get("organizationUuid")}
    os.makedirs(os.path.join(accounts.profiles_dir(), p["dir"]), exist_ok=True)
    accounts.write_secret(p, data)
    accounts.save_profiles(accounts.load_profiles() + [p])
    return p, True


def adopt_current(ignored=()):
    """Сохраняет текущий вход Claude Code в профиль AI Limits, если его там ещё нет и он не в ignored.
    Возвращает созданный профиль (dict) или None."""
    creds = _load(storage.CLAUDE_CREDS) or {}
    cfg = _load(config_path()) or {}
    oauth, account = creds.get("claudeAiOauth") or {}, cfg.get("oauthAccount") or {}
    email = (account.get("emailAddress") or "").strip()
    if not email or not oauth.get("accessToken"):
        return None
    key = accounts.ident("claude", email)
    if key in {(x or "").lower() for x in (ignored or ())}:
        return None
    if any(p["kind"] == "claude" and accounts.ident("claude", p["email"]) == key for p in accounts.load_profiles()):
        return None
    p, created = _keep_current(oauth, account)
    return p if created else None


def _write(oauth, account):
    """Записать токены и аккаунт, сохранив всё остальное в обоих файлах (перечитываются перед записью)."""
    creds = _load(storage.CLAUDE_CREDS) or {}
    creds["claudeAiOauth"] = oauth
    os.makedirs(os.path.dirname(storage.CLAUDE_CREDS), exist_ok=True)
    storage.atomic_write_json(storage.CLAUDE_CREDS, creds)
    cfg = _load(config_path()) or {}
    cfg["oauthAccount"] = account
    storage.atomic_write_json(config_path(), cfg)


def switch(profile, on_status=lambda s: None, transfer=None):
    """Сделать профиль Claude аккаунтом Claude Code и Claude for Windows. Возвращает {"email", "kept", "created"}.
    transfer — перенос сессий Code приложения ({"groups": {папка: [id]}, "dst": папка, "replace": [id]}): пока
    приложение закрыто, после записи входа (результат — "transfer")."""
    target = accounts.read_secret(profile)
    t_oauth = target.get("claudeAiOauth") or {}
    if not t_oauth.get("accessToken"):
        raise RuntimeError(T("вход профиля потерян — удалите аккаунт и добавьте заново"))
    t_account = _profile_account(profile, target)
    t_email = t_account.get("emailAddress") or profile["email"]
    t_uuid = (t_account.get("accountUuid") or "").strip()
    creds, cfg = _load(storage.CLAUDE_CREDS) or {}, _load(config_path()) or {}
    cur_oauth, cur_account = creds.get("claudeAiOauth"), cfg.get("oauthAccount")
    cli_same = (bool((cur_oauth or {}).get("accessToken"))
                and (cur_account or {}).get("emailAddress", "").lower() == t_email.lower())
    d_dir = desktop_data_dir()
    d_st = desktop_state(d_dir) if d_dir else None
    desktop_same = (not d_dir) or (bool(d_st and d_st["signed_in"])
                                   and (not t_uuid or d_st["account_uuid"] == t_uuid))
    if cli_same and desktop_same:
        return {"email": t_email, "kept": None, "created": False}

    was_running = had_window = started = False
    tres = None
    cur_desktop = None
    exe = None
    if d_dir:
        was_running = bool(desktop_pids())
        had_window = was_running and desktop_window()  # открыто окно — после смены запустить снова; в трее или
        exe = desktop_exe()                              # закрыто — смена тихая, без запуска (владелец 01.12.2026)
        if was_running:
            on_status(T("Claude: закрываю приложение…"))
            stop_desktop()
        cur_desktop = capture_desktop_session(d_dir)
        backup_desktop(cur_desktop)
        if cur_desktop and cur_desktop.get("signed_in") and cur_desktop.get("account_uuid"):
            prev_prof = _find_profile_by_uuid(cur_desktop["account_uuid"])
            if prev_prof:
                save_desktop_session(prev_prof, cur_desktop)

    backup(creds, cur_account)
    kept, created = _keep_current(cur_oauth, cur_account)
    if (cur_desktop and cur_desktop.get("signed_in") and kept and not load_desktop_session(kept)
            and _profile_account(kept, accounts.read_secret(kept)).get("accountUuid") == cur_desktop.get("account_uuid")):
        save_desktop_session(kept, cur_desktop)  # только если приложение было под тем же аккаунтом
    on_status(T("Claude: записываю вход…"))
    try:
        _write(t_oauth, t_account)
        got = (_load(config_path()) or {}).get("oauthAccount") or {}
        tok = ((_load(storage.CLAUDE_CREDS) or {}).get("claudeAiOauth") or {}).get("accessToken")
        if (got.get("emailAddress") or "").lower() != t_email.lower() or tok != t_oauth["accessToken"]:
            raise RuntimeError(T("в Claude Code записался {now}, а не {email}",
                                 now=got.get("emailAddress") or T("никто"), email=t_email))
        if d_dir:
            target_desktop = load_desktop_session(profile)
            _write_desktop_session(d_dir, target_desktop)
            _mark_cleared(None if target_desktop and target_desktop.get("signed_in") else t_email)
            if transfer and transfer.get("dst"):
                import desktop_sessions
                on_status(T("Claude: переношу сессии…"))
                tres = desktop_sessions.move(transfer["groups"], transfer["dst"], transfer.get("replace", ()))
            if had_window:
                on_status(T("Claude: запускаю приложение…"))
                started = ensure_desktop_started(desktop_family(d_dir), exe=exe)
    except Exception:
        if cur_oauth is not None or cur_account is not None:
            _write(cur_oauth, cur_account)
        if d_dir and cur_desktop is not None:
            try:
                _write_desktop_session(d_dir, cur_desktop)
                if cur_desktop.get("signed_in"):
                    _mark_cleared(None)
            except Exception:
                pass
        raise
    return {"email": t_email, "kept": kept, "created": created, "restarted": had_window,
            "not_started": bool(d_dir and had_window and not started), "transfer": tres}


def transfer_now(groups=None, dst=None, replace=(), undo=False, on_status=lambda s: None):
    """«Перенести сейчас» и «Отменить последний перенос» из меню ⚙: приложение закрывается (файлы сессий работающее
    приложение перезаписало бы), сессии переносятся (или перенос отменяется), открытое окно — запускается снова."""
    import desktop_sessions
    d_dir = desktop_data_dir()
    running = bool(desktop_pids())
    win = running and desktop_window()
    exe = desktop_exe()
    if running:
        on_status(T("Claude: закрываю приложение…"))
        stop_desktop()
    started = True
    try:
        if undo:
            res = {"undone": desktop_sessions.undo(), "moved": [], "skipped": [], "failed": None}
        else:
            on_status(T("Claude: переношу сессии…"))
            res = desktop_sessions.move(groups or {}, dst, replace)
    finally:
        if win:
            on_status(T("Claude: запускаю приложение…"))
            started = ensure_desktop_started(desktop_family(d_dir), exe=exe)
    res["not_started"] = bool(win and not started)
    return res
