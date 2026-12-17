"""Смена аккаунта IDE Antigravity: резервные копии учётных данных, подстановка токена, откат."""
import datetime as dt
import json
import os
import secrets
import threading
import time

import cloud
import ide_local
import storage
import winapi
from i18n import T


IDE_CRED_TARGET = "gemini:antigravity"
IDE_CRED_USER = "antigravity"
IDE_UNIFIED_TARGET = "gemini:antigravity-unified"  # вход через новое окно Antigravity 2.41+ (с файлом-флажком)
IDE_UNIFIED_USER = "antigravity-unified"
IDE_BACKUPS_KEEP = 5  # сколько последних резервных копий хранить


def _copy_file(src, dst):
    with open(src, "rb") as fi:
        data = fi.read()
    with open(dst, "wb") as fo:
        fo.write(data)
    return data


def _prune_ide_backups(folder=None, keep=IDE_BACKUPS_KEEP):
    """Оставляет keep последних резервных копий (в них лежат токены — не копим без нужды).
    Файлы user_scope_<email> не трогает."""
    import re
    folder = folder or storage.IDE_BACKUP_DIR
    try:
        names = os.listdir(folder)
    except OSError:
        return
    stamp = re.compile(r"_(\d{8}_\d{6})(?:\.json)?$")
    stamps = sorted({m.group(1) for m in map(stamp.search, names) if m})
    old = set(stamps[:-keep]) if keep else set(stamps)
    for n in names:
        m = stamp.search(n)
        if (m and m.group(1) in old) or n.endswith("_latest.json"):  # *_latest — копии от прежней версии
            try:
                os.remove(os.path.join(folder, n))
            except OSError:
                pass


def _unified_cred():
    """Новая запись входа (Antigravity 2.41+), если действует она (есть файл-флажок), иначе None."""
    if not os.path.exists(storage.AGY_UNIFIED_FLAG):
        return None
    cred = winapi._wincred_read(IDE_UNIFIED_TARGET)
    return cred if cred and cred.get("blob") else None


def _drop_unified():
    """Убирает новую запись входа и её флажок: Antigravity снова берёт вход из gemini:antigravity."""
    if os.path.exists(storage.AGY_UNIFIED_FLAG):
        os.remove(storage.AGY_UNIFIED_FLAG)
    if winapi._wincred_read(IDE_UNIFIED_TARGET):
        winapi._wincred_delete(IDE_UNIFIED_TARGET)


