"""Связки сессий — цепочка без оркестратора (владелец 02.12.2026, идея из навыка роя Antigravity).

Оркестратор один раз задаёт маршрут: ответ сессии — следующей по списку (автор → проверяющий → …), с back — ответ
последней снова первой («круг»), пока последняя не ответит меткой until (по умолчанию [approved]) или не кончатся
круги. Пересылает AI Limits сам, по концу хода сессии; оркестратор спит (`wait_sessions` считает связанные сессии
работающими) и просыпается, когда связка кончилась (принято, лимит кругов, [blocked], ошибка, ручное сообщение,
отмена) или сессия ждёт разрешения. Связки хранятся в agents\\links.json и переживают перезапуск окна.
"""
import json
import os
import secrets
import threading
import time

import agent_sessions as S

LINK_WHO = "связка"          # кто «написал» пересланное сообщение (лента, ручное ли вмешательство)
BLOCKED = "[blocked]"
DEFAULT_UNTIL = "[approved]"
MAX_ROUNDS = 10
HEAD = 300                   # метку ищем в начале и в конце ответа
HISTORY_SHOWN = 10
STOP_STATES = ("permission", "error", "closed", "suspended")  # связка ждёт оркестратора или владельца


def _path():
    return os.path.join(S.DATA, "links.json")


def _has(text, marker):
    t = (text or "").lower()
    m = marker.lower()
    return m in t[:HEAD] or m in t[-HEAD:]


