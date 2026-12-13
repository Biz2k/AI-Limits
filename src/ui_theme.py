"""Оформление окна AI Limits: цвета, шрифты, полоса лимита, кнопка, подсказка, подписи времени."""
import datetime as dt
import os
import tkinter as tk
import tkinter.font as tkfont

from i18n import T, day


BG = "#0e1014"
CARD = "#171a21"
CARD_HI = "#1d212a"
LINE = "#262b36"
TRACK = "#262b36"
FG = "#e8eaef"
MUTED = "#8a91a0"
FAINT = "#5c6372"
GREEN = "#3ecf8e"
YELLOW = "#f2c94c"
RED = "#ff5c5c"
CLAUDE = "#d97757"
GOOGLE = "#6d6af2"  # индиго (1.5.1, выбор владельца): синий сливался с бирюзовым Codex
BLUE = "#5b8def"    # общий цвет окна: кнопка «Да», галочки, выбранный вариант, линия графика, иконка
CODEX = "#22b8cf"   # бирюзовый: зелёный сливался с полосами и процентами (выбор владельца, 1.5.0)
FONT = "Segoe UI Variable Text" if os.name == "nt" else "Helvetica"
FONT_D = "Segoe UI Variable Display" if os.name == "nt" else "Helvetica"
INTERVALS = [("1 мин", 60), ("5 мин", 300), ("15 мин", 900), ("выкл", 0)]


def color_for(used, warn):
    warn = warn or 80  # предупреждение выключено — цвета как при 80%
    if used >= max(warn, 90):
        return RED
    if used >= min(warn, 70):
        return YELLOW
    return GREEN


def short_reset(iso):
    if not iso:
        return ""
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""
    secs = int((t - dt.datetime.now(dt.timezone.utc)).total_seconds())
    if secs <= 0:
        return T("сброшено")
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return T("{d}д {h}ч", d=d, h=h) if d else (T("{h}ч {m}м", h=h, m=f"{m:02d}") if h else T("{m}м", m=m))


def local_time(iso):
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
        return f"{day(t.weekday())} {t:%d.%m, %H:%M}"
    except Exception:
        return ""


# ---------------------------------------------------------------- виджеты
FADE_IN_MS = 250  # плавное появление всплывающих окон — как у предупреждения о пороге
# Принцип для всех подсказок (владелец 29.11.2026): как мини-окно у иконки трея — появляется, если мышь задержалась
# на элементе TOOLTIP_DELAY_MS, и плавно проявляется (fade_in). Все всплывающие окна (меню, подтверждения) —
# тоже с плавным появлением.
TOOLTIP_DELAY_MS = 1000


