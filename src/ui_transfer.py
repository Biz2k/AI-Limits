"""Перенос сессий вкладки Code приложения Claude между аккаунтами — интерфейс (решения владельца 01.12.2026).

Список сессий с галочками (вверху «Перенести все», у заголовка аккаунта — своя галочка; архивные — серым, без галочки)
в подтверждении «→ в Claude» и в окне «Перенести сейчас» (меню ⚙, строка «Переносить сессии Claude»); совпадения —
«Заменить» / «Пропустить» с галочкой «для всех»; «Отменить последний перенос». Логика — desktop_sessions.
"""
import threading
import time
import tkinter as tk

import accounts as A
import claude_switch as CL
import desktop_sessions as DS
from i18n import T
from ui_theme import BLUE, CARD, CARD_HI, CLAUDE, FAINT, FG, FONT, GREEN, MUTED, RED, YELLOW, ThinScrollbar

ROWS_MAX = 8      # строк списка без прокрутки
TITLE_MAX = 42    # знаков названия сессии в строке

WARN_OPEN = ("Приложение Claude закроется вместе со всеми окнами и сессиями Claude Code в нём — идущая работа "
             "прервётся. Затем оно откроется снова.")
WARN_BG = ("Приложение Claude работает в фоне: оно закроется вместе с сессиями Claude Code в нём — идущая работа "
           "прервётся. Снова запускаться оно не будет.")


