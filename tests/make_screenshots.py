"""Снимки для README (docs/screenshot-*.png): python tests/make_screenshots.py. Не входит в run_tests.
Снимки для README на вымышленных данных (example.com), английский интерфейс. Окно на время снимков — поверх всех."""
import os, sys, time, tempfile
import tkinter as tk
from importlib.machinery import SourceFileLoader

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
DOCS = os.path.join(os.path.dirname(SRC), "docs")
OUT = os.environ.get("SHOTS_OUT", DOCS)
sys.path.insert(0, SRC)
G = SourceFileLoader("limits_gui", os.path.join(SRC, "limits_gui.pyw")).load_module()
L = G.L
import accounts, history, storage, ui_accounts, updater

storage.APPDIR = tempfile.mkdtemp(prefix="ailimits_shots_")
import agent_sessions
agent_sessions.DATA = os.path.join(storage.APPDIR, "agents")
import agent_hub as H
RESET = history._iso(time.time() + 58 * 3600)
R5 = history._iso(time.time() + 2 * 3600 + 900)


def rows(week, five, r=RESET):
    return [{"name": "Неделя", "used": week, "resets_at": r}, {"name": "5 часов", "used": five, "resets_at": R5}]


GOOGLE = {"work@example.com": (34.0, 12.0), "personal@example.com": (71.0, 46.0), "team@example.com": (8.0, 0.0)}
G.load_settings = lambda: {"interval": 300, "warn": 80, "geometry": "600x640+200+60", "lang": "en",
                           "names": {"work@example.com": "Work", "personal@example.com": "Personal",
                                     "team@example.com": "Team", "claude:me@example.com": "Claude Pro",
                                     "codex:cx@example.com": "Codex Plus", "claude:alt@example.com": "Claude Team"},
                           "mcp_server": False}
G.save_settings = lambda s: None
L.load_accounts = lambda: [{"email": e} for e in GOOGLE]
L.claude_fetch = lambda profile=None: {"plan": "pro", "limits": [
    {"name": "Неделя", "used": 46.0, "resets_at": RESET}, {"name": "5 часов", "used": 22.0, "resets_at": R5}]}
L.claude_installed = lambda: True
L.codex_installed = lambda: True
L.codex_fetch = lambda profile=None: {"plan": "plus", "limits": rows(18.0, 7.0)}
L.stored_ide_account = lambda: "work@example.com"
L.stored_ide_login = lambda: None
L.adopt_ide_account = lambda ignored=(): None
ui_accounts.CL.adopt_current = lambda ignored=(): None
ui_accounts.CX.adopt_current = lambda ignored=(): None
accounts.claude_ide_email = lambda: "me@example.com"
accounts.codex_ide_email = lambda: "cx@example.com"
L.ag_fetch = lambda acc, a=False, l=None: {"plan": "Pro", "models": rows(*GOOGLE[acc["email"]]), "credits": None,
                                           "source": "облако"}
L.merge_with_cache = lambda ag: ag
L.local_ide_info = lambda: {"running": True, "email": "work@example.com",
                            "accounts": {"work@example.com": {"rows": rows(*GOOGLE["work@example.com"]), "plan": "Pro"}}}
L.ide_installed = lambda: True
L.protect_stored_secrets = lambda: 0
updater.check_latest = lambda timeout=12: {"current": L.__version__, "latest": L.__version__, "tag": "", "available": False,
                                           "notes": "", "url": updater.RELEASES_URL, "asset_url": None, "asset_name": None,
                                           "sha256": None, "checked_at": time.time()}
now = time.time()
# история за всю неделю графика (владелец: тренд был коротким): конец прошлого периода (сброс 110 ч назад) и
# рабочие сессии этого периода — днём растёт, ночью ровно
prev_reset = history._iso(now - 110 * 3600)
used = 52.0
for h in range(168, 110, -3):
    used = min(90.0, used + (2.2 if (now / 3600 - h) % 24 < 14 else 0.0))
    history.record(None, [("work@example.com", {"models": rows(used, 10.0, prev_reset)})], now=now - h * 3600)
used = 0.0
for h in range(108, 0, -3):
    used = min(34.0, used + (1.45 if (now / 3600 - h) % 24 < 14 else 0.0))
    history.record(None, [("work@example.com", {"models": rows(used, 10.0)})], now=now - h * 3600)

# приложение Claude for Windows «установлено» (пункт «Move Claude sessions» в меню ⚙) и его сессии у двух аккаунтов
import json, claude_switch, desktop_sessions, ui_transfer
APP_DIR = os.path.join(storage.APPDIR, "claude_app")
SRC_F, DST_F = (os.path.join(APP_DIR, "claude-code-sessions", a, "org") for a in ("alt", "me"))
for fold, items in ((SRC_F, [("local_a1", "Refactor the parser", 3, False, None),
                             ("local_a2", "Side chat", 2.5, False, "local_a1"),
                             ("local_a3", "Write integration tests", 26, False, None),
                             ("local_a4", "Old experiment", 300, True, None)]), (DST_F, [])):
    os.makedirs(fold, exist_ok=True)
    for sid, title, hours, arch, parent in items:
        j = {"sessionId": sid, "title": title, "lastActivityAt": int((now - hours * 3600) * 1000), "isArchived": arch}
        if parent:
            j["spawnedFrom"] = {"sessionId": parent, "sideSession": True}
        with open(os.path.join(fold, sid + ".json"), "w", encoding="utf-8") as f:
            json.dump(j, f)
claude_switch.desktop_data_dir = lambda: APP_DIR
claude_switch.desktop_window = lambda: True
claude_switch.desktop_pids = lambda: [1]
claude_switch.adopt_desktop_session = lambda: False
ui_transfer.A.load_profiles = lambda: [{"kind": "claude", "email": "alt@example.com", "dir": "claude-alt"}]
desktop_sessions.profile_folder = lambda p, d=None: SRC_F
desktop_sessions.last_journal = lambda: None