def fade_in(win, ms=FADE_IN_MS, alpha=1.0, from_hidden=False):
    """Плавное появление окна win. Вызывать сразу после создания Toplevel: окно становится прозрачным
    до первой отрисовки, а проявляться начинает, когда построено и размещено. from_hidden — окно уже
    прозрачное и только что показано (главное окно из трея): проявлять после первой отрисовки."""
    try:
        win.attributes("-alpha", 0.0)
    except tk.TclError:
        return
    steps = max(1, ms // 16)

    def tick(i):
        try:
            if not win.winfo_exists():
                return
            win.attributes("-alpha", alpha * i / steps)
        except tk.TclError:  # окно уже закрыто
            return
        if i < steps:
            win.after(16, tick, i + 1)
    # from_hidden: сначала дать Tk нарисовать содержимое (иначе первый видимый кадр — белый)
    win.after(30 if from_hidden else 0, tick, 1)


_EDIT_KEYS = {67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>"}  # коды клавиш C, V, X — одинаковы при любой раскладке


def _select_all(w):
    if isinstance(w, tk.Text):
        w.tag_add("sel", "1.0", "end-1c")
    else:
        w.select_range(0, "end")
        w.icursor("end")


def popup_menu(w, x, y, items):
    """Своё тёмное меню у точки (x, y) экрана — как меню иконки трея: рамка цвета линий, отступы, пункты-надписи.
    items — (надпись, команда, доступен ли[, подсказка]) или None (разделитель); доступен = "head" — заголовок группы
    (мелко, бледно, без щелчка). Недоступный пункт — серый, на наведение и
    щелчок не отвечает (владелец: в системном меню Windows серым он становился только при наведении).
    Закрывается выбором, Esc, щелчком мимо и уходом фокуса."""
    p, box, close = popup_shell(w)
    for it in items:
        if it is None:
            tk.Frame(box, bg=LINE, height=1).pack(fill="x", pady=5, padx=4)
            continue
        label, cmd, enabled = it[:3]
        if enabled == "head":
            tk.Label(box, text=label, bg=CARD, fg=MUTED, font=(FONT, 8, "bold"), anchor="w", padx=14,
                     pady=2).pack(fill="x")
            continue
        lb = tk.Label(box, text=label, bg=CARD, fg=FG if enabled else FAINT, font=(FONT, 10), anchor="w", padx=14,
                      pady=5, cursor="hand2" if enabled else "arrow")
        lb.pack(fill="x")
        lb._enabled = enabled
        if enabled:
            lb.bind("<Enter>", lambda e, lb=lb: lb.config(bg=CARD_HI))
            lb.bind("<Leave>", lambda e, lb=lb: lb.config(bg=CARD))
            lb.bind("<ButtonRelease-1>", lambda e, c=cmd: (close(), c()))
        if len(it) > 3 and it[3]:
            lb.tip = Tooltip(lb, it[3])
    return popup_show(p, x, y, close)


def popup_shell(w):
    """Пустое тёмное меню (рамка, отступы): (окно, рамка для пунктов, закрыть). Показать — popup_show."""
    old = getattr(w, "_popup", None)
    if old is not None and old.winfo_exists():
        old.destroy()
    p = tk.Toplevel(w)
    fade_in(p)
    p.overrideredirect(True)
    p.configure(bg=LINE)
    w._popup = p
    box = tk.Frame(p, bg=CARD, padx=6, pady=6)
    box.pack(padx=1, pady=1)
    tk.Frame(box, bg=CARD, width=round(w.winfo_fpixels("1i") / 96 * 150), height=1).pack()

    def close(_e=None):
        if p.winfo_exists():
            try:
                p.grab_release()
            except tk.TclError:
                pass
            p.destroy()
    return p, box, close


def work_area(x, y, w=None):
    """Рабочая область (без панели задач) монитора, на котором точка (x, y); w — виджет для запасного ответа
    (главный экран), если Windows не ответила."""
    if os.name == "nt":
        try:
            import ctypes
            import ctypes.wintypes as wt

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
            u32 = ctypes.windll.user32
            u32.MonitorFromPoint.restype = ctypes.c_void_p
            u32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
            u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(mi)
            mon = u32.MonitorFromPoint(wt.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
            if mon and u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                r = mi.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    return 0, 0, (w.winfo_screenwidth() if w else 1920), (w.winfo_screenheight() if w else 1080)


def popup_show(p, x, y, close):
    """Меню popup_shell — у точки (x, y) экрана, в пределах монитора этой точки (ревью 13.12.2026: на втором мониторе
    winfo_screenwidth — размер главного, и меню уезжали на его край); закрывается Esc, щелчком мимо, уходом фокуса."""
    p.update_idletasks()
    pw, ph = p.winfo_reqwidth(), p.winfo_reqheight()
    left, top, right, bottom = work_area(x, y, p)
    p.geometry(f"+{max(left, min(x, right - pw - 4))}+{max(top, min(y, bottom - ph - 4))}")
    p.lift()
    _topmost_noactivate(p)

    def outside(e):  # щелчок мимо меню (пока меню держит захват мыши)
        if not (p.winfo_rootx() <= e.x_root < p.winfo_rootx() + p.winfo_width()
                and p.winfo_rooty() <= e.y_root < p.winfo_rooty() + p.winfo_height()):
            close()
    p.bind("<ButtonPress>", outside, add="+")
    p.bind("<Escape>", close)
    try:  # без grab_set: захват мыши не давал закрыть окно крестиком, пока меню открыто (владелец 01.12.2026);
        p.focus_force()  # щелчок мимо меню забирает у него фокус — FocusOut его и закрывает
    except tk.TclError:
        pass
    p.after(200, lambda: p.winfo_exists() and p.bind("<FocusOut>", close))
    return p


def edit_support(w, readonly=False, extra=()):
    """Копирование и вставка в поле Text/Entry (1.7.0, владелец: в окне сессий не работали Ctrl+C, Ctrl+V и правая
    кнопка). Сочетания — по коду клавиши: при русской раскладке Tk получает «с»/«м», а не «c»/«v», и стандартные
    привязки молчат. readonly — только копировать и выделить всё (лента). Правая кнопка — тёмное меню."""
    from i18n import T

    def on_key(e):
        if not e.state & 0x4:  # Control
            return None
        if e.keycode == 65:  # A — выделить всё
            _select_all(w)
            return "break"
        ev = _EDIT_KEYS.get(e.keycode)
        if ev and (not readonly or ev == "<<Copy>>"):
            w.event_generate(ev)
            return "break"
        return None
    w.bind("<Control-KeyPress>", on_key, add="+")
    if isinstance(w, tk.Text):  # выделение видно и без фокуса (меню правой кнопки забирает фокус — владелец)
        w.configure(inactiveselectbackground=w.cget("selectbackground"))
    w._edit_key = on_key  # для проверок: клавиатурные события Tk идут только окну с фокусом
    if readonly:  # недоступный для ввода Text сам фокус не берёт — без фокуса не работает Ctrl+C
        w.bind("<Button-1>", lambda e: w.focus_set(), add="+")
    def popup(e):
        try:
            has_sel = bool(w.tag_ranges("sel")) if isinstance(w, tk.Text) else w.selection_present()
        except tk.TclError:
            has_sel = False
        try:
            has_clip = bool(w.clipboard_get())
        except tk.TclError:
            has_clip = False
        items = []
        if not readonly:
            items.append((T("Вырезать"), lambda: w.event_generate("<<Cut>>"), has_sel))
        items.append((T("Копировать"), lambda: w.event_generate("<<Copy>>"), has_sel))
        if not readonly:
            items.append((T("Вставить"), lambda: w.event_generate("<<Paste>>"), has_clip))
        for label, cmd, need_sel in extra:  # например «Цитировать» у ленты
            items.append((label() if callable(label) else label, cmd, has_sel or not need_sel))
        items += [None, (T("Выделить всё"), lambda: _select_all(w), True)]
        w.focus_set()
        return popup_menu(w, e.x_root, e.y_root, items)
    w.bind("<Button-3>", popup, add="+")
    w._edit_popup = popup  # для проверок
    return popup


def dark_title(win):
    """Тёмная полоса заголовка окна Windows 11 (как у основного окна): DWMWA_USE_IMMERSIVE_DARK_MODE."""
    if os.name != "nt":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        v = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


def _topmost_noactivate(win):
    """Окно — поверх всех, не делая его активным: `attributes("-topmost")` в Windows активирует окно, и меню ⚙
    (теряет фокус — закрывается) уходило бы. Так же поднимается само меню (_menu_raise)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        win.update_idletasks()
        swp = ctypes.windll.user32.SetWindowPos
        swp.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
        swp(int(win.wm_frame(), 16), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x13)  # NOSIZE | NOMOVE | NOACTIVATE
    except Exception:
        pass


class Tooltip:
    """Всплывающая подсказка. text — строка или функция (1.7.0: текст на нынешнем языке в момент показа).
    Окно подсказки — поверх всех: меню ⚙ бывает поверх всех, и подсказка иначе уходила бы под него."""
    WRAP = 300

    def __init__(self, w, text, delay=None):
        """delay — задержка появления, мс (по умолчанию TOOLTIP_DELAY_MS; 0 — сразу, но тоже плавно)."""
        self.w, self.text, self.tip, self.job = w, text, None, None
        self.delay = TOOLTIP_DELAY_MS if delay is None else delay
        w.bind("<Enter>", self.enter, add="+")
        w.bind("<Leave>", self.hide, add="+")
        w.bind("<ButtonPress>", self.hide, add="+")

    def enter(self, _):
        """Подсказка — через TOOLTIP_DELAY_MS, если мышь всё ещё на элементе (как мини-окно у трея)."""
        self.hide(None)
        self.job = self.w.after(self.delay, self._due)

    def _due(self):
        self.job = None
        try:
            if self.w.winfo_exists() and self.w.winfo_ismapped():
                self.show(None)
        except tk.TclError:
            pass

    def show(self, _):
        text = self.text() if callable(self.text) else self.text
        if not text:
            return
        self.hide(None)
        x, y = self.w.winfo_rootx() + 10, self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip = tk.Toplevel(self.w)
        fade_in(self.tip)
        self.tip.wm_overrideredirect(True)
        tk.Label(self.tip, text=text, bg="#2a2f3a", fg=FG, font=(FONT, 9), justify="left",
                 wraplength=self.WRAP, padx=8, pady=4).pack()
        self.tip.update_idletasks()
        top = self.w.winfo_toplevel()  # не выходить за правый край окна, в котором элемент
        x = max(top.winfo_rootx() + 4, min(x, top.winfo_rootx() + top.winfo_width() - self.tip.winfo_reqwidth() - 4))
        self.tip.wm_geometry(f"+{x}+{y}")
        _topmost_noactivate(self.tip)

    def hide(self, _):
        job, self.job = self.job, None
        if job:
            try:
                self.w.after_cancel(job)
            except tk.TclError:
                pass
        if self.tip:
            self.tip.destroy()
            self.tip = None


def fit_text(text, font, width):
    """text, укороченный «…» до ширины width в точках; width <= 1 (виджет ещё не размещён) — как есть."""
    f = tkfont.Font(font=font)
    if width <= 1 or f.measure(text) <= width:
        return text
    while len(text) > 1 and f.measure(text + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"


def fit_label(lb, text, width):
    """Правило для всех сокращённых названий (владелец 02.12.2026): длинный текст не раздвигает окно — lb
    показывает его укороченным «…» до width, полный текст — во всплывающей подсказке (только если укорочен)."""
    shown = fit_text(text, lb.cget("font"), width)
    if lb.cget("text") != shown:
        lb.config(text=shown)
    lb._full_text = text if shown != text else None
    if not getattr(lb, "_fit_tip", None):
        lb._fit_tip = Tooltip(lb, lambda: lb._full_text)
    return shown


def fit_fill(lb, text):
    """fit_label по ширине, которую lb занимает сам (pack fill="x"); при изменении размера — заново."""
    lb._fit_src = text
    if not getattr(lb, "_fit_bound", False):
        lb._fit_bound = True
        lb.bind("<Configure>", lambda e: fit_label(lb, lb._fit_src, e.width - _padx(lb)), add="+")
    return fit_label(lb, text, lb.winfo_width() - _padx(lb))


def _padx(lb):
    try:
        return 2 * int(float(str(lb.cget("padx") or 0)))
    except (ValueError, tk.TclError):
        return 0


def rounded(cv, x1, y1, x2, y2, r, **kw):
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class Bar(tk.Canvas):
    H = 8

    def __init__(self, master, used, color, **kw):
        super().__init__(master, height=self.H, bg=CARD, highlightthickness=0, **kw)
        self.used, self.color = used, color
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, used, color):
        if (used, color) != (self.used, self.color):
            self.used, self.color = used, color
            self.draw()

    def draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w < 4:
            return
        rounded(self, 0, 0, w, self.H, self.H / 2, fill=TRACK, outline="")
        fw = max(self.H, w * min(self.used, 100) / 100) if self.used > 0 else 0
        if fw:
            rounded(self, 0, 0, fw, self.H, self.H / 2, fill=self.color, outline="")


class ThinScrollbar(tk.Canvas):
    """Тонкая вертикальная полоса прокрутки в стиле окна (1.5.6, владелец): скруглённый ползунок цвета линий,
    светлее при наведении и пока тянут. Видна, только когда содержимое не помещается; лежит поверх правого поля
    окна (place), поэтому карточки не сдвигаются. Ползунок тянется мышью, щелчок по дорожке — на страницу."""
    W = 6
    THUMB, THUMB_HI = "#3a4150", "#566074"
    MIN_THUMB = 24

    def __init__(self, master, target, x=-7, bg=BG):
        super().__init__(master, width=self.W, bg=bg, highlightthickness=0, cursor="arrow")
        self.target, self.x = target, x
        self.first, self.last = 0.0, 1.0
        self.hover = self.drag = False
        self.shown = False
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, first, last):
        """yscrollcommand прокручиваемого Canvas."""
        self.first, self.last = float(first), float(last)
        need = self.last - self.first < 0.999
        if need != self.shown:
            self.shown = need
            if need:
                self.place(relx=1.0, x=self.x, y=2, relheight=1.0, height=-4, anchor="ne")
                tk.Misc.tkraise(self)  # у Canvas lift — это порядок фигур, а не окна
            else:
                self.place_forget()
        if need:
            self.draw()

    def _thumb(self):
        h = self.winfo_height()
        size = max(self.MIN_THUMB, (self.last - self.first) * h)
        top = self.first / max(1e-6, 1 - (self.last - self.first)) * (h - size) if self.last < 1 else h - size
        return max(0.0, top), size, h

    def draw(self):
        self.delete("all")
        if not self.shown or self.winfo_height() < 8:
            return
        top, size, _ = self._thumb()
        rounded(self, 0, top, self.W, top + size, self.W / 2, outline="",
                fill=self.THUMB_HI if self.hover or self.drag else self.THUMB)

    def _hover(self, on):
        self.hover = on
        self.draw()

    def _press(self, e):
        top, size, h = self._thumb()
        if top <= e.y <= top + size:  # за ползунок — тянуть
            self.drag, self._grab = True, e.y - top
            self.draw()
        else:  # по дорожке — на страницу в сторону щелчка
            self.target.yview_scroll(-1 if e.y < top else 1, "pages")

    def _motion(self, e):
        if not self.drag:
            return
        top, size, h = self._thumb()
        room = max(1.0, h - size)
        frac = min(1.0, max(0.0, (e.y - self._grab) / room))
        self.target.yview_moveto(frac * (1 - (self.last - self.first)))

    def _release(self, _e):
        self.drag = False
        self.draw()


class FlatButton(tk.Label):
    def __init__(self, master, text, cmd, bg=CARD_HI, fg=FG, hover="#2a2f3a", **kw):
        super().__init__(master, text=text, bg=bg, fg=fg, cursor="hand2",
                         font=(FONT, 10), padx=12, pady=6, **kw)
        self._bg, self._hover, self.cmd = bg, hover, cmd
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<Button-1>", lambda e: self.cmd())
