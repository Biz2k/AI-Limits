"""Всплывающие окна AI Limits: меню настроек, подтверждение, ввод OAuth-ключей, предупреждение о пороге."""
import ctypes
import ctypes.wintypes
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont
import webbrowser

import i18n
import claude_switch as CL
import limits as L
import updater
from i18n import T
from ui_theme import fade_in
from ui_theme import (
    CARD, CARD_HI, CLAUDE, CODEX, FAINT, FG, FONT, FONT_D, FlatButton, BLUE, GOOGLE, GREEN, INTERVALS, LINE, MUTED,
    RED, ThinScrollbar, Tooltip, YELLOW,
    color_for)
from autostart import autostart_enabled, set_autostart
from ui_cards import _set

def wrapped_lines(text, font, width):
    """Сколько строк займёт текст при переносе по словам в ширину width пикселей."""
    total = 0
    for para in text.split("\n"):
        n, cur = 1, ""
        for word in para.split(" "):
            probe = word if not cur else cur + " " + word
            if cur and font.measure(probe) > width:
                n, cur = n + 1, word
            else:
                cur = probe
        total += n
    return total


STAR_BG, STAR_HOVER, STAR_LINE = "#2a2514", "#3a3319", "#8a7426"  # «Поддержать звездой» — тёмно-жёлтая
NOTES_LINES = 6       # окно обновлений: заметки не выше стольких строк, дальше — полоса прокрутки (владелец 29.11.2026)
NOTES_CHARS = 6000    # заметки целиком (раньше обрезались до 480 знаков «…»)
POINTER_GAP = 24  # окно подтверждения у указателя мыши — с таким зазором, чтобы не перекрывать то, что под ним
# подсказки у пунктов меню ⚙ (владелец 30.11.2026; «Добавить аккаунт» и «Управление аккаунтами» — без подсказок)
MENU_TIPS = {
    "Поверх всех окон": "Окно AI Limits всегда поверх других окон",
    "Сворачивать в трей": "Кнопка «—» прячет окно в трей, а не на панель задач",
    "Сворачивать в трей при закрытии": "Крестик окна прячет AI Limits в трей — программа продолжает работать в фоне; выйти — через меню значка в трее",
    "Автозапуск после старта системы": "Запускать AI Limits при входе в Windows",
    "Предупреждения по прогнозу": "Всплывающее предупреждение, если при нынешнем темпе недельного лимита не хватит "
                                  "до его сброса",
    "Карточки в две колонки": "Плитки аккаунтов — в две колонки, окно становится шире",
    "MCP-сервер": "Сервер для ИИ-агентов: ваши агенты смогут создавать сессии субагентов и видеть текущие лимиты на аккаунтах, которые добавлены в AI Limits",
    "Автообновление": "Как часто обновлять лимиты",
    "Порог предупреждения": "Всплывающее предупреждение, когда расход любого лимита дойдёт до выбранного процента; "
                            "«выкл» — без предупреждений",
    "Язык": "Язык интерфейса",
    "Открыть папку данных": "Открыть в Проводнике папку с настройками, историей лимитов и журналом AI Limits",
    "Проверить обновления": "Проверить, есть ли новая версия AI Limits на GitHub",
    "Переносить сессии Claude": "При смене аккаунта кнопкой «→ в Claude» сессии вкладки Code приложения Claude прежнего "
                                "аккаунта отмечены для переноса на новый (снять можно в подтверждении)",
}
CONFIRM_GRACE = 0.6  # с, первые после показа: уход фокуса не закрывает подтверждение (фокус после закрытия меню)