class Check(tk.Canvas):
    """Квадратик-галочка как в меню ⚙: True — отмечен, False — пуст, "mixed" — отмечена часть (черта)."""

    def __init__(self, master, on_click, size):
        super().__init__(master, width=size + 4, height=size + 2, bg=CARD, highlightthickness=0, cursor="hand2")
        s = size
        self.rect = self.create_rectangle(2, 1, 2 + s, 1 + s)
        self.tick = self.create_line(2 + s * .22, 1 + s * .52, 2 + s * .42, 1 + s * .72, 2 + s * .78, 1 + s * .28,
                                     fill="white", width=max(2, s // 7), capstyle="round", joinstyle="round")
        self.dash = self.create_line(2 + s * .25, 1 + s * .5, 2 + s * .75, 1 + s * .5, fill="white",
                                     width=max(2, s // 7), capstyle="round")
        self.state_ = None
        self.bind("<Button-1>", lambda e: on_click())
        self.set(False)

    def set(self, state):
        if state == self.state_:
            return
        self.state_ = state
        lit = state is True or state == "mixed"
        self.itemconfig(self.rect, outline=BLUE if lit else MUTED, fill=BLUE if lit else CARD_HI)
        self.itemconfig(self.tick, state="normal" if state is True else "hidden")
        self.itemconfig(self.dash, state="normal" if state == "mixed" else "hidden")


def _when(ms):
    return time.strftime("%d.%m %H:%M", time.localtime(ms / 1000)) if ms else ""


def _short(text, n=TITLE_MAX):
    return text if len(text) <= n else text[:n - 1] + "…"


class Picker:
    """Список сессий с галочками. groups — [(название аккаунта или None, папка, сессии)]; heads — заголовки групп."""

    def __init__(self, parent, wrap, groups, default_on, heads):
        self.listener = None  # вызывается при каждом изменении галочек (кнопка «Перенести (N)»)
        self.rows = []       # (папка, id, Check) — только переносимые
        self.heads = []      # (Check, [Check строк группы])
        size = max(12, round(parent.winfo_fpixels("1i") / 96 * 13))
        self.all = None
        movable = [s for _, _, ss in groups for s in ss if not s["archived"] and not self._is_side(s, ss)]
        if movable:
            top = tk.Frame(parent, bg=CARD)
            top.pack(fill="x")
            self.all = Check(top, self._toggle_all, size)
            self.all.pack(side="left")
            lb = tk.Label(top, text=T("Перенести все"), bg=CARD, fg=FG, font=(FONT, 9, "bold"), cursor="hand2")
            lb.pack(side="left", padx=(4, 0))
            lb.bind("<Button-1>", lambda e: self._toggle_all())
        count = sum(len(ss) for _, _, ss in groups) + (len(groups) if heads else 0)
        holder = tk.Frame(parent, bg=CARD)
        holder.pack(fill="x", pady=(4, 0))
        if count > ROWS_MAX:  # длинный список — тонкая прокрутка
            row_h = size + 10
            cv = tk.Canvas(holder, bg=CARD, highlightthickness=0, height=ROWS_MAX * row_h, width=wrap)
            body = tk.Frame(cv, bg=CARD)
            cv.create_window((0, 0), window=body, anchor="nw")
            cv.pack(fill="x")
            sb = ThinScrollbar(holder, cv, x=-1, bg=CARD)
            cv.configure(yscrollcommand=sb.set)
            body.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
            wheel = lambda e: (cv.yview_scroll(-1 if e.delta > 0 else 1, "units"), "break")[1]
            self._wheel = (cv, wheel)
            cv.bind("<MouseWheel>", wheel)
        else:
            body = holder
            self._wheel = None
        for name, fold, sessions in groups:
            group_rows = []
            ids = {s["id"] for s in sessions}
            kids = {}
            for s in sessions:  # боковые чаты — под своей сессией, без своей галочки (едут вместе с ней)
                if s["parent"] in ids:
                    kids.setdefault(s["parent"], []).append(s)
            ordered = []
            for s in sessions:
                if s["parent"] not in ids:
                    ordered.append((s, False))
                    ordered += [(k, True) for k in kids.get(s["id"], ())]
            sessions = ordered
            if heads:
                hr = tk.Frame(body, bg=CARD)
                hr.pack(fill="x", pady=(6, 0))
                hc = Check(hr, lambda g=group_rows: self._toggle_group(g), size)
                hc.pack(side="left")
                self._bind_wheel(hc)
                tk.Label(hr, text=name, bg=CARD, fg=CLAUDE, font=(FONT, 9, "bold")).pack(side="left", padx=(4, 0))
                self.heads.append((hc, group_rows))
            for s, side in sessions:
                r = tk.Frame(body, bg=CARD)
                r.pack(fill="x", padx=((size + 8 if heads else 0) + (size + 8 if side else 0), 0), pady=1)
                if side:
                    tk.Label(r, text="↳ " + _short(s["title"], TITLE_MAX - 4), bg=CARD, fg=FAINT,
                             font=(FONT, 8)).pack(side="left")
                elif s["archived"]:
                    tk.Frame(r, bg=CARD, width=size + 4, height=size).pack(side="left")
                    tk.Label(r, text=_short(s["title"]) + "  · " + T("в архиве"), bg=CARD, fg=FAINT,
                             font=(FONT, 9)).pack(side="left", padx=(4, 0))
                else:
                    c = Check(r, lambda: None, size)
                    c.bind("<Button-1>", lambda e, c=c: self._toggle(c))
                    c.pack(side="left")
                    lb = tk.Label(r, text=_short(s["title"]), bg=CARD, fg=FG, font=(FONT, 9), cursor="hand2")
                    lb.pack(side="left", padx=(4, 0))
                    lb.bind("<Button-1>", lambda e, c=c: self._toggle(c))
                    c.set(bool(default_on))
                    self.rows.append((fold, s["id"], c))
                    group_rows.append(c)
                    self._bind_wheel(c, lb)
                tk.Label(r, text=_when(s["last"]), bg=CARD, fg=MUTED, font=(FONT, 8)).pack(side="right")
        tk.Label(parent, text=T("Облачные сессии (без папки) хранятся на сервере и не переносятся."), bg=CARD,
                 fg=FAINT, font=(FONT, 8), anchor="w", justify="left", wraplength=wrap).pack(fill="x", pady=(6, 0))
        self._sync()

    @staticmethod
    def _is_side(s, sessions):
        return bool(s["parent"]) and any(x["id"] == s["parent"] for x in sessions)

    def _bind_wheel(self, *ws):
        if self._wheel:
            for w in ws:
                w.bind("<MouseWheel>", self._wheel[1])

    def _toggle(self, c):
        c.set(not c.state_)
        self._sync()

    def _toggle_group(self, rows):
        on = not all(c.state_ for c in rows)
        for c in rows:
            c.set(on)
        self._sync()

    def _toggle_all(self):
        on = not all(c.state_ for _, _, c in self.rows)
        for _, _, c in self.rows:
            c.set(on)
        self._sync()

    def _sync(self):
        def mark(cs):
            n = sum(1 for c in cs if c.state_)
            return True if cs and n == len(cs) else ("mixed" if n else False)
        for hc, rows in self.heads:
            hc.set(mark(rows))
        if self.all:
            self.all.set(mark([c for _, _, c in self.rows]))
        self.on_change()

    def on_change(self):
        if self.listener:
            self.listener()

    def count(self):
        return sum(1 for _, _, c in self.rows if c.state_)

    def selected(self):
        """{папка: [id]} — отмеченные сессии и их боковые чаты."""
        out = {}
        for fold, sid, c in self.rows:
            if c.state_:
                out.setdefault(fold, []).append(sid)
        return {fold: DS.with_side_chats(fold, ids) for fold, ids in out.items()}


class TransferMixin:
    """Часть класса App: перенос сессий приложения Claude. Пользуется полями и методами App через self."""

    def claude_move_default(self):
        return self.s.get("claude_move_sessions", True)

    def _claude_app_folder(self):
        """(папка сессий аккаунта, под которым сейчас приложение Claude, его профиль или None) или (None, None)."""
        st = CL.desktop_state()
        if not st or not st["signed_in"] or not st["account_uuid"]:
            return None, None
        prof = CL._find_profile_by_uuid(st["account_uuid"])
        return (DS.profile_folder(prof) if prof else DS.folder(st["account_uuid"])), prof

    def _claude_name(self, prof):
        return self.names().get(A.ident("claude", prof["email"])) or prof["email"] if prof else T("этот аккаунт")

    def _picker_extra(self, groups, heads, after=None):
        def build(box, wrap):
            self._picker = Picker(box, wrap, groups, self.claude_move_default(), heads)
            if after:
                after(box)
            return self._picker
        return build

    @staticmethod
    def _app_warn():
        if CL.desktop_window():
            return T(WARN_OPEN)
        if CL.desktop_pids():
            return T(WARN_BG)
        return None

    # ---------------------------------------------------------------- совпадения
    def claude_resolve(self, groups, dst, then):
        """Совпадения у цели: «Заменить» / «Пропустить» по одной, галочка «для всех». then(replace) — по окончании."""
        same, replace = [], set()
        for fold, ids in groups.items():
            titles = {s["id"]: s for s in DS.list_sessions(fold)}
            for sid, kind in DS.conflicts(ids, dst).items():
                if kind != "same":
                    continue
                if titles.get(sid, {}).get("parent") in ids:  # боковой чат едет с родителем — заменяется без вопроса
                    replace.add(sid)                         # (владелец 02.12.2026)
                else:
                    same.append((fold, sid, titles.get(sid, {}).get("title", sid)))

        def ask(i):
            if i >= len(same):
                return then(replace)
            fold, sid, title = same[i]
            box = {}

            def extra(fr, wrap):
                if len(same) - i < 2:
                    return None
                row = tk.Frame(fr, bg=CARD)
                row.pack(fill="x")
                size = max(12, round(fr.winfo_fpixels("1i") / 96 * 13))
                c = box["all"] = Check(row, lambda: c.set(not c.state_), size)
                c.pack(side="left")
                lb = tk.Label(row, text=T("Для всех совпадений ({n})", n=len(same) - i), bg=CARD, fg=FG,
                              font=(FONT, 9), cursor="hand2")
                lb.pack(side="left", padx=(4, 0))
                lb.bind("<Button-1>", lambda e: c.set(not c.state_))
                return c

            def decide(rep):
                rest = same[i:] if box.get("all") is not None and box["all"].state_ else same[i:i + 1]
                for _, s, _ in rest:
                    (replace.add if rep else replace.discard)(s)
                self.root.after(10, lambda: ask(i + len(rest)))

            self.confirm(None, T("Сессия «{title}» уже есть у этого аккаунта", title=_short(title)),
                         T("У этого аккаунта: последняя работа {a}. Переносимая: {b}. Разговор у них общий — "
                           "различаются название, модель и режим.",
                           a=_when(DS.last_activity(dst, sid)) or "—", b=_when(DS.last_activity(fold, sid)) or "—"),
                         lambda: decide(True), at_pointer=True, extra=extra, yes_text="Заменить",
                         no_text="Пропустить", on_no=lambda: decide(False))
        ask(0)

    def transfer_message(self, res):
        """Итог переноса для строки сообщений: (текст или None, цвет)."""
        if not res:
            return None, GREEN
        if res.get("failed"):
            return T("Перенос сессий не удался — всё возвращено как было: {error}", error=res["failed"]), RED
        parts = []
        if res.get("undone"):
            parts.append(T("возвращено сессий: {n}", n=res["undone"]))
        if res.get("moved"):
            parts.append(T("перенесено сессий: {n}", n=len(res["moved"])))
        if res.get("skipped"):
            parts.append(T("пропущено: {n}", n=len(res["skipped"])))
        return ("; ".join(parts) or None), (YELLOW if res.get("skipped") else GREEN)

    # ---------------------------------------------------------------- «Перенести сейчас»
    def open_claude_transfer(self, anchor=None):
        """Окно «Перенести сейчас»: сессии всех других аккаунтов Claude — на аккаунт, под которым сейчас приложение."""
        if not CL.desktop_data_dir():
            return self.notify(T("Приложение Claude не установлено"), YELLOW)
        dst, prof = self._claude_app_folder()
        if not dst:
            return self.notify(T("Приложение Claude сейчас не вошло ни в один аккаунт — переносить некуда"), YELLOW)
        groups = []
        for p in A.load_profiles():
            if p["kind"] != "claude":
                continue
            f = DS.profile_folder(p)
            if not f or f == dst:
                continue
            ss = DS.list_sessions(f)
            if ss:
                groups.append((self._claude_name(p), f, ss))
        journal = DS.last_journal()
        target = self._claude_name(prof)
        title = T("Перенос сессий Claude на «{name}»", name=target)
        left = ("Отменить последний перенос", self._claude_undo, bool(journal))
        if not groups:
            self.confirm(anchor, title, T("На других аккаунтах нет сессий для переноса."), lambda: None,
                         at_pointer=anchor is None, yes_text="Перенести", no_text="Отмена", left=left)
            self.confirm_win._yes_state(T("Перенести ({n})", n=0), False)
            return

        def listen(box, wrap):
            pk = self._picker_extra(groups, True)(box, wrap)
            pk.listener = lambda: (getattr(self.confirm_win, "_yes_state", None) and self.confirm_win._yes_state(
                T("Перенести ({n})", n=pk.count()), pk.count() > 0))
            return pk
        self.confirm(anchor, title,
                     T("Отмеченные сессии других аккаунтов перейдут на этот аккаунт; разговоры сохранятся."),
                     lambda: self._claude_transfer_go(dst), at_pointer=anchor is None, warn=self._app_warn(),
                     extra=listen, yes_text="Перенести", no_text="Отмена", left=left)

    def _claude_transfer_go(self, dst, undo=False):
        sel = {} if undo else self._picker.selected()
        if not undo and not sel:
            return

        def run(replace=()):
            self.say(T("Claude: подготовка…"), CLAUDE)

            def work():
                try:
                    res = CL.transfer_now(sel, dst, replace, undo=undo,
                                          on_status=lambda s: self.root.after(0, lambda: self.say(s, CLAUDE)))
                    msg, col = self.transfer_message(res)
                    if res.get("not_started"):
                        msg, col = T("Сессии перенесены, но приложение Claude не открылось — запустите его сами"), YELLOW
                except Exception as e:
                    msg, col = T("Перенос сессий не удался: {error}", error=e), RED
                self.root.after(0, lambda: (self.notify(msg or T("Ничего не перенесено"), col, hold=20),
                                            self.refresh()))
            threading.Thread(target=work, daemon=True).start()
        if undo:
            run()
        else:
            self.claude_resolve(sel, dst, run)

    def _claude_undo(self):
        j = DS.last_journal()
        if not j:
            return
        self.confirm(None, T("Отменить последний перенос?"),
                     T("Вернётся сессий: {n}. Работа в них после переноса сохранится.", n=len(j["items"])),
                     lambda: self._claude_transfer_go(j["dst"], undo=True), at_pointer=True, warn=self._app_warn())
