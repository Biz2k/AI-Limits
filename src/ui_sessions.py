"""Окно «Сессии агентов» (1.7.0): сессии agy, запущенные оркестраторами через MCP-сервер (agent_hub).

Владелец видит ленту каждой сессии, пишет в неё, разрешает или отклоняет вызовы инструментов (вместе с
оркестратором — кто первый), прерывает ход и закрывает сессию. Открывается кнопкой «Сессии» в шапке, пунктом
меню трея и значками с номерами сессий на плитках аккаунтов (открывает сразу нужную сессию).
"""
import os
import threading
import tkinter as tk

import agent_hub as H
from i18n import T
from ui_cards import _set
from ui_theme import (BG, BLUE, CARD, CARD_HI, FAINT, FG, FONT, FONT_D, FlatButton, GREEN, LINE, MUTED, RED,
                      ThinScrollbar, Tooltip, YELLOW, dark_title, edit_support, popup_menu)

STATE_VIEW = {  # состояние → (надпись, цвет); цвета — как у квадратиков на плитке (владелец 29.11.2026)
    "starting": ("запуск", GREEN), "working": ("работает", GREEN), "permission": ("ждёт разрешения", YELLOW),
    "idle": ("ждёт сообщения", MUTED), "error": ("ошибка", RED), "suspended": ("приостановлена", FAINT),
    "closed": ("закрыта", FAINT)}
REFRESH_MS = 150
PERM_LINES, PERM_CHARS = 5, 360  # длинный запрос (скрипт) в полосе разрешения — обрезается; целиком — в ленте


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


def state_text(state):
    text, color = STATE_VIEW.get(state, (state, MUTED))
    return T(text), color


def who_text(who):
    return {"владелец": T("Вы"), "правило": T("правило"), "режим": T("режим")}.get(who, who or "")