class PopupsMixin:
    """Часть класса App (limits_gui.pyw): всплывающие окна. Пользуется полями и методами App через self."""

    # ------------------------------------------------ окно подтверждения
    def close_confirm(self, *_):
        w, self.confirm_win = getattr(self, "confirm_win", None), None
        if w:
            cancel, w._cancel = getattr(w, "_cancel", None), None
            try:
                w.destroy()
            except tk.TclError:
                pass
            if cancel:  # закрыто не кнопкой (Esc, щелчок мимо, другое окно) — confirm(on_cancel=…)
                cancel()

    def _work_area(self, x, y):
        """Рабочая область (без панели задач) монитора, на котором находится точка (x, y)."""
        if os.name == "nt":
            try:
                class MONITORINFO(ctypes.Structure):
                    _fields_ = [("cbSize", ctypes.wintypes.DWORD), ("rcMonitor", ctypes.wintypes.RECT),
                                ("rcWork", ctypes.wintypes.RECT), ("dwFlags", ctypes.wintypes.DWORD)]
                u32 = ctypes.windll.user32
                u32.MonitorFromPoint.restype = ctypes.c_void_p
                u32.MonitorFromPoint.argtypes = [ctypes.wintypes.POINT, ctypes.wintypes.DWORD]
                u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(mi)
                mon = u32.MonitorFromPoint(ctypes.wintypes.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
                if mon and u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                    r = mi.rcWork
                    return r.left, r.top, r.right, r.bottom
            except Exception:
                pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def confirm(self, anchor, title, text, on_yes, at_pointer=False, near=None, warn=None, note=None, extra=None,
                yes_text="Да", no_text="Нет", on_no=None, left=None, on_cancel=None):
        """Своё тёмное окно подтверждения (вместо системного) рядом с виджетом anchor, в пределах экрана.
        at_pointer — рядом с указателем мыши (не вплотную) и в пределах главного окна (1.5.2: удаление аккаунта
        из меню — его кнопка исчезает вместе с меню, и окно уезжало в угол экрана).
        near — у точки экрана (x, y), над ней, в пределах её монитора (меню трея: окно программы может быть
        спрятано). warn — предупреждение жёлтым над текстом; note — заметная строка под текстом (жёлтая, крупнее);
        extra(box, wrap) — своё содержимое под текстом (список сессий Claude); yes_text / no_text — надписи кнопок
        (русский исходник); on_no — вызывается кнопкой «Нет» (Esc и щелчок мимо просто закрывают); left — (надпись,
        команда, доступна ли) — отдельная кнопка под заголовком (недоступная — серая и не нажимается).
        p._yes_state(text, enabled) — сменить надпись и доступность «Да» (недоступная — серая, Enter не срабатывает). «Да» вызывает on_yes; «Нет», Esc и щелчок мимо окна —
        закрывают."""
        self.close_confirm()
        px, py = self.root.winfo_pointerxy()
        ax, ay, aw, ah = (anchor.winfo_rootx(), anchor.winfo_rooty(), anchor.winfo_width(), anchor.winfo_height()) \
            if anchor is not None else (px, py, 0, 0)
        self.close_menu()  # координаты взяты до закрытия меню: anchor может лежать в нём
        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=LINE)
        self.confirm_win = p
        wrap = round(self.root.winfo_fpixels("1i") / 96 * 250)
        box = tk.Frame(p, bg=CARD, padx=16, pady=14)
        box.pack(padx=1, pady=1)
        p._title = tk.Label(box, text=title, bg=CARD, fg=FG, font=(FONT, 11, "bold"), anchor="w", justify="left",
                            wraplength=wrap)
        p._title.pack(fill="x")
        if left:  # отдельная кнопка под заголовком (владелец 02.12.2026: в ряду кнопок окно становилось шире)
            l_text, l_cmd, l_on = left
            lb = FlatButton(box, T(l_text), lambda: l_on and (setattr(p, "_cancel", None), self.close_confirm(), l_cmd()))
            lb.config(font=(FONT, 9), padx=10, pady=3)
            if not l_on:  # нечего делать — серая и не нажимается
                lb._hover = lb._bg
                lb.config(fg=FAINT, cursor="arrow")
            lb.pack(anchor="w", pady=(8, 0))
            p._left = lb
        if warn:
            warn_lb = tk.Label(box, text=warn, bg=CARD, fg=YELLOW, font=(FONT, 9, "bold"), anchor="w", justify="left",
                               wraplength=wrap)
            warn_lb.pack(fill="x", pady=(8, 0))
            p._warn = warn_lb
        tk.Label(box, text=text, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w", justify="left",
                 wraplength=wrap).pack(fill="x", pady=(8, 0 if note or extra else 14))
        if extra:
            ex = tk.Frame(box, bg=CARD)
            ex.pack(fill="x", pady=(8, 0 if note else 14))
            p._extra = extra(ex, wrap)
        if note:
            note_lb = tk.Label(box, text=note, bg=CARD, fg=YELLOW, font=(FONT, 11, "bold"), anchor="w",
                               justify="left", wraplength=wrap)
            note_lb.pack(fill="x", pady=(10, 14))
            p._note = note_lb
        btns = tk.Frame(box, bg=CARD)
        btns.pack(fill="x")

        p._cancel = on_cancel  # закрыли не кнопкой — on_cancel (цепочка вопросов не обрывается молча)

        def yes(*_):
            if getattr(p, "_yes_off", False):
                return
            p._cancel = None
            self.close_confirm()
            on_yes()
        def no(*_):
            p._cancel = None
            self.close_confirm()
            if on_no:
                on_no()
        FlatButton(btns, T(no_text), no).pack(side="right")
        yes_btn = FlatButton(btns, T(yes_text), yes, bg=BLUE, fg="white", hover="#7aa2f5")
        yes_btn.pack(side="right", padx=(0, 8))

        def yes_state(text=None, enabled=True):
            if text is not None:
                yes_btn.config(text=text)
            p._yes_off = not enabled
            yes_btn._bg, yes_btn._hover = (BLUE, "#7aa2f5") if enabled else (CARD_HI, CARD_HI)
            yes_btn.config(bg=yes_btn._bg, fg="white" if enabled else FAINT, cursor="hand2" if enabled else "arrow")
        p._yes, p._yes_state = yes_btn, yes_state
        if getattr(p, "_extra", None) is not None and hasattr(p._extra, "on_change"):
            p._extra.on_change()

        # под кнопкой, правым краем по её правому краю; не помещается — над ней; всегда в пределах монитора
        p.update_idletasks()
        w, h = p.winfo_reqwidth(), p.winfo_reqheight()
        if near:
            left, top, right, bottom = self._work_area(*near)
            x, y = near[0] - w // 2, near[1] - h - POINTER_GAP  # над точкой (у трея — над панелью задач)
            if y < top + 8:
                y = near[1] + POINTER_GAP
        elif at_pointer:
            x, y = px - w // 2, py + POINTER_GAP  # под указателем, с зазором
            r = self.root
            left, top = r.winfo_rootx(), r.winfo_rooty()
            right, bottom = left + r.winfo_width(), top + r.winfo_height()
            if y + h > bottom - 8:
                y = py - h - POINTER_GAP  # снизу не помещается — над указателем
            if w > right - left - 16 or h > bottom - top - 16:  # окно меньше подтверждения — по экрану
                left, top, right, bottom = self._work_area(px, py)
        else:
            left, top, right, bottom = self._work_area(ax, ay)
            x = ax + aw - w
            y = ay + ah + 6
            if y + h > bottom - 8:
                y = ay - h - 6
        x = max(left + 8, min(x, right - w - 8))
        y = max(top + 8, min(y, bottom - h - 8))
        p.geometry(f"+{x}+{y}")
        p.bind("<Escape>", self.close_confirm)
        p.bind("<Return>", yes)
        p._born = time.monotonic()
        p.focus_force()
        p.bind("<FocusOut>", lambda e: self.root.after(120, self._confirm_focus_check))

    def notice(self, title, text, pos=None):
        """Своё тёмное окно-предупреждение в стиле AI Limits: появляется под курсором мыши,
        не выходя за правую грань основного окна программы."""
        self.close_confirm()
        px, py = pos if pos is not None else self.root.winfo_pointerxy()
        self.close_menu()
        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=LINE)
        self.confirm_win = p
        r = self.root
        rw = max(r.winfo_width(), 220)
        wrap = min(round(r.winfo_fpixels("1i") / 96 * 250), max(160, rw - 48))
        box = tk.Frame(p, bg=CARD, padx=16, pady=14)
        box.pack(padx=1, pady=1)
        tk.Label(box, text=title, bg=CARD, fg=FG, font=(FONT, 11, "bold"), anchor="w", justify="left",
                 wraplength=wrap).pack(fill="x")
        tk.Label(box, text=text, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w", justify="left",
                 wraplength=wrap).pack(fill="x", pady=(8, 14))
        btns = tk.Frame(box, bg=CARD)
        btns.pack(fill="x")
        FlatButton(btns, T("Понятно"), self.close_confirm, bg=BLUE, fg="white", hover="#7aa2f5").pack(side="right")

        p.update_idletasks()
        w, h = p.winfo_reqwidth(), p.winfo_reqheight()
        left, top, right, bottom = self._work_area(px, py)
        r_right = r.winfo_rootx() + r.winfo_width()
        max_x = min(r_right, right) - w - 8
        x = max(left + 8, min(px - w // 2, max_x))
        y = py + POINTER_GAP
        if y + h > bottom - 8:
            y = max(top + 8, py - h - POINTER_GAP)
        p.geometry(f"+{x}+{y}")
        p.bind("<Escape>", self.close_confirm)
        p.bind("<Return>", self.close_confirm)
        p._born = time.monotonic()
        p.focus_force()
        p.bind("<FocusOut>", lambda e: self.root.after(120, self._confirm_focus_check))

    def _confirm_focus_check(self):
        w = getattr(self, "confirm_win", None)
        if not w:
            return
        f = self.root.focus_get()
        if f is None or not str(f).startswith(str(w)):
            # только что показано (из меню правой кнопки, меню трея): Windows после закрытия меню отдаёт фокус
            # прежнему окну — это не щелчок мимо; окно забирает фокус обратно (владелец 30.11.2026: мелькало)
            if time.monotonic() - getattr(w, "_born", 0) < CONFIRM_GRACE:
                try:
                    w.focus_force()
                except tk.TclError:
                    pass
                return
            self.close_confirm()

    # ------------------------------------------------ меню настроек
    def close_menu(self, *_):
        if getattr(self, "menu_win", None):
            self.menu_win.destroy()
            self.menu_win = None

    def open_menu(self):
        """Кнопка ⚙: открыть или закрыть меню."""
        if getattr(self, "menu_win", None):
            self.close_menu()
        else:
            self._menu_manage = False  # «Управление аккаунтами» открывается свёрнутым
            self._show_menu(False, fade=True)

    MENU_ANIM_MS = 180  # раскрытие и сворачивание «Добавить аккаунт» и «Управление аккаунтами»

    def _show_menu(self, show_remove=False, fade=False):
        """Своё тёмное меню настроек. Собирается один раз при открытии; дальше щелчки по галочкам, порогам,
        автообновлению и языку меняют только сами эти элементы (`_menu_sync`), а «Добавить аккаунт» и «Управление
        аккаунтами» плавно раскрываются внутри того же окна (`_menu_toggle`) — 1.5.6, владелец: «мерцание при каждом
        изменении», «анимация разворачивания». show_remove — выбор сервиса в «Добавить аккаунт» сразу раскрыт;
        «Управление аккаунтами» — по self._menu_manage. fade — плавно проявить (открытие кнопкой ⚙)."""
        self.close_menu()
        p = tk.Toplevel(self.root)
        if fade:
            fade_in(p)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=LINE)
        wrap = tk.Frame(p, bg=CARD)
        wrap.pack(fill="both", expand=True, padx=1, pady=1)
        cv = tk.Canvas(wrap, bg=CARD, highlightthickness=0, yscrollincrement=16)
        box = tk.Frame(cv, bg=CARD, padx=6, pady=6)
        box_id = cv.create_window((0, 0), window=box, anchor="nw")
        cv.pack(fill="both", expand=True)
        sb = ThinScrollbar(wrap, cv, x=-2, bg=CARD)
        cv.configure(yscrollcommand=sb.set)
        self.menu_win = p
        m = self._menu = {"tr": [], "sync": [], "sections": {}, "cv": cv, "box": box, "box_id": box_id, "sb": sb}

        def tr(w, text):  # надпись, которая меняется при смене языка: запоминаем русский исходник
            w._ru = text
            m["tr"].append(w)
            return w

        mark_w = tkfont.Font(font=(FONT, 10, "bold")).measure("00") + 4  # ширина колонки отметок
        sz = max(13, round(self.root.winfo_fpixels("1i") / 96 * 14))    # сторона квадрата чекбокса

        def item(parent, text, cmd, enabled=True, mark=None, fg=FG, check=None, translate=True, tip=None):
            """Строка меню. mark — функция, отдающая значок ▸/▾; check — функция, отдающая состояние галочки;
            tip — русский текст подсказки (переводится в момент показа)."""
            row = tk.Frame(parent, bg=CARD, cursor="hand2" if enabled else "arrow")
            row.pack(fill="x")
            if check is None:
                mk = tk.Label(row, text="", bg=CARD, fg=MUTED, width=2, font=(FONT, 10, "bold"))
                mk.pack(side="left")
                if mark:
                    m["sync"].append(lambda: _set(mk, text=mark()))
            else:  # чекбокс: пустой квадрат виден и без отметки
                cb = tk.Canvas(row, width=mark_w, height=sz + 2, bg=CARD, highlightthickness=0)
                cb.pack(side="left")
                x0 = (mark_w - sz) // 2
                rect = cb.create_rectangle(x0, 1, x0 + sz, 1 + sz)
                tick = cb.create_line(x0 + sz * .22, 1 + sz * .52, x0 + sz * .42, 1 + sz * .72,
                                      x0 + sz * .78, 1 + sz * .28, fill="white" if enabled else FAINT,
                                      width=max(2, sz // 7), capstyle="round", joinstyle="round")

                def draw():
                    on_ = bool(check())
                    if getattr(cb, "_on", None) is not on_:  # меняется только квадрат, и только при смене
                        cb._on = on_
                        lit = on_ and enabled
                        cb.itemconfig(rect, outline=BLUE if lit else (MUTED if enabled else FAINT),
                                      fill=BLUE if lit else CARD_HI)
                        cb.itemconfig(tick, state="normal" if on_ else "hidden")
                m["sync"].append(draw)
            lb = tk.Label(row, text=T(text) if translate else text, bg=CARD, fg=fg if enabled else FAINT,
                          font=(FONT, 10), anchor="w", padx=4, pady=5)
            if translate:
                tr(lb, text)
            lb.pack(side="left", fill="x", expand=True)
            if enabled:
                def on(_e, c=CARD_HI):
                    for w in (row, *row.winfo_children()):
                        if not getattr(w, "_keep_bg", False):  # кнопка в строке («Перенести сейчас») — свой фон
                            w.config(bg=c)
                row.bind("<Enter>", on)
                row.bind("<Leave>", lambda e: on(e, CARD))
                for w in (row, *row.winfo_children()):
                    w.bind("<Button-1>", lambda e: cmd())
            if tip:  # подсказки у пунктов меню ⚙ (владелец 30.11.2026)
                row.tip = Tooltip(row, lambda: T(tip))
            return row

        def sep():
            tk.Frame(box, bg=LINE, height=1).pack(fill="x", pady=5, padx=4)

        def chips(title, options, current, setter, tip=None):
            """Ряд кнопок выбора; options — (надпись, значение, переводить ли); current — функция."""
            head = tr(tk.Label(box, text=T(title), bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w", padx=28), title)
            head.pack(fill="x", pady=(4, 2))
            row = tk.Frame(box, bg=CARD)
            row.pack(fill="x", padx=(28, 8), pady=(0, 4))
            if tip:  # подсказка — у заголовка и у ряда кнопок
                head.tip = Tooltip(head, lambda: T(tip))
                row.tip = Tooltip(row, lambda: T(tip))
            group = []
            for label, val, translate in options:
                ch = tk.Label(row, text=T(label) if translate else label, padx=9, pady=3, cursor="hand2")
                if translate:
                    tr(ch, label)
                ch.pack(side="left", padx=(0, 4))
                ch.bind("<Button-1>", lambda e, v=val: (setter(v), self._menu_sync()))
                group.append((ch, val))

            def draw():
                cur = current()
                for ch, val in group:
                    sel = val == cur
                    _set(ch, bg=BLUE if sel else CARD_HI, fg="white" if sel else MUTED,
                         font=(FONT, 9, "bold" if sel else "normal"))
            m["sync"].append(draw)

        def section(key, title, build, opened):
            """Раскрывающийся пункт: заголовок ▸/▾ и под ним рамка clip, которая при анимации обрезает содержимое."""
            sec = {"open": opened, "anim": None, "build": build}
            sec["head"] = item(box, title, lambda: self._menu_toggle(key), mark=lambda: "▾" if sec["open"] else "▸")
            sec["clip"] = clip = tk.Frame(box, bg=CARD)
            sec["inner"] = inner = tk.Frame(clip, bg=CARD)
            m["sections"][key] = sec
            if opened:
                build(inner)
                inner.pack(fill="x")
                clip.pack(fill="x", after=sec["head"])

        def run(fn):
            self.close_menu()
            fn()

        def build_add(parent):  # названия сервисов — их цветами, как в «Управлении аккаунтами» (1.5.3, владелец)
            for kind, label, color in (("claude", "Claude", CLAUDE), ("chatgpt", "ChatGPT", CODEX),
                                       ("google", "Google", GOOGLE)):
                item(parent, "   " + label, lambda k=kind: run(lambda: self.add_account(k)), fg=color,
                     translate=False)

        section("add", "Добавить аккаунт", build_add, bool(show_remove))
        section("manage", "Управление аккаунтами", lambda parent: self.accounts_list(parent, self._menu_accounts_refresh),
                bool(getattr(self, "_menu_manage", False)))
        sep()

        def toggle_topmost():
            self.root.attributes("-topmost", not self.root.attributes("-topmost"))
            self.persist()
            # окно программы стало поверх всех — меню снова над ним (1.5.6, владелец); Windows переставляет окно
            # программы не сразу, поэтому — и после обработки события
            self._menu_raise()
            self.root.after_idle(self._menu_raise)
            self.root.after(100, self._menu_raise)

        def toggle_minimize_to_tray():
            self.s["minimize_to_tray"] = not self.s.get("minimize_to_tray")
            self.persist()

        def toggle_close_to_tray():
            self.s["close_to_tray"] = not self.s.get("close_to_tray")
            self.persist()
            if getattr(self, "tray", None):  # иконка в трее появляется/исчезает сразу
                (self.tray.show if self.s["close_to_tray"] else self.tray.hide)()

        def toggle_autostart():
            try:
                set_autostart(not autostart_enabled())
            except Exception as e:
                self.say(T("Автозапуск: {error}", error=e), RED)

        def toggle_forecast_alerts():
            self.s["forecast_alerts"] = not self.s.get("forecast_alerts")
            self.persist()

        def toggle_mcp():  # 1.7.0: MCP-сервер для моделей внутри окна (по ссылке)
            self.s["mcp_server"] = not self.s.get("mcp_server")
            self.persist()
            if self.s["mcp_server"]:
                self.start_mcp()
            else:
                self.stop_mcp()
                self.notify(T("MCP-сервер остановлен"), GREEN)

        def toggle_move_sessions():  # 01.12.2026: начальное состояние галочек переноса сессий приложения Claude
            self.s["claude_move_sessions"] = not self.claude_move_default()
            self.persist()

        def toggle_two_columns():  # окно меняет ширину — меню переезжает под кнопку ⚙
            self.toggle_two_columns()
            self.root.update()

        tray = bool(getattr(self, "tray", None))
        rows = {}
        claude_app = bool(CL.desktop_data_dir())
        for text, fn, enabled, check in (
                ("Поверх всех окон", toggle_topmost, True, lambda: bool(self.root.attributes("-topmost"))),
                ("Сворачивать в трей", toggle_minimize_to_tray, tray, lambda: self.s.get("minimize_to_tray")),
                ("Сворачивать в трей при закрытии", toggle_close_to_tray, tray, lambda: self.s.get("close_to_tray")),
                ("Автозапуск после старта системы", toggle_autostart, os.name == "nt", autostart_enabled),
                ("Предупреждения по прогнозу", toggle_forecast_alerts, True, lambda: self.s.get("forecast_alerts")),
                ("Карточки в две колонки", toggle_two_columns, True, lambda: self.s.get("two_columns")),
                ("Переносить сессии Claude", toggle_move_sessions, True, self.claude_move_default),
                ("MCP-сервер", toggle_mcp, True, lambda: self.s.get("mcp_server"))):
            if text == "Переносить сессии Claude" and not claude_app:  # только при установленном приложении Claude
                continue
            rows[text] = item(box, text, lambda fn=fn: (fn(), self._menu_sync()), enabled=enabled, check=check,
                              tip=MENU_TIPS[text])
        # «Скопировать промт» — в строке «MCP-сервер», справа, только когда сервер включён (1.7.0, владелец)
        copy_btn = tr(tk.Label(rows["MCP-сервер"], text=T("Скопировать промт"), bg=CARD, fg=BLUE, font=(FONT, 9),
                               cursor="hand2", padx=8, pady=2), "Скопировать промт")
        copy_btn.bind("<Button-1>", lambda e: (self.copy_mcp_prompt(), "break")[1])
        copy_btn.bind("<Enter>", lambda e: rows["MCP-сервер"].tip.hide(None), add="+")  # не две подсказки сразу
        copy_btn.tip = Tooltip(copy_btn, lambda: T(  # без задержки, но плавно (владелец 29.11.2026)
            "Копирует промт для подключения MCP-сервера. Вставьте его в строку сообщения вашего агента "
            "(Claude Code, Codex или Antigravity) и отправьте — агент подключит сервер сам."), delay=0)
        m["copy_prompt"] = copy_btn
        if claude_app:  # «Перенести сейчас» — справа в строке, а если меню от этого расширится — под строкой
            mrow = rows["Переносить сессии Claude"]
            def mk_btn(parent):  # обычная кнопка (как «Да» / «Нет»), но высотой со строку меню (владелец 02.12.2026)
                b = tr(FlatButton(parent, T("Перенести сейчас"), lambda: None), "Перенести сейчас")
                b.config(font=(FONT, 9), padx=10, pady=1)
                b._keep_bg = True
                return b
            now_btn = mk_btn(mrow)
            now_btn.pack(side="right", padx=(0, 6), pady=2, before=mrow.winfo_children()[1])
            box.update_idletasks()
            others = max(w.winfo_reqwidth() for w in box.winfo_children() if w is not mrow)
            if mrow.winfo_reqwidth() > others:
                below = tk.Frame(box, bg=CARD)
                below.pack(fill="x", after=mrow)
                now_btn.destroy()
                now_btn = mk_btn(below)
                now_btn.pack(side="left", padx=(mark_w + 4, 0), pady=(0, 4))
            now_btn.cmd = lambda: run(self.open_claude_transfer)
            now_btn.bind("<Button-1>", lambda e: "break", add="+")
            now_btn.bind("<Enter>", lambda e: mrow.tip.hide(None), add="+")
            now_btn.tip = Tooltip(now_btn, lambda: T(
                "Перенести сессии других аккаунтов Claude на текущий аккаунт"))
            m["move_now"] = now_btn

        def sync_copy():
            show = bool(self.s.get("mcp_server"))
            if show != getattr(copy_btn, "_shown", False):
                copy_btn._shown = show
                if show:
                    copy_btn.pack(side="right", padx=(0, 6), before=copy_btn.master.winfo_children()[1])
                else:
                    copy_btn.pack_forget()
        m["sync"].append(sync_copy)
        sync_copy()
        chips("Автообновление", [(n, s, True) for n, s in INTERVALS], lambda: self.interval, self.set_interval,
              tip=MENU_TIPS["Автообновление"])
        chips("Порог предупреждения", [(f"{v}%", v, False) for v in (70, 80, 90, 95)] + [("выкл", 0, True)],
              lambda: int(self.warn), self.set_warn, tip=MENU_TIPS["Порог предупреждения"])
        chips("Язык", [(name, code, False) for code, name in i18n.LANGS], i18n.lang, self.set_lang, tip=MENU_TIPS["Язык"])
        sep()
        item(box, "Открыть папку данных", lambda: run(self.open_data_folder), tip=MENU_TIPS["Открыть папку данных"])
        upd_row = item(box, "Проверить обновления",
                       lambda: run(lambda: self.open_update_popup(
                           check_now=not (self._update_info and self._update_info.get("available")))),
                       tip=MENU_TIPS["Проверить обновления"])
        upd_lb = upd_row.winfo_children()[-1]

        def sync_upd():
            info = getattr(self, "_update_info", None)
            if info and info.get("available"):
                _set(upd_lb, text=T("Доступна версия {ver}", ver=info["latest"]), fg=GREEN)
            else:
                _set(upd_lb, text=T("Проверить обновления"), fg=FG)
        m["sync"].append(sync_upd)
        tk.Label(box, text=f"AI Limits {L.__version__}", bg=CARD, fg=FAINT, font=(FONT, 8), anchor="e",
                 padx=8).pack(fill="x", pady=(2, 0))

        for f in m["sync"]:
            f()
        box.bind("<Configure>", lambda _e: self._menu_place())
        self._menu_place()
        # закрыть по Esc и по щелчку вне меню
        p.bind("<Escape>", self.close_menu)
        p.focus_force()
        p.bind("<FocusOut>", lambda e: self.root.after(120, self._menu_focus_check))

    def _menu_raise(self):
        """Меню ⚙ — над окном программы. После смены «Поверх всех окон» Windows ставит окно программы выше
        меню, а lift и повторный -topmost средствами Tk его не поднимают — SetWindowPos(HWND_TOPMOST)."""
        p = getattr(self, "menu_win", None)
        if p is not None and p.winfo_exists():
            try:  # HWND_TOPMOST, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
                swp = ctypes.windll.user32.SetWindowPos
                swp.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
                swp(int(p.wm_frame(), 16), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x13)
            except (AttributeError, OSError, ValueError):
                p.lift()

    def _menu_sync(self):
        """Привести открытое меню к настройкам: галочки, выбранные кнопки, значки ▸/▾, язык надписей. Меняется
        только то, что изменилось (`_set`), окно и остальные элементы не пересоздаются."""
        m, p = getattr(self, "_menu", None), getattr(self, "menu_win", None)
        if not m or not p or not p.winfo_exists():
            return
        for w in m["tr"]:
            if w.winfo_exists():
                _set(w, text=T(w._ru))
        for f in m["sync"]:
            f()
        self._menu_place()

    def _menu_place(self):
        """Меню под кнопкой ⚙; правый край — не дальше правого края кнопки «Обновить» (поле содержимого окна).
        Если меню уходит ниже рабочей области экрана (выше панели задач), высота ограничивается и включается
        вертикальная прокрутка с тонкой полосой на правой грани."""
        p, m = getattr(self, "menu_win", None), getattr(self, "_menu", None)
        if not p or not m or not p.winfo_exists():
            return
        cv, box, box_id = m["cv"], m["box"], m["box_id"]
        p.update_idletasks()
        req_w, req_h = box.winfo_reqwidth(), box.winfo_reqheight()
        bx = self.menu_btn.winfo_rootx()
        by = self.menu_btn.winfo_rooty() + self.menu_btn.winfo_height() + 4
        left, top, _work_right, bottom = self._work_area(bx, by)
        avail_h = bottom - by - 8
        if req_h <= avail_h:
            vis_h, y = req_h, by
        elif avail_h >= 120:
            vis_h, y = avail_h, by
        else:
            vis_h = min(req_h, max(120, bottom - top - 16))
            y = max(top + 8, bottom - vis_h - 8)
        state = (req_w, vis_h, req_h)
        if m.get("_size") != state:
            m["_size"] = state
            cv.configure(width=req_w, height=vis_h, scrollregion=(0, 0, req_w, req_h))
            cv.itemconfig(box_id, width=req_w)
            if req_h <= vis_h:
                cv.yview_moveto(0)
            else:
                first, last = cv.yview()
                max_first = max(0.0, 1.0 - vis_h / req_h)
                if first > max_first:
                    cv.yview_moveto(max_first)
        right = self.menu_btn.winfo_rootx() + self.menu_btn.winfo_width()  # ⚙ — крайняя справа (1.7.0)
        x = max(left + 8, min(bx, right - (req_w + 2)))
        geo = f"{req_w + 2}x{vis_h + 2}+{x}+{y}"
        if getattr(p, "_geo", None) != geo:
            p._geo = geo
            p.geometry(geo)

    def _menu_toggle(self, key, open_=None):
        """Раскрыть или свернуть пункт меню с анимацией: рамка clip плавно меняет высоту (ease-out,
        MENU_ANIM_MS), содержимое под ней лежит целиком и открывается сверху вниз."""
        m = getattr(self, "_menu", None)
        if not m or key not in m["sections"]:
            return
        sec = m["sections"][key]
        want = (not sec["open"]) if open_ is None else bool(open_)
        if key == "manage":
            self._menu_manage = want
        if want == sec["open"]:
            return
        sec["open"] = want
        self._menu_sync()  # ▸ → ▾
        clip, inner = sec["clip"], sec["inner"]
        cur = clip.winfo_height() if clip.winfo_manager() else 0
        if want and not sec["anim"]:  # содержимое собирается заново — список аккаунтов всегда свежий
            for w in inner.winfo_children():
                w.destroy()
            sec["build"](inner)
        inner.pack_forget()
        inner.place(x=0, y=0, relwidth=1)
        clip.pack_propagate(False)
        clip.update_idletasks()
        clip.config(width=inner.winfo_reqwidth(), height=max(cur, 1))
        if not clip.winfo_manager():
            clip.pack(fill="x", after=sec["head"])
        start, end = cur, inner.winfo_reqheight() if want else 0
        t0, token = time.monotonic(), object()
        sec["anim"] = token

        def step():
            if sec["anim"] is not token or not clip.winfo_exists():
                return  # меню закрыли или пункт щёлкнули снова — эта анимация больше не нужна
            k = min(1.0, (time.monotonic() - t0) * 1000 / self.MENU_ANIM_MS)
            clip.config(height=max(1, round(start + (end - start) * (1 - (1 - k) ** 3))))
            self._menu_place()
            if k < 1:
                self.root.after(12, step)
                return
            sec["anim"] = None
            if want:  # дальше рамка снова подстраивается под содержимое (поле имени, сообщение об ошибке)
                inner.place_forget()
                inner.pack(fill="x")
                clip.pack_propagate(True)
            else:
                clip.pack_forget()
                for w in inner.winfo_children():
                    w.destroy()
            self._menu_place()
        step()

    def _menu_accounts_refresh(self):
        """Список «Управления аккаунтами» собрать заново (переименовали, удалили, сменили язык): новый собирается
        рядом и заменяет прежний за один проход; остальное меню не трогается."""
        sec = (getattr(self, "_menu", None) or {}).get("sections", {}).get("manage")
        p = getattr(self, "menu_win", None)
        if not sec or not p or not p.winfo_exists() or not sec["open"] or sec["anim"]:
            return
        new = tk.Frame(sec["clip"], bg=CARD)
        sec["build"](new)
        sec["inner"].destroy()
        new.pack(fill="x")
        sec["inner"] = new
        self._menu_place()

    def set_lang(self, code):
        """Смена языка интерфейса. С 1.5.6 карточки и строка «макс.» не пересоздаются: уже показанным надписям
        подставляется новый текст (`CardView.retranslate`), остальное делает обычный render; прогнозы
        пересчитываются — в них есть текст. Меню ⚙ переводит само себя (`_menu_sync` после щелчка)."""
        if code == i18n.lang():
            return
        i18n.set_lang(code)
        self.s["lang"] = i18n.lang()
        self.persist()
        self.refresh_btn.config(text=T("⟳  Обновить"))
        self.menu_tip.text = T("Настройки")
        self._sync_update_badge()
        for card in self.cards.values():
            card.retranslate()
        if self.footer is not None:
            self.footer_max.config(text=T("макс."))
        self._menu_accounts_refresh()
        if self.data:
            self.update_history()
            self.render(self.data)
            self.update_tray_tip(self.data)
        self.set_status_updated()

    def open_data_folder(self):
        """Папка с настройками, журналами и резервными копиями — в Проводнике."""
        try:
            os.makedirs(L.APPDIR, exist_ok=True)
            os.startfile(L.APPDIR)
        except Exception as e:
            self.say(T("Не удалось открыть папку: {error}", error=e), RED)

    def _menu_focus_check(self):
        w = getattr(self, "menu_win", None)
        if not w:
            return
        f = self.root.focus_get()
        if f is None or not str(f).startswith(str(w)):
            self.close_menu()

    # ------------------------------------------------ проверка и загрузка обновлений (GitHub Releases)
    def maybe_check_updates(self):
        """Тихая проверка обновлений раз в сутки после запуска окна."""
        if getattr(self, "_update_checking", False):
            return
        last_ts = float(self.s.get("update_check_ts", 0) or 0)
        if time.time() - last_ts >= updater.CHECK_INTERVAL:
            self.check_updates(silent=True)

    def check_updates(self, silent=False):
        """Запускает проверку последнего релиза на GitHub в фоновом потоке."""
        if getattr(self, "_update_checking", False):
            return
        self._update_checking = True
        if not silent:
            self._render_update_popup()

        def work():
            try:
                info, err = updater.check_latest(), None
            except Exception as e:
                info, err = None, str(e)
            try:
                self.root.after(0, self._on_update_result, info, err, silent)
            except tk.TclError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _on_update_result(self, info, err, silent):
        self._update_checking = False
        if info is not None:
            self._update_info = info
            self.s["update_check_ts"] = info["checked_at"]
            self.persist()
        self._sync_update_badge()
        if getattr(self, "update_win", None) and self.update_win.winfo_exists():
            self._render_update_popup(err=err if not silent or info is None else None)

    def _sync_update_badge(self):
        """Значок доступного обновления в шапке основного окна рядом с ⚙."""
        btn = getattr(self, "update_btn", None)
        if not btn or not btn.winfo_exists():
            return
        info = getattr(self, "_update_info", None)
        if info and info.get("available"):
            _set(btn, text=f"● ↑ {info['latest']}", fg=GREEN)
            self.update_tip.text = T("Доступна версия {ver}", ver=info["latest"])
            if not btn.winfo_manager():
                btn.pack(side="right", padx=(0, 6), before=self.status_row)  # кнопки — раньше строки статуса
            self._fit_header()
        else:
            self.update_tip.text = T("Проверить обновления")
            if btn.winfo_manager():
                btn.pack_forget()
                self._fit_header()

    def close_update_popup(self, *_):
        w, self.update_win = getattr(self, "update_win", None), None
        if w:
            try:
                w.destroy()
            except tk.TclError:
                pass

    def open_update_popup(self, check_now=False):
        """Тёмное окно статуса обновлений (версия, заметки релиза, проверка и установка с SHA-256)."""
        self.close_menu()
        self.close_update_popup()
        p = tk.Toplevel(self.root)
        fade_in(p)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg=LINE)
        self.update_win = p
        self._update_box = tk.Frame(p, bg=CARD, padx=16, pady=14)
        self._update_box.pack(padx=1, pady=1)
        p.bind("<Escape>", self.close_update_popup)
        p.focus_force()
        p.bind("<FocusOut>", lambda e: self.root.after(120, self._update_focus_check))
        self._render_update_popup()
        if check_now or self._update_info is None:
            self.check_updates(silent=False)

    def _update_focus_check(self):
        w = getattr(self, "update_win", None)
        if not w or getattr(self, "_update_downloading", False):
            return
        f = self.root.focus_get()
        if f is None or not str(f).startswith(str(w)):
            self.close_update_popup()

    def _render_update_popup(self, err=None, status=None):
        p = getattr(self, "update_win", None)
        box = getattr(self, "_update_box", None)
        if not p or not box or not p.winfo_exists():
            return
        for w in box.winfo_children():
            w.destroy()
        scale = self.root.winfo_fpixels("1i") / 96
        wrap = max(260, round(320 * scale))
        tk.Frame(box, bg=CARD, width=wrap, height=1).pack()  # фиксированная аккуратная ширина окна

        info = getattr(self, "_update_info", None)
        checking = getattr(self, "_update_checking", False)
        avail = bool(info and info.get("available"))
        if checking:
            dot_col, head_txt, head_col = BLUE, T("Проверка обновлений…"), FG
        elif err:
            dot_col, head_txt, head_col = YELLOW, T("Не удалось проверить обновления"), YELLOW
        elif avail:
            dot_col, head_txt, head_col = GREEN, T("Доступна версия {ver}", ver=info["latest"]), GREEN
        else:
            dot_col, head_txt, head_col = GREEN, T("Установлена последняя версия"), GREEN

        head = tk.Frame(box, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text="●", bg=CARD, fg=dot_col, font=(FONT, 11)).pack(side="left", padx=(0, 6))
        tk.Label(head, text=head_txt, bg=CARD, fg=head_col, font=(FONT_D, 11, "bold"),
                 anchor="w").pack(side="left", fill="x", expand=True)
        x_btn = tk.Label(head, text="✕", bg=CARD, fg=MUTED, font=(FONT, 10), cursor="hand2", padx=5)
        x_btn.pack(side="right")
        x_btn.bind("<Enter>", lambda e: x_btn.config(fg=FG, bg=CARD_HI))
        x_btn.bind("<Leave>", lambda e: x_btn.config(fg=MUTED, bg=CARD))
        x_btn.bind("<Button-1>", self.close_update_popup)

        ver_txt = (T("Версия: v{cur}  •  GitHub: v{lat}", cur=L.__version__, lat=info["latest"])
                   if info else T("Версия: v{cur}", cur=L.__version__))
        pill = tk.Frame(box, bg=CARD_HI, padx=10, pady=5)
        pill.pack(anchor="w", pady=(10, 0))
        tk.Label(pill, text=ver_txt, bg=CARD_HI, fg=FG, font=(FONT, 9, "bold")).pack()

        notes = (updater.clean_notes(info["raw_notes"], i18n.lang(), max_chars=NOTES_CHARS)
                 if info and info.get("raw_notes") else (info or {}).get("notes"))
        if notes:  # заметки — не выше NOTES_LINES строк, дальше — тонкая полоса прокрутки (владелец 29.11.2026)
            nf = tk.Frame(box, bg=CARD)
            nf.pack(fill="x", pady=(10, 0))
            import tkinter.font as tkfont
            fnt = tkfont.Font(font=(FONT, 9))
            chars = max(20, wrap // max(1, fnt.measure("0")))
            txt = tk.Text(nf, bg=CARD, fg=MUTED, font=(FONT, 9), wrap="word", relief="flat", highlightthickness=0,
                          borderwidth=0, padx=0, pady=0, width=chars, height=NOTES_LINES, cursor="arrow")
            txt.insert("1.0", notes)
            txt.configure(state="disabled")
            txt.pack(fill="x", padx=(0, 10))
            sb = ThinScrollbar(nf, txt, x=0, bg=CARD)
            txt.configure(yscrollcommand=sb.set)
            # строки после переноса — считаем сами: до показа окна Text считает их по ширине в 1 пиксель
            lines = wrapped_lines(notes, fnt, chars * fnt.measure("0"))
            txt.configure(height=max(1, min(NOTES_LINES, lines)))
            self._update_notes, self._update_notes_sb = txt, sb
        if err:
            tk.Label(box, text=str(err), bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w",
                     justify="left", wraplength=wrap).pack(fill="x", pady=(8, 0))

        self._update_status_lb = tk.Label(box, text=status or "", bg=CARD, fg=BLUE, font=(FONT, 9),
                                          anchor="w", justify="left", wraplength=wrap)
        if status:
            self._update_status_lb.pack(fill="x", pady=(8, 0))

        btns = tk.Frame(box, bg=CARD)
        btns.pack(fill="x", pady=(12, 0))
        star = FlatButton(btns, "⭐  " + T("Поддержать звездой на GitHub"),  # просьба владельца 29.11.2026
                          lambda: (webbrowser.open(f"https://github.com/{updater.REPO}"), self.close_update_popup()),
                          bg=STAR_BG, fg=YELLOW, hover=STAR_HOVER, highlightthickness=1,
                          highlightbackground=STAR_LINE, highlightcolor=STAR_LINE)
        star.configure(font=(FONT, 10, "bold"))
        star.pack(fill="x", pady=(0, 6))
        self._update_star = star
        can_install = avail and bool(info.get("asset_url")) and getattr(sys, "frozen", False)
        if can_install and not getattr(self, "_update_downloading", False):
            FlatButton(btns, "⬇  " + T("Скачать и установить v{ver}", ver=info["latest"]),
                       self._start_exe_update, bg=GREEN, fg="#0e1014", hover="#57d99f").pack(fill="x", pady=(0, 6))
        if not getattr(self, "_update_downloading", False):
            FlatButton(btns, "⟳  " + T("Проверить обновления"), lambda: self.check_updates(silent=False),
                       bg=CARD_HI if can_install else GREEN,
                       fg=FG if can_install else "#0e1014",
                       hover="#2a2f3a" if can_install else "#57d99f").pack(fill="x", pady=(0, 6))
        url = (info or {}).get("url") or updater.RELEASES_URL
        FlatButton(btns, T("Открыть релиз на GitHub"),
                   lambda u=url: (webbrowser.open(u), self.close_update_popup()),
                   bg=CARD_HI, fg=FG, hover="#2a2f3a").pack(fill="x")

        p.update_idletasks()
        w, h = p.winfo_reqwidth(), p.winfo_reqheight()
        anchor = self.update_btn if self.update_btn.winfo_manager() else self.menu_btn
        ax, ay = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height() + 4
        right = self.menu_btn.winfo_rootx() + self.menu_btn.winfo_width()  # ⚙ — крайняя справа (1.7.0)
        left, top, work_right, bottom = self._work_area(ax, ay)
        x = max(left + 8, min(ax, min(right, work_right) - w))
        y = ay if ay + h <= bottom - 8 else max(top + 8, bottom - h - 8)
        p.geometry(f"+{x}+{y}")

    def _start_exe_update(self):
        """Скачивает новый exe, сверяет SHA-256 и запускает замену после выхода."""
        info = getattr(self, "_update_info", None)
        if not info or not info.get("asset_url") or getattr(self, "_update_downloading", False):
            return
        self._update_downloading = True
        self._render_update_popup(status=T("Загрузка обновления…"))

        def set_status(text, fg=BLUE):
            def _u():
                lb = getattr(self, "_update_status_lb", None)
                if lb and lb.winfo_exists():
                    if not lb.winfo_manager():
                        lb.pack(fill="x", pady=(8, 0))
                    lb.config(text=text, fg=fg)
            try:
                self.root.after(0, _u)
            except tk.TclError:
                pass

        def work():
            try:
                def prog(got, total):
                    if total > 0:
                        set_status(T("Загрузка обновления… {pct}%", pct=min(100, int(got * 100 / total))))
                path = updater.download_and_verify(info["asset_url"], info.get("sha256"), on_progress=prog)
                set_status(T("Проверка SHA-256 и перезапуск…"), GREEN)
                updater.apply_exe_update(path)
                self.root.after(200, self.quit_app)
            except Exception as e:
                def fail():
                    self._update_downloading = False
                    self._render_update_popup(err=T("Ошибка обновления: {error}", error=e))
                try:
                    self.root.after(0, fail)
                except tk.TclError:
                    pass

        threading.Thread(target=work, daemon=True).start()

    def hide_alert(self):
        w, self.alert_win = getattr(self, "alert_win", None), None
        if w:
            try:
                w.destroy()
            except tk.TclError:
                pass

    def _fade_alert(self, win, a, b, ms, then=None):
        """Плавно меняет прозрачность окна win от a до b за ms миллисекунд, затем вызывает then."""
        steps = max(1, ms // 16)

        def tick(i):
            if self.alert_win is not win:  # окно уже закрыто или заменено новым
                return
            try:
                win.attributes("-alpha", a + (b - a) * i / steps)
            except tk.TclError:
                return
            if i < steps:
                win.after(16, tick, i + 1)
            elif then:
                then()
        tick(0)

    def show_alert(self, hits, soon=()):
        """Всплывающее предупреждение о пороге — справа над часами: плавно появляется,
        через 5 секунд плавно исчезает; ✕ закрывает сразу. hits: [(название лимита, % израсходовано)]."""
        self.hide_alert()
        p = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.attributes("-alpha", 0.0)
        p.configure(bg=LINE)
        self.alert_win = p
        box = tk.Frame(p, bg=CARD)
        box.pack(padx=1, pady=1)
        # soon: [(чей недельный лимит, «чт 14:00»)] — предупреждение по прогнозу
        accent = color_for(max(u for _, u in hits), self.warn) if hits else YELLOW
        tk.Frame(box, bg=accent, width=4).pack(side="left", fill="y")
        inner = tk.Frame(box, bg=CARD, padx=14, pady=11)
        inner.pack(side="left")
        tk.Frame(inner, bg=CARD, width=300, height=1).pack()  # минимальная ширина
        head = tk.Frame(inner, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text="AI Limits", bg=CARD, fg=FG, font=(FONT_D, 11, "bold")).pack(side="left")
        x = tk.Label(head, text="✕", bg=CARD, fg=MUTED, font=(FONT, 10), cursor="hand2", padx=5)
        x.pack(side="right")
        x.bind("<Enter>", lambda e: x.config(fg=FG, bg=CARD_HI))
        x.bind("<Leave>", lambda e: x.config(fg=MUTED, bg=CARD))
        x.bind("<Button-1>", lambda e: self.hide_alert())
        if hits:
            tk.Label(inner, text=T("Израсходовано больше {pct}% лимита", pct=f"{self.warn:.0f}"), bg=CARD, fg=MUTED,
                     font=(FONT, 9), anchor="w").pack(fill="x", pady=(1, 6))
        for name, used in hits[:5]:
            row = tk.Frame(inner, bg=CARD)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=f"{used:.0f}%", bg=CARD, fg=color_for(used, self.warn),
                     font=(FONT, 10, "bold"), width=5, anchor="e").pack(side="right")
            who, _, win = name.rpartition(" · ")  # название окна лимита в данных русское — переводим при показе
            tk.Label(row, text=f"{who} · {T(win)}", bg=CARD, fg=FG, font=(FONT, 10), anchor="w").pack(side="left")
        if len(hits) > 5:
            tk.Label(inner, text=T("и ещё {n}", n=len(hits) - 5), bg=CARD, fg=FAINT, font=(FONT, 9),
                     anchor="w").pack(fill="x", pady=(3, 0))

        if soon:
            tk.Label(inner, text=T("При таком темпе закончится раньше сброса"), bg=CARD, fg=MUTED,
                     font=(FONT, 9), anchor="w").pack(fill="x", pady=(8 if hits else 1, 6))
            for name, when in soon[:5]:
                row = tk.Frame(inner, bg=CARD)
                row.pack(fill="x", pady=1)
                tk.Label(row, text=T("до {when}", when=when), bg=CARD, fg=YELLOW,
                         font=(FONT, 10, "bold"), anchor="e").pack(side="right", padx=(12, 0))
                tk.Label(row, text=name, bg=CARD, fg=FG, font=(FONT, 10), anchor="w").pack(side="left")

        # правый нижний угол рабочей области экрана (над часами)
        p.update_idletasks()
        w, h = p.winfo_reqwidth(), p.winfo_reqheight()
        right, bottom = self.root.winfo_screenwidth(), self.root.winfo_screenheight() - 48
        if os.name == "nt":
            try:
                rc = ctypes.wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rc), 0):  # SPI_GETWORKAREA
                    right, bottom = rc.right, rc.bottom
            except Exception:
                pass
        p.geometry(f"+{right - w - 14}+{bottom - h - 14}")

        def fade_out():
            self._fade_alert(p, self.ALERT_ALPHA, 0.0, 450, then=self.hide_alert)
        self._fade_alert(p, 0.0, self.ALERT_ALPHA, 250, then=lambda: p.after(self.ALERT_SHOW_MS, fade_out))