def backup_ide_credentials():
    r"""Резервная копия учётных данных IDE перед изменением:
    - запись gemini:antigravity (Credential Manager) и новая gemini:antigravity-unified, если действует она
    - %APPDATA%\Antigravity\app_storage.json
    - %APPDATA%\Antigravity\credential-user-scope
    Возвращает dict с метаданными (его принимает restore_ide_credentials)."""
    os.makedirs(storage.IDE_BACKUP_DIR, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    meta = {"timestamp": ts, "files": {}}

    # 1. Windows Credential Manager
    cred = winapi._wincred_read(IDE_CRED_TARGET)
    if cred and cred.get("blob"):
        blob = cred["blob"]
        cred_path = os.path.join(storage.IDE_BACKUP_DIR, f"gemini_antigravity_{ts}.json")
        with open(cred_path, "wb") as f:
            f.write(storage.protect_bytes(blob))  # в записи лежат токены — храним зашифрованной
        meta["files"]["cred"] = cred_path
        meta["cred_user"] = cred.get("user")
        meta["cred_persist"] = cred.get("persist")
        try:
            parsed = json.loads(blob.decode("utf-8"))
            meta["previous_email"] = parsed.get("id_token_email")
            meta["writer_id"] = parsed.get("writer_id")
        except Exception:
            pass

    uni = _unified_cred()
    if uni:
        uni_path = os.path.join(storage.IDE_BACKUP_DIR, f"gemini_unified_{ts}.json")
        with open(uni_path, "wb") as f:
            f.write(storage.protect_bytes(uni["blob"]))
        meta["files"]["unified"] = uni_path
        meta["unified_user"], meta["unified_persist"] = uni.get("user"), uni.get("persist")
        meta["previous_email"] = stored_ide_account()  # в прежней записи может стоять другой аккаунт

    # 2. app_storage.json
    storage_file = os.path.join(storage.ANTIGRAVITY_APPDATA, "app_storage.json")
    if os.path.exists(storage_file):
        storage_backup = os.path.join(storage.IDE_BACKUP_DIR, f"app_storage_{ts}.json")
        try:
            with open(storage_file, "rb") as fi, open(storage_backup, "wb") as fo:
                fo.write(storage.protect_bytes(fi.read()))
            meta["files"]["app_storage"] = storage_backup
        except Exception as e:
            ide_local._ide_log(f"Ошибка бэкапа app_storage.json: {e}")

    # 3. credential-user-scope
    scope_file = os.path.join(storage.ANTIGRAVITY_APPDATA, "credential-user-scope")
    if os.path.exists(scope_file):
        scope_backup = os.path.join(storage.IDE_BACKUP_DIR, f"credential-user-scope_{ts}")
        try:
            raw_scope = _copy_file(scope_file, scope_backup)
            meta["files"]["scope"] = scope_backup
            meta["scope_content"] = raw_scope.decode("utf-8", errors="replace")
            if meta.get("previous_email"):
                safe_email = meta["previous_email"].replace("@", "_at_")
                with open(os.path.join(storage.IDE_BACKUP_DIR, f"user_scope_{safe_email}"), "wb") as fo:
                    fo.write(raw_scope)
        except Exception as e:
            ide_local._ide_log(f"Ошибка бэкапа credential-user-scope: {e}")

    storage.atomic_write_json(os.path.join(storage.IDE_BACKUP_DIR, f"meta_{ts}.json"), meta)
    _prune_ide_backups()
    return meta


def restore_ide_credentials(meta):
    """Возвращает учётные данные IDE из резервной копии (meta от backup_ide_credentials). IDE должна быть закрыта."""
    files = (meta or {}).get("files") or {}
    cred_path = files.get("cred")
    if cred_path:
        with open(cred_path, "rb") as f:
            winapi._wincred_write(IDE_CRED_TARGET, meta.get("cred_user") or IDE_CRED_USER, storage.unprotect_bytes(f.read()),
                           meta.get("cred_persist") or 2)
    else:  # до переключения записи не было (в IDE никто не входил)
        winapi._wincred_delete(IDE_CRED_TARGET)
    if files.get("unified"):
        with open(files["unified"], "rb") as f:
            winapi._wincred_write(IDE_UNIFIED_TARGET, meta.get("unified_user") or IDE_UNIFIED_USER,
                                  storage.unprotect_bytes(f.read()), meta.get("unified_persist") or 2)
        os.makedirs(os.path.dirname(storage.AGY_UNIFIED_FLAG), exist_ok=True)
        with open(storage.AGY_UNIFIED_FLAG, "ab"):
            pass
    else:
        _drop_unified()
    if files.get("app_storage"):
        with open(files["app_storage"], "rb") as fi:
            data = storage.unprotect_bytes(fi.read())
        with open(os.path.join(storage.ANTIGRAVITY_APPDATA, "app_storage.json"), "wb") as fo:
            fo.write(data)
    scope_file = os.path.join(storage.ANTIGRAVITY_APPDATA, "credential-user-scope")
    if files.get("scope"):
        _copy_file(files["scope"], scope_file)
    elif os.path.exists(scope_file):
        os.remove(scope_file)


def _ide_write_account(acc, token_resp, writer_id):
    """Записывает токен аккаунта во все места хранения учётных данных IDE (IDE должна быть закрыта)."""
    expires_in = token_resp.get("expires_in", 3599)
    cred_data = {
        "token": {
            "access_token": token_resp["access_token"],
            "token_type": token_resp.get("token_type", "Bearer"),
            "refresh_token": acc["refresh_token"],
            "expiry": (dt.datetime.now().astimezone() + dt.timedelta(seconds=expires_in)).isoformat(),
            "expires_in": expires_in,
        },
        "auth_method": "consumer",
        "id_token_email": acc["email"],
        "writer_id": writer_id,
    }
    winapi._wincred_write(IDE_CRED_TARGET, IDE_CRED_USER, json.dumps(cred_data, separators=(",", ":")).encode("utf-8"))
    ide_local._ide_log("Windows Credential gemini:antigravity записан для", acc["email"])
    if os.path.exists(storage.AGY_UNIFIED_FLAG):
        _drop_unified()  # иначе Antigravity 2.41+ останется под прежним аккаунтом
        ide_local._ide_log("Новая запись входа (unified) убрана — действует gemini:antigravity")

    # app_storage.json
    os.makedirs(storage.ANTIGRAVITY_APPDATA, exist_ok=True)
    storage_file = os.path.join(storage.ANTIGRAVITY_APPDATA, "app_storage.json")
    storage_data = {}
    if os.path.exists(storage_file):
        with open(storage_file, "r", encoding="utf-8") as f:
            storage_data = json.load(f)  # не читается — ошибка и откат, а не затирание настроек IDE
    storage_data["agy.onboarding.lastLoginUsername"] = acc["email"]
    storage.atomic_write_json(storage_file, storage_data)
    ide_local._ide_log("app_storage.json обновлен (lastLoginUsername)")

    # credential-user-scope
    scope_file = os.path.join(storage.ANTIGRAVITY_APPDATA, "credential-user-scope")
    saved_user_scope = os.path.join(storage.IDE_BACKUP_DIR, "user_scope_" + acc["email"].replace("@", "_at_"))
    if os.path.exists(saved_user_scope):
        _copy_file(saved_user_scope, scope_file)
        ide_local._ide_log("Восстановлен сохранённый credential-user-scope для", acc["email"])
    elif os.path.exists(scope_file):
        os.remove(scope_file)
        ide_local._ide_log("Старый credential-user-scope удалён (будет пересоздан при старте)")
    return scope_file, saved_user_scope


def stored_ide_account():
    """Email, под которым IDE войдёт при запуске (поле id_token_email действующей записи), или None."""
    try:
        cred = _unified_cred() or winapi._wincred_read(IDE_CRED_TARGET)
        return json.loads(cred["blob"].decode("utf-8")).get("id_token_email") if cred and cred.get("blob") else None
    except Exception:
        return None


def stored_ide_login():
    """(email, refresh_token) входа, сохранённого IDE (запись gemini:antigravity), или None. Нужен, чтобы
    показывать лимиты аккаунта закрытой IDE из облака, даже если этот аккаунт не добавлен в AI Limits.
    У новой записи (unified) refresh_token — None: подходит ли он нашему OAuth-клиенту, не проверено."""
    try:
        if _unified_cred():
            return stored_ide_account(), None
        cred = winapi._wincred_read(IDE_CRED_TARGET)
        if not (cred and cred.get("blob")):
            return None
        d = json.loads(cred["blob"].decode("utf-8"))
        return d.get("id_token_email"), (d.get("token") or {}).get("refresh_token")
    except Exception:
        return None


def adopt_ide_account(ignored=()):
    """Сохраняет обнаруженный вход IDE (gemini:antigravity) в accounts.json, если его там ещё нет
    и пользователь не удалял его вручную (ignored). Возвращает добавленный dict или None."""
    login = stored_ide_login()
    if not login or not login[0] or not login[1]:
        return None
    email, rt = login[0].strip(), login[1].strip()
    low = email.lower()
    if low in {(x or "").lower() for x in (ignored or ())}:
        return None
    accs = cloud.load_accounts()
    if any((a.get("email") or "").lower() == low for a in accs):
        return None
    acc = {"email": email, "refresh_token": rt, "project": None}
    cloud.save_accounts(accs + [acc])
    return acc


def _launch(exe_path, cli_path):
    """Запуск IDE, а если она не установлена — консольной версии agy.exe."""
    if exe_path:
        ide_local.start_ide(exe_path)
        ide_local._ide_log("IDE запущена:", exe_path)
    else:
        ide_local.start_cli(cli_path)
        ide_local._ide_log("IDE не установлена — запущен agy.exe:", cli_path)


class IdeSwitchUnverified(RuntimeError):
    """Токен записан и IDE запущена, но её локальный сервер так и не ответил — проверить аккаунт не удалось."""


NO_LOGIN_TIMEOUT = 20  # с: сервер IDE устойчиво отвечает «входа нет» — откат (не больше общего ожидания)
SWITCH_TIMEOUT = 20    # с: ожидание входа IDE после смены (было 90; владелец 30.11.2026: «20 с достаточно» — обычно 5–10 с)


AICODE_VERSION = (2, 41, 0)  # с этой версии Antigravity выходит из аккаунта, если у токена нет права aicode


def ide_switch_account(target_email, on_status=None, timeout=SWITCH_TIMEOUT, bad_token=False):
    r"""Смена аккаунта IDE Antigravity на target_email без окна Google:
    1. Находит refresh_token выбранного аккаунта в accounts.json и получает свежий access_token
       (OAuth-клиент тот же, что у входа IDE).
    2. Делает резервную копию учётных данных IDE.
    3. Штатно закрывает IDE (не закрылась — отмена, ничего не изменено).
    4. Записывает токен в Credential Manager (gemini:antigravity), lastLoginUsername в
       %APPDATA%\Antigravity\app_storage.json и обновляет credential-user-scope.
    5. Запускает IDE и проверяет аккаунт через GetUserStatus её локального сервера.
    При сбое на шагах 4–5 возвращает прежние учётные данные из резервной копии. Если же сервер IDE просто
    не ответил за timeout секунд (IDE ещё запускается), отката нет — IdeSwitchUnverified.
    bad_token=True — проверка отката: в IDE подставляется заведомо негодный токен."""
    say = on_status or (lambda s: None)
    target_email = (target_email or "").strip()
    if not target_email:
        raise ValueError(T("Не указан email аккаунта для Antigravity"))

    accs = cloud.load_accounts()
    acc = next((a for a in accs if a.get("email", "").lower() == target_email.lower()), None)
    if not acc:
        raise RuntimeError(T("Аккаунт {email} не найден в {file}", email=target_email, file=storage.ACCOUNTS_FILE))
    if not acc.get("refresh_token"):
        raise RuntimeError(T("У аккаунта {email} отсутствует refresh_token", email=target_email))

    ide_local._ide_log("=== Старт переключения IDE на", target_email, "===")
    was_running = ide_local._ide_open()  # нужно для отката: закрытую IDE после него не запускаем
    if was_running:
        try:
            cur = ide_local.ide_current_account()
        except Exception:
            cur = None
        if cur and cur.lower() == acc["email"].lower():
            ide_local._ide_log("IDE уже работает под", cur, "— перезапуск не нужен")
            return cur
    exe_path = ide_local.find_ide_executable()
    cli_path = None if exe_path else ide_local.find_cli_executable()
    if not exe_path and not cli_path:
        raise RuntimeError(T("Не найден Antigravity.exe — убедитесь, что Antigravity установлена"))
    if not was_running and not bad_token:  # IDE закрыта, а в ней и так нужный аккаунт — ничего не делать
        stored = stored_ide_account()
        if stored and stored.lower() == acc["email"].lower():
            ide_local._ide_log("IDE закрыта, в ней уже", stored, "— ничего не меняется")
            return stored

    say(T("Проверка токена Google…"))
    try:
        cloud._need_google_keys()
        token_resp = cloud.http_json(cloud.G_TOKEN_URL, {
            "client_id": cloud.G_CLIENT_ID,
            "client_secret": cloud.G_CLIENT_SECRET,
            "refresh_token": acc["refresh_token"],
            "grant_type": "refresh_token"
        }, form=True)
    except Exception as e:
        ide_local._ide_log("Ошибка обновления токена:", str(e))
        raise RuntimeError(T("Не удалось обновить токен для {email}: {error}", email=target_email, error=e)) from None
    if not token_resp.get("access_token"):
        raise RuntimeError(T("Google не вернул access_token для {email}", email=target_email))
    if not bad_token:  # Google требует подтвердить аккаунт — IDE с ним не войдёт: не закрываем её зря (1.5.4)
        problem = cloud.account_problem(token_resp["access_token"], acc["email"])
        if problem:
            ide_local._ide_log("Переключение отменено:", problem)
            raise RuntimeError(problem)
        ver = ide_local.ide_version() if exe_path else None
        if ver and ver >= AICODE_VERSION and cloud.lacks_aicode(token_resp):
            ide_local._ide_log("Переключение отменено: у токена нет права aicode", acc["email"])
            raise RuntimeError(T("Новой Antigravity нужен новый вход в {email} — переключение отменено. Войдите в "
                                 "него заново кнопкой ↻ в «Управлении аккаунтами»", email=acc["email"]))
    if bad_token:
        ide_local._ide_log("ПРОВЕРКА ОТКАТА: в IDE подставляется заведомо негодный токен")
        token_resp = dict(token_resp, access_token="ai-limits-rollback-test")
        acc = dict(acc, refresh_token="ai-limits-rollback-test")

    say(T("Резервное копирование прежних настроек…"))
    adopt_ide_account()
    backup_meta = backup_ide_credentials()
    previous = backup_meta.get("previous_email")
    ide_local._ide_log("Бэкап сохранён:", backup_meta.get("timestamp"), "предыдущий email:", str(previous))
    writer_id = backup_meta.get("writer_id") or secrets.token_urlsafe(16)[:22]

    say(T("Закрытие Antigravity…"))
    try:
        ide_local.stop_ide()
    except Exception as e:
        ide_local._ide_log("IDE не закрылась, переключение отменено:", str(e))
        raise
    ide_local._ide_log("IDE остановлена")

    try:
        say(T("Подстановка токена в Credential Manager и настройки…"))
        scope_file, saved_user_scope = _ide_write_account(acc, token_resp, writer_id)
        if not was_running and not bad_token:  # закрытую IDE не запускаем — смена тихая (владелец 01.12.2026)
            ide_local._ide_log("IDE закрыта — вход записан без запуска:", acc["email"])
            return acc["email"]

        say(T("Перезапуск Antigravity…"))
        _launch(exe_path, cli_path)
        if not exe_path:  # у консольной версии нет окна IDE и её сервера — проверять вход негде
            return acc["email"]

        say(T("Проверка входа через GetUserStatus…"))
        started = time.time()
        deadline = started + timeout
        last_detected = None
        state = None  # что видно в IDE: None — сервер не найден, "нет входа" — сервер отвечает без аккаунта
        no_login_since = None
        early_rollback = False
        seen_line, seen_at = None, 0
        while time.time() < deadline:
            time.sleep(1)
            diag, began = [], time.time()
            try:
                servers = ide_local.find_ide_servers(diag)
            except Exception as e:
                ide_local._ide_log("Опрос language_server:", str(e))
                continue
            if not servers:
                diag.append("Antigravity.exe " + ("запущен" if ide_local._ide_running() else "не запущен"))
            line = "; ".join(diag)
            if line != seen_line or time.time() - seen_at >= 15:  # каждое изменение и не реже раза в 15 с
                ide_local._ide_log(f"Ожидание {int(began - started)} с (опрос {time.time() - began:.1f} с):", line)
                seen_line, seen_at = line, time.time()
            if not servers and ide_local.ide_server_hidden():  # новая IDE: ждать ответа её сервера бессмысленно
                raise IdeSwitchUnverified(T("Antigravity запущена; новая версия Antigravity не даёт проверить вход — "
                                            "проверьте аккаунт в самой Antigravity"))
            cur = next((us["email"] for _, us in servers if us and us.get("email")), None)
            state = cur or ("нет входа" if servers else None)
            if state == "нет входа":
                if no_login_since is None:
                    no_login_since = time.time()
                elif time.time() - no_login_since >= min(NO_LOGIN_TIMEOUT, timeout):
                    ide_local._ide_log(f"Сервер IDE устойчиво отвечает «входа нет» "
                                       f"{int(time.time() - no_login_since)} с — досрочный откат")
                    early_rollback = True
                    break
            else:
                no_login_since = None
            if not cur:
                continue
            if cur.lower() == acc["email"].lower():
                ide_local._ide_log("Успешный вход под целевым аккаунтом:", cur)
                try:
                    if os.path.exists(scope_file):
                        _copy_file(scope_file, saved_user_scope)
                except Exception:
                    pass
                return cur
            if cur != last_detected:
                ide_local._ide_log("В IDE обнаружен другой аккаунт:", cur)
            last_detected = cur
        if last_detected:
            raise RuntimeError(T("в Antigravity обнаружен аккаунт {found}, а не {email}", found=last_detected, email=acc["email"]))
        if state == "нет входа":
            waited = max(1, int(round(time.time() - started))) if early_rollback else timeout
            raise RuntimeError(T("Antigravity не вошла в аккаунт за {timeout} с", timeout=waited))
        raise IdeSwitchUnverified(T("Antigravity не ответила за {timeout} с — проверьте аккаунт в самой Antigravity", timeout=timeout))
    except IdeSwitchUnverified as e:
        ide_local._ide_log("Проверка не удалась, отката нет:", str(e))
        raise
    except Exception as e:
        ide_local._ide_log("Сбой переключения:", str(e), "— возвращаю прежние учётные данные")
        say(T("Не получилось — возвращаю прежний аккаунт Antigravity…"))
        try:
            ide_local.stop_ide()
            restore_ide_credentials(backup_meta)
            if was_running and exe_path:
                ide_local.start_ide(exe_path)
            ide_local._ide_log("Откат выполнен, прежний аккаунт:", str(previous))
        except Exception as e2:
            ide_local._ide_log("Откат не удался:", str(e2))
            raise RuntimeError(T("{error}. Вернуть прежний аккаунт тоже не удалось ({error2}) — "
                                 "копии лежат в {folder}, журнал: {log}", error=e, error2=e2,
                                 folder=storage.IDE_BACKUP_DIR, log=ide_local.IDE_LOG)) from None
        raise RuntimeError(T("{error}. Прежний аккаунт Antigravity ({previous}) возвращён (журнал: {log})", error=e,
                             previous=previous or T("без входа"), log=ide_local.IDE_LOG)) from None


def latest_ide_backup():
    """Метаданные самой свежей резервной копии учётных данных IDE или None."""
    try:
        names = sorted(n for n in os.listdir(storage.IDE_BACKUP_DIR) if n.startswith("meta_") and n.endswith(".json"))
    except OSError:
        return None
    for name in reversed(names):
        try:
            with open(os.path.join(storage.IDE_BACKUP_DIR, name), encoding="utf-8") as f:
                meta = json.load(f)
            if isinstance(meta, dict) and meta.get("timestamp"):
                return meta
        except Exception:
            continue
    return None


def ide_restore_backup(meta=None, on_status=None):
    """Возвращает учётные данные IDE из резервной копии (по умолчанию — из последней): закрывает IDE,
    сохраняет нынешние данные новой копией (так что повтор команды отменяет возврат), записывает прежние
    и запускает IDE, если она была запущена. Возвращает метаданные возвращённой копии."""
    say = on_status or (lambda s: None)
    meta = meta or latest_ide_backup()
    if not meta:
        raise RuntimeError(T("Резервных копий нет в {folder}", folder=storage.IDE_BACKUP_DIR))
    ide_local._ide_log("=== Возврат учётных данных IDE из копии", meta.get("timestamp"),
             "аккаунт:", str(meta.get("previous_email")), "===")
    was_running = ide_local._ide_open()
    exe_path = ide_local.find_ide_executable() if was_running else None
    say(T("Закрытие Antigravity…"))
    try:
        ide_local.stop_ide()
    except Exception as e:
        ide_local._ide_log("IDE не закрылась, возврат отменён:", str(e))
        raise
    say(T("Сохранение нынешних учётных данных…"))
    now = backup_ide_credentials()
    ide_local._ide_log("Нынешние данные сохранены копией:", now.get("timestamp"))
    say(T("Возврат учётных данных из копии…"))
    restore_ide_credentials(meta)
    ide_local._ide_log("Учётные данные возвращены")
    if was_running and exe_path:
        say(T("Запуск Antigravity…"))
        ide_local.start_ide(exe_path)
    return meta


def ide_login_browser(on_status=None, timeout=300):
    """Запасной способ смены аккаунта IDE — через окно Google, без записи учётных данных
    (`python limits.py switch-ide --browser`). Метод IDE `Login` сам открывает в браузере
    «Вход – Google Аккаунты» и отвечает после входа. IDE должна быть запущена."""
    say = on_status or (lambda s: None)
    servers = ide_local.find_ide_servers()
    if not servers:
        raise RuntimeError(T("Antigravity не запущена — откройте её и повторите"))
    srv, us = servers[0]
    before = (us or {}).get("email")
    ide_local._ide_log("вход через браузер; сейчас в IDE:", str(before), "порт", str(srv.port))
    if before:
        say(T("Antigravity: выход из текущего аккаунта…"))
        ide_local._ide_log("AuthLogout ->", srv.call("AuthLogout", {}))

    result = {}

    def login():
        # LoginWithBrowser в новых версиях IDE отключён («deprecated»), основной метод — Login
        try:
            for method in ("Login", "LoginWithBrowser"):
                try:
                    result["resp"] = srv.call(method, {}, timeout=timeout)
                    ide_local._ide_log(f"{method} ->", result["resp"])
                    return
                except Exception as e:
                    ide_local._ide_log(f"{method} ошибка:", str(e))
                    result["err"] = e
                    if not any(s in str(e) for s in ("deprecated", "404", "unimplemented")):
                        return
        finally:
            result["done"] = True

    threading.Thread(target=login, daemon=True).start()
    say(T("Выберите аккаунт в открывшемся окне Google…"))
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(2)
        try:
            cur = ide_local.ide_current_account()
        except Exception:
            cur = None
        if cur:
            ide_local._ide_log("вход выполнен:", cur)
            return cur
        if result.get("done"):  # IDE ответила (или отказала), а входа так и нет
            time.sleep(2)
            cur = ide_local.ide_current_account()
            if cur:
                ide_local._ide_log("вход выполнен:", cur)
                return cur
            err = result.get("err")
            raise RuntimeError(T("Antigravity не выполнила вход: {error}", error=err) if err and "resp" not in result
                               else T("Antigravity ответила, но вход не выполнен — войдите в самой Antigravity"))
    ide_local._ide_log("время ожидания вышло, вход не выполнен")
    raise RuntimeError(T("Вход не выполнен за 5 минут — войдите в самой Antigravity (журнал: {log})", log=ide_local.IDE_LOG))
