"""Лента окна сессий (01.12.2026, решения владельца): ответы агента — Markdown (заголовки, списки, жирный, курсив,
код, блоки кода с «Копировать», ссылки, цитаты), вывод команд сворачивается щелчком по строке команды (неудачная —
развёрнута), файлы перетаскиваются в окно (WM_DROPFILES) — в сообщение уходит путь к файлу.

Без сторонних библиотек: Markdown — теги tk.Text, перетаскивание — подмена оконной процедуры через ctypes.
"""
import os
import re
import tkinter as tk
import webbrowser

from i18n import T
from ui_theme import BG, BLUE, CARD_HI, FAINT, FG, FONT, FONT_D, GREEN, MUTED, RED, YELLOW

MONO = "Consolas"
CODE_FG = "#e5c07b"   # код в строке и блоки кода — тёплым, чтобы отличался от текста
LINK_HI = "#86a9f5"

FENCE = re.compile(r"^\s*(```|~~~)\s*([\w.+#-]*)\s*$")
HEAD = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
NUMBER = re.compile(r"^(\s*)(\d{1,3})[.)]\s+(.*)$")
QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
INLINE = re.compile(
    r"(?P<code>`[^`\n]+`)"
    r"|(?P<bold>\*\*(?=\S)[^\n]+?\*\*|__(?=\S)[^\n]+?__)"
    r"|(?P<link>\[[^\]\n]+\]\((?:https?://|file:)[^)\s]+\))"
    r"|(?P<url>https?://[^\s<>()\[\]`]+)"
    r"|(?P<it>(?<![\w*])\*(?=\S)[^*\n]+?\*(?![\w*])|(?<!\w)_(?=\S)[^_\n]+?_(?!\w))")


def setup_tags(t):
    """Теги ленты. Порядок важен: тег, настроенный позже, главнее (шрифт заголовка — над шрифтом «agent»)."""
    for tag, color, font in (("who_user", BLUE, (FONT, 9, "bold")), ("who_agent", GREEN, (FONT, 9, "bold")),
                             ("time", FAINT, (FONT, 8)), ("thought", FAINT, (FONT, 9, "italic")),
                             ("tool", MUTED, (FONT, 9)), ("perm", YELLOW, (FONT, 9, "bold")),
                             ("out", FAINT, (MONO, 9)), ("out_bad", RED, (MONO, 9)),
                             ("ok", GREEN, (FONT, 9, "bold")), ("bad", RED, (FONT, 9, "bold")),
                             ("error", RED, (FONT, 10)), ("note", FAINT, (FONT, 9, "italic")),
                             ("agent", FG, (FONT, 10)), ("user", FG, (FONT, 10))):
        t.tag_configure(tag, foreground=color, font=font)
    t.tag_configure("fold", foreground=FAINT, font=(FONT, 9))
    t.tag_configure("md_quote", foreground=MUTED, font=(FONT, 10, "italic"), lmargin1=14, lmargin2=14)
    for n in (1, 2, 3):  # отступ пунктов списка по уровню вложенности
        t.tag_configure(f"md_li{n}", lmargin1=6 + 16 * (n - 1), lmargin2=22 + 16 * (n - 1))
    t.tag_configure("md_b", font=(FONT, 10, "bold"))
    t.tag_configure("md_i", font=(FONT, 10, "italic"))
    t.tag_configure("md_code", foreground=CODE_FG, background=CARD_HI, font=(MONO, 9))
    t.tag_configure("md_pre", foreground=CODE_FG, background=BG, font=(MONO, 9), lmargin1=10, lmargin2=10,
                    rmargin=10)
    t.tag_configure("md_prehead", foreground=FAINT, background=BG, font=(FONT, 8), lmargin1=10, lmargin2=10,
                    spacing3=4)
    t.tag_configure("md_copy", foreground=BLUE)
    t.tag_configure("md_rule", foreground=FAINT)
    t.tag_configure("md_link", foreground=BLUE, underline=True)
    for n, size in ((1, 14), (2, 12), (3, 11)):
        t.tag_configure(f"md_h{n}", font=(FONT_D, size, "bold"), foreground=FG, spacing1=6, spacing3=2)
    t._md_data = {}
    # выделение — главнее фона кода: иначе выделенный в блоке кода текст не виден (владелец 01.12.2026)
    t.tag_raise("sel")


