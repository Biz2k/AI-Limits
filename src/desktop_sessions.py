"""Перенос сессий вкладки Code приложения Claude for Windows между аккаунтами (решения владельца 01.12.2026).

Как хранит приложение (проверено 01.12.2026): запись сессии в списке — файл
`<данные приложения>\\claude-code-sessions\\<accountUuid>\\<orgUuid>\\local_<uuid>.json`; аккаунт задаёт только папка,
поля аккаунта в файле нет. Сам разговор — `~\\.claude\\projects\\…\\<cliSessionId>.jsonl`, общий для всех аккаунтов,
поэтому перенесённая сессия продолжается под другим аккаунтом (опыт владельца 01.12.2026: копия «Бокового чата»
у второго аккаунта видна и отвечает). Рядом: `deleted_<uuid>` — пометка удалённой сессии, `archived-sessions.idx`
({"v": 1, "archived": [id]}) — архив; облачные сессии («Без папки») локальных файлов не имеют.

Перенос только добавляет файлы в папку цели и убирает их из папки источника; совпадения решает владелец
(«Заменить» / «Пропустить»). Перед переносом — копия обеих папок в claude_backups (последние KEEP), при сбое — возврат
из неё; каждый перенос пишет журнал, по нему «Отменить последний перенос» возвращает только то, что перенёс.
"""
import glob
import json
import os
import shutil
import time

import accounts
import claude_switch
import storage

KEEP = 5
ARCHIVE = "archived-sessions.idx"


def root(data_dir=None):
    d = data_dir or claude_switch.desktop_data_dir()
    return os.path.join(d, "claude-code-sessions") if d else None


def profile_ids(profile):
    """(accountUuid, organizationUuid) аккаунта профиля Claude — по ним приложение называет папки сессий."""
    oa = claude_switch._profile_account(profile, accounts.read_secret(profile))
    return (oa.get("accountUuid") or "").strip(), (oa.get("organizationUuid") or "").strip()


def folder(acc, org=None, data_dir=None):
    """Папка сессий аккаунта. Организация неизвестна — единственная подпапка аккаунта (иначе None)."""
    r = root(data_dir)
    if not r or not acc:
        return None
    if org:
        return os.path.join(r, acc, org)
    subs = [x for x in glob.glob(os.path.join(r, acc, "*")) if os.path.isdir(x)]
    return subs[0] if len(subs) == 1 else None


def profile_folder(profile, data_dir=None):
    try:
        acc, org = profile_ids(profile)
    except Exception:
        return None
    return folder(acc, org, data_dir)


def _uuid(sid):
    return sid[len("local_"):] if sid.startswith("local_") else sid


def _archived(fold):
    try:
        with open(os.path.join(fold, ARCHIVE), encoding="utf-8") as f:
            return set(json.load(f).get("archived") or ())
    except (OSError, ValueError, AttributeError):
        return set()


def _set_archived(fold, sid, on):
    """Пометка сессии в archived-sessions.idx папки (прочие поля файла — как были). True — что-то изменилось."""
    path = os.path.join(fold, ARCHIVE)
    try:
        with open(path, encoding="utf-8") as f:
            j = json.load(f)
    except (OSError, ValueError):
        if not on:
            return False
        j = {}
    if not isinstance(j, dict):
        return False
    arch = list(j.get("archived") or [])
    if (sid in arch) == on:
        return False
    j["archived"] = arch + [sid] if on else [x for x in arch if x != sid]
    storage.atomic_write_json(path, j)
    return True


