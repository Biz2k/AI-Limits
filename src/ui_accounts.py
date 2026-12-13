"""Аккаунты в окне (1.5.0): плитки программ и добавленных аккаунтов, имена, добавление аккаунтов,
окно «Управление аккаунтами» и переименование прямо в плитке.

Добавленный аккаунт всегда показывается своей плиткой (ключ — ключ аккаунта); если программа вошла в него,
у плитки метка «● IDE». Плитка программы (ключ "claude", "codex", "antigravity") — только для аккаунта программы,
которого нет среди добавленных: без имени — с названием программы. Имена: s["names"] = {ключ: имя}.
"""
import threading
import time
import tkinter as tk
from tkinter import font as tkfont

import accounts as A
import claude_switch as CL
import codex_switch as CX
import desktop_sessions as DS
import history as H
import limits as L
from i18n import T
from ui_theme import (
    BLUE, CARD, CARD_HI, CLAUDE, CODEX, FAINT, FG, FONT, GOOGLE, GREEN, LINE, MUTED, RED, YELLOW, Tooltip)
from ui_cards import mix

DIM_MCP = 0.55  # MCP-сервер выключен: доля фона в синем чекбокса «mcp»

ACCENT = {"claude": CLAUDE, "chatgpt": CODEX, "google": GOOGLE}
GROUP = {"claude": "Claude", "chatgpt": "ChatGPT", "google": "Google"}


