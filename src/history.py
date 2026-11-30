"""История лимитов: запись значений в history.csv (хранится 60 дней), прогноз исчерпания, ряды для графика.

Строка файла: время (UTC, ISO), ключ ("claude" или email), окно лимита, израсходовано %, время сброса (ISO).
Записываются только свежие значения — сохранённые из кэша (помеченные «≈» в окне) в историю не попадают.
"""
import csv
import datetime as dt
import os

import storage
from i18n import T, day, duration

HISTORY_DAYS = 60     # сколько дней хранить
SAME_VALUE_GAP = 600  # не изменившееся значение записывается не чаще раза в 10 минут
WEEK, FIVE = 7 * 86400, 5 * 3600
DAY = 86400
# окно лимита -> (длина окна, за какое время брать расход, наименьший отрезок данных, считать ли расход суточным)
# Недельный лимит: люди работают сессиями с простоями, поэтому всё набранное за последние сутки считается
# расходом одного дня (даже если данных меньше суток) — темп сессии на круглые сутки не растягивается.
# 5-часовой лимит: темп текущей сессии за последние полтора часа.
RULES = {"нед": (WEEK, DAY, 3600, True), "5 ч": (FIVE, 90 * 60, 600, False)}
# Неделя, дополнительно (30.11.2026, сверка с фактом на постоянной нагрузке Claude Code): темп не ниже среднего с
# начала периода, а отрезок для него — не короче 6 часов (короткая сессия в начале недели не считается непрерывной
# работой). Сутки сами по себе в первый день недели занижали расход: исчерпание предсказывалось на ~100 ч позже.
PERIOD_MIN_SPAN = 6 * 3600
OLD_NAMES = {("claude", "Неделя (все модели)"): "Неделя"}  # прежние названия окон в файле истории

_series = None  # {(ключ, окно): [(время, %, сброс)]} — вся история в памяти, читается один раз


def history_file():
    return os.path.join(storage.APPDIR, "history.csv")


def _ts(iso):
    """ISO-время -> секунды эпохи (None, если не разобрать)."""
    if not iso:
        return None
    try:
        t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).timestamp()


def _iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now():
    return dt.datetime.now(dt.timezone.utc).timestamp()


def _rule(window):
    low = window.lower()
    return next((r for k, r in RULES.items() if low.startswith(k)), None)


def load(now=None):
    """Читает историю в память (один раз за запуск) и убирает из файла записи старше HISTORY_DAYS."""
    global _series
    if _series is not None:
        return _series
    now = now or _now()
    edge = now - HISTORY_DAYS * 86400
    data, total = {}, 0
    try:
        with open(history_file(), encoding="utf-8", newline="") as f:
            for row in csv.reader(f):
                total += 1
                try:
                    ts, used = _ts(row[0]), float(row[3])
                except (IndexError, ValueError):
                    continue
                if ts is None or ts < edge:
                    continue
                win = OLD_NAMES.get((row[1], row[2]), row[2])
                data.setdefault((row[1], win), []).append((ts, used, _ts(row[4]) if len(row) > 4 else None))
    except OSError:
        pass
    for pts in data.values():
        pts.sort()
    _series = data
    if total > sum(len(p) for p in data.values()):  # есть устаревшие или испорченные строки — переписать файл
        try:
            rows = sorted((ts, key, win, used, rs) for (key, win), pts in data.items() for ts, used, rs in pts)
            tmp = history_file() + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows([_iso(ts), key, win, f"{used:g}", _iso(rs) if rs else ""]
                                        for ts, key, win, used, rs in rows)
            os.replace(tmp, history_file())
        except OSError:
            pass
    return _series


def _points(claude, ag, codex=None, items=None):
    """Свежие значения из данных окна: [(ключ, окно, %, время сброса ISO)].
    items — [(ключ аккаунта, данные плитки)] (окно 1.5.0); claude/ag/codex — прежний вид (консоль, проверки)."""
    out = []
    for key, res in items or []:
        if isinstance(res, dict):
            rows = res.get("limits") or res.get("models") or []
            out += [(key.lower(), r["name"], r["used"], r.get("resets_at")) for r in rows
                    if r.get("used") is not None and not r.get("seen")]
    for key, res in (("claude", claude), ("codex", codex)):
        if isinstance(res, dict):
            out += [(key, r["name"], r["used"], r.get("resets_at")) for r in res.get("limits", [])]
    for email, res in ag or []:
        if isinstance(res, dict):
            out += [(email.lower(), m["name"], m["used"], m.get("resets_at")) for m in res.get("models", [])
                    if m.get("used") is not None and not m.get("seen")]
    return out