def list_sessions(fold):
    """Сессии папки (новые сверху): [{"id", "title", "last" (мс), "archived", "parent", "fork"}]. Удалённые — пропущены.
    parent — id сессии, от которой ответвлён боковой чат или форк (`spawnedFrom.sideSession`): приложение показывает их
    внутри родителя. Боковой чат переносится вместе с родителем; форк (`userFork`, свой разговор) — своей галочкой
    (владелец 02.12.2026)."""
    out = []
    if not fold or not os.path.isdir(fold):
        return out
    arch = _archived(fold)
    for path in glob.glob(os.path.join(fold, "local_*.json")):
        sid = os.path.basename(path)[:-5]
        if os.path.exists(os.path.join(fold, "deleted_" + _uuid(sid))):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                j = json.load(f)
        except (OSError, ValueError):
            continue
        sp = j.get("spawnedFrom") if isinstance(j.get("spawnedFrom"), dict) else {}
        out.append({"id": sid, "title": (j.get("title") or "").strip() or sid[:14],
                    "last": int(j.get("lastActivityAt") or j.get("createdAt") or 0),
                    "archived": bool(j.get("isArchived")) or sid in arch,
                    "parent": sp.get("sessionId") if sp.get("sideSession") else None,
                    "fork": bool(sp.get("sideSession") and sp.get("userFork"))})
    return sorted(out, key=lambda s: -s["last"])


def with_side_chats(fold, ids):
    """ids и боковые чаты этих сессий из той же папки (и их боковые чаты) — они переносятся вместе с родителем.
    Форки — нет: у форка свой разговор и своя галочка (владелец 02.12.2026)."""
    out, kids = list(ids), {}
    for s in list_sessions(fold):
        if s["parent"] and not s["fork"]:
            kids.setdefault(s["parent"], []).append(s["id"])
    i = 0
    while i < len(out):
        for k in kids.get(out[i], ()):
            if k not in out:
                out.append(k)
        i += 1
    return out


def conflicts(ids, dst):
    """Что уже есть у цели: {id: "same" (такой файл есть) | "deleted" (там удалена)}."""
    res = {}
    for sid in ids:
        if os.path.exists(os.path.join(dst, "deleted_" + _uuid(sid))):
            res[sid] = "deleted"
        elif os.path.exists(os.path.join(dst, sid + ".json")):
            res[sid] = "same"
    return res


def last_activity(fold, sid):
    try:
        with open(os.path.join(fold, sid + ".json"), encoding="utf-8") as f:
            return int(json.load(f).get("lastActivityAt") or 0)
    except (OSError, ValueError):
        return 0


def backups_dir():
    return os.path.join(storage.APPDIR, "claude_backups")


def journal_path():
    return os.path.join(backups_dir(), "sessions_journal.json")


def backup(*folders):
    """Копия папок сессий (только файлы сессий и архива) — claude_backups\\sessions_<время>\\<n>; последние KEEP."""
    base = os.path.join(backups_dir(), time.strftime("sessions_%Y%m%d_%H%M%S"))
    n = 0
    while os.path.exists(base + ("_%d" % n if n else "")):
        n += 1
    base += "_%d" % n if n else ""
    for i, fold in enumerate(folders):
        dst = os.path.join(base, str(i))
        os.makedirs(dst, exist_ok=True)
        if fold and os.path.isdir(fold):
            for p in glob.glob(os.path.join(fold, "local_*.json")) + glob.glob(os.path.join(fold, ARCHIVE)):
                shutil.copy2(p, dst)
        with open(os.path.join(dst, "folder.txt"), "w", encoding="utf-8") as f:
            f.write(fold or "")
    olds = sorted(x for x in os.listdir(backups_dir()) if x.startswith("sessions_"))
    for old in olds[:-KEEP]:
        shutil.rmtree(os.path.join(backups_dir(), old), ignore_errors=True)
    return base


