"""«Новая сессия» владельцем (03.12.2026, решения владельца по макету — вариант А).

Кнопка «+ Новая сессия» в левой колонке окна сессий; справа вместо ленты — форма: аккаунт (по сервисам, остаток
недели цветом, «● программа» — аккаунт, в котором работает программа владельца), папка (последние + «Обзор…»),
агент · модель · уровень · режим ▾ (по умолчанию — аккаунта), название (пусто — из начала задания) и свёрнутое
«Ещё»: навыки, MCP, плагины, разрешения, инструкции, папка или git worktree, заготовка. Задание пишется в обычное
поле ввода окна, Enter или ➤ запускают сессию (`mcp_server.owner_start`: запустил — владелец). Оркестраторы такой
сессией могут управлять (решение владельца). Последний выбор (аккаунт, папка, модель, режим) запоминается в
gui.json (`new_session`, `new_session_dirs`); «Новая такая же» в меню сессии заполняет форму её набором.
"""
import os
import re
import threading
import tkinter as tk
from tkinter import filedialog

import agent_hub as H
import agent_sessions as S
from i18n import T
from ui_sessions import AGENT_NAMES, GAP, MODE_NAMES
from ui_theme import (BG, BLUE, CARD, CARD_HI, CLAUDE, CODEX, FAINT, FG, FONT, FONT_D, FlatButton, GOOGLE, LINE,
                      MUTED, RED, ThinScrollbar, Tooltip, YELLOW, color_for, edit_support, popup_menu, popup_shell,
                      popup_show)

GROUPS = (("claude", "Claude", CLAUDE), ("codex", "ChatGPT", CODEX), ("google", "Google", GOOGLE))
AGENT_KIND = {"google": "acp", "codex": "codex", "claude": "claude"}  # вид аккаунта → вид сессии (AGENT_NAMES)
RECENT_DIRS = 8
TITLE_CHARS = 60
PICK_ROWS = 14  # больше пунктов в списке с галочками — прокрутка


def auto_title(text):
    """Название из начала задания: первые TITLE_CHARS знаков по границе слова."""
    line = " ".join((text or "").split())
    if len(line) <= TITLE_CHARS:
        return line
    cut = line[:TITLE_CHARS].rsplit(" ", 1)[0] or line[:TITLE_CHARS]
    return cut.rstrip(" ,.;:—-") + "…"


def split_rules(text):
    """Правила allow из поля: через «;» или с новой строки."""
    return [r.strip() for r in re.split(r"[;\n]+", text or "") if r.strip()]


def _check(parent, on, bg=CARD):
    c = tk.Canvas(parent, width=14, height=14, bg=bg, highlightthickness=0)

    def draw(state):
        c.delete("all")
        c.create_rectangle(1, 1, 13, 13, outline=BLUE if state else MUTED, fill=BLUE if state else bg, width=1.5)
        if state:
            c.create_line(4, 7, 6, 10, 11, 4, fill="white", width=2)
    draw(on)
    c.draw = draw
    return c


