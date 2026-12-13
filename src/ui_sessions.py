"""Окно «Сессии агентов» (1.7.0): сессии agy, Codex и Claude Code, запущенные оркестраторами через MCP-сервер
(agent_hub).

Владелец видит ленту каждой сессии, пишет в неё, разрешает или отклоняет вызовы инструментов (вместе с
оркестратором — кто первый), прерывает ход и закрывает сессию. Открывается кнопкой «Сессии» в шапке, пунктом
меню трея и значками с номерами сессий на плитках аккаунтов (открывает сразу нужную сессию).
Доработка 01.12.2026 (решения владельца): модель — синим со ▾, шапка «название / агент · модель · уровень · режим ▾,
папка, аккаунт», Enter — отправить, значки 📎 и ➤, закрытые сессии — свёрнутой группой, лента — Markdown (ui_feed).
"""
import os
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog

import agent_hub as H
import ui_feed
from i18n import T
from ui_cards import _set
from ui_theme import (BG, BLUE, CARD, CARD_HI, FAINT, FG, FONT, FONT_D, FlatButton, GREEN, LINE, MUTED, RED,
                      ThinScrollbar, Tooltip, YELLOW, dark_title, edit_support, fit_fill, popup_menu)

STATE_VIEW = {  # состояние → (надпись, цвет); цвета — как у квадратиков на плитке (владелец 29.11.2026)
    "starting": ("запуск", GREEN), "working": ("работает", GREEN), "permission": ("ждёт разрешения", YELLOW),
    "idle": ("ждёт сообщения", MUTED), "error": ("ошибка", RED), "suspended": ("приостановлена", FAINT),
    "closed": ("закрыта", FAINT)}
REFRESH_MS = 150
PERM_LINES, PERM_CHARS = 5, 360  # длинный запрос (скрипт) в полосе разрешения — обрезается; целиком — в ленте
SEND_HI = "#6f9cf2"
GAP = 8           # отступы между частями окна сессий — одинаковые (владелец 01.12.2026)
STATUS_MS = 6000  # сообщение внизу ленты — сколько держится

AGENT_NAMES = {"acp": "agy", "codex": "Codex", "claude": "Claude Code"}

MODE_NAMES = {"default": "Спрашивать разрешения", "accept-edits": "Правки без вопроса", "auto": "Авто",
              "plan": "План — без изменений"}


def session_model(s):
    """«модель · уровень размышления» сессии: что выставлено на самом деле (config), иначе — из набора."""
    try:
        cfg = s.config() or {}
    except Exception:
        cfg = {}
    spec = getattr(s, "spec", None) or {}
    model = cfg.get("model") or spec.get("model") or ""
    if model == "default" and cfg.get("resolved"):  # Claude Code: «default» — показать, какая модель на деле
        model = cfg["resolved"]
    level = cfg.get("thought_level") or spec.get("effort") or ""
    return " · ".join(x for x in (model, level) if x) or "—"


def session_mode(s):
    try:
        cfg = s.config() or {}
    except Exception:
        cfg = {}
    mode = cfg.get("mode") or (getattr(s, "spec", None) or {}).get("mode") or "default"
    return T(MODE_NAMES[mode]) if mode in MODE_NAMES else mode


def state_text(state):
    text, color = STATE_VIEW.get(state, (state, MUTED))
    return T(text), color


def who_text(who):
    return {"владелец": T("Вы"), "правило": T("правило"), "режим": T("режим")}.get(who, who or "")


def _link(lb, color, on_click, tip=None):
    """Надпись-ссылка: рука, подчёркивание при наведении, щелчок — on_click(событие)."""
    lb.config(cursor="hand2", fg=color)
    font = tkfont.Font(font=lb.cget("font"))
    under = font.copy()
    under.configure(underline=True)
    lb._fonts = (font, under)  # именованные шрифты живут, пока на них ссылаются
    lb.config(font=font)
    lb.bind("<Enter>", lambda e: lb.config(font=under), add="+")
    lb.bind("<Leave>", lambda e: lb.config(font=font), add="+")
    lb.bind("<Button-1>", on_click)
    if tip:
        Tooltip(lb, tip)