class SessionsMixin:
    # ------------------------------------------------ подписка на сессии
    def setup_sessions(self):
        self.sessions_win, self._sess_sel, self._sess_dirty, self._sess_flush_on = None, None, set(), False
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
            self._sess_list_render()  # закрытая выбранная сессия уходит из списка — выбор переходит на другую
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
        left = tk.Frame(w, bg=CARD, width=290)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        # «Сессии N» и кнопка «Закрыть» — закрыть все сессии (владелец 29.11.2026)
        top = tk.Frame(left, bg=CARD)
        top.pack(fill="x", padx=14, pady=10)
        self._sess_close_all_btn = FlatButton(top, T("Закрыть"), lambda: self.close_all_sessions(
            anchor=self._sess_close_all_btn))
        Tooltip(self._sess_close_all_btn, lambda: T("Закрыть все сессии"))
        self._sess_count_lb = tk.Label(top, text=T("Сессии"), bg=CARD, fg=FG, font=(FONT_D, 12, "bold"), anchor="w")
        self._sess_count_lb.pack(side="left")
        self._sess_list = tk.Frame(left, bg=CARD)
        self._sess_list.pack(fill="both", expand=True)
        self._sess_empty = tk.Label(left, text="", bg=CARD, fg=FAINT, font=(FONT, 9), justify="left",
                                    wraplength=260, anchor="nw", padx=14)
        right = tk.Frame(w, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        head = tk.Frame(right, bg=BG)
        head.pack(fill="x", padx=16, pady=(12, 4))
        self._sess_close_btn = FlatButton(head, T("Закрыть сессию"), self._sess_do_close)
        self._sess_close_btn.pack(side="right")
        self._sess_cancel_btn = FlatButton(head, T("Прервать"), self._sess_do_cancel)
        self._sess_cancel_btn.pack(side="right", padx=(0, 6))
        Tooltip(self._sess_cancel_btn, lambda: T("Остановить текущий ход агента"))
        Tooltip(self._sess_close_btn, lambda: T("Остановить агента; позже сессию можно продолжить сообщением"))
        self._sess_title = tk.Label(head, text="", bg=BG, fg=FG, font=(FONT_D, 13, "bold"), anchor="w")
        self._sess_title.pack(fill="x")
        self._sess_meta = tk.Label(right, text="", bg=BG, fg=MUTED, font=(FONT, 9), anchor="w", justify="left",
                                   padx=16, wraplength=640)
        self._sess_meta.pack(fill="x")
        body = tk.Frame(right, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=8)
        # высота 8 строк — запрос на место маленький, лента растягивается (иначе 24 строки по умолчанию вытесняли
        # полосу разрешения и поле ввода из окна)
        self._sess_text = tk.Text(body, height=8, bg=CARD, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                                  font=(FONT, 10), padx=12, pady=10, highlightthickness=0, state="disabled")
        self._sess_text.pack(fill="both", expand=True)
        sb = ThinScrollbar(body, self._sess_text, x=-3, bg=CARD)  # тонкая полоса в стиле программы (владелец)
        self._sess_text.configure(yscrollcommand=sb.set)
        edit_support(self._sess_text, readonly=True,  # выделить и скопировать из ленты (Ctrl+C, правая кнопка)
                     extra=[(lambda: T("Цитировать"), self._sess_quote, True)])
        self._sess_text.bind("<<Selection>>", lambda e: self._sess_quote_sync(), add="+")
        for tag, color, font in (("who_user", BLUE, (FONT, 9, "bold")), ("who_agent", GREEN, (FONT, 9, "bold")),
                                 ("time", FAINT, (FONT, 8)), ("thought", FAINT, (FONT, 9, "italic")),
                                 ("tool", MUTED, (FONT, 9)), ("perm", YELLOW, (FONT, 9, "bold")),
                                 ("out", FAINT, ("Consolas", 9)), ("out_bad", RED, ("Consolas", 9)),
                                 ("ok", GREEN, (FONT, 9, "bold")), ("bad", RED, (FONT, 9, "bold")),
                                 ("error", RED, (FONT, 10)), ("note", FAINT, (FONT, 9, "italic")),
                                 ("agent", FG, (FONT, 10)), ("user", FG, (FONT, 10))):
            self._sess_text.tag_configure(tag, foreground=color, font=font)
        # полоса запроса разрешения: текст слева, кнопки «Разрешить» и «Отклонить» столбиком справа (как «Отправить»)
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
        inp = tk.Frame(right, bg=BG)
        inp.pack(fill="x", side="bottom", padx=16, pady=(0, 14))
        self._sess_inp_row = inp
        side = tk.Frame(inp, bg=BG)  # справа столбиком: «Цитировать» (есть выделение в ленте) и «Отправить»
        side.pack(side="right", anchor="s")
        self._sess_quote_btn = FlatButton(side, T("Цитировать"), self._sess_quote)
        Tooltip(self._sess_quote_btn, lambda: T("Вставить выделенный в ленте текст в сообщение как цитату"))
        self._sess_send_btn = FlatButton(side, T("Отправить"), self._sess_do_send)
        self._sess_send_btn.pack(fill="x")
        Tooltip(self._sess_send_btn, lambda: T("Отправить сообщение агенту (Ctrl+Enter)"))
        self._sess_input = tk.Text(inp, height=3, bg=CARD, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                                   font=(FONT, 10), padx=10, pady=6, highlightthickness=1,
                                   highlightbackground=LINE, highlightcolor=BLUE)
        self._sess_input.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._sess_input.bind("<Control-Return>", lambda e: (self._sess_do_send(), "break")[1])
        edit_support(self._sess_input)  # Ctrl+C/V/X/A при любой раскладке и контекстное меню
        self._sess_status = tk.Label(right, text="", bg=BG, fg=FAINT, font=(FONT, 9), anchor="w", padx=16)
        self._sess_status.pack(fill="x", side="bottom")
        self._sess_rows, self._sess_rendered = {}, None
        w.bind("<Configure>", lambda e: e.widget is w and self._sess_save_geometry())
        self._sess_list_render()
        self._sess_view_render()

    def close_sessions(self):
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
        """Закрытые сессии в списке не остаются (владелец 29.11.2026); продолжить такую может оркестратор."""
        return H.HUB.all(include_closed=False)

    def _sess_list_render(self):
        ss = self._sess_visible()
        if (self._sess_sel is None or self._sess_sel not in [s.id for s in ss]) and ss:
            self._sess_sel = ss[0].id  # выбранную закрыли — выбрать первую оставшуюся
            self._sess_rendered = None
        elif not ss and self._sess_sel is not None:
            self._sess_sel = None
        ids = [s.id for s in ss]
        if list(self._sess_rows) != ids:  # набор изменился — собрать заново (редко)
            for r in self._sess_rows.values():
                r["row"].destroy()
            self._sess_rows = {s.id: self._sess_row(s) for s in ss}
        for s in ss:
            self._sess_row_update(s)
        n = len([s for s in ss if s.state != "closed"])
        _set(self._sess_count_lb, text=T("Сессии") + (f" {n}" if n else ""))
        if n and not self._sess_close_all_btn.winfo_ismapped():
            self._sess_close_all_btn.pack(side="right")
        elif not n and self._sess_close_all_btn.winfo_manager():
            self._sess_close_all_btn.pack_forget()
        if ss:
            self._sess_empty.pack_forget()
        else:
            _set(self._sess_empty, text=T("Сессий пока нет. Их открывает модель-оркестратор через MCP-сервер "
                                          "(⚙ → MCP-сервер → «Скопировать промт»)."))
            self._sess_empty.pack(fill="x")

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
        model = tk.Label(line, bg=CARD, fg=FAINT, font=(FONT, 8), anchor="w")
        model.pack(side="left", padx=(4, 0))
        owner = tk.Label(box, bg=CARD, fg=FAINT, font=(FONT, 8), anchor="w")
        owner.pack(fill="x")
        parts = (row, box, top, name, st, title, line, agent, model, owner)
        for wdg in parts:
            wdg.bind("<Button-1>", lambda e, i=s.id: self._sess_select(i))
            wdg.bind("<Button-3>", lambda e, i=s.id: self._sess_menu(i, e.x_root, e.y_root))
        # «модель · уровень» — щелчок открывает выбор модели, уровня и режима (владелец 30.11.2026)
        model.config(cursor="hand2")
        model.bind("<Button-1>", lambda e, i=s.id: self._sess_config_menu(i, e.x_root, e.y_root))
        model.bind("<Enter>", lambda e: model.config(fg=FG))
        model.bind("<Leave>", lambda e: model.config(fg=FAINT))
        Tooltip(model, lambda: T("Модель, уровень размышлений и режим — щёлкните, чтобы сменить"))
        return {"row": row, "strip": strip, "parts": parts, "name": name, "agent": agent, "st": st, "title": title,
                "model": model, "owner": owner}

    def _sess_row_update(self, s):
        r = self._sess_rows.get(s.id)
        if not r:
            return
        sel = s.id == self._sess_sel
        bg = CARD_HI if sel else CARD
        for wdg in r["parts"]:
            _set(wdg, bg=bg)
        text, color = state_text(s.state)
        num = s.hub.number(s)
        _set(r["strip"], bg=color if sel or s.state == "permission" else bg)
        _set(r["name"], text=s.info["name"] + (f" · {num}" if num else ""), fg=FG if s.state != "closed" else FAINT)
        _set(r["st"], text=text, fg=color)
        _set(r["agent"], text=AGENT_NAMES.get(s.info.get("kind"), "agy"))
        _set(r["model"], text="·  " + session_model(s))
        title = s.info.get("title") or T("без названия")
        _set(r["title"], text=title if len(title) <= 40 else title[:39] + "…")
        _set(r["owner"], text=T("запустил: {who}", who=s.info.get("owner") or "—") + "  ·  " + (s.info.get("started") or "")[5:16])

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
                  lambda: T("Снова запустить агента в этой сессии — он помнит прежний разговор")),
                 None,
                 (T("Разрешить"), lambda: self._sess_do_answer(True), st == "permission",
                  lambda: T("Разрешить действие, о котором просит агент")),
                 (T("Отклонить"), lambda: self._sess_do_answer(False), st == "permission",
                  lambda: T("Отклонить действие, о котором просит агент")),
                 None,
                 (T("Модель и режим…"), lambda: self._sess_config_menu(sid, x, y), True,
                  lambda: T("Сменить модель, уровень размышлений или режим разрешений — со следующего сообщения")),
                 (T("Переименовать"), lambda: self._sess_rename(sid), True, lambda: T("Изменить название сессии")),
                 (T("Рабочая папка"), lambda: self._sess_open_folder(cwd), bool(cwd) and os.path.isdir(cwd),
                  lambda: T("Открыть в Проводнике папку, в которой работает агент")),
                 (T("Скопировать ID"), lambda: self._sess_copy_id(sid), True,
                  lambda: T("Скопировать ID сессии — по нему оркестратор продолжает работу в ней")),
                 None,
                 (T("Удалить"), lambda: self.delete_session(sid), True,
                  lambda: T("Закрыть сессию и удалить её вместе с лентой — продолжить её будет нельзя"))]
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

    def _sess_rename(self, sid):
        """Название сессии — полем ввода прямо в строке списка: Enter или щелчок мимо — сохранить, Esc — отмена."""
        r = self._sess_rows.get(sid)
        s = H.HUB.get(sid) if r else None
        if not s or getattr(r["title"], "_rename_ent", None):
            return
        lb = r["title"]
        ent = tk.Entry(lb.master, bg=CARD_HI, fg=FG, insertbackground=FG, relief="flat", font=(FONT, 9),
                       highlightthickness=1, highlightbackground=LINE, highlightcolor=BLUE)
        ent.insert(0, s.info.get("title") or "")
        ent.select_range(0, "end")
        lb.pack_forget()
        ent.pack(fill="x", before=r["owner"])
        lb._rename_ent = ent
        edit_support(ent)

        def done(save):
            if not ent.winfo_exists():
                return
            text = ent.get()
            ent.destroy()
            lb._rename_ent = None
            lb.pack(fill="x", before=r["owner"])
            if save and text.strip() and text.strip() != (s.info.get("title") or ""):
                try:
                    s.rename(text)
                except Exception as e:
                    _set(self._sess_status, text=str(e), fg=RED)
            self._sess_list_render()
            self._sess_view_render()
        ent.bind("<Return>", lambda e: (done(True), "break")[1])
        ent.bind("<Escape>", lambda e: (done(False), "break")[1])
        ent.bind("<FocusOut>", lambda e: done(True))
        ent._done = done  # для проверок
        ent.focus_set()
        return ent

    def _sess_open_folder(self, cwd):
        try:
            os.startfile(cwd)
        except OSError as e:
            _set(self._sess_status, text=str(e), fg=RED)

    def _sess_copy_id(self, sid):
        w = self.sessions_win or self.root
        w.clipboard_clear()
        w.clipboard_append(sid)
        _set(self._sess_status, text=T("ID сессии скопирован: {id}", id=sid), fg=FAINT)

    def _sess_select(self, sid):
        self._sess_sel = sid
        self._sess_rendered = None
        self._sess_list_render()
        self._sess_view_render()

    # ------------------------------------------------ лента справа
    def _sess_current(self):
        try:
            return H.HUB.get(self._sess_sel) if self._sess_sel else None
        except Exception:
            return None

    def _sess_view_render(self):
        s = self._sess_current()
        has = s is not None
        for b in (self._sess_send_btn, self._sess_close_btn, self._sess_cancel_btn):
            _set(b, fg=FG if has else FAINT)
        if not has:
            _set(self._sess_title, text=T("Сессия не выбрана"))
            _vis_btn(self._sess_cancel_btn, False)  # сессий нет — прерывать и закрывать нечего
            _vis_btn(self._sess_close_btn, False)
            _set(self._sess_meta, text="")
            self._sess_fill_text([])
            self._sess_perm.pack_forget()
            return
        snap = s.snapshot()
        text, color = state_text(s.state)
        num = snap["number"]
        _set(self._sess_title, text=(snap["title"] or T("без названия")) + f"   ·   {s.info['name']}" + (f" · {num}" if num else ""))
        model = " ".join(s.info.get("agy_model") or [])
        meta = [T("состояние: {state}", state=text), T("запустил: {who}", who=snap.get("owner") or "—"),
                model.replace("--model ", "").replace("--effort ", ""),
                T("папка: {cwd}", cwd=snap.get("cwd") or "")]
        if s.spec.get("mode"):
            meta.insert(3, T("режим: {mode}", mode=s.spec["mode"]))
        extras = [T("навыки: {names}", names=", ".join(snap.get("skills") or []) or "—"),
                  T("MCP: {names}", names=", ".join(snap.get("mcp") or []) or "—"),
                  T("разрешено без вопроса: {rules}", rules=", ".join(snap.get("allow") or []) or "—")]
        _set(self._sess_meta, text="   ·   ".join(m for m in meta if m) + "\n" + "   ·   ".join(extras), fg=MUTED)
        _vis_btn(self._sess_close_btn, s.state != "closed")  # сначала «Закрыть сессию» — она крайняя справа
        if not self._sess_close_btn.winfo_manager() and self._sess_cancel_btn.winfo_manager():
            self._sess_cancel_btn.pack_forget()
        _vis_btn(self._sess_cancel_btn, s.state in ("working", "permission"))
        if snap.get("pending_permission"):
            p = snap["pending_permission"]
            _set(self._sess_perm_lb, text=T("Агент просит разрешения: {what}", what=short_request(p["title"])))
            if not self._sess_perm.winfo_ismapped():
                self._sess_perm.pack(fill="x", padx=16, pady=(0, 8), before=self._sess_inp_row)
        else:
            self._sess_perm.pack_forget()
        with s.lock:
            events = [dict(e) for e in s.events]
        self._sess_fill_text(events)

    def _sess_fill_text(self, events):
        """Лента: дописываются новые события, растущее последнее — заменяется (без полной перерисовки)."""
        t = self._sess_text
        key = (self._sess_sel, len(events))
        prev = self._sess_rendered
        at_end = t.yview()[1] > 0.98
        t.configure(state="normal")
        if not prev or prev[0] != self._sess_sel or prev[1] > len(events):
            t.delete("1.0", "end")
            start = 0
        else:
            start = max(0, prev[1] - 1)  # последнее событие могло вырасти — перерисовать его
            t.delete(f"ev{start}.first" if f"ev{start}" in t.tag_names() and t.tag_ranges(f"ev{start}") else "end-1c",
                     "end")
        for i in range(start, len(events)):
            self._sess_put(t, i, events[i])
        t.configure(state="disabled")
        self._sess_rendered = key
        if at_end or not prev or prev[0] != self._sess_sel:
            t.see("end")

    def _sess_put(self, t, i, e):
        tag = f"ev{i}"
        mark = t.index("end-1c")
        kind, text = e.get("kind"), e.get("text", "")
        ts = e.get("t", "")
        if kind == "user":
            who = who_text(e.get("who")) or T("Сообщение")
            t.insert("end", f"\n{who}  ", ("who_user",), ts + "\n", ("time",), text + "\n", ("user",))
        elif kind == "agent":
            t.insert("end", "\n" + T("Агент") + "  ", ("who_agent",), ts + "\n", ("time",), text + "\n", ("agent",))
        elif kind == "thought":
            t.insert("end", "  … " + text.strip() + "\n", ("thought",))
        elif kind == "tool":
            # итог команды: ✓ — код 0 (или без кода); ✕ код N — неудача, вывод красным (agy пишет «completed» и при
            # ненулевом коде — судим по коду)
            code, status = e.get("exit"), e.get("status")
            bad = status == "failed" or (code not in (None, 0))
            t.insert("end", "  ⚙ " + text, ("tool",))
            if status in ("completed", "failed"):
                t.insert("end", "  ✕ " + T("код {code}", code=code) if bad and code is not None else ("  ✕" if bad else "  ✓"),
                         ("bad" if bad else "ok",))
            t.insert("end", "\n")
            if e.get("output"):
                t.insert("end", "".join("      " + ln + "\n" for ln in e["output"].splitlines()),
                         ("out_bad" if bad else "out",))
        elif kind == "permission":
            d = e.get("decision")
            if d is None:
                line = T("Запрос разрешения: {what}", what=text)
            else:
                line = T("{decision}: {what} — {who}", decision=T("Разрешено") if d == "allow" else T("Отклонено"),
                         what=text, who=who_text(e.get("who")))
            t.insert("end", "  ! " + line + "\n", ("perm",))
        elif kind == "error":
            t.insert("end", "  ✕ " + text + "\n", ("error",))
        else:
            t.insert("end", "  — " + T(text) + (f" ({who_text(e.get('who'))})" if e.get("who") else "") + "\n", ("note",))
        t.tag_add(tag, mark, "end-1c")

    # ------------------------------------------------ цитата из ленты
    def _sess_selected_text(self):
        try:
            return self._sess_text.get("sel.first", "sel.last").strip()
        except tk.TclError:
            return ""

    def _sess_quote_sync(self):
        """«Цитировать» видна, только пока в ленте что-то выделено."""
        show = bool(self._sess_selected_text())
        btn = self._sess_quote_btn
        if show and not btn.winfo_ismapped():
            btn.pack(fill="x", pady=(0, 6), before=self._sess_send_btn)
        elif not show and btn.winfo_ismapped():
            btn.pack_forget()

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
                self.root.after(0, lambda: self.sessions_win and _set(self._sess_status, text=msg, fg=color))
            except (RuntimeError, tk.TclError):
                pass
        _set(self._sess_status, text=T("…"), fg=FAINT)
        threading.Thread(target=work, name="sess-action", daemon=True).start()

    def _sess_do_send(self):
        text = self._sess_input.get("1.0", "end").strip()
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
        """Закрыть все открытые сессии (меню трея, кнопка «Закрыть» в окне сессий). Если какой-то агент сейчас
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


def _vis_btn(btn, show):
    # winfo_manager, а не winfo_ismapped: пока окно только создано и ещё не показано, кнопка не «mapped», и
    # «Прервать» у закрытой сессии не пряталась
    if show and not btn.winfo_manager():
        btn.pack(side="right", padx=(0, 6))
    elif not show and btn.winfo_manager():
        btn.pack_forget()