class NewSessionMixin:
    # ------------------------------------------------ сборка (из open_sessions)
    def _new_build(self, left_top, right):
        self._new_btn = FlatButton(left_top.master, T("+  Новая сессия"), self.new_session, fg=BLUE)
        self._new_btn.pack(fill="x", padx=14, pady=(0, 8), after=left_top)
        Tooltip(self._new_btn, lambda: T("Открыть сессию самому: аккаунт, папка, модель, задание"))
        # форма прокручивается (владелец 13.12.2026, ревью): с раскрытым «Ещё» в окне 980×620 она выталкивала поле
        # задания и ➤ за край. Холст просит высоту 1 — поле задания внизу всегда на месте, форма берёт остаток.
        self._new_form = tk.Frame(right, bg=BG)
        cv = self._new_cv = tk.Canvas(self._new_form, bg=BG, highlightthickness=0, bd=0, height=1)
        cv.pack(fill="both", expand=True, padx=(0, 12))  # справа — место полосы прокрутки (не поверх «Отмена»)
        self._new_inner = tk.Frame(cv, bg=BG)
        item = cv.create_window(0, 0, window=self._new_inner, anchor="nw")
        self._new_inner.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(item, width=e.width))
        sb = ThinScrollbar(self._new_form, cv, x=-3, bg=BG)
        cv.configure(yscrollcommand=sb.set)
        self._new_row = None
        self._new_w = {}

    def _new_wheel(self, e):
        """Колесо над формой — прокрутка, если она не помещается (поле «Инструкции» листает себя само)."""
        cv = self._new_cv
        first, last = cv.yview()
        if last - first < 0.999:
            cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
        return "break"

    def _new_bind_wheel(self, w):
        if not isinstance(w, tk.Text):
            w.bind("<MouseWheel>", self._new_wheel)
        for c in w.winfo_children():
            self._new_bind_wheel(c)

    # ------------------------------------------------ открыть и закрыть форму
    def new_session(self, from_sid=None):
        if not (self.sessions_win and self.sessions_win.winfo_exists()):
            self.open_sessions()
        if from_sid or not self._new:
            self._new = self._new_draft(from_sid)
            self._new_w = {}  # поля прежней формы не должны перезаписать новый черновик
        self._new_cat = {}
        self._new_open = True
        self._sess_list_render()
        self._sess_view_render()
        self._sess_input.focus_set()

    def _new_cancel(self):
        self._new, self._new_open, self._new_w = None, False, {}
        self._sess_input.delete("1.0", "end")  # задание формы не остаётся в поле ввода сессии (ревью 13.12.2026)
        self._sess_feed.rendered = None
        self._sess_list_render()
        self._sess_view_render()

    def _new_draft(self, from_sid=None):
        last = dict(self.s.get("new_session") or {})
        d = {"account": last.get("account"), "cwd": last.get("cwd") or "", "model": last.get("model"),
             "effort": last.get("effort"), "mode": last.get("mode") or S.DEFAULT_MODE,
             "workspace": last.get("workspace") or "folder", "skills": [], "mcp": [], "plugins": [], "allow": "",
             "rules": "", "title": "", "more": False, "profile": None}
        s = None
        if from_sid:
            try:
                s = H.HUB.get(from_sid)
            except Exception:
                s = None
        if s:
            sp, wt = s.spec or {}, s.info.get("worktree") or {}
            d.update(account=H.account_key(s.info), cwd=wt.get("repo") or sp.get("cwd") or "", model=sp.get("model"),
                     effort=sp.get("effort"), mode=sp.get("mode") or S.DEFAULT_MODE,
                     workspace="worktree" if wt else "folder", skills=list(sp.get("skills") or []),
                     mcp=list(sp.get("mcp") or []), plugins=list(sp.get("plugins") or []),
                     allow="; ".join(sp.get("allow") or []), rules=sp.get("rules") or "")
            d["more"] = bool(d["skills"] or d["mcp"] or d["plugins"] or d["allow"] or d["rules"] or wt)
        keys = [a["key"] for a in self._new_accounts()]
        if d["account"] not in keys:
            d.update(account=self._new_best_account(), model=None, effort=None)
        return d

    def _new_accounts(self):
        import mcp_server
        try:
            return mcp_server._accounts()
        except Exception:
            return []

    def _new_limits(self):
        try:
            return self.mcp_limits() or {}
        except Exception:
            return {}

    def _new_best_account(self):
        """Аккаунт по умолчанию: больше всего недели осталось, не тот, в котором работает программа владельца."""
        accs, data = self._new_accounts(), self._new_limits()
        lim, progs = data.get("accounts") or {}, data.get("in_program") or {}

        def left(a):
            return ((lim.get(a["key"]) or {}).get("week") or {}).get("left_percent", -1)
        free = [a for a in accs if a["key"] not in progs] or accs
        return max(free, key=left)["key"] if free else None

    def _new_acc(self):
        key = (self._new or {}).get("account")
        return next((a for a in self._new_accounts() if a["key"] == key), None)

    # ------------------------------------------------ показ формы на месте ленты
    def _new_show(self, on):
        if on:
            for wdg in (self._sess_head, self._sess_chips, self._sess_extra, self._sess_body, self._sess_perm):
                wdg.pack_forget()
            self._sess_input_state(True)
            self._new_render()
            if not self._new_form.winfo_manager():
                self._new_form.pack(fill="both", expand=True, padx=(16, 4), pady=(12, GAP), before=self._sess_inp_row)
            return
        if self._new_form.winfo_manager():
            self._new_form.pack_forget()
        if not self._sess_head.winfo_manager():
            self._sess_head.pack(fill="x", padx=16, pady=(12, 0), before=self._sess_inp_row)
        if not self._sess_body.winfo_manager():
            self._sess_body.pack(fill="both", expand=True, padx=16, pady=GAP, after=self._sess_head)

    def _new_row_sync(self):
        """Строка «Новая сессия» сверху списка, пока форма открыта."""
        if not self._new_open:
            if self._new_row is not None:
                self._new_row.destroy()
                self._new_row = None
            return
        if self._new_row is None:
            row = self._new_row = tk.Frame(self._sess_list, bg=CARD_HI)
            tk.Frame(row, bg=BLUE, width=4).pack(side="left", fill="y")
            box = tk.Frame(row, bg=CARD_HI)
            box.pack(side="left", fill="x", expand=True, padx=(10, 8), pady=6)
            tk.Label(box, text=T("Новая сессия"), bg=CARD_HI, fg=FG, font=(FONT, 10, "bold"), anchor="w").pack(fill="x")
            row.sub = tk.Label(box, text="", bg=CARD_HI, fg=MUTED, font=(FONT, 9), anchor="w")
            row.sub.pack(fill="x")
            slaves = self._sess_list.pack_slaves()
            row.pack(fill="x", pady=1, **({"before": slaves[0]} if slaves else {}))
        acc = self._new_acc()
        self._new_row.sub.config(text=" · ".join(x for x in ((acc or {}).get("name"), self._new_model_text(acc))
                                                  if x))

    # ------------------------------------------------ форма
    def _new_collect(self):
        """Поля ввода формы → черновик (перед пересборкой формы и запуском)."""
        d, w = self._new, self._new_w
        for k in ("title", "allow"):
            if k in w and w[k].winfo_exists():
                d[k] = w[k].get()
        if "rules" in w and w["rules"].winfo_exists():
            d["rules"] = w["rules"].get("1.0", "end-1c")
        return d

    def _new_render(self):
        if not self._new:
            return
        d = self._new_collect() if self._new_w else self._new
        for c in self._new_inner.winfo_children():
            c.destroy()
        self._new_w = {}
        f = self._new_inner
        hd = tk.Frame(f, bg=BG)
        hd.pack(fill="x")
        FlatButton(hd, T("Отмена"), self._new_cancel).pack(side="right")
        tk.Label(hd, text=T("Новая сессия"), bg=BG, fg=FG, font=(FONT_D, 13, "bold"), anchor="w").pack(side="left")
        tk.Label(f, text=T("Задание — в поле внизу; Enter или ➤ запускает сессию. Её видят и могут вести "
                           "оркестраторы."), bg=BG, fg=FAINT, font=(FONT, 9), anchor="w", justify="left").pack(
            fill="x", pady=(2, 10))
        card = self._new_card = tk.Frame(f, bg=CARD, padx=16, pady=12)
        card.pack(fill="x")
        card.columnconfigure(1, weight=1)
        self._new_r = 0
        acc = self._new_acc()
        self._new_account_cell(self._new_field(T("Аккаунт")), acc)
        cell = self._new_field(T("Папка"))
        path = self._link(cell, (d["cwd"] or T("не выбрана")) + " ▾", YELLOW if d["cwd"] else FAINT,
                          lambda e: self._new_dirs_menu(e.widget))
        path.pack(side="left")
        FlatButton(cell, T("Обзор…"), self._new_browse).pack(side="left", padx=(12, 0))
        cell = self._new_field(T("Модель"))
        self._link(cell, self._new_model_text(acc, full=True) + " ▾", BLUE,
                   lambda e: self._new_model_menu(e.widget), T("Модель, уровень размышлений и режим")).pack(side="left")
        cell = self._new_field(T("Название"))
        ent = self._new_w["title"] = self._entry(cell, d["title"], width=40)
        ent.pack(side="left", ipady=3)
        tk.Label(cell, text=T("пусто — из начала задания"), bg=CARD, fg=FAINT, font=(FONT, 9)).pack(side="left",
                                                                                                   padx=(10, 0))
        more = T("Ещё ▾") if d["more"] else T("Ещё ▸   навыки, MCP, плагины, инструкции, разрешения, worktree, заготовка")
        lb = self._link(card, more, MUTED, lambda e: self._new_toggle_more(), size=9)
        lb.grid(row=self._new_r, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self._new_r += 1
        if d["more"]:
            self._new_render_more(d, acc)
        self._new_cv.bind("<MouseWheel>", self._new_wheel)
        self._new_bind_wheel(self._new_inner)
        self._new_row_sync()

    def _new_render_more(self, d, acc):
        kind = (acc or {}).get("kind")
        for key, name in (("skills", T("Навыки")), ("mcp", "MCP"), ("plugins", T("Плагины"))):
            cell = self._new_field(name)
            if key == "plugins" and kind != "google":
                tk.Label(cell, text=T("у {agent} не передаются", agent=self._new_agent(acc)), bg=CARD, fg=FAINT,
                         font=(FONT, 9)).pack(side="left")
                continue
            chosen = d[key]
            text = ", ".join(T("все") if x == "*" else x for x in chosen) if chosen else T("нет")
            self._link(cell, text + " ▾", FG if chosen else MUTED, lambda e, k=key: self._new_pick(k, e.widget),
                       size=9).pack(side="left")
        cell = self._new_field(T("Разрешено"), top=True)
        ent = self._new_w["allow"] = self._entry(cell, d["allow"], size=9)
        ent.pack(fill="x", ipady=3)
        tk.Label(cell, text=T("без вопроса, через «;»: command(git *); read_file(D:\\Work) — опасные команды "
                              "спрашивают всегда"), bg=CARD, fg=FAINT, font=(FONT, 8), anchor="w").pack(fill="x")
        cell = self._new_field(T("Инструкции"), top=True)
        txt = self._new_w["rules"] = tk.Text(cell, height=3, bg=CARD_HI, fg=FG, insertbackground=FG, relief="flat",
                                             font=(FONT, 9), highlightthickness=1, highlightbackground=LINE,
                                             highlightcolor=BLUE, wrap="word", padx=6, pady=4)
        txt.insert("1.0", d["rules"])
        txt.pack(fill="x")
        edit_support(txt)
        cell = self._new_field(T("Где работать"))
        for ws, name in (("folder", T("в папке")), ("worktree", T("git worktree (своя ветка)"))):
            on = d["workspace"] == ws
            self._link(cell, ("◉ " if on else "○ ") + name, FG if on else MUTED,
                       lambda e, v=ws: self._new_set(workspace=v), size=9).pack(side="left", padx=(0, 14))
        cell = self._new_field(T("Заготовка"))
        self._link(cell, (d["profile"] or T("нет")) + " ▾", BLUE, lambda e: self._new_profiles_menu(e.widget)
                   ).pack(side="left")
        self._new_w["save_lb"] = self._link(cell, T("Сохранить как заготовку"), MUTED,
                                            lambda e: self._new_save_profile(cell), size=9)
        self._new_w["save_lb"].pack(side="left", padx=(14, 0))

    def _new_field(self, name, top=False):
        tk.Label(self._new_card, text=name, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="nw" if top else "w",
                 width=12).grid(row=self._new_r, column=0, sticky="nw" if top else "w", pady=5)
        cell = tk.Frame(self._new_card, bg=CARD)
        cell.grid(row=self._new_r, column=1, sticky="we", pady=5)
        self._new_r += 1
        return cell

    def _link(self, parent, text, color, on_click, tip=None, size=10, bold=False):
        lb = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color, cursor="hand2",
                      font=(FONT, size, "bold") if bold else (FONT, size))
        lb.bind("<Button-1>", on_click)
        if tip:
            Tooltip(lb, lambda: tip)
        return lb

    def _entry(self, parent, value, width=None, size=10):
        e = tk.Entry(parent, bg=CARD_HI, fg=FG, insertbackground=FG, relief="flat", font=(FONT, size),
                     highlightthickness=1, highlightbackground=LINE, highlightcolor=BLUE, **({"width": width} if width else {}))
        e.insert(0, value or "")
        edit_support(e)
        return e

    def _new_agent(self, acc):
        return AGENT_NAMES.get(AGENT_KIND.get((acc or {}).get("kind"), "acp"), "agy")

    def _new_model_text(self, acc, full=False):
        """«модель · уровень» (full — «агент · модель · уровень · режим»); не выбраны — по умолчанию аккаунта."""
        d = self._new or {}
        model, effort = d.get("model"), d.get("effort")
        if acc and not model:
            import mcp_server
            try:
                dm = mcp_server.account_default(acc) or {}
            except Exception:
                dm = {}
            model, effort = dm.get("model"), effort or dm.get("effort")
        parts = [model or T("модель по умолчанию"), effort]
        if full:
            parts = [self._new_agent(acc)] + parts + [T(MODE_NAMES.get(d.get("mode"), "Авто"))]
        return " · ".join(x for x in parts if x)

    def _new_account_cell(self, cell, acc):
        if not acc:
            self._link(cell, T("выберите аккаунт") + " ▾", YELLOW, lambda e: self._new_accounts_menu(e.widget)
                       ).pack(side="left")
            return
        data = self._new_limits()
        color = dict((k, c) for k, _, c in GROUPS).get(acc["kind"], GOOGLE)
        self._link(cell, acc["name"] + " ▾", color, lambda e: self._new_accounts_menu(e.widget), bold=True).pack(
            side="left")
        tk.Label(cell, text="  " + acc["email"], bg=CARD, fg=FAINT, font=(FONT, 9)).pack(side="left")
        prog = (data.get("in_program") or {}).get(acc["key"])
        if prog:
            tk.Label(cell, text="   ● " + prog, bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left")
        week = (((data.get("accounts") or {}).get(acc["key"]) or {}).get("week") or {})
        if "left_percent" in week:
            tk.Label(cell, text=T("осталось {n}% недели", n=f"{week['left_percent']:g}"), bg=CARD,
                     fg=color_for(week.get("used_percent", 0), self.s.get("warn") or 80), font=(FONT, 9)).pack(
                side="right")

    # ------------------------------------------------ выбор
    def _new_set(self, **kw):
        self._new_collect()
        if "account" in kw and kw["account"] != self._new.get("account"):
            kw.update(model=None, effort=None)  # у другого аккаунта — его модель по умолчанию
            self._new_cat = {}
            kinds = {a["key"]: a["kind"] for a in self._new_accounts()}
            if kinds.get(kw["account"]) != kinds.get(self._new.get("account")):
                # другой агент — другой каталог: навыки, MCP и плагины прежнего не снять в пустом списке, и запуск
                # падал (ревью 13.12.2026)
                kw.update(skills=[], mcp=[], plugins=[])
        self._new.update(kw)
        self._new_render()

    def _new_toggle_more(self):
        self._new_set(more=not self._new.get("more"))

    def _below(self, w):
        return w.winfo_rootx() - 4, w.winfo_rooty() + w.winfo_height() + 2

    def _new_accounts_menu(self, anchor):
        """Аккаунты по сервисам: имя цветом сервиса, почта, «● программа», остаток недели."""
        p, box, close = popup_shell(anchor)
        data = self._new_limits()
        lim, progs = data.get("accounts") or {}, data.get("in_program") or {}
        accs, cur = self._new_accounts(), (self._new or {}).get("account")
        for kind, group, color in GROUPS:
            items = [a for a in accs if a["kind"] == kind]
            if not items:
                continue
            tk.Label(box, text=group, bg=CARD, fg=FAINT, font=(FONT, 8, "bold"), anchor="w").pack(fill="x", padx=6,
                                                                                                 pady=(6, 1))
            for a in items:
                bg = CARD_HI if a["key"] == cur else CARD
                row = tk.Frame(box, bg=bg, cursor="hand2")
                row.pack(fill="x")
                week = (lim.get(a["key"]) or {}).get("week") or {}
                mark = " · ".join(x for x in (("● " + progs[a["key"]]) if a["key"] in progs else "",
                                               "" if a.get("mcp", True) else T("вне MCP")) if x)
                cells = [tk.Label(row, text=a["name"], fg=color, font=(FONT, 10, "bold"), width=14, anchor="w"),
                         tk.Label(row, text=a["email"], fg=FAINT, font=(FONT, 9), width=24, anchor="w"),
                         tk.Label(row, text=mark, fg=MUTED, font=(FONT, 9), width=22, anchor="w"),
                         tk.Label(row, text=f"{week['left_percent']:g}%" if "left_percent" in week else "—",
                                  fg=color_for(week.get("used_percent", 0), self.s.get("warn") or 80) if week else FAINT,
                                  font=(FONT, 10, "bold"), width=5, anchor="e")]
                for i, c in enumerate(cells):
                    c.config(bg=bg, cursor="hand2")
                    c.pack(side="left", padx=(6, 0) if i == 0 else (0, 6) if i == 3 else 0, pady=3)
                for wdg in [row] + cells:
                    wdg.bind("<Enter>", lambda e, r=row, cs=cells: [x.config(bg=CARD_HI) for x in [r] + cs])
                    wdg.bind("<Leave>", lambda e, r=row, cs=cells, b=bg: [x.config(bg=b) for x in [r] + cs])
                    wdg.bind("<ButtonRelease-1>", lambda e, k=a["key"]: (close(), self._new_set(account=k)))
        if not accs:
            tk.Label(box, text=T("аккаунтов нет — добавьте их в меню ⚙"), bg=CARD, fg=FAINT, font=(FONT, 9)).pack(
                padx=6, pady=6)
        tk.Label(box, text=T("● — в этом аккаунте работает ваша программа; % — остаток недели"), bg=CARD, fg=FAINT,
                 font=(FONT, 8), anchor="w").pack(fill="x", padx=6, pady=(8, 2))
        return popup_show(p, *self._below(anchor), close)

    def _new_dirs_menu(self, anchor):
        dirs = [x for x in self.s.get("new_session_dirs") or [] if os.path.isdir(x)]
        items = [(T("Последние папки"), None, "head")]
        items += [(("✓  " if x == self._new.get("cwd") else "     ") + x,
                   lambda x=x: self._new_set(cwd=x), True) for x in dirs]
        if not dirs:
            items.append((T("пока нет"), None, False))
        items += [None, (T("Обзор…"), self._new_browse, True)]
        return popup_menu(anchor, *self._below(anchor), items)

    def _new_browse(self):
        path = filedialog.askdirectory(parent=self.sessions_win, title=T("Рабочая папка сессии"),
                                       initialdir=self._new.get("cwd") or None, mustexist=True)
        if path:
            self._new_set(cwd=os.path.normpath(path))

    def _new_model_menu(self, anchor):
        """Модель (и «по умолчанию»), уровни выбранной модели, режим — как меню модели в шапке сессии."""
        acc, d = self._new_acc(), self._new
        if not acc:
            return None
        models = (H.load_models(acc["key"]) or {}).get("models") or []
        import mcp_server
        try:
            dm = mcp_server.account_default(acc) or {}
        except Exception:
            dm = {}
        cur = d.get("model") or dm.get("model")
        m = next((x for x in models if x.get("model") == cur), None)
        levels = (m or {}).get("levels") or []

        def mark(on):
            return "✓  " if on else "     "
        items = [(T("Модель"), None, "head"),
                 (mark(not d.get("model")) + T("по умолчанию аккаунта") + (f" ({dm['model']})" if dm.get("model") else ""),
                  lambda: self._new_set(model=None, effort=None), True)]
        items += [(mark(d.get("model") == x["model"]) + (x.get("name") or x["model"]),
                   lambda x=x: self._new_set(model=x["model"], effort=None), True, x.get("note")) for x in models]
        if not models:
            items += [(T("список моделей ещё не получен"), None, False),
                      (T("Получить список моделей"), lambda: self._new_probe(acc), True,
                       lambda: T("Спросить у агента модели аккаунта — запрос к модели не идёт, лимит не тратится"))]
        if levels:
            cur_level = d.get("effort") or (dm.get("effort") if not d.get("model") else None)
            items += [None, (T("Уровень размышлений"), None, "head")]
            items += [(mark(lv == cur_level) + lv, lambda lv=lv: self._new_set(effort=lv), True) for lv in levels]
        items += [None, (T("Режим"), None, "head")]
        items += [(mark(md == d.get("mode")) + T(MODE_NAMES[md]), lambda md=md: self._new_set(mode=md), True)
                  for md in MODE_NAMES]
        return popup_menu(anchor, *self._below(anchor), items)

    def _new_probe(self, acc):
        import codex_sessions as C
        import claude_sessions as CL

        def work():
            try:
                mod = {C.KIND: C, CL.KIND: CL}.get(acc["kind"])
                mod.probe_models(acc) if mod else H.probe_models(acc["email"])
                msg, color = T("Список моделей получен"), FAINT
            except Exception as e:
                msg, color = str(e), RED
            self._new_after(lambda: (self._sess_say(msg, color), self._new_open and self._new_render()))
        self._sess_say(T("…"), FAINT)
        threading.Thread(target=work, name="new-probe", daemon=True).start()

    def _new_after(self, fn, always=None):
        """fn — в потоке окна, если окно сессий ещё открыто; always — в любом случае (до fn)."""
        def run():
            if always:
                always()
            if self.sessions_win and self.sessions_win.winfo_exists():
                fn()
        try:
            self.root.after(0, run)
        except (RuntimeError, tk.TclError):
            pass

    def _new_free(self):
        """Запуск сессии закончился: кнопка снова работает, даже если окно сессий закрыли во время запуска (ревью
        13.12.2026: флаг оставался, и до перезапуска AI Limits новую сессию было не запустить)."""
        self._new_busy = False

    def _new_catalog(self, acc):
        """Каталог навыков, MCP и плагинов агента аккаунта (agy — свой; Codex и Claude Code — свои, без плагинов)."""
        kind = (acc or {}).get("kind")
        if kind not in self._new_cat:
            import codex_sessions as C
            import claude_sessions as CL
            try:
                cat = {C.KIND: C.catalog, CL.KIND: CL.catalog}.get(kind, S.catalog)()
            except Exception:
                cat = {}
            self._new_cat[kind] = {"skills": [(s["name"], s.get("description")) for s in cat.get("skills") or []],
                                   "mcp": [(m["name"], None) for m in cat.get("mcp") or []],
                                   "plugins": [(p, None) for p in cat.get("plugins") or []]}
        return self._new_cat[kind]

    def _new_pick(self, key, anchor):
        """Список с галочками (навыки, MCP, плагины): щелчок — отметить, меню не закрывается; «все» — «*»."""
        acc = self._new_acc()
        names = self._new_catalog(acc).get(key) or []
        self._new_collect()
        chosen = self._new[key]
        p, box, close = popup_shell(anchor)
        if not names:
            tk.Label(box, text=T("в каталоге пусто"), bg=CARD, fg=FAINT, font=(FONT, 9)).pack(padx=8, pady=6)
            return popup_show(p, *self._below(anchor), close)
        holder, wheel = box, None
        if len(names) + 1 > PICK_ROWS:  # длинный список — прокрутка
            outer = tk.Frame(box, bg=CARD)
            outer.pack(fill="both", expand=True)
            cv = tk.Canvas(outer, bg=CARD, highlightthickness=0, bd=0, width=round(anchor.winfo_fpixels("1i") * 3.2),
                           height=round(anchor.winfo_fpixels("1i") / 96 * 30 * PICK_ROWS))
            cv.pack(side="left", fill="both", expand=True)
            holder = tk.Frame(cv, bg=CARD)
            cv.create_window(0, 0, window=holder, anchor="nw")
            holder.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
            sb = ThinScrollbar(outer, cv, x=-2, bg=CARD)
            cv.configure(yscrollcommand=sb.set)
            wheel = lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units")  # noqa: E731
        rows = []

        def toggle(name):
            if name == "*":
                chosen[:] = [] if "*" in chosen else ["*"]
            else:
                if "*" in chosen:
                    chosen.remove("*")
                chosen.remove(name) if name in chosen else chosen.append(name)
            for n, c, lb in rows:
                on = n in chosen
                c.draw(on)
                lb.config(fg=FG if on else MUTED)

        for name, desc in [("*", T("все"))] + names:
            row = tk.Frame(holder, bg=CARD, cursor="hand2")
            row.pack(fill="x")
            on = name in chosen
            c = _check(row, on)
            c.pack(side="left", padx=(8, 0), pady=4)
            lb = tk.Label(row, text=" " + (desc if name == "*" else name), bg=CARD, fg=FG if on else MUTED,
                          font=(FONT, 9), anchor="w")
            lb.pack(side="left", fill="x", expand=True, padx=(0, 8))
            if desc and name != "*":
                Tooltip(lb, lambda d_=desc: d_[:300])
            rows.append((name, c, lb))
            for wdg in (row, c, lb):
                wdg.bind("<ButtonRelease-1>", lambda e, n=name: toggle(n))
                wdg.bind("<Enter>", lambda e, ws=(row, c, lb): [x.config(bg=CARD_HI) for x in ws])
                wdg.bind("<Leave>", lambda e, ws=(row, c, lb): [x.config(bg=CARD) for x in ws])
                if wheel:
                    wdg.bind("<MouseWheel>", wheel)
        p.bind("<Destroy>", lambda e: e.widget is p and self._new_after(self._new_render), add="+")
        return popup_show(p, *self._below(anchor), close)

    def _new_profiles_menu(self, anchor):
        d = S.profiles_dir()
        names = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
        items = [(T("Заготовки"), None, "head"),
                 (("✓  " if not self._new.get("profile") else "     ") + T("нет"), lambda: self._new_set(profile=None), True)]
        items += [(("✓  " if n == self._new.get("profile") else "     ") + n, lambda n=n: self._new_load_profile(n), True)
                  for n in names]
        return popup_menu(anchor, *self._below(anchor), items)

    def _new_load_profile(self, name):
        try:
            p = S.load_profile(name)
        except Exception as e:
            return self._sess_say(str(e), RED)
        kw = {k: list(p.get(k) or []) for k in ("skills", "mcp", "plugins")}
        kw.update(allow="; ".join(p.get("allow") or []), rules=p.get("rules") or "", profile=name)
        for k in ("model", "effort", "mode", "cwd"):
            if p.get(k):
                kw[k] = p[k]
        self._new_collect()
        self._new.update(kw)
        self._new_render()
        return None

    def _new_spec(self):
        d = self._new_collect()
        acc = self._new_acc() or {}
        return {"skills": list(d["skills"]), "mcp": list(d["mcp"]),
                "plugins": list(d["plugins"]) if acc.get("kind") == "google" else [],
                "allow": split_rules(d["allow"]), "model": d["model"], "effort": d["effort"], "mode": d["mode"],
                "cwd": d["cwd"] or None, "rules": d["rules"].strip() or None}

    def _new_save_profile(self, cell):
        """«Сохранить как заготовку» — поле имени на месте ссылки; Enter — сохранить, Esc — отмена."""
        lb = self._new_w.get("save_lb")
        if lb is None or not lb.winfo_exists():
            return
        lb.pack_forget()
        ent = self._entry(cell, "", width=18, size=9)
        ent.pack(side="left", padx=(14, 0), ipady=2)
        ent.focus_set()

        def done(save):
            name = ent.get().strip()
            ent.destroy()
            lb.pack(side="left", padx=(14, 0))
            if not (save and name):
                return
            import mcp_server
            try:
                S.cmd_profile(mcp_server._ns(self._new_spec(), action="save", name=name, profile=None))
                self._new["profile"] = name
                self._sess_say(T("Заготовка «{name}» сохранена", name=name), FAINT)
                self._new_render()
            except Exception as e:
                self._sess_say(str(e), RED)
        ent.bind("<Return>", lambda e: (done(True), "break")[1])
        ent.bind("<Escape>", lambda e: (done(False), "break")[1])

    # ------------------------------------------------ запуск
    def _new_start(self, text):
        if getattr(self, "_new_busy", False):
            return
        acc = self._new_acc()
        spec = self._new_spec()
        d = self._new
        if not acc:
            return self._sess_say(T("Выберите аккаунт"), RED)
        if not spec["cwd"]:
            return self._sess_say(T("Выберите рабочую папку"), RED)
        if not os.path.isdir(spec["cwd"]):
            return self._sess_say(T("Папки нет: {path}", path=spec["cwd"]), RED)
        if not text:
            return self._sess_say(T("Напишите задание — с него сессия начнёт работу"), RED)
        args = dict(spec, account=acc["key"], workspace=d["workspace"],
                    title=(d.get("title") or "").strip() or auto_title(text))
        args = {k: v for k, v in args.items() if v not in (None, [])}
        self._new_busy = True
        self._sess_say(T("Запуск сессии…"), FAINT)

        def work():
            import mcp_server
            try:
                sess, err = mcp_server.owner_start(args, text), None
            except Exception as e:
                sess, err = None, str(e)
            self._new_after(lambda: self._new_started(sess, err, text, args), always=self._new_free)
        threading.Thread(target=work, name="new-session", daemon=True).start()
        return None

    def _new_started(self, sess, err, text, args):
        self._new_busy = False
        if err:
            return self._sess_say(err, RED)
        self.s["new_session"] = {k: args.get(k) for k in ("account", "cwd", "model", "effort", "mode", "workspace")}
        dirs = [args["cwd"]] + [x for x in self.s.get("new_session_dirs") or [] if x.lower() != args["cwd"].lower()]
        self.s["new_session_dirs"] = dirs[:RECENT_DIRS]
        self.persist()
        if not self._new_open:  # пока запускалась, владелец ушёл из формы (отмена, другая сессия) — его выбор не
            self._new, self._new_w = None, {}  # перебивать (ревью 13.12.2026); новая сессия — в списке, черновик
            self._sess_list_render()           # запущенной — не повторять
            self._sess_say(T("Сессия запущена"), FAINT)
            return None
        if self._sess_input.get("1.0", "end").strip() == text:
            self._sess_input.delete("1.0", "end")
        self._new, self._new_open, self._new_w = None, False, {}
        self._sess_sel = sess.id
        self._sess_feed.rendered = None
        self._sess_list_render()
        self._sess_view_render()
        self._sess_say(T("Сессия запущена"), FAINT)
        return None
