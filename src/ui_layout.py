"""Расположение карточек: порядок (перетаскивание мышью за цветную полоску слева) и одна или две колонки.

Одна колонка — общий порядок `order` (его же повторяют мини-окно трея, подсказка иконки и «Управление
аккаунтами»). Две колонки (владелец 01.12.2026) — два независимых столбца, у каждого своя стопка: высота карточки —
по содержимому, свёрнутая не тянет соседнюю, высота окна — по более длинному столбцу. Расположение в две колонки
хранится отдельно — `cols2` {"left": [...], "right": [...]}; карточка, которой там нет (новая), встаёт в конец
более короткого столбца; при первом включении — нечётные слева, чётные справа (ничего не переезжает)."""
import time
import tkinter as tk

from ui_theme import BG, LINE, MUTED

DRAG_START = 6     # сдвиг мыши в пикселях, после которого начинается перетаскивание
ANIM_MS = 320      # сколько едет плитка на новое место (как ярлыки в Android/iOS)
FRAME_MS = 15      # шаг анимации
GAP = 12           # между карточками по вертикали (pady 6 сверху и снизу)
NO_ACCOUNTS = "\0none"  # карточка «Аккаунтов нет» — не перетаскивается и в порядке не хранится


class LayoutMixin:
    """Часть класса App (limits_gui.pyw). Настройки в gui.json: order — порядок ключей карточек в одну колонку,
    cols2 — столбцы в две колонки, two_columns — карточки в две колонки."""

    def ordered(self, keys):
        """Ключи в сохранённом порядке; неизвестные (новый аккаунт) — в конце, в прежнем порядке."""
        pos = {k: i for i, k in enumerate(self.s.get("order", []))}
        return sorted(keys, key=lambda k: (k not in pos, pos.get(k, 0)))

    def columns(self):
        return 2 if self.s.get("two_columns") else 1

    # ------------------------------------------------ столбцы в две колонки
    def col_layout(self, save=True):
        """([ключи слева], [ключи справа]) для нынешних карточек. Сохранённое место — из cols2; новая карточка — в
        конец более короткого столбца; cols2 ещё нет — нечётные слева, чётные справа. save — дописать новые в
        cols2 (иначе новая карточка переезжала бы, пока плитки грузятся и меняют высоту)."""
        keys = [k for k in self.card_order]
        saved = self.s.get("cols2")
        if not isinstance(saved, dict):
            left, right = keys[0::2], keys[1::2]
        else:
            left = [k for k in saved.get("left") or [] if k in keys]
            right = [k for k in saved.get("right") or [] if k in keys and k not in left]
            for k in keys:
                if k in left or k in right:
                    continue
                (left if self._col_height(left) <= self._col_height(right) else right).append(k)
        real = lambda ks: [k for k in ks if k != NO_ACCOUNTS]  # noqa: E731
        new = {"left": real(left), "right": real(right)}
        if save and keys and new != saved:
            self.s["cols2"] = new
            self.persist()
        return left, right

    def _col_height(self, keys):
        return sum(self.cards[k].outer.winfo_reqheight() + GAP for k in keys if k in self.cards)

    def _col_frames(self):
        """Два столбца внутри body (создаются один раз; ниже карточек, чтобы не закрывать их)."""
        if not getattr(self, "col_frames", None):
            self.col_frames = (tk.Frame(self.body, bg=BG), tk.Frame(self.body, bg=BG))
            for f in self.col_frames:
                f.lower()
        return self.col_frames

    def layout_cards(self):
        """Раскладывает карточки по self.card_order в одну колонку или по столбцам в две."""
        if getattr(self, "_dnd", None):  # идёт перетаскивание — раскладку вернёт его окончание
            return
        cols = self.columns()
        for c in (0, 1):
            self.body.columnconfigure(c, weight=1 if c < cols else 0, uniform="cards" if c < cols else "")
        self.body.rowconfigure(0, weight=0)
        if cols == 1:
            for f in getattr(self, "col_frames", None) or ():
                f.grid_remove()
            for i, k in enumerate(self.card_order):
                outer = self.cards[k].outer
                if outer.winfo_manager() == "pack":
                    outer.pack_forget()
                outer.grid(row=i, column=0, sticky=self._card_sticky(k), padx=(20, 20), pady=6)
            return
        frames = self._col_frames()
        for c, f in enumerate(frames):
            f.grid(row=0, column=c, sticky="new")
        for c, keys in enumerate(self.col_layout()):
            for k in keys:  # заново по порядку: pack ставит в конец
                outer = self.cards[k].outer
                if outer.winfo_manager() == "grid":
                    outer.grid_forget()
                elif outer.winfo_manager() == "pack":
                    outer.pack_forget()
            for k in keys:
                self.cards[k].outer.pack(in_=frames[c], side="top", fill="x", pady=6,
                                         padx=(20, 6) if c == 0 else (6, 20))
                self.cards[k].outer.lift()
            if not keys:  # пустой столбец: Tk оставляет рамке прежнюю высоту, и окно не уменьшалось (ревью 13.12.2026)
                frames[c].config(width=1, height=1)

    def _card_sticky(self, k):
        """Одна колонка: свёрнутая плитка — одной строкой вверху своей ячейки."""
        return "new" if getattr(self.cards[k], "folded", False) else "nsew"

    def sync_card_sticky(self):
        """После сворачивания/разворачивания в одну колонку: растяжение плиток заново (сетку не пересобирать). В
        две колонки столбцы независимы — карточка всегда по своему содержимому."""
        if getattr(self, "_dnd", None):
            return
        for k in self.card_order:
            outer = self.cards[k].outer
            if outer.winfo_manager() == "grid" and set(outer.grid_info().get("sticky", "")) != set(self._card_sticky(k)):
                outer.grid_configure(sticky=self._card_sticky(k))

    def toggle_two_columns(self):
        """Галочка «Карточки в две колонки»: окно расширяется (или сужается) под новое число колонок."""
        two = not self.s.get("two_columns")
        self.s["two_columns"] = two
        k = self.root.winfo_fpixels("1i") / 96
        w = self.root.winfo_width()
        right = self.root.winfo_x() + w  # правый край окна остаётся на месте: шире — влево, уже — вправо (владелец)
        w = round(2 * w - 40 * k) if two else round((w + 40 * k) / 2)
        w = max(440, min(w, self.root.winfo_screenwidth() - 40))
        # Сначала новая ширина вместе с новым левым краем, потом наименьший размер: иначе Tk при росте minsize сам
        # расширял окно вправо и показывал это на миг до сдвига влево (владелец 29.11.2026: окно моргало).
        y = self.root.winfo_y()
        x = max(self._work_area(right - 1, y + 10)[0], right - w)
        geo = f"{w}x{self.root.winfo_height()}+{x}+{y}"
        if not two:
            self.apply_minsize(geo)
        self.root.geometry(geo)
        if two:
            self.apply_minsize(geo)  # с geo: root.geometry() до отрисовки ещё прежний — не перебить новый размер
        self.layout_cards()
        self.fit_height(width=w, right=right)
        self.persist()

    # ------------------------------------------------ перетаскивание
    # Пока плитку тащат, все плитки размещаются place() по координатам: перетаскиваемая
    # едет за мышью поверх остальных, остальные плавно (ANIM_MS) съезжают на свои новые места. После отпускания
    # плитка доезжает до своего места, и раскладка возвращается (layout_cards). В одну колонку меняется общий
    # порядок (self.card_order, order), в две — столбцы (self._cols, cols2): в любой столбец и на любое место.
    def bind_drag(self, card, handle):
        """Ручка перетаскивания — цветная полоска карточки."""
        handle.bind("<ButtonPress-1>", lambda e, c=card: self._drag_press(e, c))
        handle.bind("<B1-Motion>", self._drag_motion)
        handle.bind("<ButtonRelease-1>", self._drag_release)

    def _drag_press(self, e, card):
        if getattr(self, "_dnd", None):  # прошлая плитка ещё доезжает
            return
        self._drag = {"card": card, "x": e.x_root, "y": e.y_root, "on": False}

    def _arrangement(self):
        """Нынешнее расположение для перетаскивания: порядок (одна колонка) или (левый, правый) — две."""
        return list(self.card_order) if self.columns() == 1 else self._cols

    def _slots(self, arr):
        """Места плиток при расположении arr — как их расставит раскладка: {ключ: (x, y, ширина, высота)} в body."""
        bw, out = self.body.winfo_width(), {}
        if self.columns() == 1:
            y = 0
            for k in arr:
                h = self.cards[k].outer.winfo_reqheight()
                out[k] = (20, y + 6, bw - 40, h)
                y += h + GAP
            return out
        half = bw / 2
        for c, keys in enumerate(arr):
            y = 0
            for k in keys:
                h = self.cards[k].outer.winfo_reqheight()
                out[k] = (round(20 if c == 0 else half + 6), y + 6, round(half - 26), h)
                y += h + GAP
        return out

    def _drag_start(self, card, e):
        d = self._drag
        d["on"] = True
        self.close_menu()
        self.cv.itemconfig(self.body_id, height=self.body.winfo_height())  # высота body не меняется, пока тащат
        self._dnd = {"anim": {}, "pos": {}, "drop": False}
        self._cols = tuple(list(x) for x in self.col_layout()) if self.columns() == 2 else None
        widgets = [(k, self.cards[k].outer) for k in self.card_order]
        geo = {k: (w.winfo_x(), w.winfo_y(), w.winfo_width(), w.winfo_height()) for k, w in widgets}
        for k, w in widgets:
            x, y, ww, hh = geo[k]
            if w.winfo_manager() == "pack":
                w.pack_forget()
            else:
                w.grid_forget()
            w.place(in_=self.body, x=x, y=y, width=ww, height=hh)
            self._dnd["pos"][k] = (x, y)
        card.outer.lift()
        d["dx"], d["dy"] = d["x"] - card.outer.winfo_rootx(), d["y"] - card.outer.winfo_rooty()
        card.frame.config(highlightbackground=MUTED)  # перетаскиваемая плитка — светлой рамкой
        card.strip_hover(True)
        self.root.config(cursor="fleur")
        self._slot = self._slots(self._arrangement())
        self._tick()

    def _drag_motion(self, e):
        d = getattr(self, "_drag", None)
        if not d:
            return
        card = d["card"]
        if not d["on"]:
            if max(abs(e.x_root - d["x"]), abs(e.y_root - d["y"])) < DRAG_START:
                return
            if card.key == NO_ACCOUNTS or len(self.card_order) < 2 or card.key not in self.card_order:
                return
            self._drag_start(card, e)
        bx, by = self.body.winfo_rootx(), self.body.winfo_rooty()
        x, y = e.x_root - bx - d["dx"], e.y_root - by - d["dy"]
        self._dnd["anim"].pop(card.key, None)
        self._dnd["pos"][card.key] = (x, y)
        card.outer.place_configure(x=x, y=y)
        new = self.drop_order(card.key, e.x_root - bx, e.y_root - by)
        if new != self._arrangement():
            if self.columns() == 1:
                self.card_order = new
            else:
                self._cols = new
            self._retarget(skip=card.key)

    def drop_order(self, key, px, py):
        """Расположение, если отпустить плитку key в точке (px, py) внутри body (места — из self._slot): в одну
        колонку — порядок; в две — (левый, правый): столбец — по половине body, место — по серединам плиток."""
        def place(keys):
            before = sum(py > self._slot[k][1] + self._slot[k][3] / 2 for k in keys)
            return keys[:before] + [key] + keys[before:]

        if self.columns() == 1:
            return place([k for k in self.card_order if k != key])
        left, right = ([k for k in col if k != key] for col in self._cols)
        if px < self.body.winfo_width() / 2:
            return (place(left), right)
        return (left, place(right))

    def _retarget(self, skip=None):
        """Новые места плиток после смены расположения: каждая плавно едет со своего нынешнего места."""
        self._slot = self._slots(self._arrangement())
        now = time.time()
        for k, (x, y, w, h) in self._slot.items():
            if k == skip:
                continue
            self.cards[k].outer.place_configure(width=w, height=h)
            x0, y0 = self._dnd["pos"][k]
            cur = self._dnd["anim"].get(k)
            if (x0, y0) != (x, y) and (not cur or cur[2:4] != (x, y)):
                self._dnd["anim"][k] = (x0, y0, x, y, now)

    def _tick(self):
        dnd = getattr(self, "_dnd", None)
        if not dnd:
            return
        now = time.time()
        for k, (x0, y0, x1, y1, t0) in list(dnd["anim"].items()):
            t = min(1.0, (now - t0) * 1000 / ANIM_MS)
            ease = 1 - (1 - t) ** 3  # быстро трогается и мягко останавливается
            x, y = x0 + (x1 - x0) * ease, y0 + (y1 - y0) * ease
            dnd["pos"][k] = (x, y)
            self.cards[k].outer.place_configure(x=round(x), y=round(y))
            if t >= 1:
                del dnd["anim"][k]
        if dnd["drop"] and not dnd["anim"]:
            return self._drag_finish()
        self.root.after(FRAME_MS, self._tick)

    def _drag_release(self, e):
        d, self._drag = getattr(self, "_drag", None), None
        if not d or not d["on"]:
            return
        self.root.config(cursor="")
        card = d["card"]
        x, y, w, h = self._slot[card.key]
        card.outer.place_configure(width=w, height=h)
        x0, y0 = self._dnd["pos"][card.key]
        if (x0, y0) != (x, y):
            self._dnd["anim"][card.key] = (x0, y0, x, y, time.time())  # плитка доезжает до своего места
        self._dnd["drop"] = True
        self._dnd["card"] = card

    def _drag_finish(self):
        card = self._dnd["card"]
        self._dnd = None
        for k in self.card_order:
            self.cards[k].outer.place_forget()
        if self.columns() == 1:
            self.s["order"] = [k for k in self.card_order if k != NO_ACCOUNTS]
        else:  # две колонки — только столбцы; общий порядок (одна колонка, трей, меню) не меняется
            self.s["cols2"] = {"left": [k for k in self._cols[0] if k != NO_ACCOUNTS],
                               "right": [k for k in self._cols[1] if k != NO_ACCOUNTS]}
        self.layout_cards()
        self.cv.itemconfig(self.body_id, height=0)  # высота body снова по содержимому
        card.frame.config(highlightbackground=LINE)
        card.strip_hover(False)
        self.persist()
        if getattr(self, "popup", None):
            self.show_popup()
        if self.data:
            self.update_tray_tip(self.data)
        self.root.after_idle(self.autofit)  # другой столбец стал длиннее — подогнать окно
