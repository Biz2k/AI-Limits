"""Проверка окна AI Limits на вымышленных данных.

Окно открывается на несколько секунд; запросы, настройки, ключи и смена аккаунта IDE подменены —
настоящие данные и настройки не читаются и не меняются. Запуск: python tests\\test_gui.py
"""
import ctypes
import json
import os
import sys
import time
import tkinter as tk
import traceback
import types
from importlib.machinery import SourceFileLoader

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
sys.path.insert(0, SRC)
G = SourceFileLoader("limits_gui", os.path.join(SRC, "limits_gui.pyw")).load_module()
L = G.L
import accounts  # noqa: E402
import autostart  # noqa: E402
import claude_switch  # noqa: E402
claude_switch.desktop_data_dir = lambda: None
L._ide_open = lambda: True  # окно Antigravity «открыто» — смена с перезапуском (настоящую IDE не смотрим)
import history  # noqa: E402
import i18n  # noqa: E402
import storage  # noqa: E402
import tempfile  # noqa: E402
import ui_accounts  # noqa: E402

storage.APPDIR = tempfile.mkdtemp(prefix="ailimits_gui_")  # история пишется во временную папку
import agent_sessions  # noqa: E402
agent_sessions.DATA = os.path.join(storage.APPDIR, "agents")  # сессии агентов — тоже во временной папке
RESET = history._iso(time.time() + 72 * 3600)

SAVED, SWITCHED, IDE_CALLS = [], [], []
STATE = {"week_a": 55.0, "ide_account": "a@example.com", "ide_ready_after": 0, "codex": False}


def rows(week, five, reset=None):
    return [{"name": "Неделя", "used": week, "resets_at": reset}, {"name": "5 часов", "used": five, "resets_at": None}]


def fake_ide_info():
    IDE_CALLS.append(time.time())
    ready = len(IDE_CALLS) > STATE["ide_ready_after"]
    acc = STATE["ide_account"]
    return {"running": True, "email": acc,
            "accounts": {acc: {"rows": rows(STATE["week_a"], 1.0, RESET), "plan": "Pro"}} if ready else {}}


G.load_settings = lambda: {"interval": 300, "warn": 80, "geometry": "500x640+120+80", "lang": "ru"}
G.save_settings = SAVED.append
L.load_accounts = lambda: [{"email": "a@example.com"}, {"email": "b@example.com"}]
L.claude_fetch = lambda profile=None: {"plan": "pro", "limits": rows(30.0 if profile else 10.0, 2.0)}
L.claude_installed = lambda: True
L.codex_installed = lambda: STATE["codex"]  # настоящий вход Codex не читаем; карточку включает отдельный шаг
L.codex_fetch = lambda profile=None: {"plan": "plus", "limits": rows(20.0, 5.0)}
L.stored_ide_account = lambda: STATE["ide_account"]  # запись входа IDE Antigravity — подменена
L.stored_ide_login = lambda: None
L.adopt_ide_account = lambda ignored=(): None
ui_accounts.CL.adopt_current = lambda ignored=(): None
ui_accounts.CX.adopt_current = lambda ignored=(): None
accounts.claude_ide_email = lambda: "me@example.com"  # аккаунты программ — вымышленные
accounts.codex_ide_email = lambda: "cx@example.com"
L.ag_fetch = lambda acc, a=False, l=None: {"plan": "Pro", "models": rows(40.0, 3.0), "credits": None,
                                           "source": "облако"}
L.merge_with_cache = lambda ag: ag
L.local_ide_info = fake_ide_info
L.ide_installed = lambda: True
L.ide_switch_account = lambda email, on_status=None: (SWITCHED.append(email), STATE.update(ide_account=email),
                                                      email)[2]
L.protect_stored_secrets = lambda: 0

# два часа назад у аккаунта a@ было 15 % недельного лимита, сейчас 55 %: 40 % за день -> остатка хватит на 27 часов
# (те же 15 % и 30 ч назад: средний с начала периода — 40 % за 30 ч, медленнее суточного; 30.11.2026)
history.record(None, [("a@example.com", {"models": rows(15.0, 1.0, RESET)})], now=time.time() - 30 * 3600)
history.record(None, [("a@example.com", {"models": rows(15.0, 1.0, RESET)})], now=time.time() - 7200)

import updater  # noqa: E402
updater.check_latest = lambda timeout=12: {
    "current": L.__version__, "latest": L.__version__, "tag": f"v{L.__version__}",
    "available": False, "notes": "Latest test release", "url": updater.RELEASES_URL,
    "asset_url": None, "asset_name": None, "sha256": None, "checked_at": time.time(),
}

root = tk.Tk()
app = G.App(root)


def wait(seconds=0.3, until=None, error="условие не выполнилось за отведённое время"):
    """Шаг проверки: подождать seconds секунд либо до выполнения условия until (иначе — ошибка error)."""
    return seconds, until, error


FAILED = []


def drive(steps):
    """Выполняет шаги проверки внутри основного цикла окна: фоновые потоки программы обращаются
    к окну через root.after, а это работает только при запущенном цикле."""
    def fail():
        FAILED.append(traceback.format_exc())
        root.destroy()

    def advance():
        try:
            seconds, until, error = next(steps)
        except StopIteration:
            return
        except BaseException:
            return fail()
        poll(time.time() + seconds, until, error)

    def poll(end, until, error):
        try:
            if until and until():
                return root.after(10, advance)
            if time.time() >= end:
                if until:
                    raise AssertionError(error)
                return advance()
        except BaseException:
            return fail()
        root.after(20, poll, end, until, error)

    root.after(200, advance)
    root.mainloop()


def widgets(w):
    return 1 + sum(widgets(c) for c in w.winfo_children())


def walk_all(w):
    yield w
    for c in w.winfo_children():
        yield from walk_all(c)


def texts(w):
    out = []
    for c in w.winfo_children():
        try:
            out.append(str(c.cget("text")))
        except tk.TclError:
            pass
        out += texts(c)
    return out


def step(text):
    print("  ok ", text)