class SessionsMixin:
    # ------------------------------------------------ подписка на сессии
    def setup_sessions(self):
        self.sessions_win, self._sess_sel, self._sess_dirty, self._sess_flush_on = None, None, set(), False
        self._new_open, self._new, self._new_busy = False, None, False  # форма «Новая сессия» (ui_new_session)
        H.HUB.listeners.append(self._on_hub)
        threading.Thread(target=self._hub_load, name="hub-load", daemon=True).start()

    def _hub_load(self):
        try:
            H.HUB.load()
        finally:
            self._on_hub(None)

    def _on_hub(self, sid):
        """Из любого потока: отметить изменение и обновить окно не чаще раза в REFRESH_MS."""
        self._sess_dirty.add(sid)
        if not self._sess_flush_on:
            self._sess_flush_on = True
            try:
                self.root.after(REFRESH_MS, self._sess_flush)
            except (RuntimeError, tk.TclError):  # окно уже закрыто
                pass

    def _sess_flush(self):
        self._sess_flush_on = False
        dirty, self._sess_dirty = self._sess_dirty, set()
        self.update_session_badges()
        if self.sessions_win and self.sessions_win.winfo_exists():
            before = self._sess_sel
            self._sess_list_render()  # выбранная ушла из списка — выбор переходит на другую
            if self._sess_sel != before or self._sess_sel in dirty or None in dirty:
                self._sess_view_render()

    def open_sessions_count(self):
        return len(H.HUB.all(include_closed=False))

    def update_session_badges(self):
        """Кнопка «Сессии» в шапке (с числом открытых) и значки 1, 2, 3… на плитках аккаунтов."""
        n = self.open_sessions_count()
        if getattr(self, "sessions_btn", None):
            _set(self.sessions_btn, text=T("Сессии") + (f" · {n}" if n else ""))
        info = getattr(self, "tile_info", {}) or {}
        for key, card in getattr(self, "cards", {}).items():
            t = info.get(key) or {}
            if t.get("kind") not in ("google", "chatgpt", "claude") or not t.get("email") \
                    or not hasattr(card, "set_sessions"):
                continue
            acct = t["email"].lower() if t["kind"] == "google" else t["ident"]  # ChatGPT — Codex, Claude — Claude Code
            card.set_sessions([(s.hub.number(s), s.id, s.state) for s in H.HUB.by_account(acct)])

    # ------------------------------------------------ окно
    def open_sessions(self, sid=None):
        if sid:
            self._sess_sel = sid
        w = self.sessions_win
        if w and w.winfo_exists():
            w.deiconify()
            w.lift()
            w.focus_force()
            self._sess_list_render()
            self._sess_view_render()
            return
        w = self.sessions_win = tk.Toplevel(self.root)
        w.title(T("Сессии агентов"))
        w.configure(bg=BG)
        try:
            w.iconphoto(False, self.make_icon())
        except Exception:
            pass
        w.geometry(self.s.get("sessions_geometry") or "980x620")
        w.minsize(640, 380)
        w.protocol("WM_DELETE_WINDOW", self.close_sessions)
        dark_title(w)  # тёмный заголовок, как у основного окна (владелец)
        self._sess_build_left(w)
        right = tk.Frame(w, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self._sess_build_head(right)
        body = self._sess_body = tk.Frame(right, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=GAP)
        # высота 8 строк — запрос на место маленький, лента растягивается (иначе 24 строки по умолчанию вытесняли
        # полосу разрешения и поле ввода из окна)
        self._sess_text = tk.Text(body, height=8, bg=CARD, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                                  font=(FONT, 10), padx=12, pady=10, highlightthickness=0, state="disabled")
        self._sess_text.pack(fill="both", expand=True)
        sb = ThinScrollbar(body, self._sess_text, x=-3, bg=CARD)  # тонкая полоса в стиле программы (владелец)
        self._sess_text.configure(yscrollcommand=sb.set)
        edit_support(self._sess_text, readonly=True,  # выделить и скопировать из ленты (Ctrl+C, правая кнопка)
                     extra=[(lambda: T("Цитировать"), self._sess_quote, True)])
        self._sess_feed = ui_feed.Feed(self._sess_text, who_text)
        self._sess_text._md_on_copy = lambda: self._sess_say(T("Код скопирован"))
        # сообщения (сохранено, ошибка, скопировано) — поверх ленты справа внизу, места в окне не занимают
        self._sess_status = tk.Label(right, text="", bg=CARD_HI, fg=FAINT, font=(FONT, 9), padx=8, pady=2)
        self._sess_status_job = None
        # полоса запроса разрешения: текст слева, кнопки «Разрешить» и «Отклонить» столбиком справа
        self._sess_perm = tk.Frame(right, bg=BG)
        btns = tk.Frame(self._sess_perm, bg=BG)
        btns.pack(side="right", anchor="n")
        self._sess_allow_btn = FlatButton(btns, T("Разрешить"), lambda: self._sess_do_answer(True), fg=GREEN)
        self._sess_allow_btn.pack(fill="x")
        self._sess_reject_btn = FlatButton(btns, T("Отклонить"), lambda: self._sess_do_answer(False), fg=RED)
        self._sess_reject_btn.pack(fill="x", pady=(6, 0))
        self._sess_perm_lb = tk.Label(self._sess_perm, text="", bg=CARD, fg=YELLOW, font=(FONT, 10), anchor="nw",
                                      justify="left", wraplength=560, padx=12, pady=8)
        self._sess_perm_lb.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self._sess_perm_full = None  # запрос целиком — в подсказке, если в полосе он укорочен
        Tooltip(self._sess_perm_lb, lambda: self._sess_perm_full)
        self._sess_build_input(right)
        self._new_build(self._sess_count_lb.master, right)  # «+ Новая сессия» и форма (владелец 03.12.2026)
        self._sess_rows, self._sess_rows_key = {}, None
        for wdg in (self._sess_input, self._sess_text):  # файлы из Проводника — путями в сообщение
            ui_feed.accept_files(wdg, self._sess_add_files)
        w.bind("<Configure>", lambda e: e.widget is w and self._sess_save_geometry())
        self._sess_list_render()
        self._sess_view_render()

    def _sess_build_left(self, w):
        left = tk.Frame(w, bg=CARD, width=290)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        # «Сессии N» и кнопка «Закрыть все» — закрыть все сессии (владелец 29.11.2026, название — 01.12.2026)
        top = tk.Frame(left, bg=CARD)
        top.pack(fill="x", padx=14, pady=10)
        self._sess_close_all_btn = FlatButton(top, T("Закрыть все"), lambda: self.close_all_sessions(
            anchor=self._sess_close_all_btn))
        Tooltip(self._sess_close_all_btn, lambda: T("Закрыть все сессии"))
        self._sess_count_lb = tk.Label(top, text=T("Сессии"), bg=CARD, fg=FG, font=(FONT_D, 12, "bold"), anchor="w")
        self._sess_count_lb.pack(side="left")
        self._sess_empty = tk.Label(left, text="", bg=CARD, fg=FAINT, font=(FONT, 9), justify="left",
                                    wraplength=260, anchor="nw", padx=14)
        # список прокручивается: закрытых сессий за неделю бывает много
        holder = tk.Frame(left, bg=CARD)
        holder.pack(fill="both", expand=True)
        cv = self._sess_list_cv = tk.Canvas(holder, bg=CARD, highlightthickness=0, bd=0)
        cv.pack(fill="both", expand=True)
        self._sess_list = tk.Frame(cv, bg=CARD)
        win_id = cv.create_window(0, 0, window=self._sess_list, anchor="nw")
        self._sess_list.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win_id, width=e.width))
        sb = ThinScrollbar(holder, cv, x=-2, bg=CARD)
        cv.configure(yscrollcommand=sb.set)
        cv.bind("<MouseWheel>", self._sess_list_wheel)
        self._sess_list.bind("<MouseWheel>", self._sess_list_wheel)
        # заголовок свёрнутой группы закрытых сессий (владелец 01.12.2026)
        self._sess_closed_hdr = tk.Label(self._sess_list, bg=CARD, fg=MUTED, font=(FONT, 9, "bold"), anchor="w",
                                         padx=14, pady=8, cursor="hand2")
        self._sess_closed_hdr.bind("<Button-1>", lambda e: self._sess_toggle_closed())
        self._sess_closed_hdr.bind("<Button-3>", lambda e: self._sess_closed_menu(e.x_root, e.y_root))
        self._sess_closed_hdr.bind("<MouseWheel>", self._sess_list_wheel)
        self._sess_closed_hdr.bind("<Enter>", lambda e: self._sess_closed_hdr.config(fg=FG))
        self._sess_closed_hdr.bind("<Leave>", lambda e: self._sess_closed_hdr.config(fg=MUTED))
        Tooltip(self._sess_closed_hdr, lambda: T("Закрытые сессии можно возобновить или удалить; через 7 дней они удаляются сами"))

    def _sess_build_head(self, right):
        """Шапка над лентой (владелец 01.12.2026): строка 1 — название (двойной щелчок — переименовать) и кнопки
        сессии; строка 2 — «агент · модель · уровень · режим ▾» (щелчок — выбор), папка, аккаунт · номер;
        строка 3 — навыки, MCP, правила — только если что-то есть."""
        head = self._sess_head = tk.Frame(right, bg=BG)
        head.pack(fill="x", padx=16, pady=(12, 0))
        self._sess_close_btn = FlatButton(head, T("Закрыть"), self._sess_do_close)
        Tooltip(self._sess_close_btn, lambda: T("Остановить агента; позже сессию можно продолжить сообщением"))
        self._sess_cancel_btn = FlatButton(head, T("Прервать"), self._sess_do_cancel)
        Tooltip(self._sess_cancel_btn, lambda: T("Остановить текущий ход агента"))
        self._sess_resume_btn = FlatButton(head, T("Возобновить"), self._sess_do_resume)
        Tooltip(self._sess_resume_btn, lambda: T("Запустить сессию снова — агент помнит разговор"))
        self._sess_delete_btn = FlatButton(head, T("Удалить"), lambda: self._sess_sel and self.delete_session(
            self._sess_sel), fg=RED)
        Tooltip(self._sess_delete_btn, lambda: T("Удалить сессию с лентой — продолжить её будет нельзя"))
        self._sess_head_shown = ()
        self._sess_title = tk.Label(head, text="", bg=BG, fg=FG, font=(FONT_D, 13, "bold"), anchor="w")
        self._sess_title.pack(fill="x")
        self._sess_title.bind("<Double-Button-1>",
                              lambda e: self._sess_sel and self._sess_rename(self._sess_sel, head=True))
        chips = self._sess_chips = tk.Frame(right, bg=BG)
        chips.pack(fill="x", padx=16)
        # справа — агент и аккаунт · номер; слева ссылки: модель · уровень · режим ▾ (синим) и папка (жёлтым)
        self._sess_who_lb = tk.Label(chips, bg=BG, fg=MUTED, font=(FONT, 9), anchor="e")
        self._sess_who_lb.pack(side="right")
        self._sess_cfg_lb = tk.Label(chips, bg=BG, font=(FONT, 9), anchor="w")
        _link(self._sess_cfg_lb, BLUE, lambda e: self._sess_sel and self._sess_config_menu(
            self._sess_sel, e.widget.winfo_rootx(), e.widget.winfo_rooty() + e.widget.winfo_height() + 2),
            lambda: T("Сменить модель, уровень размышлений и режим"))
        self._sess_cfg_lb.pack(side="left")
        self._sess_dir_lb = tk.Label(chips, bg=BG, font=(FONT, 9), anchor="w")
        _link(self._sess_dir_lb, YELLOW, lambda e: self._sess_open_folder(self._sess_cwd()),
              lambda: T("Открыть в Проводнике: {path}", path=self._sess_cwd()))
        self._sess_extra = tk.Label(right, text="", bg=BG, fg=FAINT, font=(FONT, 8), anchor="w", padx=16)
        Tooltip(self._sess_extra, self._sess_extra_tip)

    def _sess_build_input(self, right):
        inp = tk.Frame(right, bg=BG)
        inp.pack(fill="x", side="bottom", padx=16, pady=(0, 12))
        self._sess_inp_row = inp
        # справа столбиком: 📎 над ➤ (владелец 01.12.2026; «Цитировать» — только в меню правой кнопки ленты)
        side = tk.Frame(inp, bg=BG)
        side.pack(side="right", fill="y")
        self._sess_attach_btn = FlatButton(side, "📎", self._sess_attach)
        self._sess_attach_btn.config(font=(FONT, 12), padx=9, pady=2)
        self._sess_attach_btn.pack(side="top", fill="x")
        Tooltip(self._sess_attach_btn, lambda: T("Добавить файлы (можно и перетащить в окно)"))
        # «Отправить» — компактный значок; подсказка про Enter — у него (владелец 01.12.2026)
        self._sess_send_btn = FlatButton(side, "➤", self._sess_do_send, bg=BLUE, fg="white", hover=SEND_HI)
        self._sess_send_btn.config(font=(FONT, 12), padx=9, pady=2)
        self._sess_send_btn.pack(side="bottom", fill="x")
        Tooltip(self._sess_send_btn, lambda: T("Отправить сообщение (Enter); Shift+Enter — новая строка"))
        self._sess_input = tk.Text(inp, height=3, bg=CARD, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                                   font=(FONT, 10), padx=10, pady=6, highlightthickness=1,
                                   highlightbackground=LINE, highlightcolor=BLUE)
        self._sess_input.pack(side="left", fill="x", expand=True, padx=(0, 8))
        send = lambda e: (self._sess_do_send(), "break")[1]  # noqa: E731
        for seq in ("<Return>", "<KP_Enter>", "<Control-Return>"):  # Enter — отправить (владелец 01.12.2026)
            self._sess_input.bind(seq, send)
        self._sess_input.bind("<Shift-Return>", lambda e: (self._sess_input.insert("insert", "\n"),
                                                           self._sess_input.see("insert"), "break")[2])
        edit_support(self._sess_input)  # Ctrl+C/V/X/A при любой раскладке и контекстное меню
        self._sess_inp_on = None

    def _sess_input_state(self, on):
        """Поле ввода, 📎 и ➤ — неактивны, если сессия не выбрана (владелец 01.12.2026)."""
        if self._sess_inp_on == on:
            return
        self._sess_inp_on = on
        self._sess_input.config(state="normal" if on else "disabled", bg=CARD if on else BG,
                                highlightcolor=BLUE if on else LINE, cursor="xterm" if on else "arrow")
        for b, bg, fg, hover in ((self._sess_attach_btn, CARD_HI, FG, "#2a2f3a"),
                                 (self._sess_send_btn, BLUE, "white", SEND_HI)):
            b._bg, b._hover = (bg, hover) if on else (CARD, CARD)
            b.config(bg=b._bg, fg=fg if on else FAINT, cursor="hand2" if on else "arrow")

    def _sess_say(self, text, color=FAINT):
        """Сообщение внизу ленты справа; через STATUS_MS — прячется."""
        lb = self._sess_status
        job, self._sess_status_job = self._sess_status_job, None
        if job:
            lb.after_cancel(job)
        lb.config(text=text, fg=color)
        if not text:
            lb.place_forget()
            return
        lb.place(in_=self._new_form if self._new_open else self._sess_text, relx=1.0, rely=1.0, x=-14, y=-6,
                 anchor="se")
        tk.Misc.lift(lb)
        self._sess_status_job = lb.after(STATUS_MS, lambda: self._sess_say(""))

    def close_sessions(self):
        self._new_open, self._new_row = False, None  # черновик формы остаётся до «Отмена» или запуска
        w, self.sessions_win = self.sessions_win, None
        if w and w.winfo_exists():
            self._sess_save_geometry(w)
            w.destroy()

    def _sess_save_geometry(self, w=None):
        w = w or self.sessions_win
        try:
            if w and w.state() == "normal":
                self.s["sessions_geometry"] = w.geometry()
        except tk.TclError:
            pass

    # ------------------------------------------------ список слева
    def _sess_visible(self):
        """Открытые сессии и, если группа «Закрытые» раскрыта, закрытые (новые сверху)."""
        ss = H.HUB.all()
        opened = [s for s in ss if s.state != "closed"]
        closed = [s for s in reversed(ss) if s.state == "closed"]
        return opened, closed

    def _sess_toggle_closed(self):
        self.s["sessions_closed_open"] = not self.s.get("sessions_closed_open")
        self._sess_list_render()
        self._sess_view_render()

    def _sess_closed_menu(self, x, y):
        """Правая кнопка на группе «Закрытые» — «Удалить все закрытые» (владелец 01.12.2026)."""
        return popup_menu(self._sess_list, x, y, [(T("Удалить все закрытые"), lambda: self.delete_closed_sessions(
            near=(x, y)), True, lambda: T("Удалить все закрытые сессии вместе с их лентами"))])

    def delete_closed_sessions(self, near=None):
        ids = [s.id for s in H.HUB.all() if s.state == "closed"]
        if not ids:
            return

        def go():
            def work():
                for sid in ids:
                    try:
                        H.HUB.delete(sid, "владелец")
                    except Exception:
                        pass
            threading.Thread(target=work, name="sess-delete-closed", daemon=True).start()
        self.confirm(None, T("Удалить все закрытые сессии?"),
                     T("Закрытых сессий: {n}. Они будут удалены вместе с лентами — продолжить их будет нельзя.",
                       n=len(ids)), go, near=near or self.root.winfo_pointerxy())

    def _sess_list_wheel(self, e):
        cv = self._sess_list_cv
        if cv.yview() != (0.0, 1.0):
            cv.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _sess_list_render(self):
        opened, closed = self._sess_visible()
        show_closed = bool(self.s.get("sessions_closed_open"))
        shown = opened + (closed if show_closed else [])
        ids = [s.id for s in shown]
        if self._sess_sel not in ids:  # выбранную закрыли (группа свёрнута) или удалили — первая из открытых
            self._sess_sel = ids[0] if ids else None
            self._sess_feed.rendered = None
        key = ([s.id for s in opened], bool(closed), [s.id for s in closed] if show_closed else [])
        if key != self._sess_rows_key:  # набор изменился — собрать заново (редко)
            self._sess_rows_key = key
            for r in self._sess_rows.values():
                r["row"].destroy()
            self._sess_closed_hdr.pack_forget()
            self._sess_rows = {s.id: self._sess_row(s) for s in opened}
            if closed:
                self._sess_closed_hdr.pack(fill="x", pady=(8, 0))
            if show_closed:
                self._sess_rows.update({s.id: self._sess_row(s) for s in closed})
        if closed:
            _set(self._sess_closed_hdr, text=("▾  " if show_closed else "▸  ") + T("Закрытые ({n})", n=len(closed)))
        for s in shown:
            self._sess_row_update(s)
        n = len(opened)
        _set(self._sess_count_lb, text=T("Сессии") + (f" {n}" if n else ""))
        if n and not self._sess_close_all_btn.winfo_ismapped():
            self._sess_close_all_btn.pack(side="right")
        elif not n and self._sess_close_all_btn.winfo_manager():
            self._sess_close_all_btn.pack_forget()
        if opened or closed:
            self._sess_empty.pack_forget()
        else:
            _set(self._sess_empty, text=T("Сессий пока нет. Откройте новую кнопкой выше или через "
                                          "модель-оркестратор (⚙ → MCP-сервер → «Скопировать промт»)."))
            self._sess_empty.pack(fill="x", before=self._sess_list_cv.master)
        self._new_row_sync()

    def _sess_row(self, s):
        row = tk.Frame(self._sess_list, bg=CARD, cursor="hand2")
        row.pack(fill="x", pady=1)
        strip = tk.Frame(row, bg=CARD, width=4)
        strip.pack(side="left", fill="y")
        box = tk.Frame(row, bg=CARD)
        box.pack(side="left", fill="x", expand=True, padx=(10, 8), pady=6)
        top = tk.Frame(box, bg=CARD)
        top.pack(fill="x")
        name = tk.Label(top, bg=CARD, fg=FG, font=(FONT, 10, "bold"), anchor="w")
        name.pack(side="left")
        st = tk.Label(top, bg=CARD, font=(FONT, 8), anchor="e")
        st.pack(side="right")
        title = tk.Label(box, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w")
        title.pack(fill="x")
        line = tk.Frame(box, bg=CARD)  # агент (agy / Codex / Claude Code) и модель · уровень размышления (владелец)
        line.pack(fill="x")
        agent = tk.Label(line, bg=CARD, fg=MUTED, font=(FONT, 8), anchor="w")
        agent.pack(side="left")
        dot = tk.Label(line, text="·", bg=CARD, fg=MUTED, font=(FONT, 8))
        dot.pack(side="left", padx=4)
        model = tk.Label(line, bg=CARD, font=(FONT, 8), anchor="w")
        model.pack(side="left")
        owner = tk.Label(box, bg=CARD, fg=FAINT, font=(FONT, 8), anchor="w")
        owner.pack(fill="x")
        parts = (row, box, top, name, st, title, line, agent, dot, model, owner)
        for wdg in parts:
            wdg.bind("<Button-1>", lambda e, i=s.id: self._sess_select(i))
            wdg.bind("<Button-3>", lambda e, i=s.id: self._sess_menu(i, e.x_root, e.y_root))
            wdg.bind("<MouseWheel>", self._sess_list_wheel)
        # «модель · уровень ▾» — синим, как ссылка «Скопировать промт»: щелчок — выбор модели, уровня и режима
        # (владелец 30.11.2026, вид — 01.12.2026)
        _link(model, BLUE, lambda e, i=s.id: self._sess_config_menu(i, e.x_root, e.y_root),
              lambda: T("Сменить модель, уровень размышлений и режим"))
        return {"row": row, "strip": strip, "parts": parts, "name": name, "agent": agent, "st": st, "title": title,
                "line": line, "model": model, "owner": owner}

    def _sess_row_update(self, s):
        r = self._sess_rows.get(s.id)
        if not r:
            return
        sel = s.id == self._sess_sel and not self._new_open  # открыта форма новой сессии — выбрана она
        bg = CARD_HI if sel else CARD
        for wdg in r["parts"]:
            _set(wdg, bg=bg)
        text, color = state_text(s.state)
        num = s.hub.number(s)
        closed = s.state == "closed"
        _set(r["strip"], bg=color if sel or s.state == "permission" else bg)
        _set(r["name"], text=s.info["name"] + (f" · {num}" if num else ""), fg=FAINT if closed else FG)
        _set(r["st"], text=text, fg=color)
        _set(r["agent"], text=AGENT_NAMES.get(s.info.get("kind"), "agy"))
        _set(r["model"], text=session_model(s) + " ▾")
        title = s.info.get("title") or T("без названия")
        fit_fill(r["title"], title)  # длинное — «…», целиком в подсказке
        _set(r["title"], fg=FAINT if closed else MUTED)
        _set(r["owner"], text=T("запустил: {who}", who=who_text(s.info.get("owner")) or "—") + "  ·  "
             + (s.info.get("started") or "")[5:16])  # «владелец» — «Вы» на языке окна (ревью 13.12.2026)

    def _sess_menu(self, sid, x, y):
        """Меню правой кнопки у сессии в списке (владелец 29.11.2026). Пункты, которые сейчас не к месту, — серые."""
        self._sess_select(sid)
        s = self._sess_current()
        if not s:
            return None
        st, cwd = s.state, s.spec.get("cwd") or ""
        items = [(T("Прервать сессию"), self._sess_do_cancel, st in ("working", "permission"),
                  lambda: T("Остановить текущий ход агента")),
                 (T("Закрыть сессию"), self._sess_do_close, st != "closed",
                  lambda: T("Остановить агента; позже сессию можно продолжить сообщением")),
                 (T("Возобновить"), self._sess_do_resume, st in ("suspended", "closed"),
                  lambda: T("Запустить сессию снова — агент помнит разговор")),
                 None,
                 (T("Разрешить"), lambda: self._sess_do_answer(True), st == "permission",
                  lambda: T("Разрешить действие, о котором просит агент")),
                 (T("Отклонить"), lambda: self._sess_do_answer(False), st == "permission",
                  lambda: T("Отклонить действие, о котором просит агент")),
                 None,
                 (T("Модель и режим…"), lambda: self._sess_config_menu(sid, x, y), True,
                  lambda: T("Сменить модель, уровень размышлений или режим разрешений — со следующего сообщения")),
                 (T("Перенести на аккаунт…"), lambda: self._sess_move_menu(sid, x, y),
                  st not in ("starting", "working", "permission"),
                  lambda: T("Продолжить сессию под другим аккаунтом того же агента — разговор сохраняется")),
                 (T("Переименовать"), lambda: self._sess_rename(sid), True, lambda: T("Изменить название сессии")),
                 (T("Новая такая же…"), lambda: self.new_session(from_sid=sid), True,
                  lambda: T("Новая сессия с тем же аккаунтом, папкой, моделью и набором")),
                 (T("Рабочая папка"), lambda: self._sess_open_folder(cwd), bool(cwd) and os.path.isdir(cwd),
                  lambda: T("Открыть в Проводнике папку, в которой работает агент")),
                 (T("Скопировать ID"), lambda: self._sess_copy_id(sid), True,
                  lambda: T("Скопировать ID сессии — по нему оркестратор продолжает работу в ней")),
                 None,
                 (T("Удалить"), lambda: self.delete_session(sid), True,
                  lambda: T("Удалить сессию с лентой — продолжить её будет нельзя"))]
        return popup_menu(self._sess_list, x, y, items)

    def _sess_config_menu(self, sid, x, y):
        """Выбор модели, уровня размышлений и режима сессии (владелец 30.11.2026) — меню у точки щелчка: группы
        «Модель», «Уровень размышлений» (уровни нынешней модели), «Режим»; нынешнее — с ✓. Выбор действует со
        следующего сообщения, идущий ход не прерывается (AcpSession.reconfigure)."""
        self._sess_select(sid)
        s = self._sess_current()
        if not s:
            return None
        try:
            cfg = s.config() or {}
        except Exception:
            cfg = {}
        models = (H.load_models(H.account_key(s.info)) or {}).get("models") or []
        cur_model = cfg.get("model") or s.spec.get("model")
        cur_level = cfg.get("thought_level") or s.spec.get("effort")
        cur_mode = cfg.get("mode") or s.spec.get("mode") or "default"
        m = next((x for x in models if x.get("model") == cur_model), None)
        levels = (m or {}).get("levels") or cfg.get("thought_levels") or []

        def mark(on):
            return "✓  " if on else "     "

        def pick(**kw):
            return lambda: self._sess_run(lambda s_: s_.reconfigure("владелец", **kw), T("Сохранено — со следующего сообщения"))
        items = [(T("Модель"), None, "head")]
        items += [(mark(x["model"] == cur_model) + (x.get("name") or x["model"]), pick(model=x["model"]), True,
                   x.get("note")) for x in models]
        if not models:
            items.append((T("список моделей ещё не получен"), None, False))
        if levels:
            items += [None, (T("Уровень размышлений"), None, "head")]
            items += [(mark(lv == cur_level) + lv, pick(effort=lv), True) for lv in levels]
        items += [None, (T("Режим"), None, "head")]
        items += [(mark(md == cur_mode) + T(MODE_NAMES[md]), pick(mode=md), True) for md in MODE_NAMES]
        return popup_menu(self._sess_list, x, y, items)

    def _sess_move_menu(self, sid, x, y):
        """Перенос сессии на другой аккаунт того же агента (владелец 01.12.2026): список аккаунтов с остатком
        недели и 5 часов; разговор сохраняется (AcpSession.move)."""
        self._sess_select(sid)
        s = self._sess_current()
        if not s:
            return None
        import mcp_server
        kind = {"acp": "google"}.get(s.info.get("kind") or "acp", s.info.get("kind"))
        try:
            limits = (self.mcp_limits() or {}).get("accounts", {})
        except Exception:
            limits = {}
        items = [(T("Перенести на аккаунт"), None, "head")]
        for acc in mcp_server._accounts():
            if acc["kind"] != kind or acc["key"] == H.account_key(s.info):
                continue
            li = limits.get(acc["key"]) or {}
            left = "  ·  ".join(f"{T(name)} {li[k]['left_percent']:g}%" for k, name in
                                (("week", "Неделя"), ("five_hours", "5 часов")) if isinstance(li.get(k), dict))
            items.append((acc["name"] + (f"   {left}" if left else ""),
                          lambda a=acc: self._sess_run(lambda s_: s_.move("владелец", a),
                                                       T("Сессия перенесена на {name}", name=a["name"])), True))
        if len(items) == 1:
            items.append((T("других аккаунтов этого агента нет"), None, False))
        return popup_menu(self._sess_list, x, y, items)

    def _sess_rename(self, sid, head=False):
        """Название сессии — полем ввода на месте названия (в строке списка или в шапке, head): Enter или щелчок
        мимо — сохранить, Esc — отмена."""
        r = self._sess_rows.get(sid)
        try:
            s = H.HUB.get(sid)
        except Exception:
            return None
        if head:
            if sid != self._sess_sel:
                return None
            lb, font, pack_kw = self._sess_title, (FONT_D, 12, "bold"), {"fill": "x"}
        else:
            if not r:
                return None
            lb, font, pack_kw = r["title"], (FONT, 9), {"fill": "x", "before": r["line"]}
        if getattr(lb, "_rename_ent", None):
            return None
        ent = tk.Entry(lb.master, bg=CARD_HI, fg=FG, insertbackground=FG, relief="flat", font=font,
                       highlightthickness=1, highlightbackground=LINE, highlightcolor=BLUE)
        ent.insert(0, s.info.get("title") or "")
        ent.select_range(0, "end")
        lb.pack_forget()
        ent.pack(**pack_kw)
        lb._rename_ent = ent
        edit_support(ent)

        def done(save):
            if not ent.winfo_exists():
                return
            text = ent.get()
            ent.destroy()
            lb._rename_ent = None
            try:
                lb.pack(**pack_kw)
            except tk.TclError:  # строку списка за это время пересобрали
                pass
            if save and text.strip() and text.strip() != (s.info.get("title") or ""):
                try:
                    s.rename(text)
                except Exception as e:
                    self._sess_say(str(e), RED)
            self._sess_list_render()
            self._sess_view_render()
        ent.bind("<Return>", lambda e: (done(True), "break")[1])
        ent.bind("<Escape>", lambda e: (done(False), "break")[1])
        def focus_out(_e):
            """Щелчок мимо — сохранить. Фокус ушёл в меню правой кнопки этого же поля — не закрывать: до 13.12.2026
            (ревью) меню забирало фокус, поле закрывалось и уничтожало меню вместе с собой. Меню закрылось — фокус
            обратно в поле."""
            def later():
                if not ent.winfo_exists():
                    return
                pop = getattr(ent, "_popup", None)
                if pop is not None and pop.winfo_exists():
                    pop.bind("<Destroy>", lambda e: e.widget is pop and ent.winfo_exists() and ent.focus_set(), add="+")
                    return
                try:
                    here = ent.focus_get() is ent
                except (KeyError, tk.TclError):
                    here = False
                if not here:
                    done(True)
            ent.after(50, later)
        ent.bind("<FocusOut>", focus_out)
        ent._done = done  # для проверок
        ent.focus_set()
        return ent

    def _sess_open_folder(self, cwd):
        if not cwd:
            return
        try:
            os.startfile(cwd)
        except OSError as e:
            self._sess_say(str(e), RED)

    def _sess_copy_id(self, sid):
        w = self.sessions_win or self.root
        w.clipboard_clear()
        w.clipboard_append(sid)
        self._sess_say(T("ID сессии скопирован: {id}", id=sid), FAINT)

    def _sess_select(self, sid):
        self._new_open = False  # черновик формы остаётся — «+ Новая сессия» вернёт его
        self._sess_sel = sid
        self._sess_feed.rendered = None
        self._sess_list_render()
        self._sess_view_render()

    # ------------------------------------------------ шапка и лента справа
    def _sess_current(self):
        try:
            return H.HUB.get(self._sess_sel) if self._sess_sel else None
        except Exception:
            return None

    def _sess_cwd(self):
        s = self._sess_current()
        return (s.spec.get("cwd") or "") if s else ""

    def _sess_extra_tip(self):
        s = self._sess_current()
        if not s:
            return ""
        snap = s.spec
        return "\n".join((T("навыки: {names}", names=", ".join(snap.get("skills") or []) or "—"),
                          T("MCP: {names}", names=", ".join(snap.get("mcp") or []) or "—"),
                          T("разрешено без вопроса: {rules}", rules=", ".join(snap.get("allow") or []) or "—")))

    def _sess_head_buttons(self, names):
        """Кнопки шапки справа налево в порядке names (крайняя справа — первая)."""
        names = tuple(names)
        if names == self._sess_head_shown:
            return
        self._sess_head_shown = names
        btns = {"close": self._sess_close_btn, "cancel": self._sess_cancel_btn, "resume": self._sess_resume_btn,
                "delete": self._sess_delete_btn}
        for b in btns.values():
            b.pack_forget()
        self._sess_title.pack_forget()
        for i, n in enumerate(names):
            btns[n].pack(side="right", padx=(0, 0 if i == 0 else 6))
        if not getattr(self._sess_title, "_rename_ent", None):
            self._sess_title.pack(fill="x")

    def _sess_view_render(self):
        if self._new_open:  # форма «Новая сессия» на месте ленты
            return self._new_show(True)
        self._new_show(False)
        s = self._sess_current()
        has = s is not None
        self._sess_input_state(has)
        if not has:
            fit_fill(self._sess_title, T("Сессия не выбрана"))
            self._sess_head_buttons(())  # сессий нет — прерывать и закрывать нечего
            self._sess_chips.pack_forget()
            self._sess_extra.pack_forget()
            self._sess_feed.fill(None, [])
            self._sess_perm.pack_forget()
            return
        snap = s.snapshot()
        num = snap["number"]
        fit_fill(self._sess_title, snap["title"] or T("без названия"))
        if s.state == "closed":
            self._sess_head_buttons(("delete", "resume"))
        else:
            self._sess_head_buttons(("close", "cancel") if s.state in ("working", "permission") else ("close",))
        # строка 2: агент · модель · уровень · режим ▾, папка, аккаунт · номер (модель — нынешняя, не модель запуска)
        _set(self._sess_cfg_lb, text=session_model(s) + "  ·  " + session_mode(s) + " ▾")
        _set(self._sess_who_lb, text=AGENT_NAMES.get(s.info.get("kind"), "agy") + "  ·  " + s.info["name"]
             + (f" · {num}" if num else ""))
        cwd = snap.get("cwd") or ""
        _set(self._sess_dir_lb, text="📁 " + (os.path.basename(cwd.rstrip("\\/")) or cwd))
        if cwd and not self._sess_dir_lb.winfo_manager():
            self._sess_dir_lb.pack(side="left", padx=(16, 0))
        elif not cwd and self._sess_dir_lb.winfo_manager():
            self._sess_dir_lb.pack_forget()
        if not self._sess_chips.winfo_manager():
            self._sess_chips.pack(fill="x", padx=16, after=self._sess_head)
        # строка 3 — только если есть навыки, MCP-серверы или правила (подробно — в подсказке)
        counts = [(T("навыки: {names}", names=len(snap.get("skills") or [])), snap.get("skills")),
                  (T("MCP: {names}", names=len(snap.get("mcp") or [])), snap.get("mcp")),
                  (T("разрешено без вопроса: {rules}", rules=len(snap.get("allow") or [])), snap.get("allow"))]
        extra = "   ·   ".join(text for text, items in counts if items)
        _set(self._sess_extra, text=extra)
        if extra and not self._sess_extra.winfo_manager():
            self._sess_extra.pack(fill="x", after=self._sess_chips)
        elif not extra and self._sess_extra.winfo_manager():
            self._sess_extra.pack_forget()
        if snap.get("pending_permission"):
            p = snap["pending_permission"]
            short = short_request(p["title"])
            self._sess_perm_full = p["title"] if short != (p["title"] or "").strip() else None
            _set(self._sess_perm_lb, text=T("Агент просит разрешения: {what}", what=short))
            if not self._sess_perm.winfo_ismapped():
                self._sess_perm.pack(fill="x", padx=16, pady=(0, GAP), before=self._sess_inp_row)
        else:
            self._sess_perm.pack_forget()
        with s.lock:
            events = [dict(e) for e in s.events]
        self._sess_feed.fill(self._sess_sel, events)

    # ------------------------------------------------ цитата из ленты, файлы
    def _sess_selected_text(self):
        try:
            return self._sess_text.get("sel.first", "sel.last").strip()
        except tk.TclError:
            return ""

    def _sess_quote(self):
        """Выделенное в ленте — в поле ввода цитатой: строки с «> », после — новая строка для своего текста."""
        text = self._sess_selected_text()
        if not text:
            return
        quote = "\n".join("> " + ln for ln in text.splitlines()) + "\n"  # строки с «> » — цитата (владелец)
        inp = self._sess_input
        if inp.get("1.0", "end-1c").strip() and not inp.get("end-2c", "end-1c") == "\n":
            quote = "\n" + quote
        inp.insert("insert", quote)
        inp.see("insert")
        inp.focus_set()

    def _sess_attach(self):
        if not (self._sess_current() or self._new_open):
            return
        paths = filedialog.askopenfilenames(parent=self.sessions_win, title=T("Файлы для агента"))
        if paths:
            self._sess_add_files(list(paths))

    def _sess_add_files(self, paths):
        """Файлы (📎 или перетаскиванием) — их пути в поле ввода, каждый своей строкой; агент читает файлы сам."""
        text = ui_feed.paths_text(paths)
        if not text or not self.sessions_win or not (self._sess_current() or self._new_open):
            return
        inp = self._sess_input
        cur = inp.get("1.0", "end-1c")
        if cur and not cur.endswith(("\n", " ")):
            text = "\n" + text
        inp.insert("end", text + "\n")
        inp.see("end")
        inp.mark_set("insert", "end")
        inp.focus_set()
        self._sess_say(T("Добавлено файлов: {n}", n=len(paths)), FAINT)

    # ------------------------------------------------ действия владельца (в потоке: продолжение сессии ждёт agy)
    def _sess_run(self, fn, done_text=None):
        s = self._sess_current()
        if not s:
            return

        def work():
            try:
                fn(s)
                msg, color = done_text or "", FAINT
            except Exception as e:
                msg, color = str(e), RED
            try:
                self.root.after(0, lambda: self.sessions_win and self._sess_say(msg, color))
            except (RuntimeError, tk.TclError):
                pass
        self._sess_say(T("…"), FAINT)
        threading.Thread(target=work, name="sess-action", daemon=True).start()

    def _sess_do_send(self):
        text = self._sess_input.get("1.0", "end").strip()
        if self._new_open:  # форма новой сессии: задание запускает её (поле очищается после запуска)
            return self._new_start(text)
        if not text or not self._sess_current():
            return
        self._sess_input.delete("1.0", "end")
        self._sess_run(lambda s: s.send(text, "владелец"))

    def _sess_do_answer(self, allow):
        self._sess_run(lambda s: s.answer(allow, "владелец"))

    def _sess_do_cancel(self):
        self._sess_run(lambda s: s.cancel("владелец"))

    def _sess_do_close(self):
        self._sess_run(lambda s: s.close("владелец"), T("Сессия закрыта"))

    def close_all_sessions(self, anchor=None, near=None):
        """Закрыть все открытые сессии (меню трея, кнопка «Закрыть все» в окне сессий). Если какой-то агент сейчас
        работает (или ждёт разрешения) — сначала подтверждение (владелец 29.11.2026)."""
        ss = H.HUB.all(include_closed=False)
        if not ss:
            return
        active = [s for s in ss if s.state in ("starting", "working", "permission")]

        def go():
            def work():
                for s in ss:
                    try:
                        s.close("владелец")
                    except Exception:
                        pass
            threading.Thread(target=work, name="sess-close-all", daemon=True).start()
        if not active:
            return go()
        self.confirm(anchor, T("Закрыть все сессии?"),
                     T("Сессий: {n}, из них работают сейчас: {active}. Их текущая работа будет прервана; "
                       "закрытую сессию можно позже продолжить.", n=len(ss), active=len(active)), go, near=near)

    def delete_session(self, sid):
        """Пункт «Удалить» (владелец 29.11.2026): подтверждение; агент работает — в нём предупреждение."""
        try:
            s = H.HUB.get(sid)
        except Exception:
            return
        active = s.state in ("starting", "working", "permission")

        def go():
            threading.Thread(target=lambda: H.HUB.delete(sid, "владелец"), name="sess-delete", daemon=True).start()
        self.confirm(None, T("Удалить сессию?"),
                     T("Сессия «{title}» будет закрыта и удалена вместе с лентой — продолжить её будет нельзя.",
                       title=s.info.get("title") or T("без названия")), go, near=self.root.winfo_pointerxy(),
                     warn=T("Агент сейчас работает — его текущая работа будет прервана.") if active else None)

    def _sess_do_resume(self):
        self._sess_run(lambda s: s.resume("владелец"), T("Сессия возобновлена"))


def short_request(text):
    """Запрос разрешения для полосы: не больше PERM_LINES строк и PERM_CHARS знаков (целиком — в ленте)."""
    lines = (text or "").strip().splitlines()
    out = "\n".join(lines[:PERM_LINES])
    if len(out) > PERM_CHARS:
        out = out[:PERM_CHARS].rstrip()
    return out + ("\n…" if len(lines) > PERM_LINES or len(out) < len("\n".join(lines)) else "")