class AccountsMixin:
    """Часть класса App (limits_gui.pyw)."""

    # ------------------------------------------------ имена
    def names(self):
        return self.s.setdefault("names", {})

    def taken_names(self, except_ident=None):
        return [n for i, n in self.names().items() if i != except_ident]

    def set_name(self, ident, name):
        """Новое имя аккаунта. Возвращает текст ошибки (дубликат, пустое) или None."""
        err = A.name_error(name, self.taken_names(ident))
        if err:
            return err
        self.names()[ident] = " ".join(name.split())
        self.persist()
        self._last_sig = None
        if getattr(self, "parts", None) is not None:
            self.redraw()
            self.update_tray_tip(self.data)
        return None

    # ------------------------------------------------ данные прежних версий (один раз)
    def migrate_accounts(self):
        """Переход на 1.5.0: имена добавленных Google-аккаунтов, ключи плиток в нижнем регистре, плитка программы
        Antigravity в сохранённом порядке, история Claude/Codex — под ключами их аккаунтов."""
        if self.s.get("accounts_v", 0) >= 2:
            return
        names = self.names()
        for a in L.load_accounts():
            key = a["email"].lower()
            if key not in names:
                names[key] = A.suggest_name("google", a["email"], list(names.values()))
        low = lambda k: k.lower() if "@" in k else k  # noqa: E731
        order = [low(k) for k in self.s.get("order", [])]
        if order and "antigravity" not in order:
            first = next((i for i, k in enumerate(order) if "@" in k), len(order))
            order.insert(first, "antigravity")
        if order:
            self.s["order"] = order
        self.collapsed = {low(k) for k in self.collapsed}
        for old, kind, email in (("claude", "claude", A.claude_ide_email()), ("codex", "chatgpt", A.codex_ide_email())):
            if email:
                try:
                    H.rename_key(old, A.ident(kind, email))
                except Exception as e:  # история — вспомогательная
                    L.log_exception("перенос истории", type(e), e, e.__traceback__)
        self.s["accounts_v"] = 2
        self.persist()

    # ------------------------------------------------ что загружать
    def plan_jobs(self):
        """Аккаунты программ и задания загрузки: {часть: (функция, аргументы…)}."""
        self.has_prog = {"claude": L.claude_installed(), "chatgpt": L.codex_installed()}
        self.has_cli = {"claude": bool(A.find_cli("claude") or CL.desktop_data_dir()),
                        "chatgpt": bool(A.find_cli("chatgpt"))}
        ignored = self.s.get("ignored_ide") or ()
        changed = False
        adopted = L.adopt_ide_account(ignored)
        if adopted:
            ident = adopted["email"].lower()
            if ident not in self.names():
                self.names()[ident] = A.suggest_product_name("google", self.taken_names(ident))
                changed = True
        for kind, mod in (("claude", CL), ("chatgpt", CX)):
            if not self.has_prog.get(kind):
                continue
            prof = mod.adopt_current(ignored)
            if prof:
                ident = A.ident(kind, prof["email"])
                if ident not in self.names():
                    self.names()[ident] = A.suggest_product_name(kind, self.taken_names(ident))
                    changed = True
        if changed:
            self.persist()
        CL.adopt_desktop_session()
        self.g_accs = L.load_accounts()
        self.profiles = A.load_profiles()
        self.ide_email = {"claude": A.claude_ide_email() if self.has_prog["claude"] else None,
                          "chatgpt": A.codex_ide_email() if self.has_prog["chatgpt"] else None,
                          "google": L.stored_ide_account()}  # закрытая IDE; запущенная уточнит в "local"
        jobs = {"local": (L.local_ide_info,)}
        if self.has_prog["claude"]:
            jobs[("ide", "claude")] = (L.claude_fetch,)
        if self.has_prog["chatgpt"]:
            jobs[("ide", "chatgpt")] = (L.codex_fetch,)
        for a in self.g_accs:
            jobs[("google", a["email"].lower())] = (L.ag_fetch, a, False, None)
        for p in self.profiles:
            if A.ident(p["kind"], p["email"]) != A.ident(p["kind"], self.ide_email.get(p["kind"]) or ""):
                jobs[("profile", p["dir"])] = (L.claude_fetch if p["kind"] == "claude" else L.codex_fetch, p)
        rec = self.ide_email["google"]
        if rec and rec.lower() not in {a["email"].lower() for a in self.g_accs}:
            login = L.stored_ide_login()  # аккаунт закрытой IDE не добавлен — лимиты по её же входу из облака
            if login and login[1]:
                jobs[("ide", "google")] = (L.ag_fetch, {"email": login[0], "refresh_token": login[1]}, False, None)
        return jobs

    # ------------------------------------------------ плитки
    def _google_res(self, email):
        e = email.lower()
        li = (getattr(self, "ide_local", None) or {}).get("accounts", {}).get(e)
        if li:  # данные запущенной IDE точнее облачных
            return self._merge(email, {"plan": li["plan"], "models": li["rows"], "credits": None,
                                       "source": self.IDE_SRC})
        if ("google", e) in self.parts:
            return self.parts[("google", e)]
        return self.parts.get(("ide", "google"))

    def build_tiles(self):
        """[(ключ плитки, плитка)]; плитка: kind, ident (ключ аккаунта и истории), email, title, ide, res."""
        names, tiles, ide_ident = self.names(), [], {}
        running = getattr(self, "ide_running", False)
        added = {a["email"].lower() for a in self.g_accs} | {A.ident(p["kind"], p["email"]) for p in self.profiles}
        for kind in A.KINDS:
            email = self.ide_email.get(kind)
            if email and A.ident(kind, email) in added:
                ide_ident[kind] = A.ident(kind, email)  # добавленный аккаунт программы — на своей плитке
                self._adopt_key(A.IDE_KEY[kind], ide_ident[kind])
        for kind in A.KINDS:
            if kind in ide_ident:
                continue
            email = self.ide_email.get(kind)
            if kind == "google":  # IDE без входа и без записи входа — плитки нет (1.5.4, владелец)
                present = bool(email)
            else:
                present = self.has_prog.get(kind)
            if not present:
                continue
            ident = A.ident(kind, email) if email else A.IDE_KEY[kind]
            ide_ident[kind] = ident
            res = self._google_res(email) if kind == "google" else self.parts.get(("ide", kind))
            tiles.append((A.IDE_KEY[kind], {"kind": kind, "ident": ident, "email": email, "ide": True,
                                            "title": names.get(ident) or A.PRODUCT[kind], "res": res}))
        # добавленные аккаунты — всегда под своим ключом: после смены аккаунта программы («→ в IDE») плитки
        # остаются на местах, переезжает только метка «● IDE» (замечание владельца 15.11.2026)
        for a in self.g_accs:
            ident = a["email"].lower()
            ide = ident == ide_ident.get("google")
            tiles.append((ident, {"kind": "google", "ident": ident, "email": a["email"], "ide": ide,
                                  "title": names.get(ident) or a["email"],
                                  "res": self._google_res(a["email"]) if ide else self.parts.get(("google", ident))}))
        for p in self.profiles:
            ident = A.ident(p["kind"], p["email"])
            ide = ident == ide_ident.get(p["kind"])
            tiles.append((ident, {"kind": p["kind"], "ident": ident, "email": p["email"], "ide": ide,
                                  "title": names.get(ident) or p["email"], "profile": p,
                                  "res": self.parts.get(("ide", p["kind"]) if ide else ("profile", p["dir"]))}))
        self.tile_info = dict(tiles)
        return tiles

    def _adopt_key(self, prog, ident):
        """1.5.0 хранила добавленный аккаунт программы под ключом плитки программы: если в сохранённом порядке
        (и в свёрнутых) есть ключ программы, а аккаунта нет, аккаунт встаёт на его место — плитка не прыгает.
        То же при добавлении аккаунта, в который вошла программа: он занимает место её плитки."""
        order = self.s.get("order") or [k for k in getattr(self, "card_order", []) if not k.startswith("\0")]
        if prog in order and ident not in order:
            order[order.index(prog)] = ident
            self.s["order"] = order
            if prog in self.collapsed:
                self.collapsed ^= {prog, ident}
            cols2 = self.s.get("cols2")  # и в столбцах двух колонок — иначе плитка уезжала в конец (ревью 13.12.2026)
            if isinstance(cols2, dict):
                for side in ("left", "right"):
                    col = cols2.get(side) or []
                    if prog in col and ident not in col:
                        col[col.index(prog)] = ident
            self.persist()

    def tile_title(self, ident):
        """Как называется плитка аккаунта с ключом ident (для графика и предупреждений)."""
        for t in getattr(self, "tile_info", {}).values():
            if t["ident"] == ident:
                return t["title"]
        return self.names().get(ident) or ident

    # ------------------------------------------------ все аккаунты (для «Управления аккаунтами»)
    def all_accounts(self):
        """{вид: [(ключ, имя или None, email, добавлен ли, профиль)]} — добавленные и аккаунты программ."""
        out = {k: [] for k in A.KINDS}
        names, seen = self.names(), set()
        for a in L.load_accounts():
            i = a["email"].lower()
            out["google"].append((i, names.get(i), a["email"], True, None))
            seen.add(i)
        for p in A.load_profiles():
            i = A.ident(p["kind"], p["email"])
            out[p["kind"]].append((i, names.get(i), p["email"], True, p))
            seen.add(i)
        for kind in A.KINDS:
            email = getattr(self, "ide_email", {}).get(kind)
            if email and A.ident(kind, email) not in seen:
                i = A.ident(kind, email)
                out[kind].append((i, names.get(i), email, False, None))
        pos = {k: n for n, k in enumerate(self.card_order)}
        for kind in out:  # в порядке плиток; недобавленный аккаунт программы — на месте плитки программы
            out[kind].sort(key=lambda r, k=kind: pos.get(r[0] if r[3] else A.IDE_KEY[k], 999))
        return out

    def notify(self, text, color, hold=10):
        """Сообщение в строке статуса, которое обновление окна не затирает hold секунд."""
        self.status_sticky = time.time() + hold
        self.say(text, color)
        self.root.after(hold * 1000 + 200, self.set_status_updated)

    # ------------------------------------------------ добавление
    def relogin(self, kind, ident, email, prof=None):
        """Кнопка ↻ в «Управлении аккаунтами» (1.5.4): войти в добавленный аккаунт заново — свежие токены."""
        self.close_menu()
        self.add_account(kind, relogin={"ident": ident, "email": email, "prof": prof})

    def _warn_missing_program(self, kind, pos=None):
        """Всплывающее предупреждение: для добавления аккаунта нужно установить соответствующую программу."""
        self.notice(
            T("Установите {product}", product=A.PRODUCT[kind]),
            T("Чтобы добавить аккаунт {service}, установите {product} на этот компьютер.",
              service=GROUP[kind], product=A.PRODUCT[kind]),
            pos=pos,
        )

    def add_account(self, kind="google", relogin=None):
        """Добавить аккаунт: Google — вход в браузере; Claude и ChatGPT — вход самой программы в окне консоли
        в отдельную папку профиля. Совпал с аккаунтом программы — плитка программы получает его имя.
        relogin — повторный вход в уже добавленный аккаунт (↻): вход заменяется, только если это тот же аккаунт."""
        if getattr(self, "adding", False):
            self.cancel_add()  # предыдущий незавершённый вход — отменить, начать новый
        pos = self.root.winfo_pointerxy()
        self._add_token = token = getattr(self, "_add_token", 0) + 1
        p = None
        if kind == "google":
            self.say(T("Поиск ключей {product}…", product=A.PRODUCT[kind]), GOOGLE)
        else:
            if not L.sync_program_keys(kind):
                self._warn_missing_program(kind, pos)
                return
            try:
                p = A.start_login(kind)
            except Exception as e:
                self.notify(str(e), RED, hold=20)
                return
            if relogin:
                self.say(T("Войдите в {email} в открывшемся браузере…", email=relogin["email"]), ACCENT[kind])
            else:
                self.say(T("Войдите в аккаунт Claude в открывшемся браузере…") if kind == "claude"
                         else T("Войдите в аккаунт ChatGPT в открывшемся браузере…"), ACCENT[kind])
        self.adding, self._add_profile = True, p
        self._show_cancel(True)

        def work():
            verify = None
            try:
                if kind == "google":
                    if not L.sync_program_keys("google"):
                        def missing():
                            if token != self._add_token:
                                return
                            self.adding = False
                            self._show_cancel(False)
                            self.set_status_updated()
                            self._warn_missing_program("google", pos)
                        self.root.after(0, missing)
                        return
                    self.root.after(0, lambda: token == self._add_token and self.say(
                        T("Войдите в {email} в открывшемся браузере…", email=relogin["email"]) if relogin
                        else T("Войдите в Google в открывшемся браузере…"), GOOGLE))
                    acc = (L.ag_login(login_hint=relogin["email"], expect=relogin["email"]) if relogin
                           else L.ag_login())
                    verify = acc.pop("verify_url", None)  # вход получен, но Google просит подтвердить аккаунт
                    if relogin and acc["email"].lower() != relogin["email"].lower():
                        raise RuntimeError(T("в браузере выбран {got}, а не {email} — вход не обновлён",
                                             got=acc["email"], email=relogin["email"]))
                    L.save_accounts([x for x in L.load_accounts() if x["email"].lower() != acc["email"].lower()]
                                    + [acc])
                    email = acc["email"]
                elif relogin:
                    email = A.relogin_profile(relogin["prof"], A.finish_login(p))["email"]
                else:
                    email = A.add_profile(A.finish_login(p))["email"]
                ident = A.ident(kind, email)

                def done():
                    if token != self._add_token:  # этот вход уже отменён и заменён новым
                        return
                    self.adding = False
                    self._show_cancel(False)
                    names = self.names()
                    if kind == "google" and verify:
                        self.notify(T("Вход {email} получен, но Google просит подтвердить аккаунт — "
                                      "ссылка на странице в браузере", email=email), YELLOW, hold=20)
                        self.refresh()
                        return
                    if relogin:
                        self.notify(T("Вход «{name}» обновлён", name=names.get(ident) or email), GREEN)
                        self.refresh()
                        return
                    if ident not in names:
                        names[ident] = A.suggest_name(kind, email, self.taken_names(ident))
                    ign = [x for x in (self.s.get("ignored_ide") or []) if x.lower() != ident]
                    if ign != (self.s.get("ignored_ide") or []):
                        self.s["ignored_ide"] = ign
                    self.persist()
                    now_in = {"claude": A.claude_ide_email, "chatgpt": A.codex_ide_email}.get(
                        kind, lambda: (getattr(self, "ide_email", {}) or {}).get("google"))()  # аккаунт программы сейчас
                    match = ident == A.ident(kind, now_in or "")
                    self.notify(T("{product}: аккаунт {email} теперь называется «{name}»", product=A.PRODUCT[kind],
                                  email=email, name=names[ident]) if match else
                                T("Добавлен {email} — «{name}»", email=email, name=names[ident]), GREEN)
                    self.refresh()
                self.root.after(0, done)
            except Exception as e:
                failed = T("Вход не выполнен: {error}", error=e)  # текст — сейчас: вне except имени e уже нет

                def fail():
                    if token != self._add_token:
                        return
                    self.adding = False
                    self._show_cancel(False)
                    self.notify(failed, RED, hold=20)
                self.root.after(0, fail)
        threading.Thread(target=work, daemon=True).start()

    def cancel_add(self):
        """Отменить незавершённый вход (ссылка «Отменить» в строке статуса или новый «Добавить аккаунт»)."""
        if getattr(self, "_add_profile", None):
            A.cancel_login(self._add_profile)
        self._add_token = getattr(self, "_add_token", 0) + 1
        self.adding, self._add_profile = False, None
        self._show_cancel(False)
        self.notify(T("Вход отменён"), MUTED, hold=5)

    def _show_cancel(self, on):
        """Ссылка «Отменить» справа в строке статуса, пока идёт вход в аккаунт."""
        lbl = getattr(self, "cancel_lbl", None)
        if lbl is None:
            lbl = self.cancel_lbl = tk.Label(self.status_row, text=T("Отменить"), bg=self.status.cget("bg"), fg=MUTED,
                                             font=(FONT, 9, "underline"), cursor="hand2")
            lbl.bind("<Button-1>", lambda e: self.cancel_add())
        if on:
            lbl.config(text=T("Отменить"))
            slaves = self.status_row.pack_slaves()  # раньше сообщения в порядке упаковки: длинное её не вытеснит
            lbl.pack(side="right", **({"before": slaves[0]} if slaves else {}))
        else:
            lbl.pack_forget()

    # ------------------------------------------------ смена аккаунта программы (кнопки «→ в IDE», «→ в Codex»)
    def switch_mode(self, t, ide_running):
        """Метка или кнопка плитки: "current"/"switch" (IDE Antigravity), "current_codex"/"switch_codex" (Codex)."""
        if t["kind"] == "google":
            # «● Antigravity» — у текущего сохранённого аккаунта Antigravity (как у Claude Code и Codex),
            # даже если Antigravity закрыта; скрывается только когда Antigravity открыта без входа (ide_nologin).
            if t["ide"] and not getattr(self, "ide_nologin", False):
                return "current"
            return "switch" if ide_running or L.ide_installed() else None
        suffix = {"chatgpt": "_codex", "claude": "_claude"}[t["kind"]]
        if t["ide"]:
            return "current" + suffix
        can = self.has_prog.get(t["kind"]) or getattr(self, "has_cli", {}).get(t["kind"])
        return "switch" + suffix if t.get("profile") and can else None

    def switch_program(self, key):
        """Кнопка «→ в Codex» / «→ в Claude»: подтверждение, затем смена аккаунта программы в потоке."""
        if getattr(self, "prog_switching", False):
            return
        t, card = getattr(self, "tile_info", {}).get(key), self.cards.get(key)
        if not t or not t.get("profile"):
            return
        if t["kind"] == "chatgpt":
            title = T("Переключить Codex на {email}?", email=t["email"])
            warn, text = None, T("Прежний вход сохранится в AI Limits — на него можно вернуться.")
            if CX.app_window():
                warn = T("Приложение Codex закроется вместе со всеми окнами — незавершённые ответы прервутся. Затем оно откроется под этим аккаунтом.")
            elif CX.app_pids():
                warn = T("Приложение Codex работает в фоне: оно закроется, незавершённые ответы прервутся. Снова запускаться оно не будет.")
            else:
                text = T("Приложение Codex закрыто — сменится только вход, приложение не запустится. Прежний вход сохранится в AI Limits — на него можно вернуться.")
            self.confirm(card.ide if card else self.menu_btn, title, text,
                         lambda: self._switch_program_go(t["kind"], t["profile"]), warn=warn,
                         yes_text="Переключить", no_text="Отмена")
            return
        elif CL.desktop_data_dir():  # приложение Claude for Windows: работает — его закрывают, чтобы подменить вход
            title = T("Переключить Claude Code на {email}?", email=t["email"])
            text = T("Консольный Claude Code тоже перейдёт на этот аккаунт. Прежний вход сохранится в AI Limits — на него можно вернуться.")
            note = None if CL.has_desktop_session(t["profile"]) else T("В приложении Claude этот аккаунт ещё не входил — оно откроется на экране входа: войдите один раз, дальше смена пройдёт без входа.")
            warn = None
            if CL.desktop_window():
                warn = T("Приложение Claude закроется вместе со всеми окнами и сессиями Claude Code в нём — идущая работа прервётся. Затем оно откроется под этим аккаунтом.")
            elif CL.desktop_pids():
                warn = T("Приложение Claude работает в фоне: оно закроется вместе с сессиями Claude Code в нём — идущая работа прервётся. Снова запускаться оно не будет.")
            else:
                text = T("Приложение Claude закрыто — сменится только вход, приложение не запустится.") + " " + text
            # сессии вкладки Code прежнего аккаунта приложения — галочками (владелец 01.12.2026)
            src, _prof = self._claude_app_folder()
            dst = DS.profile_folder(t["profile"])
            sessions = DS.list_sessions(src) if src and dst and src != dst else []
            extra = self._picker_extra([(None, src, sessions)], False) if sessions else None
            self._picker = None

            def go():
                sel = self._picker.selected() if extra and self._picker else {}
                if not sel:
                    return self._switch_program_go(t["kind"], t["profile"])
                self.claude_resolve(sel, dst, lambda rep: self._switch_program_go(
                    t["kind"], t["profile"], {"groups": sel, "dst": dst, "replace": sorted(rep)}))
            self.confirm(card.ide if card else self.menu_btn, title, text, go, warn=warn, note=note, extra=extra,
                         yes_text="Переключить", no_text="Отмена")
            return
        else:
            title = T("Переключить Claude Code на {email}?", email=t["email"])
            text = T("Новые сеансы Claude Code начнут работать под этим аккаунтом, открытые — под прежним до "
                     "перезапуска; открытый сеанс может вернуть прежний вход, тогда повторите смену. Прежний вход "
                     "сохранится в AI Limits — на него можно вернуться.")
        self.confirm(card.ide if card else self.menu_btn, title, text,
                     lambda: self._switch_program_go(t["kind"], t["profile"]), yes_text="Переключить", no_text="Отмена")

    def _switch_program_go(self, kind, profile, transfer=None):
        self.prog_switching = True
        color, mod = (CODEX, CX) if kind == "chatgpt" else (CLAUDE, CL)
        self.say(T("Codex: подготовка…") if kind == "chatgpt" else T("Claude: подготовка…"), color)

        def work():
            try:
                say = lambda s: self.root.after(0, lambda: self.say(s, color))
                r = (mod.switch(profile, on_status=say, transfer=transfer) if transfer
                     else mod.switch(profile, on_status=say))
                failed = None
            except Exception as e:
                r, failed = None, (T("Не удалось сменить аккаунт Codex: {error}", error=e) if kind == "chatgpt"
                                   else T("Не удалось сменить аккаунт Claude Code: {error}", error=e))

            def done():
                self.prog_switching = False
                if failed:
                    self.notify(failed, RED, hold=20)
                    return
                kept = r.get("kept")
                if r.get("created") and kept:  # прежний аккаунт программы добавлен сам — дать ему имя
                    ident = A.ident(kind, kept["email"])
                    if ident not in self.names():
                        self.names()[ident] = A.suggest_name(kind, kept["email"], self.taken_names(ident))
                        self.persist()
                tmsg, tcol = self.transfer_message(r.get("transfer"))
                if r.get("not_started"):
                    self.notify(T("Вход сменён, но приложение Claude не открылось — запустите его сами"), YELLOW, hold=20)
                elif tmsg and tcol != GREEN:
                    self.notify(T("Claude Code работает под {email}", email=r["email"]) + "; " + tmsg, tcol, hold=20)
                else:
                    msg = (T("Codex работает под {email}", email=r["email"]) if kind == "chatgpt"
                           else T("Claude Code работает под {email}", email=r["email"]))
                    self.notify(msg + ("; " + tmsg if tmsg else ""), GREEN)
                self.refresh()
            self.root.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def remove_account(self, ident, anchor=None):
        """Удалить добавленный аккаунт (и папку его профиля) и его имя."""
        kind, email, prof = None, ident, None
        for k, rows in self.all_accounts().items():
            for i, name, e, stored, p in rows:
                if i == ident and stored:
                    kind, email, prof = k, e, p

        def go():
            if kind == "google":
                L.save_accounts([x for x in L.load_accounts() if x["email"].lower() != ident])
            elif prof:
                A.remove_profile(prof)
            ign = self.s.setdefault("ignored_ide", [])
            if ident not in ign:
                ign.append(ident)
            self.names().pop(ident, None)
            self.persist()
            self.refresh()
            if getattr(self, "menu_win", None) or getattr(self, "_menu_manage", False):
                self.show_accounts()
        if kind:
            self.confirm(anchor or self.menu_btn, T("Удалить «{name}» ({email})?", name=self.names().get(ident) or email,
                                                    email=email),
                         T("Вернуть его можно через «Добавить аккаунт»."), go, at_pointer=True)

    # ------------------------------------------------ «Управление аккаунтами» (раскрывающийся пункт меню ⚙)
    def show_accounts(self):
        """Меню ⚙ с раскрытым «Управлением аккаунтами» (1.5.3: раньше — отдельное окно на месте меню). Меню уже
        открыто — меняется только этот список (1.5.6: без пересоздания окна)."""
        self._menu_manage = True
        sec = (getattr(self, "_menu", None) or {}).get("sections", {}).get("manage")
        if getattr(self, "menu_win", None) and sec:
            if sec["open"]:
                self._menu_accounts_refresh()
            else:
                self._menu_toggle("manage", True)
        else:
            self._show_menu(False)

    def accounts_list(self, box, redraw):
        """Аккаунты по сервисам внутри меню: группа — цветом сервиса, строка — имя и мелко email, ✎ и ✕."""
        for kind, rows in self.all_accounts().items():
            tk.Label(box, text=GROUP[kind], bg=CARD, fg=ACCENT[kind], font=(FONT, 9, "bold"),
                     anchor="w").pack(fill="x", pady=(6, 1), padx=(30, 4))
            if not rows:
                tk.Label(box, text=T("нет аккаунтов"), bg=CARD, fg=FAINT, font=(FONT, 9),
                         anchor="w").pack(fill="x", padx=(38, 4))
            for ident, name, email, stored, prof in rows:
                self._account_row(box, kind, ident, name, email, stored, redraw, prof)
        tk.Frame(box, bg=CARD, height=4).pack()

    def _account_row(self, box, kind, ident, name, email, stored, redraw=None, prof=None):
        row = tk.Frame(box, bg=CARD)
        # сессии агентов: agy — у сохранённых Google-аккаунтов; Codex и Claude Code — у аккаунтов ChatGPT и Claude, и у
        # аккаунта самой программы (1.7.2, владелец); ключ — как у сессий: email Google или «codex:» / «claude:» + email
        mcp_key = (email.lower() if kind == "google" and stored else
                   A.ident(kind, email) if kind in ("chatgpt", "claude") and email else None)
        row.pack(fill="x", padx=(4 if mcp_key else 36, 2), pady=1)
        if mcp_key:
            self._mcp_toggle(row, mcp_key)
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        title = tk.Label(text, text=name or A.PRODUCT[kind], bg=CARD, fg=FG if name else MUTED, font=(FONT, 10), anchor="w")
        title.pack(fill="x")
        sub = email + ("" if stored else "  ·  " + T("из программы"))
        tk.Label(text, text=sub, bg=CARD, fg=FAINT, font=(FONT, 8), anchor="w").pack(fill="x")

        def button(label, tip_cmd):
            b = tk.Label(row, text=label, bg=CARD, fg=MUTED, font=(FONT, 10), cursor="hand2", padx=6, pady=2)
            b.pack(side="right")
            b.bind("<Enter>", lambda e: b.config(bg=CARD_HI, fg=FG))
            b.bind("<Leave>", lambda e: b.config(bg=CARD, fg=MUTED))
            b.bind("<Button-1>", lambda e: tip_cmd(b))
            return b
        if stored:  # подсказки у всех кнопок (1.7.0, владелец)
            Tooltip(button("✕", lambda b: self.remove_account(ident, b)), T("Удалить аккаунт из AI Limits"))
        Tooltip(button("✎", lambda b: self._rename_entry(title, ident, name or "", on_done=redraw or self.show_accounts)),
                T("Переименовать"))
        if stored and (kind == "google" or prof):  # ↻ — войти заново, обновить токены (1.5.4)
            Tooltip(button("↻", lambda b: self.relogin(kind, ident, email, prof)),
                    T("Войти в аккаунт заново — обновить вход"))

    def _mcp_toggle(self, row, key):
        """Чекбокс слева от аккаунта и под ним мелко «mcp» (владелец 30.11.2026; до этого — значок со стрелками).
        Отмечен (синий квадрат с галочкой, как в меню ⚙) — аккаунт доступен через MCP-сервер; пуст — MCP его не
        показывает и сессий на нём не открывает (gui.json → mcp_off). Квадрат и надпись по высоте — квадрат, зазор и
        строка шрифта; посередине строки аккаунта (имя и email), размер при переключении не меняется."""
        sample = tk.Label(row, text="↻", font=(FONT, 10), padx=6, pady=2)
        h = sample.winfo_reqheight()
        sample.destroy()
        sz = max(13, round(self.root.winfo_fpixels("1i") / 96 * 14))  # квадрат — как у чекбоксов меню ⚙
        k = h / 25
        font = (FONT, -max(8, round(8 * k)))
        f = tkfont.Font(font=font)
        w = max(sz + 4, f.measure("mcp") + 2)
        h = 1 + sz + max(1, round(2 * k)) + f.metrics("linespace")
        b = tk.Canvas(row, width=w, height=h, bg=CARD, highlightthickness=0, bd=0, cursor="hand2")
        b.pack(side="left", padx=(2, 6))
        x0 = (w - sz) // 2
        rect = b.create_rectangle(x0, 1, x0 + sz, 1 + sz)
        tick = b.create_line(x0 + sz * .22, 1 + sz * .52, x0 + sz * .42, 1 + sz * .72, x0 + sz * .78, 1 + sz * .28,
                             fill="white", width=max(2, sz // 7), capstyle="round", joinstyle="round")
        label = b.create_text(w / 2, h, text="mcp", font=font, anchor="s")
        b._rect, b._tick, b._label, b._items = rect, tick, label, [rect, tick, label]

        def draw():
            if not b.winfo_exists():  # список аккаунтов пересобран — этот чекбокс уже не на экране
                return
            on = key not in (self.s.get("mcp_off") or [])
            live = bool(self.s.get("mcp_server"))  # сервер выключен — приглушён, но щёлкать можно (владелец 30.11.2026)
            blue = BLUE if live else mix(BLUE, CARD, DIM_MCP)
            b.itemconfig(rect, outline=blue if on else (MUTED if live else FAINT), fill=blue if on else CARD_HI)
            b.itemconfig(tick, state="normal" if on else "hidden", fill="white" if live else MUTED)
            b.itemconfig(label, fill=(MUTED if on else FAINT) if live else mix(FAINT, CARD, 0.4))
            b._on, b._live = on, live

        def flip(_e=None):
            off = set(self.s.get("mcp_off") or [])
            off ^= {key}
            self.s["mcp_off"] = sorted(off)
            self.persist()
            draw()
        b.bind("<Button-1>", flip)

        def tip():
            text = (T("Исключён из MCP: аккаунт не виден через MCP-сервер, сессии на нём не открываются")
                    if key in (self.s.get("mcp_off") or []) else T("Доступен через MCP-сервер — щёлкните, чтобы исключить"))
            if not self.s.get("mcp_server"):
                text += "\n" + T("MCP-сервер выключен — настройка начнёт действовать после его включения")
            return text
        b.tip = Tooltip(b, tip)
        draw()
        menu = getattr(self, "_menu", None)
        if menu is not None:  # галочка «MCP-сервер» в меню ⚙ перекрашивает чекбоксы сразу (_menu_sync)
            menu["sync"].append(draw)
        b._mcp_key = key
        return b

    # ------------------------------------------------ переименование
    def _rename_entry(self, label, ident, current, on_done=None, font=None):
        """Поле ввода на месте надписи label: Enter — сохранить, Esc — отменить. Занятое или пустое имя по Enter
        не применяется: поле остаётся, рядом — сообщение. Щелчок мышью в любом месте, кроме поля (в окне программы
        или в другой программе), — выход из ввода (владелец, 22.11.2026): годное имя сохраняется, негодное — нет.
        Поле уже открыто (повторный ✎, 1.5.4: раньше — TclError «isn't packed») — только фокус в него."""
        open_ent = getattr(label, "_rename_ent", None)
        if open_ent is not None and open_ent.winfo_exists():
            open_ent._keep = True  # этот же щелчок (✎ того же аккаунта) поле не закрывает
            open_ent.focus_set()
            return open_ent
        parent = label.master
        var = tk.StringVar(value=current)
        ent = tk.Entry(parent, textvariable=var, bg=CARD_HI, fg=FG, insertbackground=FG, relief="flat",
                       font=font or label.cget("font"), highlightthickness=1, highlightbackground=LINE,
                       highlightcolor=BLUE)
        info = label.grid_info() if label.winfo_manager() == "grid" else None
        if info:
            ent.grid(row=info["row"], column=info["column"], sticky="w", padx=info.get("padx", 0))
            label.grid_remove()
        else:
            ent.pack(fill="x", before=label)
            label.pack_forget()
        err = tk.Label(parent, bg=CARD, fg=RED, font=(FONT, 8), anchor="w")
        state = {"done": False}

        def close(save, leave=False):
            if state["done"]:
                return
            if save:
                problem = self.set_name(ident, var.get())
                if problem and not leave:
                    err.config(text=problem)
                    if info:
                        err.grid(row=info["row"] + 1, column=info["column"], columnspan=5, sticky="w")
                    else:
                        err.pack(fill="x", after=ent)
                    ent.focus_set()
                    return
            state["done"] = True
            self._rename_open.discard(closer)
            ent.destroy()
            err.destroy()
            if info:
                label.grid()
            elif label.winfo_exists():
                rest = [w for w in parent.winfo_children() if w is not label and w.winfo_manager()]
                label.pack(fill="x", **({"before": rest[0]} if rest else {}))
            if on_done:
                on_done()
        ent.bind("<Return>", lambda e: close(True))
        ent.bind("<Escape>", lambda e: (close(False), "break")[1])  # Esc поля не закрывает меню ⚙ вокруг него
        ent.bind("<FocusOut>", lambda e: self.root.after(150, lambda: ent.winfo_exists() and
                                                           self.root.focus_get() is not ent and close(True, True)))

        def closer(widget):
            if getattr(ent, "_keep", False):
                ent._keep = False
            elif widget is not ent:
                close(True, True)
        if not hasattr(self, "_rename_open"):
            self._rename_open = set()
            # щелчок в любом окне программы; ставится один раз, после всех своих обработчиков виджета
            self.root.bind_all("<Button-1>", lambda e: [c(e.widget) for c in list(self._rename_open)], add="+")
        # в набор — после текущего щелчка (✎ или двойной щелчок), иначе он сам закрыл бы только что открытое поле
        self.root.after_idle(lambda: state["done"] or self._rename_open.add(closer))
        ent.focus_set()
        ent.select_range(0, "end")
        label._rename_ent = ent
        self.rename_entry = ent
        return ent

    def begin_rename(self, key):
        """Двойной щелчок по имени в плитке — переименовать её аккаунт прямо в окне."""
        card, t = self.cards.get(key), getattr(self, "tile_info", {}).get(key)
        if not card or not t:
            return
        named = t["title"] != A.PRODUCT[t["kind"]] or t["ident"] in self.names()
        self._rename_entry(card.title, t["ident"], t["title"] if named else "",
                           on_done=lambda: card.fit_title())