root = tk.Tk()
app = G.App(root)
app._claude_app_folder = lambda: (DST_F, {"email": "me@example.com"})


def print_window(hwnd):
    """Картинка окна через PrintWindow (PW_RENDERFULLCONTENT): только само окно — чужие окна и меню поверх не
    попадают (владелец 29.11.2026: на снимок попало стороннее меню)."""
    import ctypes
    from ctypes import wintypes
    from PIL import Image
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    r = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 2)

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
    bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)
    img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    # рамка DWM окна с заголовком шире видимой: обрезать до видимой части (DWMWA_EXTENDED_FRAME_BOUNDS)
    v = wintypes.RECT()
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(v), ctypes.sizeof(v)) == 0:
        img = img.crop((v.left - r.left, v.top - r.top, v.right - r.left, v.bottom - r.top))
    return img


def grab(win, name):
    import ctypes
    win.update()
    win.attributes("-alpha", 1.0)  # проявление закончено — без просвечивания фона
    win.update()
    time.sleep(0.8)
    win.update()
    hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
    img = print_window(hwnd)
    img.save(os.path.join(OUT, name))
    print("saved", name, img.size, flush=True)


def fake_sessions():
    hub = H.HUB
    hub.loaded = True
    specs = [("work@example.com", None, "acp", "Work", "working", "Refactor the build script", "gemini-4-neon", "medium"),
             ("work@example.com", None, "acp", "Work", "permission", "Update the README", "gemini-4-neon", "high"),
             ("cx@example.com", "codex:cx@example.com", "codex", "Codex Plus", "idle", "Review the tests", "gpt-6.1-terra", "medium"),
             ("me@example.com", "claude:me@example.com", "claude", "Claude Pro", "idle", "Write release notes", "sonnet", "low")]
    out = []
    for i, (email, key, kind, name, state, title, model, effort) in enumerate(specs):
        sid = f"20261129-1{i}0000-ab{i}{i}"
        info = {"id": sid, "email": email, "name": name, "kind": kind, "owner": "Claude Code", "title": title,
                "title_set": True, "started": f"2026-11-29 1{i}:00:00", "agy_model": (["--model", model, "--effort", effort] if kind == "acp" else [{"codex": "Codex", "claude": "Claude Code"}[kind], model, effort]),
                "config": {"model": model, "thought_level": effort, "mode": "default"},
                "spec": {"cwd": "D:\\Projects\\demo", "skills": ["release-notes"] if i == 3 else [], "mcp": [],
                         "plugins": [], "allow": ["command(git *)"], "mode": "default"}}
        if key:
            info["key"] = key
        os.makedirs(os.path.join(agent_sessions.DATA, "sessions", sid), exist_ok=True)
        s = H.AcpSession(hub, info)
        s.state = state
        s.events = [{"t": "10:00:01", "kind": "user", "text": "Update the README: describe the new sessions window.",
                     "who": "Claude Code"},
                    {"t": "10:00:03", "kind": "thought", "text": "Reading README.md and the sessions code…", "done": True},
                    {"t": "10:00:05", "kind": "tool", "text": "git diff --stat", "status": "completed", "exit": 0,
                     "output": " README.md | 12 ++++++++----\n 1 file changed"},
                    {"t": "10:00:08", "kind": "agent", "text": "Done: the README now has a section about the sessions "
                                                              "window with the colors of the session squares.", "done": True}]
        if state == "permission":
            s.events.append({"t": "10:00:10", "kind": "tool", "text": "Remove-Item docs\\old -Recurse", "status": None})
            s.events.append({"t": "10:00:10", "kind": "permission", "text": "Remove-Item docs\\old -Recurse", "decision": None})
            s.pending = {"rid": 1, "tool": {"kind": "execute"}, "options": [], "title": "Remove-Item docs\\old -Recurse"}
        s.last_response = "Done."
        hub.sessions[sid] = s
        out.append(sid)
    app.update_session_badges()
    return out


def steps():
    yield 6
    app.toggle("team@example.com")  # одна плитка свёрнута — видно и это
    yield 1
    sids = fake_sessions()
    yield 1
    app.autofit()
    yield 1
    grab(root, "screenshot-main.png")
    app._show_menu(False)
    yield 1.2
    grab(app.menu_win, "screenshot-settings.png")
    app._menu_toggle("manage", True)
    yield 1.2
    grab(app.menu_win, "screenshot-accounts.png")
    app.close_menu()
    yield 0.5
    app.show_history("work@example.com", "Неделя", app.cards["work@example.com"].rows[0].f)
    yield 1.2
    grab(app.confirm_win, "screenshot-chart.png")
    app.close_confirm()
    yield 0.5
    app.show_alert([("Personal · Week", 86.0)])
    yield 1.5
    grab(app.alert_win, "screenshot-alert.png")
    app.hide_alert()
    app.toggle_two_columns()
    yield 2
    grab(root, "screenshot-two-columns.png")
    app.toggle_two_columns()
    yield 1.5
    root.event_generate("<Motion>", warp=True, x=40, y=60)
    app.open_claude_transfer()
    yield 1.5
    grab(app.confirm_win, "screenshot-move-sessions.png")
    app.close_confirm()
    yield 0.5
    app.open_sessions(sids[1])
    yield 1.5
    app.sessions_win.geometry("980x600")
    yield 1
    grab(app.sessions_win, "screenshot-sessions.png")
    root.destroy()


it = steps()


def tick():
    try:
        d = next(it)
    except StopIteration:
        return
    root.after(int(d * 1000), tick)


root.after(300, tick)
root.mainloop()