class Links:
    def __init__(self, hub):
        self.hub, self.lock, self.items, self.loaded = hub, threading.RLock(), {}, False
        self.sending = set()  # связки, чья пересылка ещё будит сессию (в памяти: после перезапуска пересылок нет)

    # ---------------- хранение
    def _load(self):
        with self.lock:
            if self.loaded:
                return
            self.loaded = True
            try:
                with open(_path(), encoding="utf-8") as f:
                    self.items = {x["id"]: x for x in json.load(f).get("links") or []}
            except (OSError, ValueError):
                self.items = {}

    def _save(self):
        with self.lock:
            keep = [x for x in self.items.values() if x["state"] == "active" or time.time() - x.get("ended", 0) < 86400]
            self.items = {x["id"]: x for x in keep}
            try:
                os.makedirs(S.DATA, exist_ok=True)
                S._write_json(_path(), {"links": keep})
            except OSError:
                pass

    # ---------------- запросы
    def active_for(self, sid):
        self._load()
        with self.lock:
            return next((x for x in self.items.values() if x["state"] == "active" and sid in x["sessions"]), None)

    def busy(self, sess):
        """Связанная сессия для wait_sessions «работает», пока связка идёт и никто не ждёт решения.
        «suspended» (процесса нет: перезапуск AI Limits, простой) — остановка только у той сессии, чьего ответа
        связка ждёт; ждущую пересылки (проверяющий до первой пересылки) пересылка сама возобновит (send → start)
        — замечание оркестратора 02.12.2026: wait_sessions на связку отдавал простаивающего проверяющего сразу."""
        link = self.active_for(sess.id)
        if not link:
            return False
        with self.lock:
            if link["id"] in self.sending:  # пересылка будит проверяющего (вход, запуск) — связка ещё идёт
                return True               # (ревью 13.12.2026: до этого wait_sessions отпускал оркестратора)
        for sid in link["sessions"]:
            try:
                st = self.hub.get(sid).state
            except S.SessionError:
                return False
            if st in STOP_STATES and (st != "suspended" or sid == link["expect"]):
                return False
        return True

    def info(self, sid):
        """Для снимка сессии: связка, где сессия есть (идущая или последняя законченная)."""
        self._load()
        with self.lock:
            mine = [x for x in self.items.values() if sid in x["sessions"]]
        if not mine:
            return None
        x = max(mine, key=lambda y: (y["state"] == "active", y["created"]))
        return {"link": x["id"], "sessions": x["sessions"], "position": x["sessions"].index(sid), "back": x["back"],
                "until": x["until"], "round": x["round"], "max_rounds": x["max_rounds"], "state": x["state"],
                "reason": x.get("reason"), "forwarded": x["forwarded"], "history": x["history"][-HISTORY_SHOWN:]}

    # ---------------- создание и снятие
    def link(self, sessions, back=True, until=None, max_rounds=3, note="", owner=None, forward_now=False):
        self._load()
        sessions = [str(s) for s in sessions or []]
        if len(sessions) < 2 or len(set(sessions)) != len(sessions):
            raise S.SessionError("связка — минимум две разные сессии")
        ss = [self.hub.get(s) for s in sessions]
        for s in ss:
            if self.active_for(s.id):
                raise S.SessionError(f"сессия {s.id} уже в связке {self.active_for(s.id)['id']} — снимите её "
                                     "(unlink_sessions)")
            if s.state == "closed":
                raise S.SessionError(f"сессия {s.id} закрыта")
        max_rounds = int(max_rounds or 3)
        if not 1 <= max_rounds <= MAX_ROUNDS:
            raise S.SessionError(f"max_rounds — от 1 до {MAX_ROUNDS}")
        x = {"id": "link-" + secrets.token_hex(3), "sessions": sessions, "back": bool(back),
             "until": (until or DEFAULT_UNTIL).strip(), "max_rounds": max_rounds, "note": (note or "").strip(),
             "round": 1, "expect": sessions[0], "forwarded": 0, "state": "active", "reason": None,
             "owner": owner, "created": time.time(), "history": []}
        with self.lock:
            self.items[x["id"]] = x
        self._save()
        titles = " → ".join(self._title(s) for s in ss) + (" → (снова первая)" if x["back"] else "")
        for s in ss:
            s._event("note", f"связка {x['id']}: {titles}; до {x['until']}, кругов {max_rounds}", who=owner)
        first = ss[0]
        # нынешний ответ первой — переслать сразу, только если оркестратор так сказал: иначе ушёл бы старый ответ
        # прошлой задачи; по умолчанию — ждать следующего ответа первой сессии
        if forward_now and first.state == "idle" and (first.last_response or "").strip():
            self.turn_ended(first, "idle")
        return x

    def unlink(self, key, who="MCP"):
        self._load()
        with self.lock:
            x = self.items.get(key) or self.active_for(key)
        if not x or x["state"] != "active":
            raise S.SessionError(f"идущей связки «{key}» нет")
        self._finish(x, "stopped", f"снята ({who})")
        return x

    # ---------------- ход сессии закончился
    def turn_ended(self, sess, state):
        """Из AcpSession._end_turn (в своём потоке): переслать ответ дальше по связке или закончить её."""
        x = self.active_for(sess.id)
        if not x or x["expect"] != sess.id:
            return
        if state == "error":
            return self._finish(x, "stopped", f"ошибка в сессии {self._title(sess)}")
        ans = (sess.last_response or "").strip()
        if _has(ans, BLOCKED):
            return self._finish(x, "stopped", f"{BLOCKED} от {self._title(sess)}")
        i, n = x["sessions"].index(sess.id), len(x["sessions"])
        if i < n - 1:
            return self._forward(x, sess, x["sessions"][i + 1], back=False)
        if not x["back"]:
            return self._finish(x, "done", f"цепочка пройдена: ответила {self._title(sess)}")
        if _has(ans, x["until"]):
            return self._finish(x, "done", f"{x['until']} от {self._title(sess)} (круг {x['round']})")
        if x["round"] >= x["max_rounds"]:
            return self._finish(x, "stopped", f"кончились круги ({x['max_rounds']}) — нужен оркестратор")
        x["round"] += 1
        self._forward(x, sess, x["sessions"][0], back=True)

    def manual(self, sess, who, force=False):
        """Кто-то написал в связанную сессию сам (оркестратор или владелец) после начала пересылок — связка
        останавливается: ручное вмешательство с автоматикой не смешивается. До первой пересылки — можно (задание).
        force — отмена хода или закрытие: останавливает всегда."""
        x = self.active_for(sess.id)
        if x and (force or x["forwarded"] > 0):
            what = "отмена или закрытие" if force else "ручное сообщение"
            self._finish(x, "stopped", f"{what} ({who}) в {self._title(sess)}")

    # ---------------- внутреннее
    @staticmethod
    def _title(s):
        return s.info.get("title") or s.id

    def _forward(self, x, src, dst_id, back):
        try:
            dst = self.hub.get(dst_id)
        except S.SessionError:
            return self._finish(x, "stopped", f"сессии {dst_id} больше нет")
        last = x["sessions"].index(dst_id) == len(x["sessions"]) - 1
        head = (f"[AI Limits: the answer of session «{self._title(src)}» ({src.id}), forwarded to you automatically "
                f"(chain {x['id']}, round {x['round']}/{x['max_rounds']})." + (f" {x['note']}" if x["note"] else "")
                + "]")
        if back:
            head = (f"[AI Limits: the reviewer «{self._title(src)}» ({src.id}) found things to fix in your work; "
                    f"forwarded automatically (chain {x['id']}, round {x['round']}/{x['max_rounds']})."
                    + (f" {x['note']}" if x["note"] else "") + "]")
            tail = f"[Fix them and report what you changed. If you cannot continue, start your answer with {BLOCKED}.]"
        elif last and x["back"]:
            tail = (f"[Check it according to your task. If nothing needs fixing, start your answer with {x['until']}; "
                    f"otherwise list exactly what to fix. If you cannot continue, start with {BLOCKED}.]")
        else:
            tail = f"[Continue your task with it. If you cannot continue, start your answer with {BLOCKED}.]"
        text = f"{head}\n\n{(src.last_response or '').strip()}\n\n{tail}"
        with self.lock:
            x["expect"], x["forwarded"] = dst_id, x["forwarded"] + 1
            x["history"].append({"t": time.strftime("%H:%M:%S"), "from": src.id, "to": dst_id, "round": x["round"]})
            self.sending.add(x["id"])
        self._save()
        src._event("note", f"ответ переслан в «{self._title(dst)}» (связка {x['id']}, круг {x['round']})")
        threading.Thread(target=self._send, args=(x, dst, text), name=f"link-{x['id']}", daemon=True).start()

    def _send(self, x, dst, text):
        try:
            dst.send(text, LINK_WHO)
        except Exception as e:  # noqa: BLE001 — сессия не запустилась и т. п.
            self._finish(x, "stopped", f"не удалось переслать в {self._title(dst)}: {e}")
        finally:
            with self.lock:
                self.sending.discard(x["id"])

    def _finish(self, x, state, reason):
        with self.lock:
            if x["state"] != "active":
                return
            x.update(state=state, reason=reason, ended=time.time())
        self._save()
        for sid in x["sessions"]:
            try:
                s = self.hub.get(sid)
            except S.SessionError:
                continue
            s._event("note", f"связка {x['id']} {'закончена' if state == 'done' else 'остановлена'}: {reason}")
            s._changed()