def restore(base):
    """Вернуть папки сессий из копии backup() (при сбое переноса): файлы сессий — ровно как в копии."""
    for sub in sorted(os.listdir(base)):
        src = os.path.join(base, sub)
        try:
            with open(os.path.join(src, "folder.txt"), encoding="utf-8") as f:
                fold = f.read().strip()
        except OSError:
            continue
        if not fold:
            continue
        os.makedirs(fold, exist_ok=True)
        for p in glob.glob(os.path.join(fold, "local_*.json")):
            os.remove(p)
        for p in glob.glob(os.path.join(src, "*")):
            if os.path.basename(p) != "folder.txt":
                shutil.copy2(p, fold)


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def move(groups, dst, replace=()):
    """Перенести сессии в папку dst. groups — {папка источника: [id]}; replace — id, которые заменяют сессию с тем же
    именем у цели (остальные совпадения и удалённые у цели — пропускаются). Возвращает {"moved", "skipped",
    "failed"}; при сбое всё возвращается из копии ("failed" — текст ошибки), журнал не пишется."""
    replace = set(replace)
    plan = {src: list(ids) for src, ids in groups.items() if ids and src != dst}
    res = {"moved": [], "skipped": [], "failed": None}
    if not plan:
        return res
    base = backup(dst, *plan)
    journal = {"time": time.time(), "dst": dst, "items": []}
    try:
        os.makedirs(dst, exist_ok=True)
        for src, ids in plan.items():
            clash = conflicts(ids, dst)
            for sid in ids:
                spath, dpath = os.path.join(src, sid + ".json"), os.path.join(dst, sid + ".json")
                if not os.path.exists(spath) or clash.get(sid) == "deleted" or \
                        (clash.get(sid) == "same" and sid not in replace):
                    res["skipped"].append(sid)
                    continue
                prev = _read(dpath).decode("utf-8") if os.path.exists(dpath) else None
                shutil.copy2(spath, dpath + ".tmp")
                os.replace(dpath + ".tmp", dpath)
                os.remove(spath)
                # пометка архива у цели относилась к заменённой сессии: перенесённая активная иначе сразу оказывалась
                # в архиве (ревью 13.12.2026); отмена переноса вернёт пометку
                unarch = sid in replace and _set_archived(dst, sid, False)
                journal["items"].append({"id": sid, "src": src, "prev": prev, "unarchived": unarch})
                res["moved"].append(sid)
    except Exception as e:
        restore(base)
        res.update(moved=[], failed=str(e))
        return res
    if journal["items"]:
        storage.atomic_write_json(journal_path(), journal)
    return res


def last_journal():
    try:
        with open(journal_path(), encoding="utf-8") as f:
            j = json.load(f)
        return j if j.get("items") else None
    except (OSError, ValueError):
        return None


def undo():
    """Отменить последний перенос: перенесённые сессии — обратно к источнику в нынешнем виде (с работой после
    переноса), заменённые у цели — их прежней версией. Возвращает число возвращённых; журнал после отмены удаляется."""
    j = last_journal()
    if not j:
        return 0
    dst, n = j["dst"], 0
    base = backup(dst, *{it["src"] for it in j["items"]})
    try:
        for it in j["items"]:
            dpath, spath = os.path.join(dst, it["id"] + ".json"), os.path.join(it["src"], it["id"] + ".json")
            if os.path.exists(dpath):
                os.makedirs(it["src"], exist_ok=True)
                shutil.copy2(dpath, spath + ".tmp")
                os.replace(spath + ".tmp", spath)
                if it.get("prev") is not None:
                    with open(dpath + ".tmp", "w", encoding="utf-8") as f:
                        f.write(it["prev"])
                    os.replace(dpath + ".tmp", dpath)
                else:
                    os.remove(dpath)
                n += 1
            elif it.get("prev") is not None:  # перенесённую у цели удалили — заменённая прежняя версия всё равно
                with open(dpath + ".tmp", "w", encoding="utf-8") as f:  # возвращается (ревью 13.12.2026: терялась
                    f.write(it["prev"])                                # вместе с журналом)
                os.replace(dpath + ".tmp", dpath)
            if it.get("unarchived"):
                _set_archived(dst, it["id"], True)
    except Exception:
        restore(base)
        raise
    os.remove(journal_path())
    return n