def record(claude, ag, now=None, codex=None, items=None):
    """Дописывает в историю текущие значения. Возвращает число записанных строк."""
    now = now or _now()
    data = load(now)
    rows = []
    for key, win, used, resets in _points(claude, ag, codex, items):
        pts = data.setdefault((key, win), [])
        rs = _ts(resets)
        if pts:
            ts0, used0, rs0 = pts[-1]
            if abs(used0 - used) < 0.05 and rs0 == rs and now - ts0 < SAME_VALUE_GAP:
                continue
        pts.append((now, float(used), rs))
        rows.append([_iso(now), key, win, f"{float(used):g}", _iso(rs) if rs else ""])
    if rows:
        try:
            os.makedirs(storage.APPDIR, exist_ok=True)
            with open(history_file(), "a", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows(rows)
        except OSError:
            pass
    return len(rows)


def rename_key(old, new):
    """Переносит историю с ключа old на new (переход на ключи аккаунтов в 1.5.0: «claude» → «claude:<email>»).
    Возвращает число перенесённых строк."""
    data = load()
    moved = 0
    for (key, win) in [k for k in data if k[0] == old]:
        pts = data.pop((key, win))
        data[(new, win)] = sorted(data.get((new, win), []) + pts)
        moved += len(pts)
    if moved:
        try:
            rows = sorted((ts, key, win, used, rs) for (key, win), pts in data.items() for ts, used, rs in pts)
            tmp = history_file() + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows([_iso(ts), key, win, f"{used:g}", _iso(rs) if rs else ""]
                                        for ts, key, win, used, rs in rows)
            os.replace(tmp, history_file())
        except OSError:
            pass
    return moved


def series(key, window, since):
    """Точки ряда не раньше since: [(время, %, время сброса или None)]."""
    return [p for p in load().get((key.lower(), window), []) if p[0] >= since]


def graph_path(pts):
    """Ломаная графика по точкам [(время, %, сброс)]: [(тонкая ли, [(время, %), …])], отрезки подряд одной толщины
    слиты. Если время сброса прошло между двумя точками (простой: программа не опрашивала), значение держится до
    сброса, падает до нуля и лежит на нуле до следующей точки — без косой линии через простой. Сброс без известного
    времени (значение упало) — вертикальный спуск у следующей точки. Вертикальные спуски и отрезки на нуле — тонкие."""
    segs = []
    for (t0, u0, r0), (t1, u1, _) in zip(pts, pts[1:]):
        if r0 and t0 < r0 <= t1:
            segs += [(t0, u0, r0, u0), (r0, u0, r0, 0.0), (r0, 0.0, t1, 0.0), (t1, 0.0, t1, u1)]
        elif u1 < u0 - 1:
            segs += [(t0, u0, t1, u0), (t1, u0, t1, u1)]
        else:
            segs.append((t0, u0, t1, u1))
    runs = []
    for t0, u0, t1, u1 in segs:
        if (t0, u0) == (t1, u1):
            continue
        thin = t0 == t1 or (u0 < 0.5 and u1 < 0.5)
        if runs and runs[-1][0] == thin and runs[-1][1][-1] == (t0, u0):
            runs[-1][1].append((t1, u1))
        else:
            runs.append((thin, [(t0, u0), (t1, u1)]))
    return runs


def when_text(ts, now=None):
    """«14:00» для сегодняшнего дня, иначе «чт 14:00» (день недели — на языке интерфейса)."""
    t = dt.datetime.fromtimestamp(ts)
    today = dt.datetime.fromtimestamp(now or _now()).date()
    return f"{t:%H:%M}" if t.date() == today else f"{day(t.weekday())} {t:%H:%M}"


def _gain(pts):
    """(отрезок, прирост) по точкам [(время, %)]; после сброса лимита (падение значения) — только точки после него."""
    for i in range(len(pts) - 1, 0, -1):
        if pts[i][1] < pts[i - 1][1] - 1:
            pts = pts[i:]
            break
    return pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]


def forecast(key, window, used, resets_at, now=None):
    """Прогноз: на сколько хватит лимита при нынешнем расходе. None, если данных мало, расход не растёт
    или лимит уже исчерпан. Иначе {"eta": время исчерпания, "left": секунд до него, "reset": время сброса,
    "before_reset": bool, "rate": % в час, "when": «чт 14:00», "line": «хватит на 2 дня 5 часов, до чт 14:00»
    (только если раньше сброса)} — тексты на языке интерфейса."""
    rule = _rule(window)
    reset = _ts(resets_at)
    if not rule or reset is None or used is None or used >= 100:
        return None
    length, lookback, min_span, daily = rule
    now = now or _now()
    start = max(reset - length, now - lookback)
    pts = [(ts, u) for ts, u, _ in load(now).get((key.lower(), window), []) if start <= ts <= now]
    pts.append((now, float(used)))
    span, gain = _gain(pts)
    if span < min_span or gain < 0.5:
        return None
    rate = gain / (DAY if daily else span)  # % в секунду
    if daily:  # неделя: не медленнее среднего темпа с начала периода, делённого не меньше чем на PERIOD_MIN_SPAN
        ppts = [(ts, u) for ts, u, _ in load(now).get((key.lower(), window), []) if reset - length <= ts <= now]
        pspan, pgain = _gain(ppts + [(now, float(used))])
        if pspan >= min_span and pgain >= 0.5:
            rate = max(rate, pgain / max(pspan, PERIOD_MIN_SPAN))
    left = (100 - used) / rate
    eta = now + left
    before = eta < reset
    when = when_text(eta, now)
    return {"eta": eta, "left": left, "reset": reset, "before_reset": before, "rate": rate * 3600, "when": when,
            "line": T("хватит на {span}, до {when}", span=duration(left), when=when) if before else None}


def forecasts(claude, ag, now=None, codex=None, items=None):
    """Прогнозы для всех свежих значений: {(ключ, окно): прогноз}; ключ аккаунта — email в нижнем регистре."""
    out = {}
    for key, win, used, resets in _points(claude, ag, codex, items):
        fc = forecast(key, win, used, resets, now)
        if fc:
            out[(key, win)] = fc
    return out