def _hand(t, tag, on_click):
    """Тег-«ссылка»: рука при наведении, щелчок — on_click(имя тега). Имена тегов постоянны (событие и номер),
    поэтому при перерисовке растущего ответа теги и привязки не копятся."""
    t.tag_bind(tag, "<Enter>", lambda e: t.config(cursor="hand2"))
    t.tag_bind(tag, "<Leave>", lambda e: t.config(cursor="xterm"))
    t.tag_bind(tag, "<Button-1>", lambda e: on_click(tag))


def _open_link(t, tag):
    url = t._md_data.get(tag)
    if url:
        try:
            webbrowser.open(url)
        except Exception:
            pass


def _copy_block(t, tag):
    code = t._md_data.get(tag)
    if code is None:
        return
    t.clipboard_clear()
    t.clipboard_append(code)
    cb = getattr(t, "_md_on_copy", None)
    if cb:
        cb()


def _inline(t, text, tags, key, n):
    """Строка с разметкой в строке: `код`, **жирный**, *курсив*, [ссылка](url), голая ссылка. n — счётчик ссылок."""
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            t.insert("end", text[pos:m.start()], tags)
        s, kind = m.group(0), m.lastgroup
        if kind == "code":
            t.insert("end", s[1:-1], tags + ("md_code",))
        elif kind == "bold":
            t.insert("end", s[2:-2], tags + ("md_b",))
        elif kind == "it":
            t.insert("end", s[1:-1], tags + ("md_i",))
        else:
            if kind == "link":
                label, url = s[1:].split("](", 1)
                url = url[:-1]
            else:
                url = label = s.rstrip(".,;:!?'\"")
                rest = s[len(url):]
            n[0] += 1
            tag = f"md_ln{key}_{n[0]}"
            t._md_data[tag] = url
            _hand(t, tag, lambda tg: _open_link(t, tg))
            t.insert("end", label, tags + ("md_link", tag))
            if kind == "url" and rest:
                t.insert("end", rest, tags)
        pos = m.end()
    if pos < len(text):
        t.insert("end", text[pos:], tags)