def main():
    print("Проверка окна (вымышленные данные)")
    yield wait(10, lambda: not app.loading and app.data, "данные не загрузились")
    info = app.tile_info
    assert app.card_order == ["claude", "a@example.com", "b@example.com"], app.card_order
    assert info["a@example.com"]["res"]["source"] == app.IDE_SRC and info["b@example.com"]["res"]["source"] == "облако"
    assert info["claude"]["title"] == "Claude Code" and info["a@example.com"]["title"] == "a", info  # имена при переходе
    assert app.names() == {"a@example.com": "a", "b@example.com": "b"} and app.s["accounts_v"] == 2
    assert app.cards["a@example.com"].title.cget("text") == "a" and app.cards["b@example.com"].title.cget("text") == "b"
    assert app.status.cget("text").startswith("Обновлено")
    # сохранённые ширина и положение — как есть (1.5.6; раньше при запуске запоминалось «1x1» и окно сужалось);
    # высоту дальше подгоняет autofit, когда меняется высота содержимого
    assert root.geometry().startswith("500x") and root.geometry().endswith("+120+80"), root.geometry()
    assert SAVED and all(not s.get("geometry", "").startswith("1x1") for s in SAVED), [s.get("geometry") for s in SAVED]
    step("плитки программ (Claude Code без имени, Antigravity под именем аккаунта IDE) и добавленный аккаунт;"
         " данные IDE важнее облачных; имена Google-аккаунтов — из email")

    card = " ".join(texts(app.cards["a@example.com"].outer) + texts(app.cards["b@example.com"].outer))
    assert "хватит" not in card and "облако" not in card and "Gemini" not in card, card  # ни прогноза, ни источника
    assert app.fc[("a@example.com", "Неделя")]["line"].startswith("хватит на 1 день 3 часа, до ")
    assert os.path.exists(history.history_file())
    assert getattr(app, "alert_win", None) is None and app.forecast_alerts() == []  # по умолчанию выключены
    app.s["forecast_alerts"] = True
    soon = app.forecast_alerts()
    assert len(soon) == 1 and soon[0][0] == "a", soon
    assert app.forecast_alerts() == []                                   # тот же расчёт — молчим
    key = ("a@example.com", "Неделя")
    at, eta = app.fc_alert_state[key]
    app.fc_alert_state[key] = (at - 7200, eta)
    assert app.forecast_alerts() == []                                   # час прошёл, но расчёт не изменился
    app.fc_alert_state[key] = (at - 600, eta - 7200)
    assert app.forecast_alerts() == []                                   # расчёт изменился, но часа не прошло
    app.fc_alert_state[key] = (at - 7200, eta - 7200)
    assert len(app.forecast_alerts()) == 1                               # и час прошёл, и расчёт изменился
    app.show_alert([], soon)
    yield wait()
    shown = texts(app.alert_win)
    assert "a" in shown and any(t.startswith("до ") for t in shown) and not any("неделя" in t for t in shown), shown
    app.hide_alert()
    app.s["forecast_alerts"] = False
    step("прогноз считается, но в карточках его нет; строки источника нет; всплывающее предупреждение выключено"
         " по умолчанию, не чаще раза в час")

    app.show_history("a@example.com", "Неделя", app.cards["a@example.com"].rows[0].f)
    yield wait()
    win = app.confirm_win
    assert win is not None and any("раньше сброса" in t for t in texts(win))
    yield wait(0.3)
    assert float(win.attributes("-alpha")) > 0.99                       # график проявился плавно и до конца
    cvs = [c for c in win.winfo_children()[0].winfo_children() if isinstance(c, tk.Canvas) and c.find_all()]
    assert cvs
    lines = [i for i in cvs[0].find_all() if cvs[0].type(i) == "line" and cvs[0].itemcget(i, "fill") == G.BLUE]
    wd = max(2, round(2 * app.root.winfo_fpixels("1i") / 96))
    assert lines and {float(cvs[0].itemcget(i, "width")) for i in lines} <= {wd, wd / 2}
    for i in lines:  # тонкие линии — только вертикальные спуски; горизонтальных на нуле нет
        c = cvs[0].coords(i)
        if float(cvs[0].itemcget(i, "width")) == wd / 2:
            assert len(c) == 4 and c[0] == c[2], c
    win.event_generate("<Escape>")
    yield wait()
    assert app.confirm_win is None
    row = app.cards["a@example.com"].rows[0].f
    app.show_history("a@example.com", "Неделя", row)
    yield wait()
    assert app.confirm_win is not None and "a  ·  Неделя" in texts(app.confirm_win.winfo_children()[0])
    app.show_history("a@example.com", "Неделя", row)                     # повторный щелчок по той же строке
    yield wait()
    assert app.confirm_win is None, "график не закрылся повторным щелчком"
    app.show_history("b@example.com", "5 часов", app.cards["b@example.com"].rows[1].f)
    yield wait()
    assert any("Прогноза нет" in t for t in texts(app.confirm_win))
    app.close_confirm()
    # ревью 13.12.2026: закрыли не кнопкой — on_cancel; кнопкой — нет
    cancels = []
    app.confirm(None, "t", "x", lambda: None, on_no=lambda: None, on_cancel=lambda: cancels.append(1))
    yield wait()
    app.confirm_win.event_generate("<Escape>")
    yield wait()
    app.confirm(None, "t", "x", lambda: None, on_cancel=lambda: cancels.append(2))
    yield wait()
    app.confirm_win.event_generate("<Return>")
    yield wait()
    assert cancels == [1] and app.confirm_win is None, cancels
    app._new_busy = True                                                # запуск сессии при закрытом окне сессий
    app._new_after(lambda: None, always=app._new_free)
    yield wait()
    assert app._new_busy is False
    app.show_popup()
    yield wait()
    assert not any("хватит" in t for t in texts(app.popup)), texts(app.popup)
    box = app.popup.winfo_children()[0]
    labels = [w for w in walk_all(box) if isinstance(w, tk.Label)]
    xs = {w.winfo_x() for w in labels if w.cget("text") == "●"}
    assert xs and len(xs) == 1, xs                                      # метки IDE — одна под другой
    # у аккаунта в программе — зелёная точка, как на плитке, без названия программы (владелец 30.11.2026)
    assert all(w.cget("fg") == G.GREEN for w in labels if w.cget("text") == "●")
    assert not {"Antigravity", "Claude", "Codex"} & {w.cget("text") for w in labels}, texts(app.popup)
    right = max(w.winfo_x() + w.winfo_width() for w in labels if w.cget("text").endswith("%"))
    strips = [w for w in box.grid_slaves(column=0) if isinstance(w, tk.Frame) and int(w.grid_info()["row"]) > 1]
    left = min(w.winfo_x() for w in strips)
    assert box.winfo_width() - right == left, (box.winfo_width() - right, left)  # поля справа и слева равны
    app.hide_popup()
    # подсказки у пунктов меню ⚙, кроме «Добавить аккаунт» и «Управление аккаунтами» (владелец 30.11.2026)
    import ui_popups
    app.open_menu()
    yield wait()
    tips = {}
    for w in walk_all(app.menu_win):
        if getattr(w, "tip", None) and isinstance(w, (tk.Frame, tk.Label)):
            name = w.cget("text") if isinstance(w, tk.Label) else " ".join(texts(w))
            tips[name.strip()] = w.tip.text()
    for ru, tip in ui_popups.MENU_TIPS.items():
        if ru == "Переносить сессии Claude":  # только при установленном приложении Claude (здесь его нет)
            continue
        assert any(k.startswith(ru) and v == tip for k, v in tips.items()), (ru, list(tips))
    assert not any(k.startswith(("Добавить аккаунт", "Управление аккаунтами")) for k in tips), list(tips)
    row = next(w for w in walk_all(app.menu_win) if isinstance(w, tk.Frame) and " ".join(texts(w)) == "Поверх всех окон")
    row.tip.enter(None)
    yield wait(1.3)
    assert row.tip.tip and texts(row.tip.tip) == [ui_popups.MENU_TIPS["Поверх всех окон"]]
    row.tip.hide(None)
    app.close_menu()
    step("график расхода по щелчку на строке, повторный щелчок закрывает; в мини-окне трея прогноза нет, у аккаунта "
         "в программе — зелёная точка; подсказки у пунктов меню ⚙")

    cards, count = dict(app.cards), widgets(app.body)
    STATE["week_a"] = 61.0
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert app.cards == cards and widgets(app.body) == count
    assert app.tile_info["a@example.com"]["res"]["models"][0]["used"] == 61.0
    assert "61%" in " ".join(texts(app.cards["a@example.com"].outer))
    step("обновление на месте: карточки и число виджетов прежние, значение новое")

    # сервер ответил 429: прежние данные остаются, запросы этой части — на паузе; данных нет — короткая строка
    calls, real_cf = [], L.claude_fetch

    def limited(profile=None):
        calls.append(profile)
        err = RuntimeError("HTTP 429: Rate limited. Please try again later.")
        err.code, err.retry_after = 429, 0
        raise err
    before = " ".join(texts(app.cards["claude"].outer))
    L.claude_fetch = limited
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert calls and " ".join(texts(app.cards["claude"].outer)) == before, texts(app.cards["claude"].outer)
    assert app.rate_pause[("ide", "claude")] > time.time() + 200
    n = len(calls)
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert len(calls) == n                                               # пауза: сервер не спрашиваем
    app.parts[("ide", "claude")], app.rate_pause = None, {}
    app.refresh()
    yield wait(10, lambda: not app.loading)
    t429 = " ".join(texts(app.cards["claude"].outer))
    assert "временно ограничил запросы" in t429 and "{" not in t429, t429
    L.claude_fetch, app.rate_pause = real_cf, {}
    app.refresh()
    yield wait(10, lambda: not app.loading and "%" in " ".join(texts(app.cards["claude"].outer)), "Claude не вернулся")
    step("сервер ответил 429: прежние данные остаются, пауза запросов; без данных — короткая строка вместо JSON")

    # нет связи (1.5.6): прежние данные остаются — бледные, значок OFFLINE; данных нет — OFFLINE и короткий текст
    def offline(profile=None):
        raise L.Offline("сеть: [Errno 11001] getaddrinfo failed")
    cc = app.cards["claude"]
    L.claude_fetch = offline
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert cc.badge.cget("text") == "OFFLINE" and cc.badge.winfo_ismapped() and cc.badge.cget("fg") == G.YELLOW
    assert "%" in " ".join(texts(cc.outer)) and "getaddrinfo" not in " ".join(texts(cc.outer))
    assert cc.rows[0].pct.cget("fg") != G.color_for(cc.rows[0].bar.used, app.warn)  # прежние данные — бледные
    app.show_popup()
    yield wait()
    assert "OFFLINE" in texts(app.popup) and "ошибка" not in texts(app.popup), texts(app.popup)
    app.hide_popup()
    app.parts[("ide", "claude")] = None
    app.refresh()
    yield wait(10, lambda: not app.loading)
    tx = " ".join(texts(cc.outer))
    assert cc.badge.cget("text") == "OFFLINE" and "Нет связи с сервером" in tx and "getaddrinfo" not in tx, tx
    L.claude_fetch = real_cf
    app.refresh()
    yield wait(10, lambda: not app.loading and "%" in " ".join(texts(cc.outer)), "Claude не вернулся")
    assert cc.badge.cget("text") != "OFFLINE"
    step("нет связи: значок OFFLINE, прежние данные бледные; без данных — «Нет связи с сервером»")

    # тонкая полоса прокрутки (1.5.6): видна, только когда карточки не помещаются; в правом поле, карточки не сдвигает
    sb = app.scrollbar
    app.fit_height()                                                     # окно по содержимому — полосы нет
    yield wait(0.4)
    geo = root.geometry()
    assert not sb.shown and not sb.winfo_ismapped(), (app.cv.yview(), geo)
    widths = {k: c.outer.winfo_width() for k, c in app.cards.items()}
    root.geometry(f"{root.winfo_width()}x260")
    yield wait(0.4)
    assert sb.shown and sb.winfo_ismapped() and sb.winfo_width() <= 8, (sb.shown, sb.winfo_width(), root.geometry(), root.minsize(), app.cv.yview(), root.state(), root.winfo_screenheight())
    right = max(c.outer.winfo_rootx() + c.outer.winfo_width() for c in app.cards.values())
    assert sb.winfo_rootx() >= right, (sb.winfo_rootx(), right)                # в поле справа от карточек
    assert {k: c.outer.winfo_width() for k, c in app.cards.items()} == widths   # карточки не сузились
    top, size, h = sb._thumb()
    sb.event_generate("<ButtonPress-1>", x=3, y=int(top + size / 2))         # тянем ползунок вниз
    sb.event_generate("<B1-Motion>", x=3, y=int(top + size / 2 + 60))
    sb.event_generate("<ButtonRelease-1>", x=3, y=int(top + size / 2 + 60))
    yield wait(0.2)
    assert app.cv.yview()[0] > 0, app.cv.yview()
    sb.event_generate("<ButtonPress-1>", x=3, y=1)                            # щелчок по дорожке выше — вверх
    sb.event_generate("<ButtonRelease-1>", x=3, y=1)
    yield wait(0.2)
    assert app.cv.yview()[0] == 0, app.cv.yview()
    root.geometry(geo)
    app.fit_height()
    yield wait(0.4)
    assert not sb.shown and not sb.winfo_ismapped()
    step("полоса прокрутки: тонкая, только когда карточки не помещаются, в правом поле; тянется и листает")

    # размер и положение окна (1.5.6): сохраняются после перемещения и изменения размера; в две колонки окно не
    # уже двух карточек; положение за пределами мониторов — на экран
    n0 = len(SAVED)
    root.geometry(f"{root.winfo_width()}x{root.winfo_height() - 20}+150+90")
    yield wait(1.0)
    assert len(SAVED) > n0 and SAVED[-1]["geometry"] == root.geometry() and SAVED[-1]["geometry"].endswith("+150+90"),         SAVED[-1].get("geometry")
    k = root.winfo_fpixels("1i") / 96
    app.s["two_columns"] = True
    app.apply_minsize()
    yield wait(0.3)
    assert root.winfo_width() >= round(2 * 440 - 40 * k), root.winfo_width()
    app.s["two_columns"] = False
    app.apply_minsize()
    root.geometry(f"500x{root.winfo_height()}")
    app.layout_cards()
    yield wait(0.3)
    assert root.winfo_width() == 500, root.winfo_width()
    assert app.on_screen("500x600+99999+99999") == "500x600+100+100"
    assert app.on_screen("500x600+150+90") == "500x600+150+90"
    vh = ctypes.windll.user32.GetSystemMetrics(79)
    assert app.on_screen(f"500x{vh + 200}+150+0") == f"500x{vh - 120}+150+0"   # выше экрана — по экрану
    step("окно: размер и положение сохраняются при перемещении; в две колонки не уже двух карточек; вне экрана — на экран")

    real_ag = L.ag_fetch
    L.ag_fetch = lambda acc, a=False, l=None: dict(real_ag(acc, a, l), plan="Antigravity Starter Quota")
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert app.cards["b@example.com"].badge.cget("text") == "FREE", app.cards["b@example.com"].badge.cget("text")
    L.ag_fetch = real_ag
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert app.cards["b@example.com"].badge.cget("text") == "PRO"
    step("бесплатный тариф Google («Antigravity Starter Quota») — значок FREE")

    L.ag_fetch = lambda acc, a=False, l=None: dict(real_ag(acc, a, l), verify=True) if acc["email"] == "b@example.com" \
        else real_ag(acc, a, l)
    app.refresh()
    yield wait(10, lambda: not app.loading)
    cbv = app.cards["b@example.com"]
    assert cbv.badge.cget("text") == "LOGOUT" and cbv.badge.cget("fg") == G.RED, cbv.badge.cget("text")
    assert "Verify your account" in cbv.badge_tip.text
    assert cbv.ide_mode is None and not cbv.ide.winfo_ismapped()       # ни «→ в IDE», ни метки IDE
    assert all(r.bar.color == G.FAINT and r.pct.cget("fg") == G.FAINT for r in cbv.rows if r.bar.used), \
        [(r.bar.color, r.pct.cget("fg")) for r in cbv.rows]
    ca = app.cards["a@example.com"]
    assert ca.badge.cget("fg") == G.ACCENT["google"] and any(r.bar.color != G.FAINT for r in ca.rows if r.bar.used)
    L.ag_fetch = real_ag
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert cbv.badge.cget("text") == "PRO" and cbv.badge.cget("fg") != G.RED and not cbv.badge_tip.text
    step("Google просит подтвердить аккаунт — значок LOGOUT красным, полосы и проценты приглушены; потом — как было")

    app.open_menu()
    yield wait(0.5)
    assert float(app.menu_win.attributes("-alpha")) > 0.99            # проявилось до конца
    items = texts(app.menu_win)
    for need in ("Добавить аккаунт", "Управление аккаунтами", "Сворачивать в трей при закрытии", "Предупреждения по прогнозу", "Язык", "EN", "DE", "FR", "UA", "ZH", "RU",
                 "Открыть папку данных", f"AI Limits {L.__version__}"):
        assert need in items, (need, items)
    assert not any("OAuth" in t for t in items)  # ключи задаются не в окне
    app.open_menu()
    assert app.menu_win is None
    step("меню настроек открывается и закрывается, пункты на месте")

    def seen():
        return " | ".join(texts(root)) + " | " + app.status.cget("text")
    cards = len(app.cards)
    for code, words in (("en", ("Refresh", "Week", "5 hours", "max", "Updated", "→ to Antigravity")),
                        ("de", ("Aktualisieren", "Woche", "5 Stunden", "Aktualisiert", "→ in Antigravity")),
                        ("fr", ("Actualiser", "Semaine", "5 heures", "Mis à jour", "→ vers Antigravity")),
                        ("zh", ("刷新", "每周", "5 小时", "更新于", "→ 用于 Antigravity")),
                        ("uk", ("Оновити", "Тиждень", "5 годин", "макс.", "Оновлено", "→ в Antigravity")),
                        ("ru", ("Обновить", "Неделя", "5 часов", "макс.", "Обновлено"))):
        app.set_lang(code)
        yield wait()
        text = seen()
        for word in words:
            assert word in text, (code, word, text)
        assert len(app.cards) == cards and SAVED[-1]["lang"] == code
        if code != "ru":
            assert "Неделя" not in text and "Обновлено" not in text, (code, text)
            app.open_menu()
            yield wait()
            assert {"en": "Language", "uk": "Мова", "de": "Sprache", "fr": "Langue", "zh": "语言"}[code] in texts(app.menu_win)
            app.close_menu()
            app.show_popup()
            yield wait()
            want = {"en": "week", "uk": "тиждень", "de": "Woche", "fr": "semaine", "zh": "周"}[code]
            assert any(want == t for t in texts(app.popup)), texts(app.popup)
            app.hide_popup()
    # язык — щелчком в открытом меню: окно меню и плитки те же, надписи переведены на месте (1.5.6)
    before = dict(app.cards)
    app.open_menu()
    yield wait()
    win = app.menu_win
    next(w for w in walk_all(win) if isinstance(w, tk.Label) and w.cget("text") == "EN").event_generate("<Button-1>")
    yield wait()
    assert app.menu_win is win and "Language" in texts(win) and "Язык" not in texts(win), texts(win)
    assert all(app.cards[k] is c for k, c in before.items()) and "Week" in seen()
    next(w for w in walk_all(win) if isinstance(w, tk.Label) and w.cget("text") == "RU").event_generate("<Button-1>")
    yield wait()
    assert app.menu_win is win and "Язык" in texts(win) and "Неделя" in seen()
    app.close_menu()
    assert i18n.T("нет такого перевода") == "нет такого перевода"
    step("язык интерфейса: английский, украинский и русский переключаются на лету и сохраняются")

    order_before, card_b = list(app.card_order), app.cards["b@example.com"]
    del IDE_CALLS[:]
    STATE["ide_ready_after"] = 2  # IDE отдаёт лимиты нового аккаунта только с третьего опроса
    app.switch_ide("b@example.com")
    yield wait()
    assert app.confirm_win is not None and "b@example.com" in " ".join(texts(app.confirm_win))
    app.confirm_win.event_generate("<Escape>")
    yield wait()
    assert app.confirm_win is None and not SWITCHED
    app.switch_ide("b@example.com")
    yield wait()
    app.confirm_win.event_generate("<Return>")
    yield wait(5, lambda: SWITCHED == ["b@example.com"])
    yield wait(15, lambda: app._ide_expect is None and not app.loading and not app.ide_switching, "нет данных IDE")
    t_ide = app.tile_info["b@example.com"]
    assert len(IDE_CALLS) == 3 and t_ide["ide"] and t_ide["res"]["source"] == app.IDE_SRC
    assert t_ide["title"] == "b" and not app.tile_info["a@example.com"]["ide"] and "antigravity" not in app.cards
    assert app.card_order == order_before, (order_before, app.card_order)  # плитки на местах, переехала метка IDE
    assert app.cards["b@example.com"] is card_b and card_b.ide_mode == "current" and app.cards["a@example.com"].ide_mode == "switch"
    assert "Antigravity работает под b@example.com" == app.status.cget("text"), app.status.cget("text")
    assert not app.footer.winfo_ismapped()                              # сообщение занимает всю строку
    app.status_sticky = 0
    app.set_status_updated()
    yield wait()
    # сообщение ушло — снова «Обновлено» и «макс.» (в узком окне «макс.» прячется, если не помещается — _fit_header)
    assert not app._status_msg and app._footer_on and app.status.cget("text").startswith("Обновлено")
    app.s["order"], app.collapsed = ["antigravity", "claude", "a@example.com"], {"antigravity"}  # порядок из 1.5.0
    app._last_sig = None
    app.redraw()
    yield wait()
    assert app.card_order == ["b@example.com", "claude", "a@example.com"] and app.collapsed == {"b@example.com"}
    app.s["order"], app.collapsed = [], set()
    app._last_sig = None
    app.redraw()
    yield wait()
    step("смена аккаунта: отмена, подтверждение, повтор опроса до появления данных IDE; плитки остаются на"
         " местах, метка «● IDE» переходит на новый аккаунт; на время сообщения «макс.» скрыто")

    # окно IDE открыто, а входа нет (сервера IDE нет): отдельной плитки нет, у аккаунта записи входа — «→ в IDE»
    L.local_ide_info = lambda: {"running": False, "window": True, "email": None, "accounts": {}}
    app.refresh()
    cb = app.cards["b@example.com"]
    yield wait(10, lambda: not app.loading and cb.ide_mode == "switch", "«● IDE» у IDE без входа")
    assert "antigravity" not in app.cards and cb.ide.cget("text") == "→ в Antigravity"
    assert app.cards["a@example.com"].ide_mode == "switch"
    # сервер новой IDE (ключ скрыт): аккаунт IDE — по записи входа, «● IDE»
    L.local_ide_info = lambda: {"running": False, "window": True, "hidden": True, "email": None, "accounts": {}}
    app.refresh()
    yield wait(10, lambda: not app.loading and cb.ide_mode == "current", "нет «● IDE» при новой IDE")
    assert cb.ide.cget("text") == "● Antigravity" and app.cards["a@example.com"].ide_mode == "switch"
    # аккаунт не в программе — полоса и белые надписи тусклее; в программе — как были
    ca = app.cards["a@example.com"]
    assert ca.quiet and not cb.quiet and cb.strip.cget("bg") == cb.accent and ca.strip.cget("bg") != ca.accent
    assert ca.title.cget("fg") != G.FG and cb.title.cget("fg") == G.FG
    assert ca.rows and ca.rows[0].label.cget("fg") != G.FG and cb.rows[0].label.cget("fg") == G.FG
    assert not app.cards["claude"].quiet                                 # «● Claude Code» — яркая
    assert ca.badge.cget("fg") != G.ACCENT["google"] and cb.badge.cget("fg") == G.ACCENT["google"]
    assert ca.rows[0].pct.cget("fg") != G.color_for(ca.rows[0].bar.used, app.warn)    # проценты и полосы — тоже
    assert ca.rows[0].bar.color == ca.rows[0].pct.cget("fg")
    assert cb.rows[0].pct.cget("fg") == G.color_for(cb.rows[0].bar.used, app.warn)
    L.local_ide_info = lambda: {"running": False, "window": True, "email": None, "accounts": {}}
    STATE["ide_account"] = None                                          # и записи входа нет — ни плитки, ни метки
    app.refresh()
    yield wait(10, lambda: not app.loading and cb.ide_mode == "switch", "метка IDE осталась без записи входа")
    assert "antigravity" not in app.cards
    STATE["ide_account"] = "b@example.com"
    # Antigravity закрыта: у сохранённого аккаунта сразу «● Antigravity» (как у Claude Code и Codex)
    L.local_ide_info = lambda: {"running": False, "window": False, "email": None, "accounts": {}}
    app.refresh()
    yield wait(10, lambda: not app.loading and app.tile_info["b@example.com"]["ide"], "нет записи входа IDE")
    yield wait()
    assert cb.ide_mode == "current" and cb.ide.cget("text") == "● Antigravity" and not cb.quiet, (cb.ide_mode, cb.ide.cget("text"))
    assert "○" not in " ".join(texts(app.body))                         # серой «○ IDE» нет (владелец)
    L.local_ide_info = fake_ide_info
    app.refresh()
    yield wait(10, lambda: not app.loading and app.cards["b@example.com"].ide_mode == "current", "IDE не вернулась")
    assert app.cards["b@example.com"].ide.cget("text") == "● Antigravity"
    step("IDE открыта без входа или закрыта — у аккаунта записи входа «→ в IDE», без лишней плитки и меток")

    app.alerted = set()
    fake = [("claude", {"kind": "claude", "ident": "claude:me@example.com", "title": "Claude Code", "ide": True,
                        "res": {"plan": "pro", "limits": rows(85.0, 2.0)}})]
    app.check_alerts(fake)
    yield wait()
    assert app.alert_win is not None and any("85" in t for t in texts(app.alert_win))
    app.hide_alert()
    app.warn = 0
    fake[0][1]["res"] = {"plan": "pro", "limits": rows(99.0, 2.0)}
    app.check_alerts(fake)
    yield wait()
    assert app.alert_win is None
    step("предупреждение о пороге появляется; при «выкл» — нет")

    if app.tray:
        app.q.put("hover_on")
        yield wait(0.25)
        assert getattr(app, "popup", None) is None, "мини-окно появилось раньше полсекунды"
        yield wait(1, lambda: getattr(app, "popup", None) is not None, "мини-окно не появилось через полсекунды")
        a0 = float(app.popup.attributes("-alpha"))
        yield wait(0.4)
        assert a0 < 1 and float(app.popup.attributes("-alpha")) > 0.99, (a0, app.popup.attributes("-alpha"))
        app.q.put("hover_off")
        yield wait(0.3)
        assert app.popup is None
        app.q.put("hover_on")
        yield wait(0.2)
        app.q.put("hover_off")                                         # мышь ушла раньше полсекунды
        yield wait(1)
        assert app.popup is None, "мини-окно появилось, хотя мышь ушла"
        step("мини-окно трея: через полсекунды наведения, плавно проявляется; мышь ушла раньше — не появляется")

    app.show_tray_menu(400, 400)
    yield wait()
    items = set(texts(app.tray_menu))
    assert {"Обновить", "Выход"} <= items and "Открыть" not in items, items       # окно открыто — «Открыть» нет
    assert not any(i.startswith("Сессии") or i == "Закрыть сессии" for i in items), items  # сессий нет
    app.close_tray_menu()
    assert app.tray_menu is None
    root.iconify()
    yield wait(0.3)
    app.show_tray_menu(400, 400)
    yield wait()
    assert "Открыть" in set(texts(app.tray_menu))                            # свёрнуто — «Открыть» есть
    app.close_tray_menu()
    app.show_window()
    yield wait(0.3)
    step("меню иконки в трее")
    if app.tray:  # из трея окно появляется прозрачным и проявляется — без белого первого кадра (владелец)
        app.to_tray()
        yield wait(0.3)
        app.show_window()
        assert float(root.attributes("-alpha")) == 0.0, root.attributes("-alpha")
        yield wait(0.8)
        assert float(root.attributes("-alpha")) == 1.0 and root.state() == "normal"
        step("окно из трея: появляется прозрачным и плавно проявляется")

    E = types.SimpleNamespace  # событие мыши: нужны только координаты экрана
    cl, ca, cb = (app.cards[k] for k in ("claude", "b@example.com", "a@example.com"))
    tx, ty = cl.outer.winfo_rootx() + 30, cl.outer.winfo_rooty() + 5
    assert cb.strip.winfo_width() >= 12 and str(cb.strip.cget("cursor")) == "fleur"
    cb.strip_hover(True)
    assert cb.strip.cget("bg") != cb.strip_color()                      # наведение на полоску — светлее
    cb.strip_hover(False)
    assert cb.strip.cget("bg") == cb.strip_color()
    bx, by = cb.strip.winfo_rootx() + 5, cb.strip.winfo_rooty() + 20
    app._drag_press(E(x_root=bx, y_root=by), cb)
    app._drag_motion(E(x_root=bx, y_root=by - 3))                       # меньше порога — ещё щелчок
    assert not app._drag["on"] and app.card_order == ["claude", "a@example.com", "b@example.com"]
    y_claude = cl.outer.winfo_y()
    app._drag_motion(E(x_root=tx, y_root=ty))
    assert app.card_order == ["a@example.com", "claude", "b@example.com"], app.card_order
    assert cl.outer.place_info() and "claude" in app._dnd["anim"]       # плитка Claude поехала вниз
    yield wait(0.1)
    mid = cl.outer.winfo_y()
    assert y_claude < mid < app._slot["claude"][1], (y_claude, mid, app._slot["claude"])  # плавно, а не скачком
    app._drag_release(E(x_root=tx, y_root=ty))
    yield wait(1, lambda: app._dnd is None, "плитка не доехала до места")
    assert SAVED[-1]["order"] == ["a@example.com", "claude", "b@example.com"]
    assert [int(app.cards[k].outer.grid_info()["row"]) for k in app.card_order] == [0, 1, 2]
    app.show_popup()
    yield wait()
    t = texts(app.popup)
    assert t.index("a") < t.index("Claude Code") < t.index("b"), t       # мини-окно трея — в том же порядке
    app.hide_popup()
    app.show_accounts()
    yield wait()
    t = [x.strip() for x in texts(app.menu_win)]
    assert t.index("a") < t.index("b"), t                               # «Управление аккаунтами» — тоже
    app.close_menu()
    app.refresh()
    yield wait(10, lambda: not app.loading)
    assert app.card_order == ["a@example.com", "claude", "b@example.com"]
    step("перетаскивание плитки за цветную полоску (плавно): порядок сохраняется, его повторяют мини-окно трея и меню")

    root.geometry(f"+{root.winfo_screenwidth() // 2}+{root.winfo_y()}")  # место слева — окно растёт влево
    yield wait(0.3)
    w0 = root.winfo_width()
    right0 = root.winfo_x() + w0
    frames = []                                                         # каждый размер окна по пути (без моргания)
    bid = root.bind("<Configure>", lambda e: frames.append((e.x, e.width)) if e.widget is root else None, add="+")
    app.toggle_two_columns()
    yield wait(0.5)
    root.unbind("<Configure>", bid)
    assert frames and all(abs(x + w - right0) <= 2 for x, w in frames), ("окно моргнуло: правый край сдвигался", right0, frames)
    assert SAVED[-1]["two_columns"] and root.winfo_width() > w0 * 1.5, (w0, root.winfo_width())
    assert abs(root.winfo_x() + root.winfo_width() - right0) <= 2, "окно в две колонки расширилось не влево"
    # две колонки — независимые столбцы (владелец 01.12.2026): при первом включении нечётные слева, чётные справа
    fl, fr = app.col_frames
    col = lambda c: str(c.outer.pack_info()["in"])                     # noqa: E731
    assert SAVED[-1]["cols2"] == {"left": ["a@example.com", "b@example.com"], "right": ["claude"]}, SAVED[-1].get("cols2")
    assert col(ca) == col(cb) == str(fl) and col(cl) == str(fr)
    assert cb.outer.winfo_rootx() < cl.outer.winfo_rootx()
    assert all(abs(c.outer.winfo_height() - c.outer.winfo_reqheight()) <= 1 for c in (ca, cb, cl))  # высота — своя
    # (здесь ca — плитка b@example.com, cb — a@example.com) a сверху, b под ней — стопкой, без строк сетки
    assert ca.outer.winfo_y() == cb.outer.winfo_y() + cb.outer.winfo_height() + 12, (
        "столбец не стопкой", cb.outer.winfo_y(), cb.outer.winfo_height(), ca.outer.winfo_y())
    assert app._slots(app.col_layout(save=False))["b@example.com"][1] == ca.outer.winfo_y()  # расчёт мест = раскладка
    assert abs(app.body.winfo_reqheight() - max(fl.winfo_reqheight(), fr.winfo_reqheight())) <= 1  # по длинному
    h_a = ca.outer.winfo_height()
    app.toggle("claude")                                                # свёрнутая не тянет соседнюю
    yield wait(0.3)
    assert cl.outer.winfo_height() < h_a / 2 and ca.outer.winfo_height() == h_a, (cl.outer.winfo_height(), h_a)
    app.toggle("claude")
    yield wait(0.3)
    ax, ay = ca.strip.winfo_rootx() + 5, ca.strip.winfo_rooty() + 20
    app._drag_press(E(x_root=ax, y_root=ay), ca)                        # b — в правый столбец под Claude
    app._drag_motion(E(x_root=cl.outer.winfo_rootx() + 20, y_root=cl.outer.winfo_rooty() + cl.outer.winfo_height() + 5))
    assert app._cols == (["a@example.com"], ["claude", "b@example.com"]), app._cols
    app._drag_release(E(x_root=0, y_root=0))
    yield wait(1, lambda: app._dnd is None, "плитка не доехала до места")
    assert SAVED[-1]["cols2"] == {"left": ["a@example.com"], "right": ["claude", "b@example.com"]}, SAVED[-1]["cols2"]
    assert SAVED[-1]["order"] == ["a@example.com", "claude", "b@example.com"]  # порядок в одну колонку — свой
    assert col(ca) == str(fr) and ca.outer.winfo_y() > cl.outer.winfo_y() and col(cb) == str(fl)
    saved = app.s["cols2"]
    app.s["cols2"] = {"left": ["a@example.com", "b@example.com"], "right": []}  # Claude — «новая» карточка
    assert app.col_layout(save=False) == (["a@example.com", "b@example.com"], ["claude"])  # — в короткий столбец
    app.s["cols2"] = saved
    app.layout_cards()
    yield wait(0.2)
    step("две колонки: независимые столбцы, высота по содержимому, свёрнутая не тянет соседнюю, перетаскивание в "
         "другой столбец, своё расположение, новая — в короткий столбец")
    app._show_menu(False)
    yield wait()
    item = next(w for w in app._menu["box"].winfo_children()
                if "Карточки в две колонки" in texts(w))
    item.winfo_children()[-1].event_generate("<Button-1>")              # галочка в меню — как щелчком
    yield wait(0.5)
    right = app.menu_btn.winfo_rootx() + app.menu_btn.winfo_width()       # ⚙ — крайняя справа (1.7.0)
    assert app.menu_win and abs(app.menu_win.winfo_rootx() + app.menu_win.winfo_width() - right) < 4,         "меню не переехало за кнопкой ⚙"
    # галочка «MCP-сервер» (1.7.0): сервер по ссылке внутри окна; «Скопировать промт» — текст со ссылкой и ключом
    import json as _json
    import socket as _socket
    import urllib.request as _ur
    with _socket.socket() as _s:
        _s.bind(("127.0.0.1", 0))
        app.s["mcp_port"] = _s.getsockname()[1]                         # свободный порт, а не постоянный
    try:
        def mcp_item(text):
            return next(w for w in app._menu["box"].winfo_children() if text in texts(w))
        assert not app.s.get("mcp_server") and getattr(app, "mcp_http", None) is None   # по умолчанию выключен
        copy_btn = app._menu["copy_prompt"]
        assert not copy_btn.winfo_ismapped()                               # выключен — кнопки «Скопировать промт» нет
        mcp_item("MCP-сервер").winfo_children()[1].event_generate("<Button-1>")
        yield wait(3, lambda: getattr(app, "mcp_http", None) is not None, "галочка MCP-сервер не запустила сервер")
        assert app.s.get("mcp_server") is True and "запущен" in app.status.cget("text")
        assert app.s["mcp_key"].startswith("dpapi:")                       # ключ в настройках — зашифрован
        req = _ur.Request(app.mcp_http.url, data=b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}',
                          headers={"Content-Type": "application/json"})
        with _ur.urlopen(req, timeout=10) as resp:
            assert _json.loads(resp.read())["result"]["serverInfo"]["name"] == "ai-limits"
        import mcp_server as _M                                            # get_limits: лимиты плиток окна
        lim = _M.LIMITS()
        assert set(lim["accounts"]) == {"a@example.com", "b@example.com", "claude:me@example.com"} and lim["updated"], lim
        assert all(v["state"] == "ok" and "week" in v and "five_hours" in v for v in lim["accounts"].values()), lim
        assert lim["in_program"].get("claude:me@example.com") == "Claude Code"             and set(lim["in_program"].values()) <= {"Antigravity", "Codex", "Claude Code"}, lim["in_program"]
        real_fc = getattr(app, "fc", None)                                 # прогноз окна — в get_limits (01.12.2026)
        app.fc = {("a@example.com", "Неделя"): {"eta": 1796126400, "rate": 1.234, "before_reset": True}}
        try:
            wk = _M.LIMITS()["accounts"]["a@example.com"]["week"]
            assert wk["forecast"] == {"rate_percent_per_hour": 1.23, "runs_out_at": "2026-12-01T12:00:00Z",
                                      "before_reset": True}, wk
            assert "forecast" not in _M.LIMITS()["accounts"]["b@example.com"]["week"]
        finally:
            app.fc = real_fc
        yield wait(0.3)
        copy_btn = app._menu["copy_prompt"]
        assert copy_btn.winfo_ismapped() and copy_btn.master is mcp_item("MCP-сервер")   # в строке чекбокса
        assert copy_btn.winfo_rootx() > mcp_item("MCP-сервер").winfo_children()[1].winfo_rootx()  # справа
        copy_btn.event_generate("<Enter>")
        yield wait(0.1)                                                    # сразу, без задержки (владелец)
        tip = copy_btn.tip.tip
        assert tip and "строку сообщения" in texts(tip)[0], "нет подсказки у «Скопировать промт»"
        alpha = float(tip.attributes("-alpha"))
        assert alpha < 1.0, f"подсказка не проявляется плавно (alpha {alpha})"
        yield wait(0.4)
        assert float(tip.attributes("-alpha")) > alpha, "подсказка не проявилась"
        copy_btn.event_generate("<Leave>")
        copy_btn.event_generate("<Button-1>")
        yield wait(0.5)
        clip = root.clipboard_get()
        assert app.mcp_http.url in clip and "claude mcp add" in clip, clip[:200]
        mcp_item("MCP-сервер").winfo_children()[1].event_generate("<Button-1>")
        yield wait(3, lambda: getattr(app, "mcp_http", None) is None, "галочка MCP-сервер не остановила сервер")
        assert app.s.get("mcp_server") is False and "остановлен" in app.status.cget("text")
        yield wait(0.2)
        assert not app._menu["copy_prompt"].winfo_ismapped()               # выключили — кнопка исчезла
        app._menu_toggle("manage", True)                                    # подсказки у кнопок аккаунтов (1.7.0)
        yield wait(0.5)
        for _ in range(3):  # список аккаунтов могли пересобрать после обновления данных — тогда ✎ уже другая
            pen = next(w for w in walk_all(app.menu_win) if isinstance(w, tk.Label) and w.cget("text") == "✎")
            pen.event_generate("<Enter>")
            yield wait(1.3)
            if pen.winfo_exists():
                break
        tips = [w for w in walk_all(pen) if isinstance(w, tk.Toplevel)]
        assert tips and "Переименовать" in texts(tips[0])[0], "нет подсказки у ✎"
        pen.event_generate("<Leave>")
    finally:
        app.stop_mcp()
        app.status_sticky = 0  # сообщение о MCP — не мешать следующим шагам
        app.set_status_updated()
    # окно «Сессии агентов» (1.7.0): значок на плитке, кнопка в шапке, лента, разрешение, сообщение владельца
    import agent_hub
    hub = agent_hub.HUB
    sid = "20261128-120000-aaaa"
    info = {"id": sid, "email": "a@example.com", "name": "Alpha", "kind": "acp", "owner": "Claude Code",
            "title": "Проверка окна", "started": "2026-11-28 12:00:00", "agy_model": ["--model", "gemini-4-neon"],
            "config": {"model": "gemini-4-neon", "thought_level": "medium", "mode": "plan"},
            "spec": {"cwd": "D:\\Work", "skills": ["s1"], "mcp": [], "plugins": [], "allow": ["command(git)"],
                     "mode": "plan"}}
    os.makedirs(os.path.join(agent_sessions.DATA, "sessions", sid), exist_ok=True)
    sess = agent_hub.AcpSession(hub, info)
    sess.events = [{"t": "12:00:01", "kind": "user", "text": "Сделай отчёт", "who": "Claude Code"},
                   {"t": "12:00:02", "kind": "thought", "text": "думаю", "done": True},
                   {"t": "12:00:03", "kind": "tool", "text": "Remove-Item x", "status": None},
                   {"t": "12:00:03", "kind": "permission", "text": "Remove-Item x", "decision": None}]
    sess.state = "permission"
    sess.pending = {"rid": 1, "tool": {"kind": "execute"}, "options": [], "title": "Remove-Item x"}
    calls = []

    def fake_answer(allow, who):
        calls.append(("answer", allow, who))
        sess.pending, sess.state = None, "working"
        hub._notify(sess)

    def fake_send(text, who):
        calls.append(("send", text, who))
        sess.events.append({"t": "12:01:00", "kind": "user", "text": text, "who": who})
        hub._notify(sess)
    sess.answer, sess.send = fake_answer, fake_send
    hub.sessions[sid], hub.loaded = sess, True
    app.update_session_badges()
    card = app.cards["a@example.com"]
    assert [m.cget("text") for m in card.sess_marks] == ["1"], "нет значка сессии на плитке"
    assert app.sessions_btn.cget("text") == "Сессии · 1", app.sessions_btn.cget("text")
    # шапка (владелец 28.11.2026): слева направо «Сессии», «Обновить», ⚙
    assert app.sessions_btn.winfo_rootx() < app.refresh_btn.winfo_rootx() < app.menu_btn.winfo_rootx()
    assert not app.cards["b@example.com"].sess_marks                     # у другого аккаунта значков нет
    yield wait(0.3)                                                    # значок показан на экране
    # номера — на боковой полоске, размера прежних значков, без рамки, сдвинуты на 3 px вправо (владелец)
    mk = card.sess_marks[0]
    probe = tk.Label(root, text="1", font=card.MARK_FONT, padx=card.MARK_PADX, pady=0)
    assert (mk.winfo_width(), mk.winfo_height()) == (probe.winfo_reqwidth(), probe.winfo_reqheight()), \
        (mk.winfo_width(), mk.winfo_height(), probe.winfo_reqwidth(), probe.winfo_reqheight())
    probe.destroy()
    assert str(mk.place_info()["in"]) == str(card.strip) and int(mk.cget("highlightthickness")) == 0
    left = mk.winfo_rootx() - card.strip.winfo_rootx()
    right = mk.winfo_rootx() + mk.winfo_width() - card.strip.winfo_rootx() - card.strip.winfo_width()
    assert abs((left + right) - 2 * card.MARK_SHIFT) <= 1, (left, right)     # на 3 px правее середины
    assert card.frame.winfo_rootx() <= mk.winfo_rootx(), "слева квадратик обрезан"
    assert mk.winfo_rooty() - card.strip.winfo_rooty() <= 10                 # сверху полоски
    card.set_sessions([(1, "s1", "idle"), (2, "s2", "working")])
    yield wait(0.2)
    m1, m2 = card.sess_marks
    assert 2 <= m2.winfo_rooty() - (m1.winfo_rooty() + m1.winfo_height()) <= 4, "зазор между квадратиками"
    assert (m1.cget("bg"), m2.cget("bg")) == (G.MUTED, G.GREEN) and m1.cget("fg") == m2.cget("fg") == G.BG  # залиты
    for state, color in (("starting", G.GREEN), ("suspended", G.MUTED), ("error", G.RED), ("permission", G.YELLOW)):
        card.set_sessions([(1, "s1", state)])
        yield wait(0.1)
        assert card.sess_marks[0].cget("bg") == color, (state, card.sess_marks[0].cget("bg"))
    card.set_sessions([(1, "s1", "idle"), (2, "s2", "working")])
    yield wait(0.1)
    app.toggle("a@example.com")                                              # свёрнутая: 4 сессии не помещаются — число
    yield wait(0.4)
    assert set(card.outer.grid_info()["sticky"]) == set("new"), card.outer.grid_info()["sticky"]  # не тянется под соседнюю
    card.set_sessions([(1, "s1", "idle"), (2, "s2", "working"), (3, "s3", "permission"), (4, "s4", "idle")])
    yield wait(0.3)
    assert [m.cget("text") for m in card.sess_marks] == ["4"], ([m.cget("text") for m in card.sess_marks], card.strip.winfo_height())
    assert card.sess_marks[0].cget("bg") == G.YELLOW                        # одна ждёт разрешения — жёлтый
    card.set_sessions([(1, "s1", "idle"), (2, "s2", "idle"), (3, "s3", "idle"), (4, "s4", "idle")])
    yield wait(0.3)
    cnt = card.sess_marks[0]
    assert cnt.cget("text") == "4" and cnt.cget("bg") == G.MUTED and cnt.cget("fg") == G.BG  # число — на сером
    app.toggle("a@example.com")
    yield wait(0.4)
    assert set(card.outer.grid_info()["sticky"]) == set("nsew")
    card.set_sessions([(1, "s1", "idle"), (2, "s2", "idle"), (3, "s3", "idle"), (4, "s4", "idle")])
    yield wait(0.3)
    assert [m.cget("text") for m in card.sess_marks] == ["1", "2", "3", "4"], card.strip.winfo_height()  # развёрнутая
    card._sess_items = None
    app.update_session_badges()
    yield wait(0.3)
    sess_errors = []
    root.report_callback_exception = lambda *a: sess_errors.append(a[1])
    card.sess_marks[0].event_generate("<Button-1>")                      # щелчок по значку — окно на этой сессии
    yield wait(0.5)
    assert app.sessions_win is not None, [repr(e) for e in sess_errors][-3:]
    yield wait(1, lambda: app.sessions_win is not None and app.sessions_win.winfo_ismapped(), "окно сессий не открылось")
    win = app.sessions_win
    assert app._sess_sel == sid
    lent = app._sess_text.get("1.0", "end")
    assert "Сделай отчёт" in lent and "Remove-Item x" in lent and "Claude Code" in lent, lent
    assert app._sess_perm.winfo_ismapped() and "Remove-Item x" in app._sess_perm_lb.cget("text")
    # «Разрешить» и «Отклонить» — кнопки столбиком справа, как «Отправить»; прокрутка ленты — тонкая, своя
    ab, rb = app._sess_allow_btn, app._sess_reject_btn
    assert ab.winfo_rootx() == rb.winfo_rootx() and ab.winfo_rooty() < rb.winfo_rooty()
    assert ab.winfo_rootx() > app._sess_perm_lb.winfo_rootx() and ab.cget("bg") != app._sess_perm.cget("bg")
    assert not [w for w in walk_all(win) if isinstance(w, tk.Scrollbar)], "системная полоса прокрутки"
    assert any(type(w).__name__ == "ThinScrollbar" for w in walk_all(win))
    import ui_sessions
    long_cmd = "\n".join(f"line {i}" for i in range(20))
    short = ui_sessions.short_request(long_cmd)
    assert short.count("\n") == ui_sessions.PERM_LINES and short.endswith("…"), short
    assert "Alpha · 1" in app._sess_rows[sid]["name"].cget("text") and "ждёт разрешения" in app._sess_rows[sid]["st"].cget("text")
    # шапка (владелец 01.12.2026): название; «агент · модель · уровень · режим ▾» синим, папка, аккаунт; строка 3 —
    # только непустое (навыки 1, правила 1, MCP нет)
    assert app._sess_title.cget("text") == "Проверка окна", app._sess_title.cget("text")
    # ссылки: модель · уровень · режим ▾ — синим, папка — жёлтым; агент и аккаунт — справа, не ссылкой
    assert app._sess_cfg_lb.cget("text") == "gemini-4-neon · medium  ·  План — без изменений ▾", app._sess_cfg_lb.cget("text")
    assert app._sess_cfg_lb.cget("fg") == G.BLUE and app._sess_cfg_lb.cget("cursor") == "hand2"
    assert app._sess_dir_lb.cget("text") == "📁 Work" and app._sess_dir_lb.cget("fg") == G.YELLOW
    who = app._sess_who_lb
    assert who.cget("text") == "agy  ·  Alpha · 1" and who.cget("fg") == G.MUTED and who.cget("cursor") != "hand2", who.cget("text")
    assert app._sess_dir_lb.winfo_rootx() > app._sess_cfg_lb.winfo_rootx()
    assert abs(who.winfo_rootx() + who.winfo_width() - (app._sess_text.winfo_rootx() + app._sess_text.winfo_width())) <= 2
    assert app._sess_chips.winfo_height() <= who.winfo_reqheight() + 2      # шапка не выше одной строки
    ex = app._sess_extra.cget("text")
    assert app._sess_extra.winfo_ismapped() and "навыки: 1" in ex and "MCP" not in ex and "разрешено без вопроса: 1" in ex, ex
    assert "command(git)" in app._sess_extra_tip() and "s1" in app._sess_extra_tip()
    assert "состояние" not in ex and "запустил" not in ex
    assert [b.cget("text") for b in (app._sess_close_btn,) if b.winfo_manager()] == ["Закрыть"]  # было «Закрыть сессию»
    assert app._sess_cancel_btn.winfo_manager() and app._sess_cancel_btn.winfo_rootx() < app._sess_close_btn.winfo_rootx()
    assert not app._sess_resume_btn.winfo_manager() and not app._sess_delete_btn.winfo_manager()
    # копирование из ленты и вставка в поле — по коду клавиши (любая раскладка), контекстное меню (владелец)
    app._sess_text.tag_add("sel", "1.0", "end-1c")
    root.clipboard_clear()
    app._sess_text._edit_key(types.SimpleNamespace(state=4, keycode=67))  # Ctrl + клавиша C
    assert "Сделай отчёт" in root.clipboard_get(), "Ctrl+C из ленты не скопировал"
    root.clipboard_clear()
    root.clipboard_append("вставка из буфера")
    app._sess_input._edit_key(types.SimpleNamespace(state=4, keycode=86))  # Ctrl + клавиша V
    assert app._sess_input.get("1.0", "end").strip() == "вставка из буфера", "Ctrl+V в поле ввода не вставил"
    app._sess_input.delete("1.0", "end")
    assert "<Button-3>" in app._sess_input.bind() and "<Button-3>" in app._sess_text.bind(), "нет контекстного меню"
    # меню правой кнопки — своё окно как меню трея; недоступные пункты серые и не реагируют (владелец)
    app._sess_text.tag_remove("sel", "1.0", "end")
    pm = app._sess_text._edit_popup(types.SimpleNamespace(x_root=200, y_root=200))
    items = {w.cget("text"): w for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text")}
    assert list(items) == ["Копировать", "Цитировать", "Выделить всё"], list(items)
    assert pm.cget("bg") == __import__("ui_theme").LINE                        # рамка — как у меню трея
    for name in ("Копировать", "Цитировать"):                                  # нет выделения — недоступны
        w = items[name]
        assert w.cget("fg") == __import__("ui_theme").FAINT and not w.bind("<Enter>") and not w.bind("<ButtonRelease-1>")
    assert items["Выделить всё"].bind("<ButtonRelease-1>")
    pm.destroy()
    # «Цитировать» — только в меню правой кнопки ленты (владелец 01.12.2026): вставляет выделенное цитатой
    assert not [w for w in walk_all(win) if isinstance(w, tk.Label) and w.cget("text") == "Цитировать"]
    app._sess_text.tag_add("sel", "1.0", "end-1c")
    app._sess_quote()
    q = app._sess_input.get("1.0", "end")
    assert q.startswith("> ") and "> Сделай отчёт" in q and q.endswith("\n\n") and not q.endswith("\n\n\n"), repr(q)
    assert app._sess_text.cget("inactiveselectbackground") == app._sess_text.cget("selectbackground")  # видно без фокуса
    app._sess_input.delete("1.0", "end")
    app._sess_text.tag_remove("sel", "1.0", "end")
    # Markdown в ответе агента (владелец 01.12.2026): заголовок, жирный, код в строке, список, блок кода с «Копировать»
    sess.events.append({"t": "12:00:03", "kind": "agent", "text": "## Итог\nСделано **всё** и `ok`.\n- пункт [док](https://example.com)\n```python\nprint(1)\n```"})
    hub._notify(sess)
    yield wait(0.4)
    tx = app._sess_text
    def tagged(tag):
        r = tx.tag_ranges(tag)
        return "".join(tx.get(r[k], r[k + 1]) for k in range(0, len(r), 2))
    lent = tx.get("1.0", "end")
    assert "## " not in lent and "**" not in lent and "```" not in lent, lent
    assert "Итог" in tagged("md_h2") and tagged("md_b") == "всё" and "ok" in tagged("md_code"), (tagged("md_b"), tagged("md_code"))
    assert "• пункт" in lent and tagged("md_link") == "док" and tagged("md_pre").strip() == "print(1)"
    cp = [t_ for t_ in tx.tag_names() if t_.startswith("md_cp")]
    assert cp and "Копировать" in tagged(cp[0]), cp
    root.clipboard_clear()
    ui_feed_ = __import__("ui_feed")
    ui_feed_._copy_block(tx, cp[0])
    assert root.clipboard_get() == "print(1)" and app._sess_status.cget("text") == "Код скопирован"
    assert app._sess_status.winfo_manager() == "place"                    # сообщение — поверх ленты, места не занимает
    assert tx.index(tx.tag_ranges(cp[0])[0]) > tx.index(tx.tag_ranges("md_pre")[0])  # «Копировать» — под кодом
    assert tx.tag_names()[-1] == "sel" or list(tx.tag_names()).index("sel") > list(tx.tag_names()).index("md_pre")
    app._sess_say("")
    assert tx.tk.call(tx._w, "tag", "bind", cp[0], "<Button-1>"), "у «Копировать» нет щелчка"
    # вывод удачной команды свёрнут, щелчок по строке команды — развернуть
    sess.events.append({"t": "12:00:03", "kind": "tool", "text": "git status", "status": "completed", "exit": 0,
                        "output": "On branch main"})
    hub._notify(sess)
    yield wait(0.4)
    n_ev = len(sess.events) - 1
    assert str(tx.tag_cget(f"fo{n_ev}", "elide")) in ("1", "true"), "вывод удачной команды не свёрнут"
    assert tx.get(*tx.tag_ranges(f"fa{n_ev}")) == "▸"
    app._sess_feed.toggle(n_ev)
    assert str(tx.tag_cget(f"fo{n_ev}", "elide")) in ("0", "false") and tx.get(*tx.tag_ranges(f"fa{n_ev}")) == "▾"
    app._sess_feed.toggle(n_ev)
    assert str(tx.tag_cget(f"fo{n_ev}", "elide")) in ("1", "true")
    # файлы: 📎 и перетаскивание из Проводника — пути в поле ввода (владелец 01.12.2026)
    import tkinter.filedialog as fd_
    real_ask = fd_.askopenfilenames
    fd_.askopenfilenames = lambda **kw: ("C:\\x\\a.txt", "C:\\x\\b c.png")
    try:
        app._sess_attach_btn.event_generate("<Button-1>")
    finally:
        fd_.askopenfilenames = real_ask
    assert app._sess_input.get("1.0", "end-1c") == "C:\\x\\a.txt\nC:\\x\\b c.png\n", repr(app._sess_input.get("1.0", "end-1c"))
    assert "Добавлено файлов: 2" in app._sess_status.cget("text")
    app._sess_input.delete("1.0", "end")
    if os.name == "nt":                                                   # настоящий WM_DROPFILES в поле ввода
        from ctypes import wintypes
        k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
        k32.GlobalAlloc.restype = ctypes.c_void_p
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalLock.argtypes = k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        names = "D:\\drop\\one.txt\0D:\\drop\\two.log\0\0".encode("utf-16-le")
        head_ = (20).to_bytes(4, "little") + bytes(12) + (1).to_bytes(4, "little")  # pFiles, pt, fNC, fWide
        h = k32.GlobalAlloc(0x42, len(head_) + len(names))
        ctypes.memmove(k32.GlobalLock(h), head_ + names, len(head_) + len(names))
        k32.GlobalUnlock(h)
        u32.PostMessageW(app._sess_input.winfo_id(), 0x0233, h, 0)
        yield wait(1, lambda: "two.log" in app._sess_input.get("1.0", "end"), "перетащенные файлы не попали в поле")
        assert app._sess_input.get("1.0", "end-1c") == "D:\\drop\\one.txt\nD:\\drop\\two.log\n"
        app._sess_input.delete("1.0", "end")
    # итог команды в ленте: ✕ код N и вывод красным
    sess.events.append({"t": "12:00:04", "kind": "tool", "text": "Get-Item nope", "status": "completed", "exit": 1,
                        "output": "Get-Item : Cannot find path"})
    hub._notify(sess)
    yield wait(0.4)
    lent = app._sess_text.get("1.0", "end")
    assert "✕ код 1" in lent and "Cannot find path" in lent, lent
    bad = app._sess_text.tag_ranges("out_bad")
    assert bad and "Cannot find path" in app._sess_text.get(bad[0], bad[1])
    assert str(app._sess_text.tag_cget(f"fo{len(sess.events) - 1}", "elide")) in ("0", "false")  # неудачная — развёрнута
    allow_btn = next(w for w in walk_all(app._sess_perm) if isinstance(w, tk.Label) and w.cget("text") == "Разрешить")
    allow_btn.event_generate("<Button-1>")
    yield wait(2, lambda: ("answer", True, "владелец") in calls and not app._sess_perm.winfo_ismapped(),
               "«Разрешить» не дошло до сессии")
    app._sess_input.insert("1.0", "Поправь вывод")
    binds = app._sess_input.bind()                                      # Enter — отправить, Shift+Enter — строка
    assert "<Key-Return>" in binds and "<Shift-Key-Return>" in binds, binds
    assert app._sess_send_btn.cget("text") == "➤" and app._sess_send_btn.cget("bg") == G.BLUE
    ab_, sb_ = app._sess_attach_btn, app._sess_send_btn                  # 📎 над ➤, одной ширины
    assert ab_.winfo_rootx() == sb_.winfo_rootx() and ab_.winfo_rooty() < sb_.winfo_rooty() and ab_.winfo_width() == sb_.winfo_width()
    assert app._sess_send_btn.winfo_width() < 80, app._sess_send_btn.winfo_width()  # компактный значок
    app._sess_input.focus_force()
    app._sess_input.mark_set("insert", "end")
    app._sess_input.event_generate("<Shift-Return>")
    assert app._sess_input.get("1.0", "end-1c") == "Поправь вывод\n", repr(app._sess_input.get("1.0", "end-1c"))
    app._sess_input.delete("end-2c", "end")
    app._sess_input.event_generate("<Return>")
    yield wait(2, lambda: ("send", "Поправь вывод", "владелец") in calls and "Поправь вывод" in app._sess_text.get("1.0", "end"),
               "сообщение владельца не отправилось")
    assert app._sess_input.get("1.0", "end").strip() == ""
    # меню правой кнопки у сессии в списке (владелец 29.11.2026)
    assert "<Button-3>" in app._sess_rows[sid]["title"].bind()
    row_ = app._sess_rows[sid]                                            # агент и модель с уровнем (владелец, 1.7.2)
    assert row_["agent"].cget("text") == "agy" and row_["model"].cget("text") == "gemini-4-neon · medium ▾" \
        and row_["model"].cget("fg") == G.BLUE,         (row_["agent"].cget("text"), row_["model"].cget("text"))
    assert row_["agent"].winfo_rooty() == row_["model"].winfo_rooty() > row_["title"].winfo_rooty()  # своей строкой
    assert row_["agent"].winfo_rootx() < row_["model"].winfo_rootx()
    pm = app._sess_menu(sid, 200, 200)
    items = {w.cget("text"): w for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text")}
    assert list(items) == ["Прервать сессию", "Закрыть сессию", "Возобновить", "Разрешить", "Отклонить",
                           "Модель и режим…", "Перенести на аккаунт…", "Переименовать", "Новая такая же…", "Рабочая папка", "Скопировать ID", "Удалить"], list(items)
    on = {k for k, w in items.items() if w.bind("<ButtonRelease-1>")}
    want = {"Прервать сессию", "Закрыть сессию", "Модель и режим…", "Переименовать", "Новая такая же…",
            "Скопировать ID", "Удалить"}
    # «Перенести на аккаунт…» — серый, пока агент ждёт разрешения (работает)
    if os.path.isdir("D:\\Work"):
        want.add("Рабочая папка")
    assert on == want, on
    assert all(getattr(w, "tip", None) for w in items.values()), "у пунктов нет подсказок"
    assert float(pm.attributes("-alpha")) < 1.0, "меню не проявляется плавно"
    # наведение — прямо через подсказку: меню держит захват мыши, и Tk сразу шлёт <Leave> (мыши над пунктом нет)
    items["Скопировать ID"].tip.enter(None)
    yield wait(0.5)
    assert items["Скопировать ID"].tip.tip is None
    yield wait(0.8)
    assert pm.winfo_exists(), "меню закрылось само"
    assert items["Скопировать ID"].tip.tip and "оркестратор" in texts(items["Скопировать ID"].tip.tip)[0]
    items["Скопировать ID"].event_generate("<ButtonRelease-1>")
    yield wait(0.2)
    assert not pm.winfo_exists() and root.clipboard_get() == sid, "ID не скопирован"
    # выбор модели, уровня и режима щелчком по строке «модель · уровень» (владелец 30.11.2026)
    agent_hub.save_models("a@example.com", {"models": [
        {"model": "gemini-4-neon", "name": "Gemini 4 Neon", "levels": ["low", "medium", "high"]},
        {"model": "gemini-4-carbon", "name": "Gemini 4 Carbon", "levels": ["low", "medium"]}], "modes": []})
    mrow = app._sess_rows[sid]["model"]
    assert mrow.cget("cursor") == "hand2"
    mrow.event_generate("<Button-1>")
    yield wait(0.3)
    pm = app._sess_list._popup
    labels = [w.cget("text") for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text")]
    assert labels[0] == "Модель" and "✓  Gemini 4 Neon" in labels and "Уровень размышлений" in labels         and "✓  medium" in labels and "Режим" in labels and "✓  План — без изменений" in labels, labels
    assert not pm.grab_current(), pm.grab_current()  # меню не держит захват — крестик окна сессий работает
    next(w for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text") == "     Gemini 4 Carbon")         .event_generate("<ButtonRelease-1>")
    yield wait(3, lambda: sess.spec.get("model") == "gemini-4-carbon", "модель из меню не сменилась")
    yield wait(0.5)
    assert sess.cfg_dirty == {"model"} and "gemini-4-carbon" in app._sess_rows[sid]["model"].cget("text"),         app._sess_rows[sid]["model"].cget("text")
    assert "Сохранено" in app._sess_status.cget("text"), app._sess_status.cget("text")
    assert "gemini-4-carbon" in app._sess_cfg_lb.cget("text"), app._sess_cfg_lb.cget("text")  # шапка — нынешняя модель
    ent = app._sess_rename(sid, head=True)                                 # переименование в шапке
    assert ent and ent.winfo_manager() and not app._sess_title.winfo_manager()
    ent.delete(0, "end")
    ent.insert(0, "Из шапки")
    ent._done(True)
    yield wait(0.4)
    assert sess.info["title"] == "Из шапки" and app._sess_title.cget("text") == "Из шапки" and app._sess_title.winfo_manager()
    assert "<Double-Button-1>" in app._sess_title.bind()
    sess.info["title"] = "Проверка окна"
    ent = app._sess_rename(sid)
    assert ent.get() == "Проверка окна"
    ent.delete(0, "end")
    ent.insert(0, "Отчёт по сборке")
    ent._done(True)
    yield wait(0.4)
    assert sess.info["title"] == "Отчёт по сборке" and app._sess_rows[sid]["title"].cget("text") == "Отчёт по сборке"
    assert app._sess_rows[sid]["title"].winfo_ismapped() and not ent.winfo_exists()
    ent = app._sess_rename(sid)
    ent.insert(0, "лишнее")
    ent._done(False)                                                     # Esc — без изменений
    assert sess.info["title"] == "Отчёт по сборке"
    # длинное название — «…» по ширине, целиком в подсказке; список и шапку не раздвигает (владелец 02.12.2026)
    long_t = "Очень длинное название сессии, которое не помещается ни в список, ни в шапку окна сессий целиком"
    list_w = app._sess_list_cv.winfo_width()
    sess.info["title"] = long_t
    app._sess_list_render()
    app._sess_view_render()
    yield wait(0.5)
    for lb in (app._sess_rows[sid]["title"], app._sess_title):
        assert lb.cget("text").endswith("…") and lb._full_text == long_t, (lb.cget("text"), lb._full_text)
        assert lb.winfo_reqwidth() <= lb.winfo_width() + 2, (lb.winfo_reqwidth(), lb.winfo_width())
    assert app._sess_list_cv.winfo_width() == list_w
    sess.info["title"] = "Отчёт по сборке"
    app._sess_list_render()
    app._sess_view_render()
    yield wait(0.4)
    assert app._sess_title.cget("text") == "Отчёт по сборке" and app._sess_title._full_text is None
    # «Удалить» (владелец 29.11.2026): подтверждение; агент работает — с предупреждением
    deleted, real_delete = [], hub.delete
    hub.delete = lambda s_id, who="владелец": deleted.append((s_id, who))
    sess.state = "working"
    app.delete_session(sid)
    yield wait(0.3)
    assert app.confirm_win is not None and "Удалить сессию?" in texts(app.confirm_win), "нет подтверждения удаления"
    warn = getattr(app.confirm_win, "_warn", None)
    assert warn and "работает" in warn.cget("text") and warn.cget("fg") == __import__("ui_theme").YELLOW, "нет предупреждения"
    assert any("Отчёт по сборке" in t for t in texts(app.confirm_win))
    app.confirm_win.event_generate("<Escape>")
    yield wait(0.3)
    assert app.confirm_win is None and not deleted, "Esc удалил сессию"
    sess.state = "idle"
    app.delete_session(sid)
    yield wait(0.3)
    assert app.confirm_win is not None and getattr(app.confirm_win, "_warn", None) is None, "лишнее предупреждение"
    app.confirm_win.event_generate("<Return>")
    yield wait(1, lambda: deleted == [(sid, "владелец")], "«Удалить» не дошло до сессий")
    # через само меню правой кнопки (владелец 30.11.2026: подтверждение мелькало и пропадало — фокус после
    # закрытия меню уходил окну сессий)
    pm = app._sess_menu(sid, 200, 200)
    yield wait(0.3)
    [w for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text") == "Удалить"][0].event_generate("<ButtonRelease-1>")
    yield wait(1.2)
    assert app.confirm_win is not None and app.confirm_win.winfo_exists(), "подтверждение из меню исчезло само"
    app.confirm_win.event_generate("<Escape>")
    yield wait(0.3)
    assert app.confirm_win is None
    hub.delete = real_delete
    assert app._sess_count_lb.cget("text") == "Сессии 1" and app._sess_close_all_btn.winfo_ismapped()
    app.show_tray_menu(400, 400)
    yield wait()
    items = texts(app.tray_menu)
    assert "Сессии · 1" in items and "Закрыть сессии" in items, items
    closed = []
    sess.close = lambda who: closed.append(who)
    sess.state = "working"
    [w for w in walk_all(app.tray_menu) if isinstance(w, tk.Label) and w.cget("text") == "Закрыть сессии"][0]         .event_generate("<Button-1>")                                       # из меню трея — подтверждение не мелькает
    yield wait(1.2)
    assert app.tray_menu is None and app.confirm_win is not None and app.confirm_win.winfo_exists(),         "подтверждение из меню трея исчезло само"
    app.confirm_win.event_generate("<Escape>")
    yield wait(0.3)
    assert app.confirm_win is None and not closed
    app._sess_close_all_btn.event_generate("<Button-1>")                    # агент работает — сначала подтверждение
    yield wait(0.3)
    assert app.confirm_win is not None and "Закрыть все сессии?" in texts(app.confirm_win), "нет подтверждения"
    assert not closed
    app.confirm_win.event_generate("<Return>")
    yield wait(1, lambda: closed == ["владелец"], "«Закрыть все» не закрыло сессию")
    sess.state = "idle"
    closed.clear()
    app.close_all_sessions(near=(400, 400))                                 # никто не работает — без вопроса
    yield wait(1, lambda: closed == ["владелец"], "«Закрыть все» без подтверждения не сработало")
    assert app.confirm_win is None
    del sess.close
    sess.state = "closed"                                                   # закрытая — в свёрнутую группу (01.12.2026)
    app.s["sessions_closed_open"] = False
    hub._notify(sess)
    yield wait(0.5)
    assert sid not in app._sess_rows and app._sess_sel is None, list(app._sess_rows)
    assert app._sess_title.cget("text") == "Сессия не выбрана" and app._sess_count_lb.cget("text") == "Сессии"
    # нет сессии — поле ввода, 📎 и ➤ неактивны (владелец 01.12.2026)
    assert app._sess_input.cget("state") == "disabled" and app._sess_send_btn.cget("fg") == G.FAINT
    assert app._sess_attach_btn.cget("cursor") == "arrow" and app._sess_send_btn.cget("bg") != G.BLUE
    sent_before = len(calls)
    app._sess_send_btn.event_generate("<Button-1>")
    yield wait(0.2)
    assert len(calls) == sent_before
    # правая кнопка на группе «Закрытые» — «Удалить все закрытые» с подтверждением
    pm = app._sess_closed_menu(300, 300)
    yield wait(0.3)
    item = [w for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text") == "Удалить все закрытые"]
    assert item, texts(pm)
    deleted, real_delete = [], hub.delete
    hub.delete = lambda s_id, who="владелец": deleted.append((s_id, who))
    item[0].event_generate("<ButtonRelease-1>")
    yield wait(1.0)
    assert app.confirm_win is not None and "Удалить все закрытые сессии?" in texts(app.confirm_win)
    app.confirm_win.event_generate("<Return>")
    yield wait(1, lambda: deleted == [(sid, "владелец")], "«Удалить все закрытые» не дошло до сессий")
    hub.delete = real_delete
    assert not app._sess_close_all_btn.winfo_manager() and not app._sess_cancel_btn.winfo_manager()
    assert app._sess_closed_hdr.winfo_ismapped() and app._sess_closed_hdr.cget("text") == "▸  Закрытые (1)"
    app._sess_closed_hdr.event_generate("<Button-1>")                       # раскрыть группу
    yield wait(0.3)
    assert sid in app._sess_rows and app._sess_closed_hdr.cget("text") == "▾  Закрытые (1)"
    assert app._sess_rows[sid]["row"].winfo_rooty() > app._sess_closed_hdr.winfo_rooty()
    app._sess_select(sid)
    yield wait(0.3)
    shown = [b.cget("text") for b in (app._sess_resume_btn, app._sess_delete_btn, app._sess_close_btn,
                                      app._sess_cancel_btn) if b.winfo_manager()]
    assert shown == ["Возобновить", "Удалить"], shown
    assert app._sess_rows[sid]["name"].cget("fg") == G.FAINT
    assert app._sess_input.cget("state") == "normal"                       # в закрытую можно написать — продолжится
    app._sess_closed_hdr.event_generate("<Button-1>")                       # свернуть — выбор снимается
    yield wait(0.3)
    assert sid not in app._sess_rows and app._sess_sel is None
    sess.state = "idle"
    hub._notify(sess)
    yield wait(0.5)
    assert sid in app._sess_rows and app._sess_sel == sid
    # «Новая сессия» владельцем (03.12.2026, вариант А): кнопка слева, форма на месте ленты, запуск заданием
    import mcp_server
    started, real_start, real_accs = [], mcp_server.owner_start, mcp_server._accounts
    mcp_server.owner_start = lambda args, prompt=None: started.append((dict(args), prompt)) or sess
    mcp_server._accounts = lambda: [
        {"kind": "google", "key": "a@example.com", "email": "a@example.com", "name": "Alpha", "mcp": True,
         "refresh_token": "x"},
        {"kind": "claude", "key": "claude:me@example.com", "email": "me@example.com", "name": "Claude Me", "mcp": False}]
    workdir = agent_sessions.DATA
    try:
        app.s["new_session"] = {"account": "a@example.com", "cwd": workdir, "mode": "plan"}
        app._new = None
        assert app._new_btn.winfo_ismapped() and app._new_btn.cget("text") == "+  Новая сессия"
        app._new_btn.event_generate("<Button-1>")
        yield wait(0.4)
        assert app._new_open and app._new_form.winfo_ismapped(), "форма новой сессии не открылась"
        assert not app._sess_body.winfo_ismapped() and not app._sess_head.winfo_ismapped(), "лента не скрылась"
        assert app._new_row is not None and app._new_row.winfo_ismapped(), "нет строки «Новая сессия» в списке"
        assert app._new_row.winfo_rooty() < app._sess_rows[sid]["row"].winfo_rooty(), "строка новой — не сверху"
        assert app._sess_rows[sid]["row"].cget("bg") == __import__("ui_theme").CARD, "выбранная сессия осталась подсвеченной"
        assert app._sess_input.cget("state") == "normal"
        ft = texts(app._new_form)
        assert "Новая сессия" in ft and "Alpha ▾" in ft and workdir + " ▾" in ft, ft
        assert any(x.startswith("agy · ") and x.endswith("План — без изменений ▾") for x in ft), ft
        acc_lb = [w for w in walk_all(app._new_form) if isinstance(w, tk.Label) and w.cget("text") == "Alpha ▾"][0]
        pm = app._new_accounts_menu(acc_lb)
        yield wait(0.3)
        pt = texts(pm)
        assert "Alpha" in pt and "Claude Me" in pt and "Google" in pt and "Claude" in pt, pt
        assert "● Claude Code · вне MCP" in pt, pt                         # программа и исключение из MCP — обе
        pm.destroy()
        app._new_toggle_more()                                              # «Ещё» — навыки, разрешения, …
        yield wait(0.3)
        ft = texts(app._new_form)
        assert "Навыки" in ft and "Разрешено" in ft and "Где работать" in ft and "Заготовка" in ft, ft
        # прокрутка формы (владелец 13.12.2026): в низком окне поле задания и ➤ на месте, форма прокручивается
        old_geo = app.sessions_win.geometry()
        app.sessions_win.geometry("980x480")
        yield wait(0.5)
        sw = app.sessions_win
        inp_bottom = app._sess_input.winfo_rooty() + app._sess_input.winfo_height()
        assert app._sess_input.winfo_ismapped() and inp_bottom <= sw.winfo_rooty() + sw.winfo_height() + 2, \
            "поле задания ушло за край окна"
        first, last = app._new_cv.yview()
        assert last - first < 0.999, (first, last)                          # форма не помещается — прокрутка
        app._new_cv.yview_moveto(1.0)
        yield wait(0.2)
        assert app._new_cv.yview()[1] > 0.999
        app._new_cv.yview_moveto(0.0)
        sw.geometry(old_geo)
        yield wait(0.4)
        app._new_w["allow"].insert(0, "command(git *); read_file(D:\\Work)")
        app._sess_input.delete("1.0", "end")
        app._sess_do_send()                                                 # без задания — не запускается
        yield wait(0.3)
        assert not started and "Напишите задание" in app._sess_status.cget("text"), app._sess_status.cget("text")
        assert app._sess_status.winfo_ismapped(), "сообщение формы не видно"
        app._sess_input.insert("1.0", "Проверь сборку и доложи")
        app._sess_do_send()
        yield wait(1, lambda: started and not app._new_open, "новая сессия не запустилась")
        args, prompt = started[0]
        assert prompt == "Проверь сборку и доложи" and args["account"] == "a@example.com", started
        assert args["mode"] == "plan" and args["cwd"] == workdir and args["title"] == "Проверь сборку и доложи", args
        assert args["allow"] == ["command(git *)", "read_file(D:\\Work)"] and args["workspace"] == "folder", args
        assert "plugins" not in args and "skills" not in args, args                 # пустые списки не передаются
        assert app._sess_sel == sid and app._sess_body.winfo_ismapped() and app._new_row is None
        assert app._sess_input.get("1.0", "end").strip() == "", "задание осталось в поле ввода"
        assert app.s["new_session"]["cwd"] == workdir and app.s["new_session_dirs"][0] == workdir
        assert app._new is None
        # «Новая такая же…» в меню сессии — форма с её набором
        pm = app._sess_menu(sid, 200, 200)
        yield wait(0.3)
        [w for w in walk_all(pm) if isinstance(w, tk.Label) and w.cget("text") == "Новая такая же…"][0] \
            .event_generate("<ButtonRelease-1>")
        yield wait(0.4)
        d = app._new
        assert app._new_open and d["skills"] == ["s1"] and d["allow"] == "command(git)" and d["more"], d
        assert d["account"] == "a@example.com" and d["cwd"] == "D:\\Work", d
        app._sess_select(sid)                                               # другая сессия — форма закрывается
        yield wait(0.3)
        assert not app._new_open and app._new is not None and app._sess_body.winfo_ismapped()
        app.new_session()                                                   # черновик остался
        yield wait(0.3)
        assert app._new_open and app._new["skills"] == ["s1"]
        [w for w in walk_all(app._new_form) if isinstance(w, tk.Label) and w.cget("text") == "Отмена"][0] \
            .event_generate("<Button-1>")
        yield wait(0.3)
        assert app._new is None and not app._new_open and app._sess_body.winfo_ismapped()
        assert app._new_row is None and app._sess_rows[sid]["row"].cget("bg") == __import__("ui_theme").CARD_HI
    finally:
        mcp_server.owner_start, mcp_server._accounts = real_start, real_accs
    app.close_sessions()
    assert app.sessions_win is None and not win.winfo_exists()
    # «mcp» слева от Google-аккаунта в «Управлении аккаунтами» — исключить из MCP и вернуть (владелец)
    app._show_menu(False)
    app._menu_toggle("manage", True)
    yield wait(0.5)
    marks = [w for w in walk_all(app.menu_win) if getattr(w, "_mcp_key", None) == "a@example.com"]
    assert len(marks) == 1 and isinstance(marks[0], tk.Canvas), "нет значка mcp у Google-аккаунта"
    cl_marks = [w for w in walk_all(app.menu_win) if getattr(w, "_mcp_key", None) == "claude:me@example.com"]
    assert len(cl_marks) == 1, "нет значка mcp у аккаунта Claude Code (1.7.2: сессии Claude Code через MCP)"
    cl_marks[0].event_generate("<Button-1>")
    assert app.s.get("mcp_off") == ["claude:me@example.com"]
    cl_marks[0].event_generate("<Button-1>")
    assert app.s.get("mcp_off") == []
    assert marks[0].itemcget(marks[0]._label, "text") == "mcp"                 # чекбокс и под ним «mcp» (30.11.2026)
    ui_theme_ = __import__("ui_theme")
    mk = marks[0]
    pen = next(w for w in mk.master.winfo_children() if isinstance(w, tk.Label) and w.cget("text") == "✎")
    w_on, h_on = mk.winfo_width(), mk.winfo_height()
    box_ = lambda: (mk.itemcget(mk._rect, "fill"), mk.itemcget(mk._tick, "state"))  # noqa: E731
    tip_ = lambda: mk.tip.text() if callable(mk.tip.text) else mk.tip.text  # noqa: E731
    assert not app.s.get("mcp_server") and not mk._live and box_()[0] not in (ui_theme_.BLUE, ui_theme_.CARD_HI)         and box_()[1] == "normal" and "MCP-сервер выключен" in tip_()       # сервер выключен — приглушён, подсказка о нём
    app.s["mcp_server"] = True                                          # галочка «MCP-сервер» (без запуска сервера)
    app._menu_sync()
    assert mk._live and "MCP-сервер выключен" not in tip_()               # сервер включён — ярко, сразу
    assert box_() == (ui_theme_.BLUE, "normal")                               # отмечен — синий квадрат с галочкой
    assert mk.winfo_width() < mk.winfo_height(), (mk.winfo_width(), mk.winfo_height())  # узкий: квадрат и «mcp» под ним
    assert abs((mk.winfo_rooty() + h_on / 2) - (pen.winfo_rooty() + pen.winfo_height() / 2)) <= 2, \
        (h_on, pen.winfo_height(), mk.winfo_rooty(), pen.winfo_rooty())       # посередине строки, как ✎
    assert mk.bbox(mk._label)[1] >= mk.bbox(mk._rect)[3] - 1, (mk.bbox(mk._label), mk.bbox(mk._rect))  # «mcp» не налезает
    name_box = next(c for c in mk.master.winfo_children() if isinstance(c, tk.Frame) and c is not mk)
    x_title = name_box.winfo_rootx()                                    # рамка с именем и email
    mk.event_generate("<Button-1>")
    yield wait(0.2)
    assert app.s.get("mcp_off") == ["a@example.com"] and box_() == (ui_theme_.CARD_HI, "hidden")  # пустой квадрат
    assert mk.winfo_width() == w_on and mk.winfo_height() == h_on               # размер не меняется
    assert name_box.winfo_rootx() == x_title                             # имя не сдвинулось
    mk.event_generate("<Button-1>")
    assert app.s.get("mcp_off") == [] and box_() == (ui_theme_.BLUE, "normal")
    app.s["mcp_server"] = False
    app._menu_sync()
    mk.event_generate("<Button-1>")                                     # приглушённый щёлкается — выбор запоминается
    assert app.s.get("mcp_off") == ["a@example.com"] and not mk._live and box_()[1] == "hidden"
    mk.event_generate("<Button-1>")
    assert app.s.get("mcp_off") == []
    app._menu_toggle("manage", False)                                   # меню остаётся открытым — дальше его шаги
    yield wait(0.4)
    del hub.sessions[sid]
    app.update_session_badges()
    assert not card.sess_marks and app.sessions_btn.cget("text") == "Сессии"

    def chip(text):
        return next(w for w in walk_all(app.menu_win) if isinstance(w, tk.Label) and w.cget("text") == text)
    errors = []
    app.root.report_callback_exception = lambda *a: errors.append(a[1])
    old, win = app.warn, app.menu_win
    on = __import__("ui_theme").BLUE                                    # выбранный порог — синий
    chip("90%").event_generate("<Button-1>")                            # при загруженных данных (22.11.2026:
    yield wait(0.3)                                                     # render(*data) падал, меню не обновлялось)
    assert app.warn == 90 and chip("90%").cget("bg") == on and chip("80%").cget("bg") != on, errors
    chip("80%").event_generate("<Button-1>")
    yield wait(0.3)
    assert app.warn == 80 and chip("80%").cget("bg") == on and chip("90%").cget("bg") != on and not errors, errors
    assert app.menu_win is win and len(win.winfo_children()) == 1        # то же окно, без мерцания (1.5.6)
    # «Поверх всех окон» — меню остаётся над окном программы (1.5.6, владелец: уходило на задний план)
    u32 = ctypes.windll.user32

    def menu_above():
        top, h = int(app.menu_win.wm_frame(), 16), u32.GetWindow(int(root.wm_frame(), 16), 3)  # GW_HWNDPREV
        while h:
            if h == top:
                return True
            h = u32.GetWindow(h, 3)
        return False
    was_top = bool(root.attributes("-topmost"))
    for _ in range(2):
        next(w for w in walk_all(win) if isinstance(w, tk.Label) and w.cget("text") == "Поверх всех окон"
             ).event_generate("<Button-1>")
        yield wait(0.3)
        assert app.menu_win is win and menu_above(), ("меню ушло под окно", root.attributes("-topmost"))
    assert bool(root.attributes("-topmost")) == was_top
    app.warn = old
    app.close_menu()
    assert not SAVED[-1]["two_columns"] and abs(root.winfo_width() - w0) < 4, (w0, root.winfo_width())
    assert abs(root.winfo_x() + root.winfo_width() - right0) <= 2, "окно в одну колонку сузилось не вправо"
    assert {int(app.cards[k].outer.grid_info()["column"]) for k in app.card_order} == {0}
    app.s["order"] = []
    app.render(app.data)
    yield wait()
    assert app.card_order == ["claude", "a@example.com", "b@example.com"]
    step("две колонки: окно расширяется, возврат в одну колонку — прежний порядок; меню ⚙ следует за кнопкой")

    cl.title.event_generate("<ButtonPress-1>")                         # щелчок по названию не сворачивает
    cl.title.event_generate("<ButtonRelease-1>")
    yield wait()
    assert "claude" not in app.collapsed
    assert cl.arrow.winfo_reqheight() <= cl.title.winfo_reqheight()     # стрелка не выше названия: строка прежняя
    assert cl.arrow.winfo_reqwidth() > cl.arrow.winfo_reqheight() * 0.9 and cl.arrow.cget("text") == "▼"
    app.autofit()                                                       # окно — по содержимому (шапка в одну строку)
    yield wait(0.3)
    h0 = root.winfo_height()
    cl.arrow.event_generate("<Button-1>")
    yield wait(0.5)
    assert "claude" in app.collapsed
    assert root.winfo_height() < h0 - 40, (h0, root.winfo_height())     # окно подогналось под свёрнутую плитку
    cl.arrow.event_generate("<Button-1>")
    yield wait(0.5)
    assert "claude" not in app.collapsed and abs(root.winfo_height() - h0) < 4, (h0, root.winfo_height())
    cl.arrow.event_generate("<Button-1>")
    yield wait()
    assert "claude" in app.collapsed and SAVED and "claude" in SAVED[-1]["collapsed"]
    assert cl.summary.cget("text") == "90%", cl.summary.cget("text")    # свёрнутая: остаток недели, без «макс»
    app.toggle("a@example.com")
    yield wait()
    week_b = next(m["used"] for m in app.tile_info["a@example.com"]["res"]["models"] if m["name"] == "Неделя")
    assert cb.summary.cget("text") == f"{100 - week_b:.0f}%", (cb.summary.cget("text"), week_b)
    cb.full_title = "very-long-address-for-a-narrow-card@example.com"
    cb.fit_title()
    yield wait()
    assert cb.title.cget("text").endswith("…") and cb.head.winfo_reqwidth() <= cb.head.winfo_width() + 2,         (cb.title.cget("text"), cb.head.winfo_reqwidth(), cb.head.winfo_width())  # «→ в IDE» не обрезается
    cb.full_title = "a"
    cb.fit_title()
    app.toggle("a@example.com")
    app.toggle("claude")
    yield wait()
    step("свёрнутая плитка: остаток недельного лимита без «макс»; длинный email укорачивается, кнопка видна")

    status = app.status.cget("text")
    assert status.startswith("Обновлено") and "авто" not in status, status
    # шапка в одну строку (1.7.1, владелец): «AI Limits», две строки «Обновлено» над «макс.», кнопки; места мало —
    # прячется «AI Limits», затем то, что не влезает; кнопки всегда целиком, высота шапки не меняется
    w_keep, h_keep = root.winfo_width(), root.winfo_height()
    root.geometry(f"{w_keep + 400}x{h_keep}")
    yield wait(0.4)
    hdr_h = app.hdr.winfo_height()
    assert app._hdr_state == (True, True, True, 0), app._hdr_state
    assert app.status_row.master is app.hdr and app.footer.master is app.status_row and app.footer.winfo_ismapped()
    assert (app.hdr_title.winfo_rootx() < app.status.winfo_rootx() < app.sessions_btn.winfo_rootx()
            < app.refresh_btn.winfo_rootx() < app.menu_btn.winfo_rootx())
    assert app.footer.winfo_rootx() == app.status.winfo_rootx()               # «макс.» — под «Обновлено»
    assert app.footer.winfo_rooty() >= app.status.winfo_rooty() + app.status.winfo_height() - 1
    assert app.hdr_title.cget("text") == "AI Limits"
    seen = []
    for width in range(w_keep + 400, 300, -40):
        root.geometry(f"{width}x{h_keep}")
        yield wait(0.15)
        seen.append(app._hdr_state)
        for b in (app.sessions_btn, app.refresh_btn, app.menu_btn):
            assert b.winfo_width() >= b.winfo_reqwidth(), (width, b.cget("text"))   # кнопка не сжата
        assert app.menu_btn.winfo_rootx() + app.menu_btn.winfo_width() <= app.hdr.winfo_rootx() + app.hdr.winfo_width() + 1
        assert abs(app.hdr.winfo_height() - hdr_h) <= 1, (width, app.hdr.winfo_height(), hdr_h)
        assert (app.hdr_title.cget("text") == "AI Limits") == app._hdr_state[0]
    order = [s for i, s in enumerate(seen) if i == 0 or s != seen[i - 1]]
    assert order[0][:3] == (True, True, True) and order[1][:3] == (False, True, True), order  # первой — «AI Limits»
    assert any(not s[1] or not s[2] for s in order), order
    # сообщение — в две строки на месте «Обновлено» и «макс.»; длинное — обрезается, целиком в подсказке
    root.geometry(f"{w_keep + 400}x{h_keep}")
    yield wait(0.3)
    app.say("Antigravity работает под очень-длинный-адрес-для-проверки-переноса@example.com — "
            "можно продолжать работу в программе", G.GREEN)
    yield wait(0.2)
    assert not app.footer.winfo_ismapped() and app.status.winfo_ismapped()
    assert int(app.status.cget("height")) == 2 and int(str(app.status.cget("wraplength"))) > 0
    assert abs(app.hdr.winfo_height() - hdr_h) <= 1
    for width in (w_keep + 400, w_keep):
        root.geometry(f"{width}x{h_keep}")
        yield wait(0.2)
        assert app.status.winfo_rootx() + app.status.winfo_width() <= app.sessions_btn.winfo_rootx(), width
    app.status_sticky = 0
    app.set_status_updated()
    yield wait(0.2)
    assert app.footer.winfo_ismapped() or not app._hdr_state[2]
    assert int(app.status.cget("height")) == 0
    root.geometry(f"{w_keep}x{h_keep}")
    yield wait(0.4)
    labels = app.footer.winfo_children()
    assert "→" not in [w.cget("text") for w in labels] and len(labels) == 3
    assert labels[0].cget("text") == "макс." and "bold" not in str(labels[1].cget("font"))
    assert "bold" in str(labels[-1].cget("font")) and labels[-1].cget("text").endswith("%")
    left = {t["title"]: 100 - next(r["used"] for r in (t["res"].get("models") or t["res"].get("limits"))
                                   if r["name"] == "Неделя")
            for _, t in app.data if isinstance(t["res"], dict)}
    top = max(left, key=left.get)
    assert labels[1].cget("text") == top and labels[-1].cget("text") == f"{left[top]:.0f}%", (left, labels[1].cget("text"))
    assert app.tile_info["claude"]["title"] == top and labels[1].cget("fg") == G.ACCENT["claude"]  # не Google — тоже в счёт
    assert L.best_weekly([("x", {"limits": [{"name": "Неделя Opus", "used": 0.0}, {"name": "Неделя", "used": 40.0}]}),
                          ("y", {"models": [{"name": "Неделя", "used": 50.0}]})]) == ("x", 60.0)
    step("строка статуса: «Обновлено ЧЧ:ММ» без автообновления, справа «макс. email N%» без стрелки")

    tip = cb.ide_tip                                                    # «Сделать этот аккаунт текущим в IDE…»
    tip.show(None)
    yield wait()
    right = root.winfo_rootx() + root.winfo_width()
    assert tip.tip.winfo_rootx() + tip.tip.winfo_width() <= right, (tip.tip.winfo_rootx(), tip.tip.winfo_width(), right)
    tip.hide(None)
    step("всплывающая подсказка не выходит за правый край окна")

    if app.tray:
        app._fg_at = time.time()                                        # окно в фокусе -> щелчок по иконке прячет
        app.q.put("toggle")
        yield wait(1, lambda: root.state() == "withdrawn", "окно не ушло в трей")
        app.q.put("toggle")                                             # в трее -> показать
        yield wait(1, lambda: root.state() == "normal", "окно не показалось")
        app._fg_at = 0                                                  # открыто, но не в фокусе -> только фокус
        root.after(0, lambda: None)
        app.q.put("toggle")
        yield wait(0.4)
        assert root.state() == "normal"
        step("щелчок по иконке трея: окно в фокусе — в трей, иначе — показать и дать фокус")
    cmd = autostart.autostart_command()
    assert "--autostart" in cmd and ("limits_gui.pyw" in cmd or getattr(sys, "frozen", False)), cmd
    step("сворачивание карточки сохраняется в настройках; команда автозапуска указывает на окно")

    STATE["codex"] = True
    app.refresh()
    yield wait(10, lambda: not app.loading and "codex" in app.cards, "карточка Codex не появилась")
    card = " ".join(texts(app.cards["codex"].outer))
    assert "Codex" in card and "PLUS" in card and "20%" in card and "5%" in card, card
    assert app.card_order == ["claude", "codex", "a@example.com", "b@example.com"], app.card_order  # программы — первыми
    app.s["order"] = ["a@example.com", "claude", "b@example.com"]         # порядок, сохранённый до появления Codex
    app.render(app.data)
    yield wait()
    assert app.card_order[-1] == "codex", app.card_order                # новая карточка — в конце, как новый аккаунт
    app.s["order"] = []
    app.render(app.data)
    app.show_popup()
    yield wait()
    assert "Codex" in texts(app.popup), texts(app.popup)
    app.hide_popup()
    assert history.series("codex:cx@example.com", "Неделя", 0), "Codex не пишется в историю"
    STATE["codex"] = False
    app.refresh()
    yield wait(10, lambda: not app.loading and "codex" not in app.cards, "карточка Codex не исчезла")
    step("карточка Codex: есть вход Codex — есть карточка (неделя, 5 часов, план), мини-окно и история; нет — нет")

    # переименование прямо в плитке: двойной щелчок по имени, Enter; дубликат — отказ
    ccl = app.cards["claude"]
    assert "<Double-Button-1>" in ccl.title.bind()                       # двойной щелчок по имени привязан
    app.begin_rename("claude")                                          # (Tk не умеет имитировать двойной щелчок)
    yield wait()
    ent = app.rename_entry
    assert ent.winfo_ismapped() and ent.get() == "", ent.get()           # безымянная плитка — поле пустое
    ent.insert(0, "b")
    ent.event_generate("<Return>")
    yield wait()
    assert ent.winfo_exists() and "claude:me@example.com" not in app.names()  # «b» занято — не применилось
    assert any("занято" in x for x in texts(ccl.title.master)), texts(ccl.title.master)
    ent.delete(0, "end")
    ent.insert(0, "  Работа  ")
    ent.event_generate("<Return>")
    yield wait()
    assert not ent.winfo_exists() and app.names()["claude:me@example.com"] == "Работа"
    assert ccl.title.cget("text") == "Работа" and app.tile_info["claude"]["title"] == "Работа"
    assert accounts.name_error("работа", list(app.names().values())) and accounts.name_error("Codex", [])
    # щелчок мышью в любом месте, кроме поля, — выход из ввода (22.11.2026): годное имя сохраняется, негодное — нет
    elsewhere = app.cards["a@example.com"].rows[0].label
    app.begin_rename("claude")
    yield wait()
    ent = app.rename_entry
    ent.event_generate("<Button-1>")                                    # щелчок в само поле — ввод продолжается
    yield wait()
    assert ent.winfo_exists()
    ent.delete(0, "end")
    ent.insert(0, "Дом")
    elsewhere.event_generate("<Button-1>")
    yield wait()
    assert not ent.winfo_exists() and app.names()["claude:me@example.com"] == "Дом", app.names()
    app.begin_rename("claude")
    yield wait()
    ent = app.rename_entry
    ent.delete(0, "end")
    ent.insert(0, "b")                                                  # занято
    ent.event_generate("<Return>")
    yield wait()
    assert ent.winfo_exists()
    elsewhere.event_generate("<Button-1>")                              # щелчок мимо — выход без сохранения
    yield wait()
    assert not ent.winfo_exists() and app.names()["claude:me@example.com"] == "Дом"
    assert not any("занято" in x for x in texts(ccl.title.master)) and ccl.title.winfo_ismapped()
    app.set_name("claude:me@example.com", "Работа")
    yield wait()
    step("переименование двойным щелчком по имени в плитке; дубликат и название программы не применяются; щелчок мимо")

    # «Управление аккаунтами»: раскрывающийся пункт меню ⚙ (как «Добавить аккаунт»), группы по сервисам, имя и email
    app.open_menu()
    yield wait()

    def menu_item(name):
        return next(w for w in app._menu["box"].winfo_children() if name in texts(w))
    assert "Работа" not in texts(app.menu_win)                           # открывается свёрнутым
    win = app.menu_win
    menu_item("Добавить аккаунт").winfo_children()[-1].event_generate("<Button-1>")
    clip = app._menu["sections"]["add"]["clip"]                         # раскрывается плавно (1.5.6)
    yield wait(0.05)
    full = app._menu["sections"]["add"]["inner"].winfo_reqheight()
    assert 1 <= clip.winfo_height() < full, (clip.winfo_height(), full)
    yield wait(0.4)
    assert abs(clip.winfo_height() - full) <= 1 and app.menu_win is win, (clip.winfo_height(), full)
    colors = {w.cget("text").strip(): w.cget("fg") for w in walk_all(app.menu_win)
              if isinstance(w, tk.Label) and w.cget("text").strip() in ("Claude", "ChatGPT", "Google")
              and w.master.master.master is clip}
    assert colors == {"Claude": G.ACCENT["claude"], "ChatGPT": G.ACCENT["chatgpt"], "Google": G.ACCENT["google"]}, colors
    item = menu_item("Управление аккаунтами")
    assert item.winfo_children()[0].cget("text") == "▸"
    item.winfo_children()[-1].event_generate("<Button-1>")
    yield wait(0.4)
    t = texts(app.menu_win)
    for need in ("Управление аккаунтами", "Claude", "ChatGPT", "Google", "Работа", "me@example.com  ·  из программы",
                 "a", "a@example.com", "b", "b@example.com", "Поверх всех окон", "▾"):
        assert need in t, (need, t)
    assert "←" not in t
    assert t.index("Управление аккаунтами") < t.index("Работа") < t.index("a@example.com") < t.index("Поверх всех окон")
    # ✎ дважды подряд (поле ещё открыто, например после «имя занято») — без ошибки, то же поле
    errors = []
    app.root.report_callback_exception = lambda *a: errors.append(a[1])
    def walk(w):
        yield w
        for c in w.winfo_children():
            yield from walk(c)
    pen = next(w for w in walk(app.menu_win) if isinstance(w, tk.Label) and w.cget("text") == "✎")
    pen.event_generate("<Button-1>")
    yield wait()
    first = app.rename_entry
    first.delete(0, "end")
    first.insert(0, "a")                                                  # занято — поле остаётся
    first.event_generate("<Return>")
    yield wait()
    pen.event_generate("<Button-1>")
    yield wait()
    assert not errors, errors
    assert app.rename_entry is first and first.winfo_exists()
    first.event_generate("<Escape>")
    yield wait()
    assert not first.winfo_exists() and "Работа" in texts(app.menu_win), texts(app.menu_win)
    menu_item("Управление аккаунтами").winfo_children()[-1].event_generate("<Button-1>")  # повторный щелчок — свернуть
    yield wait(0.4)
    assert "Работа" not in texts(app.menu_win) and "Добавить аккаунт" in texts(app.menu_win)
    assert app.menu_win is win                                          # всё — в том же окне меню
    # вертикальная прокрутка меню настроек при выходе за нижнюю границу экрана (выше панели задач)
    sb_m = app._menu["sb"]
    cv_m = app._menu["cv"]
    assert not sb_m.shown and not sb_m.winfo_ismapped()
    orig_wa = app._work_area
    by_m = app.menu_btn.winfo_rooty() + app.menu_btn.winfo_height() + 4
    app._work_area = lambda x, y: (0, 0, 1920, by_m + 240)              # экран ниже кнопки ⚙ короче меню
    app._menu_place()
    yield wait(0.3)
    assert sb_m.shown and sb_m.winfo_ismapped() and sb_m.winfo_width() <= 8, (sb_m.shown, sb_m.winfo_width())
    assert app.menu_win.winfo_height() <= 240, app.menu_win.winfo_height()
    assert abs((sb_m.winfo_rootx() + sb_m.winfo_width()) - (app.menu_win.winfo_rootx() + app.menu_win.winfo_width())) <= 6
    main_y0 = app.cv.yview()[0]
    app._wheel(E(widget=app._menu["box"], delta=-120))                  # колесо над меню крутит меню, не главное окно
    yield wait(0.1)
    assert cv_m.yview()[0] > 0 and app.cv.yview()[0] == main_y0, (cv_m.yview(), app.cv.yview())
    sb_m.event_generate("<ButtonPress-1>", x=3, y=1)                    # щелчок по дорожке сверху — возврат вверх
    sb_m.event_generate("<ButtonRelease-1>", x=3, y=1)
    yield wait(0.1)
    assert cv_m.yview()[0] == 0, cv_m.yview()
    app._work_area = orig_wa
    app._menu_place()
    yield wait(0.2)
    assert not sb_m.shown and not sb_m.winfo_ismapped()
    app.close_menu()
    step("«Управление аккаунтами» — раскрывающийся пункт меню ⚙, группы по сервисам, имя и email мелко;"
         " сервисы в «Добавить аккаунт» — их цветами")
    # добавление аккаунтов Claude и ChatGPT (вход программы подменён): совпал с программой — плитка получает имя
    STATE["codex"] = True
    started = []

    def fake_start(kind):
        started.append(kind)
        return {"kind": kind, "dir": f"{kind}-{len(started)}"}

    def fake_finish(p, **k):
        os.makedirs(os.path.join(accounts.profiles_dir(), p["dir"]), exist_ok=True)
        p["email"] = {"chatgpt": "cx@example.com", "claude": "second@example.com"}[p["kind"]]
        return p
    accounts.start_login, accounts.finish_login = fake_start, fake_finish
    real_finish = fake_finish

    def waiting_finish(p, **k):  # вход в браузере ещё не завершён — ждём отмены
        for _ in range(100):
            if p.get("_cancel"):
                raise RuntimeError("отменено")
            time.sleep(0.05)
        return real_finish(p)
    accounts.finish_login = waiting_finish
    app.add_account("chatgpt")
    yield wait()
    assert app.adding and app.cancel_lbl.winfo_ismapped() and "браузере" in app.status.cget("text")
    app.add_account("claude")                                            # новый вход отменяет незавершённый
    yield wait()
    assert app.adding and app._add_profile["kind"] == "claude"
    app.cancel_lbl.event_generate("<Button-1>")                         # «Отменить» в строке статуса
    yield wait(1)
    assert not app.adding and not app.cancel_lbl.winfo_ismapped() and app.status.cget("text") == "Вход отменён"
    assert len(accounts.load_profiles()) == 0
    accounts.finish_login = real_finish
    step("вход без окна консоли: «Отменить» в строке статуса, новый «Добавить аккаунт» отменяет незавершённый")
    app.refresh()
    yield wait(10, lambda: not app.loading and "codex" in app.cards, "нет плитки Codex")
    at = app.card_order.index("codex")
    app.add_account("chatgpt")
    yield wait(10, lambda: not app.adding and not app.loading and "codex:cx@example.com" in app.cards,
               "ChatGPT не добавился")
    tcx = app.tile_info["codex:cx@example.com"]
    assert app.names()["codex:cx@example.com"] == "cx" and tcx["title"] == "cx" and tcx["ide"]
    assert tcx["res"]["plan"] and "codex" not in app.cards and "называется" in app.status.cget("text"), \
        (list(app.cards), app.status.cget("text"))
    assert app.card_order.index("codex:cx@example.com") == at, (at, app.card_order)  # на месте плитки Codex
    app.add_account("claude")
    yield wait(10, lambda: not app.adding and not app.loading and "claude:second@example.com" in app.cards,
               "Claude не добавился")
    t2 = app.tile_info["claude:second@example.com"]
    yield wait(0.5)
    assert abs(root.winfo_height() - (app.cv.winfo_rooty() - root.winfo_rooty() + app.body.winfo_reqheight() + 14)) < 4         or root.winfo_height() >= root.winfo_screenheight() - 130, "окно не подогналось под новую плитку"
    assert t2["title"] == "second" and t2["res"]["limits"][0]["used"] == 30.0 and not t2["ide"]
    c3 = app.cards["claude:second@example.com"]
    assert c3.ide_mode == "switch_claude" and c3.ide.cget("text") == "→ в Claude", (c3.ide_mode, c3.ide.cget("text"))
    assert app.cards["claude"].ide_mode == "current_claude"           # недобавленный аккаунт Claude Code
    assert app.cards["claude"].ide.cget("text") == "● Claude Code", app.cards["claude"].ide.cget("text")
    real_cl = ui_accounts.CL.switch
    got = []
    ui_accounts.CL.switch = lambda p, on_status=None: got.append(p["email"]) or {
        "email": p["email"], "kept": {"kind": "claude", "email": "me@example.com", "dir": "claude-me"}, "created": True}
    real_ddir = ui_accounts.CL.desktop_data_dir                         # установлено приложение Claude for Windows
    ui_accounts.CL.desktop_data_dir = lambda: storage.APPDIR
    real_dw, real_dp = ui_accounts.CL.desktop_window, ui_accounts.CL.desktop_pids
    for win, pids, want, no in ((True, [1], "закроется вместе со всеми окнами и сессиями Claude Code", None),
                                (False, [1], "работает в фоне", "закрыто"),
                                (False, [], "закрыто — сменится только вход", "закроется")):
        ui_accounts.CL.desktop_window, ui_accounts.CL.desktop_pids = (lambda w=win: w), (lambda p=pids: p)
        c3.ide.event_generate("<Button-1>")
        yield wait()
        ws = texts(app.confirm_win)
        assert any(want in x for x in ws), (want, ws)                  # окно / в трее / закрыто — свой текст
        assert not no or not any(no in x for x in ws), (no, ws)
        note = getattr(app.confirm_win, "_note", None)                  # о первом входе — заметной строкой
        assert note and "ещё не входил" in note.cget("text") and note.cget("fg") == G.YELLOW, ws
        assert "11" in str(note.cget("font")), note.cget("font")          # крупнее текста (9)
        app.confirm_win.event_generate("<Escape>")
        yield wait()
    # список сессий прежнего аккаунта приложения: «Перенести все», отмеченные по умолчанию, архивная — серым;
    # совпадение у цели — «Пропустить»; в смену уходит перенос отмеченных (01.12.2026)
    sbase = os.path.join(storage.APPDIR, "sess_test")
    s_src, s_dst = os.path.join(sbase, "a"), os.path.join(sbase, "b")
    os.makedirs(s_src, exist_ok=True)
    os.makedirs(s_dst, exist_ok=True)
    for sid, title, last, arch in (("local_s1", "Первая", 3000, False), ("local_s2", "Вторая", 2000, False),
                                   ("local_s3", "Старая", 1000, True)):
        with open(os.path.join(s_src, sid + ".json"), "w", encoding="utf-8") as f:
            json.dump({"title": title, "lastActivityAt": last, "isArchived": arch}, f)
    with open(os.path.join(s_src, "local_s4.json"), "w", encoding="utf-8") as f:  # боковой чат «Первой»
        json.dump({"title": "Боковой", "lastActivityAt": 900,
                   "spawnedFrom": {"sessionId": "local_s1", "sideSession": True}}, f)
    with open(os.path.join(s_dst, "local_s4.json"), "w", encoding="utf-8") as f:  # боковой уже у цели — без вопроса
        json.dump({"title": "Боковой-b"}, f)
    fork_t = "Форк «Первой» с очень длинным названием, которое не должно раздвигать окно переноса"
    for fold in (s_src, s_dst):  # форк «Первой» (свой разговор): своя галочка, у цели — спросить (владелец 02.12.2026)
        with open(os.path.join(fold, "local_s5.json"), "w", encoding="utf-8") as f:
            json.dump({"title": fork_t, "lastActivityAt": 950 if fold == s_src else 100,
                       "spawnedFrom": {"sessionId": "local_s1", "sideSession": True, "userFork": True}}, f)
    with open(os.path.join(s_dst, "local_s2.json"), "w", encoding="utf-8") as f:
        json.dump({"title": "Вторая-b", "lastActivityAt": 500}, f)
    real_af, real_pf = app._claude_app_folder, ui_accounts.DS.profile_folder
    app._claude_app_folder = lambda: (s_src, None)
    ui_accounts.DS.profile_folder = lambda p, d=None: s_dst
    ui_accounts.CL.desktop_window, ui_accounts.CL.desktop_pids = (lambda: False), (lambda: [])
    tgot, got_switch = [], ui_accounts.CL.switch
    ui_accounts.CL.switch = lambda p, on_status=None, transfer=None: tgot.append(transfer) or {
        "email": p["email"], "kept": None, "created": False,
        "transfer": {"moved": ["local_s1"], "skipped": ["local_s2"], "failed": None}}
    c3.ide.event_generate("<Button-1>")
    yield wait()
    pk = app.confirm_win._extra
    ws = texts(app.confirm_win)
    assert "Перенести все" in ws and any("Старая" in x and "в архиве" in x for x in ws), ws
    assert "↳ Боковой" in ws, ws                                         # под родителем, без галочки и подписи
    assert [sid for _, sid, c in pk.rows if c.state_] == ["local_s1", "local_s5", "local_s2"] and pk.all.state_ is True
    fork_lb = next(w for w in walk_all(app.confirm_win) if isinstance(w, tk.Label) and w.cget("text").startswith("Форк «"))
    row_ws = fork_lb.master.pack_slaves()
    assert row_ws[1].cget("text") == "форк" and row_ws[2] is fork_lb     # «форк» — между галочкой и названием
    assert fork_lb.cget("text").endswith("…") and fork_lb._full_text == fork_t, fork_lb.cget("text")
    wrap = round(app.root.winfo_fpixels("1i") / 96 * 250)
    assert app.confirm_win.winfo_width() <= wrap + 40, (app.confirm_win.winfo_width(), wrap)  # окно не раздвинуто
    pk._toggle_all()
    assert not pk.selected() and pk.all.state_ is False                  # «Перенести все» снимает все
    pk._toggle(pk.rows[0][2])
    assert pk.all.state_ == "mixed" and pk.rows[1][2].state_ is True     # форк — следом за родителем
    pk._toggle(pk.rows[1][2])
    assert pk.rows[0][2].state_ is True and pk.rows[1][2].state_ is False  # и снимается отдельно
    pk._toggle(pk.rows[1][2])
    pk._toggle(pk.rows[2][2])
    app.confirm_win.event_generate("<Return>")
    yield wait()
    ws = texts(app.confirm_win)                                         # форк спрошен, как обычная сессия
    assert any("уже есть у этого аккаунта" in x and "Форк" in x for x in ws) and "Для всех совпадений (2)" in ws, ws
    for _ in range(2):
        next(w for w in walk_all(app.confirm_win) if isinstance(w, tk.Label) and w.cget("text") == "Пропустить")             .event_generate("<Button-1>")
        yield wait()
    yield wait(5, lambda: tgot and not app.prog_switching, "смена с переносом не прошла")
    assert tgot[0] == {"groups": {s_src: ["local_s1", "local_s5", "local_s2", "local_s4"]}, "dst": s_dst,
                       "replace": ["local_s4"]}, tgot                    # без вопроса — только боковой чат
    assert "перенесено сессий: 1" in app.status.cget("text") and "пропущено: 1" in app.status.cget("text"),         app.status.cget("text")
    app._claude_app_folder, ui_accounts.DS.profile_folder = real_af, real_pf
    ui_accounts.CL.switch = got_switch
    app.status_sticky = 0
    # меню ⚙: «Переносить сессии Claude» (над «MCP-сервер») и «Перенести сейчас» — при установленном приложении
    ui_accounts.CL.desktop_data_dir = lambda: None
    app._show_menu()
    yield wait()
    w_plain = app.menu_win.winfo_width()
    assert "Переносить сессии Claude" not in texts(app.menu_win)           # приложения нет — пункта нет
    app.close_menu()
    ui_accounts.CL.desktop_data_dir = lambda: storage.APPDIR
    app._show_menu()
    yield wait()
    ws = texts(app.menu_win)
    assert "Переносить сессии Claude" in ws and "Перенести сейчас" in ws, ws
    assert ws.index("Переносить сессии Claude") < ws.index("MCP-сервер"), ws
    assert app.menu_win.winfo_width() <= w_plain + 4, (app.menu_win.winfo_width(), w_plain)  # меню не расширилось
    row = next(w for w in walk_all(app.menu_win) if isinstance(w, tk.Label) and w.cget("text") == "Переносить сессии Claude")
    row.event_generate("<Button-1>")
    yield wait()
    assert app.s.get("claude_move_sessions") is False                    # галочка по умолчанию была включена
    row.event_generate("<Button-1>")
    yield wait()
    assert app.s.get("claude_move_sessions") is True
    app.close_menu()
    # окно «Перенести сейчас»: «Перенести (N)» по галочкам, «Отмена», «Отменить последний перенос» — отдельной
    # кнопкой слева, серой, когда отменять нечего (владелец 01.12.2026)
    import ui_transfer
    real_pf2, real_lj = ui_transfer.DS.profile_folder, ui_transfer.DS.last_journal
    app._claude_app_folder = lambda: (s_dst, None)
    ui_transfer.DS.profile_folder = lambda p, d=None: s_src
    ui_transfer.DS.last_journal = lambda: None
    app.open_claude_transfer()
    yield wait()
    cw = app.confirm_win
    assert any(x.startswith("Перенос сессий Claude на") and "?" not in x for x in texts(cw)), texts(cw)
    assert cw._yes.cget("text") == "Перенести (3)" and not cw._yes_off, cw._yes.cget("text")  # боковой не считается
    assert cw._left.cget("text") == "Отменить последний перенос" and cw._left.cget("fg") == G.FAINT
    assert "Отмена" in texts(cw) and "Да" not in texts(cw), texts(cw)
    cw._extra._toggle_all()
    assert cw._yes.cget("text") == "Перенести (0)" and cw._yes_off               # ничего не отмечено — неактивна
    cw.event_generate("<Escape>")
    yield wait()
    app._claude_app_folder, ui_transfer.DS.profile_folder, ui_transfer.DS.last_journal = real_af, real_pf2, real_lj
    ui_accounts.CL.desktop_window, ui_accounts.CL.desktop_pids = real_dw, real_dp
    ui_accounts.CL.desktop_data_dir = real_ddir
    c3.ide.event_generate("<Button-1>")
    yield wait()
    assert "Переключить Claude Code на second@example.com?" in texts(app.confirm_win)
    assert any("открытые — под прежним" in x for x in texts(app.confirm_win))  # предупреждение об открытых сеансах
    app.confirm_win.event_generate("<Return>")
    yield wait(5, lambda: got == ["second@example.com"] and not app.prog_switching, "Claude не переключился")
    assert app.status.cget("text") == "Claude Code работает под second@example.com"
    assert app.names().get("claude:me@example.com") == "Работа"         # имя прежнего аккаунта сохранилось
    ui_accounts.CL.switch = real_cl
    app.status_sticky = 0
    app.add_account("claude")
    yield wait(10, lambda: not app.adding, "повтор не завершился")
    assert "уже добавлен" in app.status.cget("text") and len(accounts.load_profiles()) == 2

    # ↻ «войти заново» в «Управлении аккаунтами»: тот же аккаунт — вход заменён; другой — не тронут
    app.show_accounts()
    yield wait()
    assert texts(app.menu_win).count("↻") == 4, texts(app.menu_win)    # a, b, cx, second — у «из программы» нет
    app.close_menu()
    prof2 = next(q for q in accounts.load_profiles() if q["email"] == "second@example.com")
    with open(os.path.join(accounts.profiles_dir(), prof2["dir"], "creds.dat"), "w") as f:
        f.write("old")

    def finish_fresh(p, **k):
        p = real_finish(p)
        with open(os.path.join(accounts.profiles_dir(), p["dir"], "creds.dat"), "w") as f:
            f.write("fresh")
        return p
    accounts.finish_login = finish_fresh
    app.relogin("claude", "claude:second@example.com", "second@example.com", prof2)
    yield wait(10, lambda: not app.adding, "повторный вход Claude не завершился")
    assert app.status.cget("text") == "Вход «second» обновлён", app.status.cget("text")
    with open(os.path.join(accounts.profiles_dir(), prof2["dir"], "creds.dat")) as f:
        assert f.read() == "fresh"
    assert len(accounts.load_profiles()) == 2 and not os.path.exists(
        os.path.join(accounts.profiles_dir(), "claude-%d" % len(started)))  # временная папка входа убрана
    prof_cx = next(q for q in accounts.load_profiles() if q["kind"] == "chatgpt")
    accounts.finish_login = lambda p, **k: dict(real_finish(p), email="zz@example.com")
    app.relogin("chatgpt", "codex:cx@example.com", "cx@example.com", prof_cx)
    yield wait(10, lambda: not app.adding, "повторный вход ChatGPT не завершился")
    assert "не обновлён" in app.status.cget("text") and "zz@example.com" in app.status.cget("text")
    assert [q["email"] for q in accounts.load_profiles() if q["kind"] == "chatgpt"] == ["cx@example.com"]
    accounts.finish_login = real_finish
    saved, hints = [], []
    real_save, L.save_accounts = L.save_accounts, saved.append
    L.ag_login = lambda login_hint=None, expect=None: hints.append(login_hint) or {"email": "x@example.com", "refresh_token": "t"}
    app.relogin("google", "a@example.com", "a@example.com")
    yield wait(10, lambda: not app.adding, "повторный вход Google не завершился")
    assert hints == ["a@example.com"] and not saved and "не обновлён" in app.status.cget("text")
    L.ag_login = lambda login_hint=None, expect=None: {"email": "A@example.com", "refresh_token": "t2"}
    app.relogin("google", "a@example.com", "a@example.com")
    yield wait(10, lambda: not app.adding, "повторный вход Google не завершился")
    assert saved and [x["email"] for x in saved[-1]] == ["b@example.com", "A@example.com"], saved
    assert app.status.cget("text") == "Вход «a» обновлён", app.status.cget("text")
    L.save_accounts = real_save
    app.status_sticky = 0
    step("↻ в «Управлении аккаунтами»: повторный вход заменяет вход того же аккаунта; другой аккаунт — отказ")
    assert accounts.suggest_name("chatgpt", "b@example.com", list(app.names().values())) == "Codex b"
    step("«Добавить аккаунт»: совпавший с программой — имя у плитки программы; другой — своя плитка;"
         " повтор не добавляется; занятое имя — с приставкой сервиса")

    # «→ в Codex»: у добавленного аккаунта ChatGPT, в который Codex не вошёл, — кнопка того же вида, что «→ в IDE»
    other = {"kind": "chatgpt", "dir": "chatgpt-other", "email": "cx2@example.com", "account_id": "acc-cx2"}
    os.makedirs(os.path.join(accounts.profiles_dir(), other["dir"]), exist_ok=True)
    accounts.save_profiles(accounts.load_profiles() + [other])
    app.refresh()
    yield wait(10, lambda: not app.loading and "codex:cx2@example.com" in app.cards, "нет плитки второго ChatGPT")
    c2 = app.cards["codex:cx2@example.com"]
    assert c2.ide_mode == "switch_codex" and c2.ide.cget("text") == "→ в Codex", (c2.ide_mode, c2.ide.cget("text"))
    assert app.cards["codex:cx@example.com"].ide_mode == "current_codex"
    assert app.cards["codex:cx@example.com"].ide.cget("text") == "● Codex"
    assert app.cards["a@example.com"].ide.cget("text") in ("● Antigravity", "→ в Antigravity")
    assert c2.ide.cget("bg") == app.cards["a@example.com"].ide.cget("bg")  # одного вида с «→ в IDE»
    switched = []
    real_switch = ui_accounts.CX.switch

    def fake_switch(p, on_status=None):
        switched.append(p["email"])
        on_status("Codex: закрываю приложение…")
        return {"email": p["email"], "kept": None, "created": False, "restarted": True}
    ui_accounts.CX.switch = fake_switch
    c2.ide.event_generate("<Button-1>")
    yield wait()
    assert app.confirm_win is not None and "Переключить Codex на cx2@example.com?" in texts(app.confirm_win)
    assert "Переключить" in texts(app.confirm_win) and "Отмена" in texts(app.confirm_win)  # кнопки как у всех
    assert any("закроется" in x or "закрыто" in x for x in texts(app.confirm_win))  # Codex: предупреждение по состоянию
    app.confirm_win.event_generate("<Return>")
    yield wait(5, lambda: switched == ["cx2@example.com"] and not app.prog_switching, "Codex не переключился")
    assert app.status.cget("text") == "Codex работает под cx2@example.com", app.status.cget("text")
    ui_accounts.CX.switch = real_switch
    accounts.remove_profile(other)
    app.status_sticky = 0
    app.refresh()
    yield wait(10, lambda: not app.loading and "codex:cx2@example.com" not in app.cards, "плитка не убралась")
    step("«→ в Codex» у другого аккаунта ChatGPT (вид как у «→ в IDE»), подтверждение, смена; у текущего — «● Codex»")

    # удаление: профиль и его папка, имя; аккаунт программы удалить нельзя
    prof = next(p for p in accounts.load_profiles() if p["kind"] == "claude")
    app.show_accounts()
    yield wait()
    cx, cy = root.winfo_rootx() + root.winfo_width() // 2, root.winfo_rooty() + 120
    root.winfo_pointerxy = lambda: (cx, cy)                             # указатель — над окном
    app.remove_account("claude:second@example.com", anchor=app.menu_win.winfo_children()[0])  # ✕ в меню
    yield wait(1)                                                       # меню закрылось — подтверждение осталось
    cw = app.confirm_win
    del root.winfo_pointerxy
    wx, wy, ww, wh = cw.winfo_rootx(), cw.winfo_rooty(), cw.winfo_width(), cw.winfo_height()
    assert root.winfo_rootx() <= wx and wx + ww <= root.winfo_rootx() + root.winfo_width(), (wx, ww)
    assert root.winfo_rooty() <= wy and wy + wh <= root.winfo_rooty() + root.winfo_height(), (wy, wh)
    assert wy >= cy + 20 or wy + wh <= cy - 20, (wy, wh, cy)               # рядом с указателем, но не вплотную
    cw.event_generate("<Return>")
    yield wait(10, lambda: not app.loading and "claude:second@example.com" not in app.cards, "аккаунт не удалился")
    assert not os.path.exists(os.path.join(accounts.profiles_dir(), prof["dir"]))
    assert "claude:second@example.com" not in app.names()
    app.remove_account("claude:me@example.com")                         # аккаунт программы — не удаляется
    yield wait()
    assert app.confirm_win is None
    STATE["codex"] = False
    step("удаление аккаунта: профиль, папка и имя; аккаунт программы удалить нельзя")

    # предупреждение при отсутствии программы и ключа (Google / Claude / ChatGPT): под курсором, в пределах правой грани окна
    real_sync = L.sync_program_keys
    L.sync_program_keys = lambda k: False
    try:
        px, py = root.winfo_rootx() + root.winfo_width() - 10, root.winfo_rooty() + 80
        root.winfo_pointerxy = lambda: (px, py)
        for kind, expected in (("claude", "Установите Claude Code"),
                               ("chatgpt", "Установите Codex"),
                               ("google", "Установите Antigravity")):
            app.add_account(kind)
            yield wait(5, lambda: app.confirm_win is not None, f"не появилось предупреждение для {kind}")
            nw = app.confirm_win
            joined = " ".join(texts(nw))
            assert expected in joined, joined
            nx, ny, nw_w = nw.winfo_rootx(), nw.winfo_rooty(), nw.winfo_width()
            assert ny > py, (ny, py)
            assert nx + nw_w <= root.winfo_rootx() + root.winfo_width(), (nx, nw_w, root.winfo_rootx(), root.winfo_width())
            nw.event_generate("<Escape>")
            yield wait()
            assert app.confirm_win is None
    finally:
        if "winfo_pointerxy" in root.__dict__:
            del root.winfo_pointerxy
        L.sync_program_keys = real_sync
    step("предупреждение об установке программы: появляется под курсором в пределах правой грани окна")

    # автосохранение обнаруженного аккаунта программы с нумерацией дефолтных имён: Antigravity -> Antigravity1 -> Antigravity2
    real_adopt = L.adopt_ide_account
    seq = iter([{"email": "ag1@example.com", "refresh_token": "r1"},
                {"email": "ag2@example.com", "refresh_token": "r2"},
                {"email": "ag3@example.com", "refresh_token": "r3"}])
    L.adopt_ide_account = lambda ignored=(): next(seq, None)
    try:
        for _ in range(3):
            app.plan_jobs()
        assert app.names()["ag1@example.com"] == "Antigravity", app.names()
        assert app.names()["ag2@example.com"] == "Antigravity1", app.names()
        assert app.names()["ag3@example.com"] == "Antigravity2", app.names()
    finally:
        L.adopt_ide_account = real_adopt
        for k in ("ag1@example.com", "ag2@example.com", "ag3@example.com"):
            app.names().pop(k, None)
    step("автосохранение обнаруженных аккаунтов: дефолтные имена Antigravity, Antigravity1, Antigravity2")

    # проверка обновлений с GitHub: значок в шапке при новой версии, окно статуса с версией и заметками
    real_upd = updater.check_latest
    updater.check_latest = lambda timeout=12: {
        "current": L.__version__, "latest": "9.9.9", "tag": "v9.9.9",
        "available": True, "notes": "• Новая функция\n• Исправление ошибок",
        "url": "https://github.com/Biz2k/AI-Limits/releases/tag/v9.9.9",
        "asset_url": "https://example.com/AI.Limits.exe", "asset_name": "AI.Limits.exe",
        "sha256": "a" * 64, "checked_at": time.time(),
    }
    try:
        app.check_updates(silent=True)
        yield wait(3, lambda: app.update_btn.winfo_manager() != "", "значок обновления не появился в шапке")
        assert "9.9.9" in app.update_btn.cget("text"), app.update_btn.cget("text")
        app.open_update_popup()
        yield wait(0.3)
        ut = " ".join(texts(app.update_win))
        notes = app._update_notes
        assert "Доступна версия 9.9.9" in ut and "GitHub: v9.9.9" in ut and "Новая функция" in notes.get("1.0", "end"), ut
        assert int(notes.cget("height")) == 2 and not app._update_notes_sb.shown       # коротко — без полосы
        star = app._update_star                                                         # «Поддержать звездой» (владелец)
        assert star.cget("text").endswith("Поддержать звездой на GitHub") and star.cget("fg") == __import__("ui_theme").YELLOW
        opened = []
        import webbrowser
        real_open = webbrowser.open
        webbrowser.open = opened.append
        try:
            star.event_generate("<Button-1>")
        finally:
            webbrowser.open = real_open
        assert opened == ["https://github.com/Biz2k/AI-Limits"] and app.update_win is None, opened
        app.open_update_popup()
        yield wait(0.3)
        app.update_win.event_generate("<Escape>")
        yield wait(0.2)
        assert app.update_win is None
        long_notes = "\n".join(f"• Пункт {i}: длинное описание изменения, которое занимает строку" for i in range(30))
        real_long = updater.check_latest
        updater.check_latest = lambda timeout=12: dict(real_long(), notes=long_notes)
        app.check_updates(silent=True)
        yield wait(1)
        app.open_update_popup()
        yield wait(0.4)
        notes = app._update_notes
        import ui_popups as _UP
        assert int(notes.cget("height")) == _UP.NOTES_LINES and app._update_notes_sb.shown,             (notes.cget("height"), app._update_notes_sb.shown)                      # длинно — 6 строк и полоса
        assert "Пункт 29" in notes.get("1.0", "end"), "заметки обрезаны"
        assert app._update_notes_sb.winfo_rootx() >= notes.winfo_rootx() + notes.winfo_width() - 2
        app.close_update_popup()
        updater.check_latest = real_long

        updater.check_latest = lambda timeout=12: {
            "current": L.__version__, "latest": L.__version__, "tag": f"v{L.__version__}",
            "available": False, "notes": "", "url": updater.RELEASES_URL,
            "asset_url": None, "asset_name": None, "sha256": None, "checked_at": time.time(),
        }
        app.check_updates(silent=True)
        yield wait(3, lambda: app.update_btn.winfo_manager() == "", "значок обновления не скрылся")
        app.open_update_popup()
        yield wait(0.3)
        ut = " ".join(texts(app.update_win))
        assert "Установлена последняя версия" in ut, ut
        app.close_update_popup()
    finally:
        updater.check_latest = real_upd
    step("проверка обновлений GitHub: значок в шапке при новой версии, окно статуса с версией и заметками")

    print("Все проверки окна пройдены.")
    app.quit_app()


if __name__ == "__main__":
    drive(main())
    if FAILED:
        print(FAILED[0])
        sys.exit(1)