def insert_markdown(t, text, base, key):
    """Вставить text в конец ленты как Markdown. base — теги всего текста (например, ("agent",)); key — метка
    события (имена тегов ссылок и блоков кода — постоянные для него)."""
    base = tuple(base)
    lines = (text or "").split("\n")
    n, blocks, i = [0], 0, 0
    while i < len(lines):
        line = lines[i]
        f = FENCE.match(line)
        if f:  # блок кода — до закрывающей ``` (пока ответ растёт, может не закрыться — тогда до конца)
            fence = f.group(1)
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(fence):
                j += 1
            code = "\n".join(lines[i + 1:j])
            blocks += 1
            tag = f"md_cp{key}_{blocks}"
            t._md_data[tag] = code
            _hand(t, tag, lambda tg: _copy_block(t, tg))
            t.insert("end", code + "\n", base + ("md_pre",))
            # «Копировать» — под кодом (владелец 01.12.2026)
            t.insert("end", "⧉ " + T("Копировать"), base + ("md_prehead", "md_copy", tag), "\n", base + ("md_prehead",))
            i = j + 1
            continue
        h = HEAD.match(line)
        if h:
            _inline(t, h.group(2), base + (f"md_h{min(3, len(h.group(1)))}",), key, n)
            t.insert("end", "\n", base)
        elif RULE.match(line):
            t.insert("end", "─" * 40 + "\n", base + ("md_rule",))
        elif line.lstrip().startswith("|"):  # таблица — моноширинным шрифтом, как есть
            t.insert("end", line.strip() + "\n", base + ("md_code",))
        elif QUOTE.match(line):
            _inline(t, QUOTE.match(line).group(1), base + ("md_quote",), key, n)
            t.insert("end", "\n", base + ("md_quote",))
        elif BULLET.match(line) or NUMBER.match(line):
            b = BULLET.match(line)
            m = b or NUMBER.match(line)
            level = min(3, 1 + len(m.group(1).expandtabs(4)) // 2)
            mark = ("•", "◦", "▪")[level - 1] if b else m.group(2) + "."
            li = base + (f"md_li{level}",)
            t.insert("end", mark + " ", li)
            _inline(t, m.group(2) if b else m.group(3), li, key, n)
            t.insert("end", "\n", li)
        else:
            _inline(t, line, base, key, n)
            t.insert("end", "\n", base)
        i += 1


# ------------------------------------------------------------------ перетаскивание файлов (Windows)
_DROP_KEEP = []
POLL_MS = 150  # оконные процедуры живут, пока живёт процесс: окно может получить сообщение и после <Destroy>


def accept_files(widget, callback):
    """Принимать файлы, перетащенные из Проводника на widget: callback(список путей) в потоке окна.
    Возвращает True, если удалось (только Windows)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
        lresult = ctypes.c_ssize_t
        proc_t = ctypes.WINFUNCTYPE(lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        user32.SetWindowLongPtrW.restype = ctypes.c_void_p
        user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                           wintypes.LPARAM]
        user32.CallWindowProcW.restype = lresult
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        hwnd = widget.winfo_id()
        old, dropped = [None], []

        def poll():
            try:
                if not widget.winfo_exists():
                    return
                while dropped:
                    callback(dropped.pop(0))
                widget.after(POLL_MS, poll)
            except tk.TclError:
                pass

        def proc(h, msg, wp, lp):
            if msg == 0x0233:  # WM_DROPFILES
                files = []
                try:
                    for k in range(shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)):
                        size = shell32.DragQueryFileW(wp, k, None, 0) + 1
                        buf = ctypes.create_unicode_buffer(size)
                        shell32.DragQueryFileW(wp, k, buf, size)
                        files.append(buf.value)
                finally:
                    shell32.DragFinish(wp)
                if files:  # к Tk отсюда обращаться нельзя (вызов Tcl внутри оконной процедуры роняет Python:
                    dropped.append(files)  # «PyEval_RestoreThread … GIL is released») — забирает poll
                return 0
            return user32.CallWindowProcW(old[0], h, msg, wp, lp)
        cb = proc_t(proc)
        _DROP_KEEP.append(cb)
        old[0] = user32.SetWindowLongPtrW(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p))  # GWLP_WNDPROC
        if not old[0]:
            return False
        shell32.DragAcceptFiles(hwnd, True)
        widget.after(POLL_MS, poll)
        return True
    except Exception:
        return False


def paths_text(paths):
    """Пути для сообщения агенту — каждый своей строкой."""
    return "\n".join(os.path.normpath(p) for p in paths if p)


# ------------------------------------------------------------------ лента
class Feed:
    """Заполнение ленты событиями сессии: дописываются новые, растущее последнее — заменяется."""

    def __init__(self, t, who_text):
        self.t, self.who_text = t, who_text
        self.rendered = None       # (сессия, число событий)
        self.folds = {}            # (сессия, номер события) → вывод развёрнут
        setup_tags(t)

    def fill(self, sid, events):
        t = self.t
        prev = self.rendered
        at_end = t.yview()[1] > 0.98
        t.configure(state="normal")
        if not prev or prev[0] != sid or prev[1] > len(events):
            t.delete("1.0", "end")
            start = 0
        else:
            start = max(0, prev[1] - 1)  # последнее событие могло вырасти — перерисовать его
            rng = t.tag_ranges(f"ev{start}")
            t.delete(rng[0] if rng else "end-1c", "end")
        for i in range(start, len(events)):
            self.put(sid, i, events[i])
        t.configure(state="disabled")
        self.rendered = (sid, len(events))
        if at_end or not prev or prev[0] != sid:
            t.see("end")

    def put(self, sid, i, e):
        t = self.t
        tag = f"ev{i}"
        mark = t.index("end-1c")
        kind, text = e.get("kind"), e.get("text", "")
        ts = e.get("t", "")
        if kind == "user":
            who = self.who_text(e.get("who")) or T("Сообщение")
            t.insert("end", f"\n{who}  ", ("who_user",), ts + "\n", ("time",), text + "\n", ("user",))
        elif kind == "agent":
            t.insert("end", "\n" + T("Агент") + "  ", ("who_agent",), ts + "\n", ("time",))
            insert_markdown(t, text.rstrip("\n"), ("agent",), i)
        elif kind == "thought":
            t.insert("end", "  … " + text.strip() + "\n", ("thought",))
        elif kind == "tool":
            self._tool(sid, i, e)
        elif kind == "permission":
            d = e.get("decision")
            if d is None:
                line = T("Запрос разрешения: {what}", what=text)
            else:
                line = T("{decision}: {what} — {who}", decision=T("Разрешено") if d == "allow" else T("Отклонено"),
                         what=text, who=self.who_text(e.get("who")))
            t.insert("end", "  ! " + line + "\n", ("perm",))
        elif kind == "error":
            t.insert("end", "  ✕ " + T(text) + "\n", ("error",))  # известные ошибки — на языке окна (ревью)
        else:
            t.insert("end", "  — " + T(text) + (f" ({self.who_text(e.get('who'))})" if e.get("who") else "") + "\n",
                     ("note",))
        t.tag_add(tag, mark, "end-1c")

    def _tool(self, sid, i, e):
        """Команда: «▸ ⚙ команда ✓»; вывод (последние строки) — под ней, свёрнут; щелчок по строке — развернуть.
        Итог: ✓ — код 0 (или без кода); ✕ код N — неудача, вывод красным и развёрнут (agy пишет «completed» и при
        ненулевом коде — судим по коду)."""
        t = self.t
        code, status, out = e.get("exit"), e.get("status"), e.get("output") or ""
        bad = status == "failed" or (code not in (None, 0))
        head = f"fh{i}"
        opened = self.folds.setdefault((sid, i), bad) if out else False
        if out:
            t.insert("end", "  ", ("tool", head), "▾" if opened else "▸", ("fold", head, f"fa{i}"), " ⚙ " + text_of(e), ("tool", head))
        else:
            t.insert("end", "    ⚙ " + text_of(e), ("tool",))
        if status in ("completed", "failed"):
            t.insert("end", "  ✕ " + T("код {code}", code=code) if bad and code is not None else ("  ✕" if bad else "  ✓"),
                     ("bad" if bad else "ok", head) if out else ("bad" if bad else "ok",))
        t.insert("end", "\n")
        if out:
            t.insert("end", "".join("      " + ln + "\n" for ln in out.splitlines()),
                     ("out_bad" if bad else "out", f"fo{i}"))
            t.tag_configure(f"fo{i}", elide=not opened)
            _hand(t, head, lambda tg: self.toggle(i))

    def toggle(self, i):
        sid = self.rendered[0] if self.rendered else None
        key = (sid, i)
        if key not in self.folds:
            return
        opened = self.folds[key] = not self.folds[key]
        t = self.t
        t.tag_configure(f"fo{i}", elide=not opened)
        rng = t.tag_ranges(f"fa{i}")
        if rng:
            t.configure(state="normal")
            t.delete(rng[0], rng[1])
            t.insert(rng[0], "▾" if opened else "▸", ("fold", f"fh{i}", f"fa{i}", f"ev{i}"))
            t.configure(state="disabled")


def text_of(e):
    return e.get("text", "")
