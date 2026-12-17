"""Языки интерфейса AI Limits: английский (по умолчанию), немецкий, французский, украинский, китайский, русский
(1.7.2; порядок — всегда EN, DE, FR, UA, ZH, RU — решение владельца; немецкий, французский и китайский — i18n_extra).

Исходные строки в коде — русские: T("Обновить") возвращает перевод на текущий язык, а для русского — саму строку.
Подстановки — именованные: T("Добавлен {email}", email=...). Названия окон лимитов («Неделя», «5 часов») и
источников данных в программе остаются русскими (это ключи кэша и истории) и переводятся только при показе.
Консольная версия и журналы не переводятся.
"""

LANGS = (("en", "EN"), ("de", "DE"), ("fr", "FR"), ("uk", "UA"), ("zh", "ZH"), ("ru", "RU"))  # код, кнопка в меню ⚙
NAMES = {"en": "English", "de": "Deutsch", "fr": "Français", "uk": "Українська", "zh": "中文", "ru": "Русский"}
DEFAULT = "en"
_lang = DEFAULT

_DAYS = {"ru": ("пн", "вт", "ср", "чт", "пт", "сб", "вс"),
         "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
         "uk": ("пн", "вт", "ср", "чт", "пт", "сб", "нд"),
         "de": ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
         "fr": ("lun", "mar", "mer", "jeu", "ven", "sam", "dim"),
         "zh": ("周一", "周二", "周三", "周四", "周五", "周六", "周日")}


def set_lang(code):
    """Выбирает язык; неизвестный код — язык по умолчанию. Возвращает установленный код."""
    global _lang
    _lang = code if code in dict(LANGS) else DEFAULT
    return _lang


def lang():
    return _lang


def day(index):
    """Короткое название дня недели (0 — понедельник)."""
    return _DAYS[_lang][index]


# единицы времени после «хватит на …»: ru/uk — формы для 1, 2–4, 5+; en — единственное и множественное число
_UNITS = {"ru": {"d": ("день", "дня", "дней"), "h": ("час", "часа", "часов"), "m": ("минуту", "минуты", "минут")},
          "uk": {"d": ("день", "дні", "днів"), "h": ("годину", "години", "годин"),
                 "m": ("хвилину", "хвилини", "хвилин")},
          "en": {"d": ("day", "days"), "h": ("hour", "hours"), "m": ("minute", "minutes")},
          "de": {"d": ("Tag", "Tage"), "h": ("Stunde", "Stunden"), "m": ("Minute", "Minuten")},
          "fr": {"d": ("jour", "jours"), "h": ("heure", "heures"), "m": ("minute", "minutes")},
          "zh": {"d": ("天",), "h": ("小时",), "m": ("分钟",)}}


def _count(n, unit):
    forms = _UNITS[_lang][unit]
    if len(forms) == 1:  # китайский: без числа и без пробела
        return f"{n}{forms[0]}"
    if len(forms) == 2:
        return f"{n} {forms[0] if n == 1 else forms[1]}"
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {forms[0]}"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} {forms[1]}"
    return f"{n} {forms[2]}"


def duration(seconds):
    """Промежуток словами для «хватит на …»: «2 дня 5 часов», «3 часа 20 минут», «40 минут»."""
    minutes = max(1, round(seconds / 60))
    d, rest = divmod(minutes, 1440)
    h, m = divmod(rest, 60)
    if d:
        parts = [_count(d, "d")] + ([_count(h, "h")] if h else [])
    elif h:
        parts = [_count(h, "h")] + ([_count(m, "m")] if m else [])
    else:
        parts = [_count(m, "m")]
    return ("" if _lang == "zh" else " ").join(parts)


EXTRA_INDEX = {"de": 0, "fr": 1, "zh": 2}


def T(text, **kw):
    """Перевод строки на текущий язык (нет перевода — русский исходник) с подстановкой именованных значений."""
    if _lang != "ru":
        pair = TEXTS.get(text)
        if pair:
            if _lang in EXTRA_INDEX:  # немецкий, французский, китайский — по английскому тексту; нет перевода — английский
                import i18n_extra
                row = i18n_extra.ROWS.get(pair[0])
                text = row[EXTRA_INDEX[_lang]] if row else pair[0]
            else:
                text = pair[0 if _lang == "en" else 1]
    return text.format(**kw) if kw else text


# русский исходник -> (английский, украинский)
TEXTS = {
    # ---- главное окно
    "⟳  Обновить": ("⟳  Refresh", "⟳  Оновити"),
    "Настройки": ("Settings", "Налаштування"),
    "Загрузка…": ("Loading…", "Завантаження…"),
    "Войдите в Google в открывшемся браузере…": ("Sign in to Google in the browser window that opened…",
                                                 "Увійдіть у Google у браузері, що відкрився…"),
    "Добавлен {email}": ("Added {email}", "Додано {email}"),
    "Вход не выполнен: {error}": ("Sign-in failed: {error}", "Вхід не виконано: {error}"),
    "Переключить Antigravity на {email}?": ("Switch Antigravity to {email}?", "Перемкнути Antigravity на {email}?"),
    "Antigravity перезапустится, незавершённые ответы агента прервутся.":
        ("Antigravity will restart; unfinished agent replies will be interrupted.",
         "Antigravity перезапуститься, незавершені відповіді агента перервуться."),
    "Antigravity: подготовка…": ("Antigravity: preparing…", "Antigravity: підготовка…"),
    "Antigravity работает под {email}": ("Antigravity runs as {email}", "Antigravity працює під {email}"),
    "В Antigravity вошёл {now}, а не {email}": ("Antigravity signed in as {now}, not {email}", "В Antigravity увійшов {now}, а не {email}"),
    "никто": ("nobody", "ніхто"),
    "Не удалось сменить аккаунт: {error}": ("Could not switch the account: {error}",
                                            "Не вдалося змінити акаунт: {error}"),
    "Нет данных о лимитах Gemini": ("No Gemini limit data", "Немає даних про ліміти Gemini"),
    "макс.": ("max", "макс."),
    'Claude: записываю вход…':
        ('Claude: writing the sign-in…',
         'Claude: записую вхід…'),
    'в Claude Code записался {now}, а не {email}':
        ('Claude Code got {now} instead of {email}',
         'у Claude Code записався {now}, а не {email}'),
    'Переключить Claude Code на {email}?':
        ('Switch Claude Code to {email}?',
         'Перемкнути Claude Code на {email}?'),
    'Новые сеансы Claude Code начнут работать под этим аккаунтом, открытые — под прежним до перезапуска; открытый сеанс может вернуть прежний вход, тогда повторите смену. Прежний вход сохранится в AI Limits — на него можно вернуться.':
        ('New Claude Code sessions will use this account; open ones keep the previous account until restarted, and an open session may bring the previous sign-in back — then switch again. The current sign-in is kept in AI Limits, so you can switch back.',
         'Нові сеанси Claude Code працюватимуть під цим акаунтом, відкриті — під попереднім до перезапуску; відкритий сеанс може повернути попередній вхід — тоді повторіть зміну. Попередній вхід збережеться в AI Limits — до нього можна повернутися.'),
    'Claude: подготовка…':
        ('Claude: preparing…',
         'Claude: підготовка…'),
    'Не удалось сменить аккаунт Claude Code: {error}':
        ('Could not switch the Claude Code account: {error}',
         'Не вдалося змінити акаунт Claude Code: {error}'),
    'Claude Code работает под {email}':
        ('Claude Code works as {email}',
         'Claude Code працює під {email}'),
    'Этот аккаунт сейчас вошёл в Claude Code':
        ('Claude Code is signed in to this account now',
         'Цей акаунт зараз увійшов у Claude Code'),
    '→ в Claude':
        ('→ to Claude',
         '→ в Claude'),
    'Сделать этот аккаунт текущим в Claude Code':
        ('Make this the current account in Claude Code',
         'Зробити цей акаунт поточним у Claude Code'),
    'Codex не закрылся за {timeout} с':
        ('Codex did not close within {timeout} s',
         'Codex не закрився за {timeout} с'),
    'во входе профиля нет аккаунта ChatGPT — добавьте его заново':
        ('the profile sign-in has no ChatGPT account — add it again',
         'у вході профілю немає акаунта ChatGPT — додайте його знову'),
    'Codex запущен в терминале — закройте его и повторите':
        ('Codex is running in a terminal — close it and try again',
         'Codex запущено в терміналі — закрийте його і повторіть'),
    'Codex: закрываю приложение…':
        ('Codex: closing the app…',
         'Codex: закриваю застосунок…'),
    'в Codex записался {now}, а не {email}':
        ('Codex got {now} instead of {email}',
         'у Codex записався {now}, а не {email}'),
    'Codex: запускаю приложение…':
        ('Codex: starting the app…',
         'Codex: запускаю застосунок…'),
    'Этот аккаунт сейчас вошёл в Codex':
        ('Codex is signed in to this account now',
         'Цей акаунт зараз увійшов у Codex'),
    '→ в Codex':
        ('→ to Codex',
         '→ в Codex'),
    'Сделать этот аккаунт текущим в Codex':
        ('Make this the current account in Codex',
         'Зробити цей акаунт поточним у Codex'),
    'Переключить Codex на {email}?':
        ('Switch Codex to {email}?',
         'Перемкнути Codex на {email}?'),
    'Приложение Codex перезапустится, незавершённые ответы прервутся. Прежний вход сохранится в AI Limits — на него можно вернуться.':
        ('The Codex app will restart and unfinished answers will stop. The current sign-in is kept in AI Limits, so you can switch back.',
         "Застосунок Codex перезапуститься, незавершені відповіді перерв'ються. Попередній вхід збережеться в AI Limits — до нього можна повернутися."),
    'Codex: подготовка…':
        ('Codex: preparing…',
         'Codex: підготовка…'),
    'Не удалось сменить аккаунт Codex: {error}':
        ('Could not switch the Codex account: {error}',
         'Не вдалося змінити акаунт Codex: {error}'),
    'Codex работает под {email}':
        ('Codex works as {email}',
         'Codex працює під {email}'),
    'Войдите в аккаунт Claude в открывшемся браузере…':
        ('Sign in to your Claude account in the browser that opened…',
         'Увійдіть в акаунт Claude у браузері, що відкрився…'),
    'Войдите в аккаунт ChatGPT в открывшемся браузере…':
        ('Sign in to your ChatGPT account in the browser that opened…',
         'Увійдіть в акаунт ChatGPT у браузері, що відкрився…'),
    'Вход отменён':
        ('Sign-in cancelled',
         'Вхід скасовано'),
    'Отменить':
        ('Cancel',
         'Скасувати'),
    'отменено':
        ('cancelled',
         'скасовано'),
    'время ожидания вышло':
        ('timed out',
         'час очікування минув'),
    'программа входа завершилась без входа':
        ('the sign-in program exited without signing in',
         'програма входу завершилася без входу'),
    'Antigravity запущена, но вход не выполнен':
        ('Antigravity is running but not signed in',
         'Antigravity запущено, але вхід не виконано'),
    '{product}: аккаунт {email} теперь называется «{name}»':
        ('{product}: account {email} is now called “{name}”',
         '{product}: акаунт {email} тепер називається «{name}»'),
    'Аккаунт {email} уже добавлен':
        ('Account {email} is already added',
         'Акаунт {email} уже додано'),
    'Аккаунтов нет. Добавьте его в меню ⚙ → «Добавить аккаунт».':
        ('No accounts. Add one in ⚙ → “Add account”.',
         'Акаунтів немає. Додайте його в меню ⚙ → «Додати акаунт».'),
    'Вернуть его можно через «Добавить аккаунт».':
        ('You can add it back with “Add account”.',
         'Повернути його можна через «Додати акаунт».'),
    'Вход не выполнен':
        ('Not signed in',
         'Вхід не виконано'),
    'Добавить аккаунт':
        ('Add account',
         'Додати акаунт'),
    'Добавлен {email} — «{name}»':
        ('Added {email} — “{name}”',
         'Додано {email} — «{name}»'),
    'Имя «{name}» уже занято':
        ('The name “{name}” is already taken',
         "Ім'я «{name}» уже зайняте"),
    'Имя длиннее {n} символов':
        ('The name is longer than {n} characters',
         "Ім'я довше за {n} символів"),
    'Имя не может быть пустым':
        ("The name can't be empty",
         "Ім'я не може бути порожнім"),
    'Не найден Claude Code (claude.exe) — установите его':
        ('Claude Code (claude.exe) not found — install it',
         'Не знайдено Claude Code (claude.exe) — встановіть його'),
    'Не найден Codex (codex.exe) — установите его':
        ('Codex (codex.exe) not found — install it',
         'Не знайдено Codex (codex.exe) — встановіть його'),
    'Не удалось узнать email вошедшего аккаунта':
        ("Couldn't get the email of the signed-in account",
         'Не вдалося дізнатися email акаунта, що увійшов'),
    'Удалить «{name}» ({email})?':
        ('Delete “{name}” ({email})?',
         'Видалити «{name}» ({email})?'),
    'Управление аккаунтами':
        ('Manage accounts',
         'Керування акаунтами'),
    'вход профиля потерян — удалите аккаунт и добавьте заново':
        ('the profile sign-in is lost — delete the account and add it again',
         'вхід профілю втрачено — видаліть акаунт і додайте знову'),
    'вход профиля устарел — удалите аккаунт и добавьте заново ({error})':
        ('the profile sign-in has expired — delete the account and add it again ({error})',
         'вхід профілю застарів — видаліть акаунт і додайте знову ({error})'),
    'из программы':
        ('from the app',
         'з програми'),
    'нет аккаунтов':
        ('no accounts',
         'немає акаунтів'),
    "Нет данных о лимитах": ("No limit data", "Немає даних про ліміти"),
    "Codex не установлен или в него не входили": ("Codex is not installed or not signed in",
                                                  "Codex не встановлено або в нього не входили"),
    "Codex вошёл не через аккаунт ChatGPT — лимитов подписки нет":
        ("Codex is not signed in with a ChatGPT account — there are no subscription limits",
         "Codex увійшов не через акаунт ChatGPT — лімітів підписки немає"),
    "вход Codex устарел — запустите Codex, он обновит его сам":
        ("the Codex sign-in is out of date — start Codex, it will renew it",
         "вхід Codex застарів — запустіть Codex, він оновить його сам"),
    "Обновлено {time}": ("Updated {time}", "Оновлено {time}"),
    # ---- время
    "1 мин": ("1 min", "1 хв"),
    "5 мин": ("5 min", "5 хв"),
    "15 мин": ("15 min", "15 хв"),
    "выкл": ("off", "вимк"),
    "сброшено": ("reset", "скинуто"),
    "{d}д {h}ч": ("{d}d {h}h", "{d}д {h}г"),
    "{h}ч {m}м": ("{h}h {m}m", "{h}г {m}хв"),
    "{m}м": ("{m}m", "{m}хв"),
    # ---- карточки
    "нет данных": ("no data", "немає даних"),
    "Облако сейчас отдаёт только другой лимит.\nЗначение появится, когда он сбросится,\n"
    "или если войти этим аккаунтом в Antigravity.":
        ("The cloud currently reports only the other limit.\nThe value will appear when that one resets,\n"
         "or if you sign in to Antigravity with this account.",
         "Хмара зараз віддає лише інший ліміт.\nЗначення з'явиться, коли він скинеться,\n"
         "або якщо увійти цим акаунтом в Antigravity."),
    "Google просит подтвердить этот аккаунт (Verify your account).\n"
    "Лимиты Gemini недоступны, пока вы не войдёте им в Antigravity\n"
    "и не подтвердите аккаунт.":
        ("Google asks to verify this account (Verify your account).\n"
         "Gemini limits are unavailable until you sign in with it in Antigravity\n"
         "and verify the account.",
         "Google просить підтвердити цей акаунт (Verify your account).\n"
         "Ліміти Gemini недоступні, доки ви не увійдете ним в Antigravity\n"
         "і не підтвердите акаунт."),
    "Войдите в {email} в открывшемся браузере…":
        ("Sign in to {email} in the browser that opened…", "Увійдіть у {email} у браузері, що відкрився…"),
    "в браузере выбран {got}, а не {email} — вход не обновлён":
        ("{got} was chosen in the browser, not {email} — the sign-in was not updated",
         "у браузері вибрано {got}, а не {email} — вхід не оновлено"),
    "Google просит подтвердить аккаунт": ("Google asks to verify the account", "Google просить підтвердити акаунт"),
    "Вход в {email} выполнен, но лимиты Gemini недоступны, пока аккаунт не подтверждён в Google.":
        ("Signed in to {email}, but Gemini limits are unavailable until the account is verified at Google.",
         "Вхід у {email} виконано, але ліміти Gemini недоступні, доки акаунт не підтверджено в Google."),
    "Подтвердить аккаунт": ("Verify the account", "Підтвердити акаунт"),
    "Зачем это нужно —": ("Why this is needed —", "Навіщо це потрібно —"),
    "справка Google": ("Google Help", "довідка Google"),
    "Готово": ("Done", "Готово"),
    "Вход в {email} выполнен. Эту вкладку можно закрыть.":
        ("Signed in to {email}. You can close this tab.", "Вхід у {email} виконано. Цю вкладку можна закрити."),
    "Сервер временно ограничил запросы — повторю через {min} мин":
        ("The server is temporarily limiting requests — will retry in {min} min",
         "Сервер тимчасово обмежив запити — повторю через {min} хв"),
    "Antigravity запущена; новая версия Antigravity не даёт проверить вход — проверьте аккаунт в самой Antigravity":
        ("Antigravity is running; the new Antigravity version does not allow checking the sign-in — check the account in Antigravity",
         "Antigravity запущена; нова версія Antigravity не дає перевірити вхід — перевірте акаунт у самій Antigravity"),
    "Google просит подтвердить аккаунт {email} — переключение отменено. Войдите в него заново кнопкой ↻ в "
    "«Управлении аккаунтами»":
        ("Google asks to verify the account {email} — the switch was cancelled. Sign in to it again with ↻ in "
         "“Manage accounts”",
         "Google просить підтвердити акаунт {email} — перемикання скасовано. Увійдіть у нього знову кнопкою ↻ в "
         "«Керуванні акаунтами»"),
    "Новой Antigravity нужен новый вход в {email} — переключение отменено. Войдите в него заново кнопкой ↻ в "
    "«Управлении аккаунтами»":
        ("The new Antigravity needs a new sign-in to {email} — the switch was cancelled. Sign in to it again with ↻ "
         "in “Manage accounts”",
         "Новій Antigravity потрібен новий вхід у {email} — перемикання скасовано. Увійдіть у нього знову кнопкою ↻ в "
         "«Керуванні акаунтами»"),
    "Вход не выполнен": ("Sign-in failed", "Вхід не виконано"),
    "неверный ответ Google": ("invalid response from Google", "неправильна відповідь Google"),
    "Вход {email} получен, но Google просит подтвердить аккаунт — ссылка на странице в браузере":
        ("Signed in to {email}, but Google asks to verify the account — the link is on the page in the browser",
         "Вхід {email} отримано, але Google просить підтвердити акаунт — посилання на сторінці в браузері"),
    "Вход «{name}» обновлён": ("Sign-in of “{name}” updated", "Вхід «{name}» оновлено"),
    "Войти в аккаунт заново — обновить вход":
        ("Sign in to the account again — refresh the sign-in", "Увійти в акаунт заново — оновити вхід"),
    "Сохранённое значение от {seen}.\nСейчас облако отдаёт другой лимит.":
        ("Saved value from {seen}.\nThe cloud currently reports a different limit.",
         "Збережене значення від {seen}.\nЗараз хмара віддає інший ліміт."),
    "Этот аккаунт сейчас вошёл в Antigravity": ("This account is signed in to Antigravity",
                                                   "Цей акаунт зараз увійшов в Antigravity"),
    "→ в Antigravity": ("→ to Antigravity", "→ в Antigravity"),
    "Сделать этот аккаунт текущим в Antigravity": ("Make this the current account of Antigravity",
                                                      "Зробити цей акаунт поточним в Antigravity"),
    # ---- названия лимитов и источников (в данных остаются русскими)
    "Неделя": ("Week", "Тиждень"),
    "5 часов": ("5 hours", "5 годин"),
    "Неделя Opus": ("Week Opus", "Тиждень Opus"),
    "Неделя Sonnet": ("Week Sonnet", "Тиждень Sonnet"),
    "Действующий лимит": ("Active limit", "Чинний ліміт"),
    "неделя": ("week", "тиждень"),
    "данные Antigravity": ("Antigravity data", "дані Antigravity"),
    "облако": ("cloud", "хмара"),
    "облако · действующий лимит": ("cloud · active limit", "хмара · чинний ліміт"),
    # ---- прогноз и график
    "хватит на {span}, до {when}": ("lasts {span}, until {when}", "вистачить на {span}, до {when}"),
    "до {when}": ("until {when}", "до {when}"),
    "Предупреждения по прогнозу": ("Forecast warnings", "Попередження за прогнозом"),
    "Карточки в две колонки": ("Cards in two columns", "Картки у дві колонки"),
    "MCP-сервер": ("MCP server", "MCP-сервер"),
    "MCP-сервер не запущен: порт {port} занят": ("MCP server not started: port {port} is busy",
                                                 "MCP-сервер не запущено: порт {port} зайнятий"),
    "MCP-сервер запущен — скопируйте промт для подключения в меню ⚙": (
        "MCP server started — copy the prompt to connect it in the ⚙ menu",
        "MCP-сервер запущено — скопіюйте промт для підключення в меню ⚙"),
    "MCP-сервер остановлен": ("MCP server stopped", "MCP-сервер зупинено"),
    "Сначала включите MCP-сервер": ("Turn on the MCP server first", "Спершу ввімкніть MCP-сервер"),
    "Промт для MCP-сервера скопирован": ("Prompt for the MCP server copied", "Промт для MCP-сервера скопійовано"),
    "Скопировать промт": ("Copy prompt", "Скопіювати промт"),
    # ---- окно «Сессии агентов» (1.7.0)
    "Исключён из MCP: аккаунт не виден через MCP-сервер, сессии на нём не открываются": ("Excluded from MCP: the account is not visible through the MCP server, no sessions are opened on it", "Виключено з MCP: акаунт не видно через MCP-сервер, сесії на ньому не відкриваються"),
    "MCP-сервер выключен — настройка начнёт действовать после его включения": ("The MCP server is off — the setting takes effect once it is on",
        "MCP-сервер вимкнено — налаштування почне діяти після його ввімкнення"),
    "Сменить модель, уровень размышлений и режим": ("Change the model, thinking level and mode", "Змінити модель, рівень міркувань і режим"),
    "Модель и режим…": ("Model and mode…",
        "Модель і режим…"),
    "Сменить модель, уровень размышлений или режим разрешений — со следующего сообщения": ("Change the model, thinking level or permission mode — from the next message",
        "Змінити модель, рівень міркувань або режим дозволів — з наступного повідомлення"),
    "Сохранено — со следующего сообщения": ("Saved — from the next message",
        "Збережено — з наступного повідомлення"),
    "Модель": ("Model",
        "Модель"),
    "Уровень размышлений": ("Thinking level",
        "Рівень міркувань"),
    "Режим": ("Mode",
        "Режим"),
    "список моделей ещё не получен": ("the model list is not known yet",
        "список моделей ще не отримано"),
    "Спрашивать разрешения": ("Ask for permissions",
        "Питати дозволи"),
    "Правки без вопроса": ("Edits without asking",
        "Правки без питань"),
    "Авто": ("Auto",
        "Авто"),
    "План — без изменений": ("Plan — no changes",
        "План — без змін"),
    "Доступен через MCP-сервер — щёлкните, чтобы исключить": ("Available through the MCP server — click to exclude", "Доступний через MCP-сервер — клацніть, щоб виключити"),
    "Цитировать": ("Quote", "Цитувати"),
    "Вставить выделенный в ленте текст в сообщение как цитату": ("Insert the text selected in the feed into the message as a quote", "Вставити виділений у стрічці текст у повідомлення як цитату"),
    "код {code}": ("code {code}", "код {code}"),
    "Вырезать": ("Cut", "Вирізати"),
    "Копировать": ("Copy", "Копіювати"),
    "Вставить": ("Paste", "Вставити"),
    "Выделить всё": ("Select all", "Виділити все"),
    "Сессии": ("Sessions", "Сесії"),
    "Сессии агентов": ("Agent sessions", "Сесії агентів"),
    "Сессии агентов, запущенные моделями через MCP-сервер": ("Agent sessions started by models through the MCP server", "Сесії агентів, запущені моделями через MCP-сервер"),
    "Сессия агента {n}: {state}": ("Agent session {n}: {state}", "Сесія агента {n}: {state}"),
    "запуск": ("starting", "запуск"),
    "работает": ("working", "працює"),
    "ожидание": ("waiting", "очікування"),
    "режим": ("mode", "режим"),
    "ждёт разрешения": ("waiting for permission", "чекає дозволу"),
    "ждёт сообщения": ("waiting for a message", "чекає повідомлення"),
    "приостановлена": ("suspended", "призупинена"),
    "закрыта": ("closed", "закрита"),
    "Вы": ("You", "Ви"),
    "правило": ("rule", "правило"),
    "Закрыть сессию": ("Close session", "Закрити сесію"),
    "Прервать": ("Stop", "Перервати"),
    "Сессий агентов: {n}": ("Agent sessions: {n}", "Сесій агентів: {n}"),
    "одна из них ждёт разрешения": ("one of them is waiting for permission", "одна з них чекає дозволу"),
    "Закрыть": ("Close", "Закрити"),
    "Закрыть сессии": ("Close sessions", "Закрити сесії"),
    "Закрыть все сессии": ("Close all sessions", "Закрити всі сесії"),
    "Закрыть все сессии?": ("Close all sessions?", "Закрити всі сесії?"),
    "Сессий: {n}, из них работают сейчас: {active}. Их текущая работа будет прервана; закрытую сессию можно позже продолжить.": ("Sessions: {n}, working right now: {active}. Their current work will be stopped; a closed session can be continued later.", "Сесій: {n}, з них працюють зараз: {active}. Їхню поточну роботу буде перервано; закриту сесію можна пізніше продовжити."),
    "Прервать сессию": ("Interrupt session", "Перервати сесію"),
    "Возобновить": ("Resume", "Відновити"),
    "Запустить сессию снова — агент помнит разговор": ("Start the session again — the agent remembers the conversation", "Запустити сесію знову — агент пам'ятає розмову"),
    "Разрешить действие, о котором просит агент": ("Allow the action the agent asks for", "Дозволити дію, про яку просить агент"),
    "Отклонить действие, о котором просит агент": ("Reject the action the agent asks for", "Відхилити дію, про яку просить агент"),
    "Изменить название сессии": ("Change the session title", "Змінити назву сесії"),
    "Рабочая папка": ("Working folder", "Робоча тека"),
    "Открыть в Проводнике папку, в которой работает агент": ("Open the folder the agent works in, in File Explorer", "Відкрити в Провіднику теку, в якій працює агент"),
    "Скопировать ID": ("Copy ID", "Скопіювати ID"),
    "Удалить": ("Delete", "Видалити"),
    "Удалить сессию с лентой — продолжить её будет нельзя": ("Delete the session with its feed — it cannot be continued", "Видалити сесію зі стрічкою — продовжити її буде неможливо"),
    "Удалить сессию?": ("Delete the session?", "Видалити сесію?"),
    "Сессия «{title}» будет закрыта и удалена вместе с лентой — продолжить её будет нельзя.": ("The session “{title}” will be closed and deleted with its feed — it cannot be continued.", "Сесію «{title}» буде закрито й видалено разом зі стрічкою — продовжити її буде неможливо."),
    "Агент сейчас работает — его текущая работа будет прервана.": ("The agent is working now — its current work will be stopped.", "Агент зараз працює — його поточну роботу буде перервано."),
    "Скопировать ID сессии — по нему оркестратор продолжает работу в ней": ("Copy the session ID — the orchestrator uses it to continue the session", "Скопіювати ID сесії — за ним оркестратор продовжує роботу в ній"),
    "ID сессии скопирован: {id}": ("Session ID copied: {id}", "ID сесії скопійовано: {id}"),
    "Сессия возобновлена": ("Session resumed", "Сесію відновлено"),
    "Остановить текущий ход агента": ("Stop the agent's current turn", "Зупинити поточний хід агента"),
    "Остановить агента; позже сессию можно продолжить сообщением": ("Stop the agent; the session can be continued later with a message", "Зупинити агента; пізніше сесію можна продовжити повідомленням"),
    "Отклонить": ("Reject", "Відхилити"),
    "Разрешить": ("Allow", "Дозволити"),
    "Отправить": ("Send", "Надіслати"),
    "Отправить сообщение агенту (Ctrl+Enter)": ("Send a message to the agent (Ctrl+Enter)", "Надіслати повідомлення агенту (Ctrl+Enter)"),
    "Сессий пока нет. Их открывает модель-оркестратор через MCP-сервер (⚙ → MCP-сервер → «Скопировать промт»).": ("No sessions yet. An orchestrator model opens them through the MCP server (⚙ → MCP server → “Copy prompt”).", "Сесій поки немає. Їх відкриває модель-оркестратор через MCP-сервер (⚙ → MCP-сервер → «Скопіювати промт»)."),
    "без названия": ("untitled", "без назви"),
    "запустил: {who}": ("started by: {who}", "запустив: {who}"),
    "Сессия не выбрана": ("No session selected", "Сесію не вибрано"),
    "состояние: {state}": ("state: {state}", "стан: {state}"),
    "папка: {cwd}": ("folder: {cwd}", "тека: {cwd}"),
    "режим: {mode}": ("mode: {mode}", "режим: {mode}"),
    "навыки: {names}": ("skills: {names}", "навички: {names}"),
    "MCP: {names}": ("MCP: {names}", "MCP: {names}"),
    "разрешено без вопроса: {rules}": ("allowed without asking: {rules}", "дозволено без запиту: {rules}"),
    "Агент просит разрешения: {what}": ("The agent asks for permission: {what}", "Агент просить дозволу: {what}"),
    "Сообщение": ("Message", "Повідомлення"),
    "Агент": ("Agent", "Агент"),
    "Запрос разрешения: {what}": ("Permission request: {what}", "Запит дозволу: {what}"),
    "{decision}: {what} — {who}": ("{decision}: {what} — {who}", "{decision}: {what} — {who}"),
    "Разрешено": ("Allowed", "Дозволено"),
    "Отклонено": ("Rejected", "Відхилено"),
    "…": ("…", "…"),
    "Сессия закрыта": ("Session closed", "Сесію закрито"),
    "сессия закрыта": ("session closed", "сесію закрито"),
    "сессия возобновлена": ("session resumed", "сесію відновлено"),
    "ход прерван": ("turn stopped", "хід перервано"),
    "процесс агента завершился": ("the agent process exited", "процес агента завершився"),
    "Копирует промт для подключения MCP-сервера. Вставьте его в строку сообщения вашего агента (Claude Code, Codex "
    "или Antigravity) и отправьте — агент подключит сервер сам.": (
        "Copies a prompt that connects the MCP server. Paste it into your agent's message box (Claude Code, Codex or "
        "Antigravity) and send it — the agent will connect the server itself.",
        "Копіює промт для підключення MCP-сервера. Вставте його в рядок повідомлення вашого агента (Claude Code, "
        "Codex або Antigravity) і надішліть — агент підключить сервер сам."),
    "Удалить аккаунт из AI Limits": ("Remove the account from AI Limits", "Видалити акаунт з AI Limits"),
    "Переименовать": ("Rename", "Перейменувати"),
    "Подключи себе MCP-сервер «ai-limits» по ссылке {url} (транспорт Streamable HTTP). Используй свою команду "
    "добавления MCP-серверов, например: Claude Code — claude mcp add --transport http --scope user ai-limits \"{url}\"; "
    "Codex — codex mcp add ai-limits --url \"{url}\"; Antigravity (agy) — agy mcp add ai-limits \"{url}\". Если "
    "сервер с этим именем уже есть — замени его. В ссылке ключ доступа: не показывай её и не записывай в файлы "
    "проектов. После подключения скажи, что сервер появится в новом сеансе.": (
        "Connect the MCP server \"ai-limits\" at {url} (Streamable HTTP transport). Use your own command for adding "
        "MCP servers, for example: Claude Code — claude mcp add --transport http --scope user ai-limits \"{url}\"; "
        "Codex — codex mcp add ai-limits --url \"{url}\"; Antigravity (agy) — agy mcp add ai-limits \"{url}\". If a "
        "server with this name already exists, replace it. The link contains an access key: do not show it or write "
        "it into project files. When done, say that the server appears in a new session.",
        "Підключи собі MCP-сервер «ai-limits» за посиланням {url} (транспорт Streamable HTTP). Використай свою "
        "команду додавання MCP-серверів, наприклад: Claude Code — claude mcp add --transport http --scope user "
        "ai-limits \"{url}\"; Codex — codex mcp add ai-limits --url \"{url}\"; Antigravity (agy) — agy mcp add "
        "ai-limits \"{url}\". Якщо сервер із цією назвою вже є — заміни його. У посиланні ключ доступу: не показуй "
        "його й не записуй у файли проєктів. Після підключення скажи, що сервер з'явиться в новому сеансі."),
    "Затем установи себе навык «ai-limits»: создай файл SKILL.md с текстом из блока ниже в "
    "папке навыков своей программы — Claude Code: ~\\.claude\\skills\\ai-limits\\SKILL.md; Codex: "
    "~\\.codex\\skills\\ai-limits\\SKILL.md (если задан CODEX_HOME — в его папке skills); Antigravity (agy): "
    "~\\.gemini\\config\\skills\\ai-limits\\SKILL.md. Если такой навык уже есть — замени его. Ссылку с "
    "ключом в навык не записывай. Навык тоже появится в новом сеансе.": (
        "Then install the skill \"ai-limits\": create the file SKILL.md with the text of the block below "
        "in the skills folder of your program — Claude Code: ~\\.claude\\skills\\ai-limits\\SKILL.md; "
        "Codex: ~\\.codex\\skills\\ai-limits\\SKILL.md (if CODEX_HOME is set, in its skills folder); Antigravity "
        "(agy): ~\\.gemini\\config\\skills\\ai-limits\\SKILL.md. If the skill already exists, replace it. Do not "
        "write the link with the key into the skill. The skill too appears in a new session.",
        "Потім встанови собі навичку «ai-limits»: створи файл SKILL.md з текстом із блоку нижче у "
        "теці навичок своєї програми — Claude Code: ~\\.claude\\skills\\ai-limits\\SKILL.md; Codex: "
        "~\\.codex\\skills\\ai-limits\\SKILL.md (якщо задано CODEX_HOME — у його теці skills); Antigravity (agy): "
        "~\\.gemini\\config\\skills\\ai-limits\\SKILL.md. Якщо така навичка вже є — заміни її. Посилання з "
        "ключем у навичку не записуй. Навичка теж з'явиться в новому сеансі."),
    "Расход за 7 дней": ("Usage over 7 days", "Витрата за 7 днів"),
    "Расход за сутки": ("Usage over 24 hours", "Витрата за добу"),
    "Истории пока нет — она копится при каждом обновлении": ("No history yet — it builds up with every refresh",
                                                            "Історії поки немає — вона накопичується з кожним оновленням"),
    "При таком темпе {line} — раньше сброса ({reset}).":
        ("At this pace it {line} — before the reset ({reset}).",
         "За такого темпу {line} — раніше скидання ({reset})."),
    "При таком темпе лимита хватит до сброса.": ("At this pace the limit lasts until the reset.",
                                                "За такого темпу ліміту вистачить до скидання."),
    "Прогноза нет: мало данных или расход не растёт.": ("No forecast: not enough data, or usage is not growing.",
                                                       "Прогнозу немає: мало даних або витрата не зростає."),
    "При таком темпе закончится раньше сброса": ("At this pace runs out before the reset",
                                                "За такого темпу закінчиться раніше скидання"),
    # ---- меню и всплывающие окна
    "Нет": ("No", "Ні"),
    "Да": ("Yes", "Так"),
    "Поверх всех окон": ("Always on top", "Поверх усіх вікон"),
    "Автозапуск: {error}": ("Autostart: {error}", "Автозапуск: {error}"),
    "Сворачивать в трей": ("Minimize to tray", "Згортати в трей"),
    "Сворачивать в трей при закрытии": ("Close to tray", "Згортати в трей під час закриття"),
    "Автозапуск после старта системы": ("Start with Windows", "Автозапуск після старту системи"),
    "Автообновление": ("Auto refresh", "Автооновлення"),
    "Порог предупреждения": ("Warning threshold", "Поріг попередження"),
    "Язык": ("Language", "Мова"),
    "Открыть папку данных": ("Open data folder", "Відкрити папку даних"),
    "Не удалось открыть папку: {error}": ("Could not open the folder: {error}", "Не вдалося відкрити папку: {error}"),
    "Израсходовано больше {pct}% лимита": ("More than {pct}% of the limit used", "Витрачено понад {pct}% ліміту"),
    "и ещё {n}": ("and {n} more", "і ще {n}"),
    # ---- трей
    "Открыть": ("Open", "Відкрити"),
    "Обновить": ("Refresh", "Оновити"),
    "Выход": ("Exit", "Вихід"),
    "загрузка": ("loading", "завантаження"),
    "загрузка…": ("loading…", "завантаження…"),
    "ошибка": ("error", "помилка"),
    "{name}  нед {week} · 5ч {five}": ("{name}  wk {week} · 5h {five}", "{name}  тиж {week} · 5г {five}"),
    # ---- сообщения логики, которые видны в окне
    "нет OAuth-ключей Antigravity — задайте их: python limits.py keys или переменные окружения (см. README)":
        ("Antigravity OAuth keys are missing — set them: python limits.py keys, or environment variables (see README)",
         "немає OAuth-ключів Antigravity — задайте їх: python limits.py keys або змінні середовища (див. README)"),
    "сеть: {reason}": ("network: {reason}", "мережа: {reason}"),
    "Подписка не активна — Anthropic не пускает этот аккаунт. Оплатите подписку или удалите аккаунт": (
        "Subscription is not active — Anthropic does not let this account in. Pay for the subscription or remove "
        "the account",
        "Підписка не активна — Anthropic не пускає цей акаунт. Оплатіть підписку або видаліть акаунт"),
    "Нет связи с сервером": ("No connection to the server", "Немає зв'язку з сервером"),
    "нет ~/.claude/.credentials.json — войдите в Claude Code командой `claude`":
        ("~/.claude/.credentials.json not found — sign in to Claude Code with `claude`",
         "немає ~/.claude/.credentials.json — увійдіть у Claude Code командою `claude`"),
    "Claude Code не залогинен через подписку (claudeAiOauth нет)":
        ("Claude Code is not signed in with a subscription (no claudeAiOauth)",
         "Claude Code не увійшов через підписку (claudeAiOauth немає)"),
    "токен аккаунта не расшифрован (данные с другого компьютера?) — добавьте аккаунт заново":
        ("the account token cannot be decrypted (data from another computer?) — add the account again",
         "токен акаунта не розшифровано (дані з іншого комп'ютера?) — додайте акаунт знову"),
    "Готово, можно закрыть вкладку.": ("Done, you can close this tab.", "Готово, вкладку можна закрити."),
    "Ошибка входа, см. консоль.": ("Sign-in error.", "Помилка входу."),
    "вход не завершён: {reason}": ("sign-in not completed: {reason}", "вхід не завершено: {reason}"),
    "таймаут": ("timeout", "таймаут"),
    "Google не выдал refresh_token — попробуйте ещё раз": ("Google did not return a refresh token — try again",
                                                          "Google не видав refresh_token — спробуйте ще раз"),
    "Antigravity не закрылся за {timeout} с": ("Antigravity did not close in {timeout} s",
                                               "Antigravity не закрився за {timeout} с"),
    "Исполняемый файл Antigravity не найден: {exe}": ("Antigravity executable not found: {exe}",
                                                         "Виконуваний файл Antigravity не знайдено: {exe}"),
    "Не указан email аккаунта для Antigravity": ("No account email given for Antigravity", "Не вказано email акаунта для Antigravity"),
    "Аккаунт {email} не найден в {file}": ("Account {email} not found in {file}", "Акаунт {email} не знайдено в {file}"),
    "У аккаунта {email} отсутствует refresh_token": ("Account {email} has no refresh token",
                                                    "В акаунта {email} немає refresh_token"),
    "Проверка токена Google…": ("Checking the Google token…", "Перевірка токена Google…"),
    "Не удалось обновить токен для {email}: {error}": ("Could not refresh the token for {email}: {error}",
                                                      "Не вдалося оновити токен для {email}: {error}"),
    "Google не вернул access_token для {email}": ("Google did not return an access token for {email}",
                                                 "Google не повернув access_token для {email}"),
    "Не найден Antigravity.exe — убедитесь, что Antigravity установлена":
        ("Antigravity.exe not found — make sure Antigravity is installed",
         "Не знайдено Antigravity.exe — переконайтеся, що Antigravity встановлено"),
    "Резервное копирование прежних настроек…": ("Backing up the current credentials…",
                                               "Резервне копіювання попередніх налаштувань…"),
    "Закрытие Antigravity…": ("Closing Antigravity…", "Закриття Antigravity…"),
    "Подстановка токена в Credential Manager и настройки…": ("Writing the token to Credential Manager and settings…",
                                                            "Підставлення токена в Credential Manager і налаштування…"),
    "Перезапуск Antigravity…": ("Restarting Antigravity…", "Перезапуск Antigravity…"),
    "Проверка входа через GetUserStatus…": ("Checking the sign-in…", "Перевірка входу…"),
    "в Antigravity обнаружен аккаунт {found}, а не {email}": ("Antigravity shows account {found}, not {email}",
                                                     "в Antigravity виявлено акаунт {found}, а не {email}"),
    "Antigravity не вошла в аккаунт за {timeout} с": ("Antigravity did not sign in within {timeout} s",
                                              "Antigravity не увійшла в акаунт за {timeout} с"),
    "Antigravity не ответила за {timeout} с — проверьте аккаунт в самой Antigravity":
        ("Antigravity did not respond within {timeout} s — check the account in Antigravity itself",
         "Antigravity не відповіла за {timeout} с — перевірте акаунт у самій Antigravity"),
    "Не получилось — возвращаю прежний аккаунт Antigravity…": ("It did not work — restoring the previous Antigravity account…",
                                                      "Не вийшло — повертаю попередній акаунт Antigravity…"),
    "{error}. Вернуть прежний аккаунт тоже не удалось ({error2}) — копии лежат в {folder}, журнал: {log}":
        ("{error}. Restoring the previous account failed too ({error2}) — backups are in {folder}, log: {log}",
         "{error}. Повернути попередній акаунт теж не вдалося ({error2}) — копії лежать у {folder}, журнал: {log}"),
    "{error}. Прежний аккаунт Antigravity ({previous}) возвращён (журнал: {log})":
        ("{error}. The previous Antigravity account ({previous}) was restored (log: {log})",
         "{error}. Попередній акаунт Antigravity ({previous}) повернуто (журнал: {log})"),
    "без входа": ("not signed in", "без входу"),
    "Резервных копий нет в {folder}": ("No backups in {folder}", "Резервних копій немає в {folder}"),
    "Сохранение нынешних учётных данных…": ("Saving the current credentials…", "Збереження поточних облікових даних…"),
    "Возврат учётных данных из копии…": ("Restoring the credentials from the backup…",
                                        "Повернення облікових даних із копії…"),
    "Запуск Antigravity…": ("Starting Antigravity…", "Запуск Antigravity…"),
    "Antigravity не запущена — откройте её и повторите": ("Antigravity is not running — open it and try again",
                                                             "Antigravity не запущено — відкрийте її та повторіть"),
    "Antigravity: выход из текущего аккаунта…": ("Antigravity: signing out of the current account…",
                                        "Antigravity: вихід із поточного акаунта…"),
    "Выберите аккаунт в открывшемся окне Google…": ("Choose an account in the Google window that opened…",
                                                   "Виберіть акаунт у вікні Google, що відкрилося…"),
    "Antigravity не выполнила вход: {error}": ("Antigravity did not sign in: {error}", "Antigravity не виконала вхід: {error}"),
    "Antigravity ответила, но вход не выполнен — войдите в самой Antigravity": ("Antigravity responded but did not sign in — sign in in Antigravity itself",
                                                               "Antigravity відповіла, але вхід не виконано — увійдіть у самій Antigravity"),
    "Вход не выполнен за 5 минут — войдите в самой Antigravity (журнал: {log})":
        ("Sign-in was not completed in 5 minutes — sign in in Antigravity itself (log: {log})",
         "Вхід не виконано за 5 хвилин — увійдіть у самій Antigravity (журнал: {log})"),
    "Понятно": ("OK", "Зрозуміло"),
    "Поиск ключей {product}…": ("Looking for {product} keys…", "Пошук ключів {product}…"),
    "Установите {product}": ("Install {product}", "Установіть {product}"),
    "Чтобы добавить аккаунт {service}, установите {product} на этот компьютер.":
        ("To add a {service} account, install {product} on this computer.",
         "Щоб додати акаунт {service}, установіть {product} на цей комп'ютер."),
    "Поддержать звездой на GitHub": ("Support with a star on GitHub", "Підтримати зіркою на GitHub"),
    "Проверить обновления": ("Check for updates", "Перевірити оновлення"),
    "Проверка обновлений…": ("Checking for updates…", "Перевірка оновлень…"),
    "Установлена последняя версия": ("You are on the latest version", "Встановлено останню версію"),
    "Доступна версия {ver}": ("Version {ver} available", "Доступна версія {ver}"),
    "Версия: v{cur}  •  GitHub: v{lat}": ("Version: v{cur}  •  GitHub: v{lat}", "Версія: v{cur}  •  GitHub: v{lat}"),
    "Версия: v{cur}": ("Version: v{cur}", "Версія: v{cur}"),
    "Скачать и установить v{ver}": ("Download and install v{ver}", "Завантажити та встановити v{ver}"),
    "Открыть релиз на GitHub": ("Open release on GitHub", "Відкрити реліз на GitHub"),
    "Не удалось проверить обновления": ("Could not check for updates", "Не вдалося перевірити оновлення"),
    "Загрузка обновления… {pct}%": ("Downloading update… {pct}%", "Завантаження оновлення… {pct}%"),
    "Загрузка обновления…": ("Downloading update…", "Завантаження оновлення…"),
    "Проверка SHA-256 и перезапуск…": ("Verifying SHA-256 and restarting…", "Перевірка SHA-256 і перезапуск…"),
    "Контрольная сумма SHA-256 не совпала": ("SHA-256 checksum mismatch", "Контрольна сума SHA-256 не збіглася"),
    "Автообновление доступно только для собранного AI Limits.exe":
        ("Auto-update is only available for the packaged AI Limits.exe",
         "Автооновлення доступне лише для зібраного AI Limits.exe"),
    "Ошибка обновления: {error}": ("Update failed: {error}", "Помилка оновлення: {error}"),
    # ---- подсказки меню ⚙ (30.11.2026)
    "Окно AI Limits всегда поверх других окон": ("Keep the AI Limits window above other windows", "Вікно AI Limits завжди поверх інших вікон"),
    "Кнопка «—» прячет окно в трей, а не на панель задач": ("The “—” button hides the window to the tray instead of the taskbar", "Кнопка «—» ховає вікно в трей, а не на панель завдань"),
    "Крестик окна прячет AI Limits в трей — программа продолжает работать в фоне; выйти — через меню значка в трее": ("The window’s close button hides AI Limits to the tray — it keeps running in the background; quit from the tray icon menu", "Хрестик вікна ховає AI Limits у трей — програма далі працює у фоні; вийти — через меню значка в треї"),
    "Запускать AI Limits при входе в Windows": ("Start AI Limits when you sign in to Windows", "Запускати AI Limits під час входу в Windows"),
    "Всплывающее предупреждение, если при нынешнем темпе недельного лимита не хватит до его сброса": ("A pop-up warning when, at the current pace, a weekly limit will run out before it resets", "Спливне попередження, якщо за поточного темпу тижневого ліміту не вистачить до його скидання"),
    "Плитки аккаунтов — в две колонки, окно становится шире": ("Account tiles in two columns; the window gets wider", "Плитки акаунтів — у дві колонки, вікно стає ширшим"),
    "Сервер для ИИ-агентов: ваши агенты смогут создавать сессии субагентов и видеть текущие лимиты на аккаунтах, которые добавлены в AI Limits": ("A server for AI agents: your agents can create sub-agent sessions and see the current limits of the accounts added to AI Limits", "Сервер для ШІ-агентів: ваші агенти зможуть створювати сесії субагентів і бачити поточні ліміти акаунтів, доданих до AI Limits"),
    "Как часто обновлять лимиты": ("How often to refresh the limits", "Як часто оновлювати ліміти"),
    "Всплывающее предупреждение, когда расход любого лимита дойдёт до выбранного процента; «выкл» — без предупреждений": ("A pop-up warning when any limit’s usage reaches the chosen percentage; “off” — no warnings", "Спливне попередження, коли витрата будь-якого ліміту дійде до вибраного відсотка; «вимк» — без попереджень"),
    "Язык интерфейса": ("Interface language", "Мова інтерфейсу"),
    "Открыть в Проводнике папку с настройками, историей лимитов и журналом AI Limits": ("Open the folder with AI Limits settings, limit history and log in Explorer", "Відкрити в Провіднику теку з налаштуваннями, історією лімітів і журналом AI Limits"),
    "Проверить, есть ли новая версия AI Limits на GitHub": ("Check GitHub for a new version of AI Limits", "Перевірити, чи є нова версія AI Limits на GitHub"),
    "Закрыть все": ("Close all", "Закрити всі"),
    "Закрытые сессии можно возобновить или удалить; через 7 дней они удаляются сами": ("Closed sessions can be resumed or deleted; they are deleted on their own after 7 days", "Закриті сесії можна відновити чи видалити; через 7 днів вони видаляються самі"),
    "Открыть в Проводнике: {path}": ("Open in Explorer: {path}", "Відкрити в Провіднику: {path}"),
    "Добавить файлы (можно и перетащить в окно)": ("Add files (you can also drag them into the window)", "Додати файли (можна й перетягнути у вікно)"),
    "Отправить сообщение (Enter); Shift+Enter — новая строка": ("Send the message (Enter); Shift+Enter — new line", "Надіслати повідомлення (Enter); Shift+Enter — новий рядок"),
    "Закрытые ({n})": ("Closed ({n})", "Закриті ({n})"),
    "Код скопирован": ("Code copied", "Код скопійовано"),
    "Файлы для агента": ("Files for the agent", "Файли для агента"),
    "Добавлено файлов: {n}": ("Files added: {n}", "Додано файлів: {n}"),
    "Удалить все закрытые": ("Delete all closed", "Видалити всі закриті"),
    "Удалить все закрытые сессии вместе с их лентами": ("Delete all closed sessions together with their feeds", "Видалити всі закриті сесії разом з їхніми стрічками"),
    "Удалить все закрытые сессии?": ("Delete all closed sessions?", "Видалити всі закриті сесії?"),
    "Закрытых сессий: {n}. Они будут удалены вместе с лентами — продолжить их будет нельзя.": ("Closed sessions: {n}. They will be deleted with their feeds — they can't be continued.", "Закритих сесій: {n}. Їх буде видалено разом зі стрічками — продовжити їх буде неможливо."),
    "Перенести на аккаунт…": ("Move to account…", "Перенести на акаунт…"),
    "Продолжить сессию под другим аккаунтом того же агента — разговор сохраняется": ("Continue the session under another account of the same agent — the conversation is kept", "Продовжити сесію під іншим акаунтом того самого агента — розмова зберігається"),
    "Перенести на аккаунт": ("Move to account", "Перенести на акаунт"),
    "Сессия перенесена на {name}": ("Session moved to {name}", "Сесію перенесено на {name}"),
    "других аккаунтов этого агента нет": ("no other accounts of this agent", "інших акаунтів цього агента немає"),
    "Claude: закрываю приложение…": ("Claude: closing the app…", "Claude: закриваю застосунок…"),
    "Claude: запускаю приложение…": ("Claude: starting the app…", "Claude: запускаю застосунок…"),
    "Claude не закрылся за {timeout} с": ("Claude did not close within {timeout} s", "Claude не закрився за {timeout} с"),
    'Приложение Claude закроется вместе со всеми окнами и сессиями Claude Code в нём — идущая работа прервётся. Затем оно откроется под этим аккаунтом.': ('The Claude app will close with all its windows and Claude Code sessions — work in progress will stop. Then it opens under this account.', 'Застосунок Claude закриється разом з усіма вікнами та сесіями Claude Code в ньому — поточна робота перерветься. Потім він відкриється під цим акаунтом.'),
    'Консольный Claude Code тоже перейдёт на этот аккаунт. Прежний вход сохранится в AI Limits — на него можно вернуться.': ('The Claude Code console also switches to this account. The current sign-in is kept in AI Limits, so you can switch back.', 'Консольний Claude Code теж перейде на цей акаунт. Попередній вхід збережеться в AI Limits — до нього можна повернутися.'),
    'В приложении Claude этот аккаунт ещё не входил — оно откроется на экране входа: войдите один раз, дальше смена пройдёт без входа.': ('This account has not signed in to the Claude app yet — it will open on the sign-in screen: sign in once, later switches need no sign-in.', 'У застосунку Claude цей акаунт ще не входив — він відкриється на екрані входу: увійдіть один раз, далі зміна пройде без входу.'),
    'Приложение Claude работает в фоне: оно закроется вместе с сессиями Claude Code в нём — идущая работа прервётся. Снова запускаться оно не будет.': ('The Claude app runs in the background: it will close with its Claude Code sessions — work in progress will stop. It will not start again.', 'Застосунок Claude працює у фоні: він закриється разом із сесіями Claude Code в ньому — поточна робота перерветься. Знову запускатися він не буде.'),
    'Приложение Claude закрыто — сменится только вход, приложение не запустится.': ('The Claude app is closed — only the sign-in changes, the app will not start.', 'Застосунок Claude закритий — зміниться лише вхід, застосунок не запуститься.'),
    'Приложение Codex работает в фоне: оно закроется, незавершённые ответы прервутся; снова запускаться не будет. Прежний вход сохранится в AI Limits — на него можно вернуться.': ('The Codex app runs in the background: it will close and unfinished replies will stop; it will not start again. The current sign-in is kept in AI Limits, so you can switch back.', 'Застосунок Codex працює у фоні: він закриється, незавершені відповіді перерветься; знову запускатися не буде. Попередній вхід збережеться в AI Limits — до нього можна повернутися.'),
    'Приложение Codex закрыто — сменится только вход, приложение не запустится. Прежний вход сохранится в AI Limits — на него можно вернуться.': ('The Codex app is closed — only the sign-in changes, the app will not start. The current sign-in is kept in AI Limits, so you can switch back.', 'Застосунок Codex закритий — зміниться лише вхід, застосунок не запуститься. Попередній вхід збережеться в AI Limits — до нього можна повернутися.'),
    'Antigravity закрыта — сменится только вход, Antigravity не запустится.': ('Antigravity is closed — only the sign-in changes, Antigravity will not start.', 'Antigravity закрита — зміниться лише вхід, Antigravity не запуститься.'),
    'Вход Antigravity сменён на {email} — при запуске она войдёт под ним': ('Antigravity sign-in changed to {email} — it will use it when started', 'Вхід Antigravity змінено на {email} — під час запуску вона увійде під ним'),
    'Вход сменён, но приложение Claude не открылось — запустите его сами': ('Sign-in changed, but the Claude app did not open — start it yourself', 'Вхід змінено, але застосунок Claude не відкрився — запустіть його самі'),
    'Прежний вход сохранится в AI Limits — на него можно вернуться.': ('The current sign-in is kept in AI Limits, so you can switch back.', 'Попередній вхід збережеться в AI Limits — до нього можна повернутися.'),
    'Приложение Codex закроется вместе со всеми окнами — незавершённые ответы прервутся. Затем оно откроется под этим аккаунтом.': ('The Codex app will close with all its windows — unfinished replies will stop. Then it opens under this account.', 'Застосунок Codex закриється разом з усіма вікнами — незавершені відповіді перервуться. Потім він відкриється під цим акаунтом.'),
    'Приложение Codex работает в фоне: оно закроется, незавершённые ответы прервутся. Снова запускаться оно не будет.': ('The Codex app runs in the background: it will close and unfinished replies will stop. It will not start again.', 'Застосунок Codex працює у фоні: він закриється, незавершені відповіді перервуться. Знову запускатися він не буде.'),
    'Antigravity закроется вместе со всеми окнами — незавершённые ответы агента прервутся. Затем она откроется под этим аккаунтом.': ('Antigravity will close with all its windows — unfinished agent replies will stop. Then it opens under this account.', 'Antigravity закриється разом з усіма вікнами — незавершені відповіді агента перервуться. Потім вона відкриється під цим акаунтом.'),
    'Перенести все': ('Move all', 'Перенести всі'),
    'в архиве': ('archived', 'в архіві'),
    'форк': ('fork', 'форк'),
    'Облачные сессии (без папки) хранятся на сервере и не переносятся.': ('Cloud sessions (no folder) live on the server and are not moved.', 'Хмарні сесії (без папки) зберігаються на сервері й не переносяться.'),
    'этот аккаунт': ('this account', 'цей акаунт'),
    'Приложение Claude закроется вместе со всеми окнами и сессиями Claude Code в нём — идущая работа прервётся. Затем оно откроется снова.': ('The Claude app will close with all its windows and Claude Code sessions — work in progress will stop. Then it opens again.', 'Застосунок Claude закриється разом з усіма вікнами та сесіями Claude Code в ньому — поточна робота перерветься. Потім він відкриється знову.'),
    'Для всех совпадений ({n})': ('For all matches ({n})', 'Для всіх збігів ({n})'),
    'Сессия «{title}» уже есть у этого аккаунта': ('Session “{title}” already exists on this account', 'Сесія «{title}» вже є в цього акаунта'),
    'У этого аккаунта: последняя работа {a}. Переносимая: {b}. Разговор у них общий — различаются название, модель и режим.': ('On this account: last activity {a}. Being moved: {b}. They share one conversation — only the title, model and mode differ.', 'У цього акаунта: остання робота {a}. Та, що переноситься: {b}. Розмова в них спільна — відрізняються назва, модель і режим.'),
    'Заменить': ('Replace', 'Замінити'),
    'Пропустить': ('Skip', 'Пропустити'),
    'Перенос сессий не удался — всё возвращено как было: {error}': ('Moving sessions failed — everything was put back: {error}', 'Перенесення сесій не вдалося — усе повернуто як було: {error}'),
    'возвращено сессий: {n}': ('sessions returned: {n}', 'повернуто сесій: {n}'),
    'перенесено сессий: {n}': ('sessions moved: {n}', 'перенесено сесій: {n}'),
    'пропущено: {n}': ('skipped: {n}', 'пропущено: {n}'),
    'Приложение Claude не установлено': ('The Claude app is not installed', 'Застосунок Claude не встановлено'),
    'Приложение Claude сейчас не вошло ни в один аккаунт — переносить некуда': ('The Claude app is not signed in to any account now — nowhere to move to', 'Застосунок Claude зараз не увійшов у жоден акаунт — переносити нікуди'),
    'Отменить последний перенос': ('Undo the last move', 'Скасувати останнє перенесення'),
    'На других аккаунтах нет сессий для переноса.': ('Other accounts have no sessions to move.', 'На інших акаунтах немає сесій для перенесення.'),
    'Перенести сессии Claude на «{name}»': ('Move Claude sessions to “{name}”', 'Перенести сесії Claude на «{name}»'),
    'Перенести сессии Claude на «{name}»?': ('Move Claude sessions to “{name}”?', 'Перенести сесії Claude на «{name}»?'),
    'Отмена': ('Cancel', 'Скасувати'),
    'Отмеченные сессии других аккаунтов перейдут на этот аккаунт; разговоры сохранятся.': ('The checked sessions of other accounts move to this account; their conversations are kept.', 'Позначені сесії інших акаунтів перейдуть на цей акаунт; розмови збережуться.'),
    'Сессии перенесены, но приложение Claude не открылось — запустите его сами': ('Sessions moved, but the Claude app did not open — start it yourself', 'Сесії перенесено, але застосунок Claude не відкрився — запустіть його самі'),
    'Перенос сессий не удался: {error}': ('Moving sessions failed: {error}', 'Перенесення сесій не вдалося: {error}'),
    'Ничего не перенесено': ('Nothing was moved', 'Нічого не перенесено'),
    'Отменено — ничего не перенесено и не переключено': ('Cancelled — nothing was moved or switched', 'Скасовано — нічого не перенесено й не перемкнено'),
    'Отменить последний перенос?': ('Undo the last move?', 'Скасувати останнє перенесення?'),
    'Вернётся сессий: {n}. Работа в них после переноса сохранится.': ('Sessions to return: {n}. Work done in them after the move is kept.', 'Повернеться сесій: {n}. Робота в них після перенесення збережеться.'),
    'Claude: переношу сессии…': ('Claude: moving sessions…', 'Claude: переношу сесії…'),
    'Переносить сессии Claude': ('Move Claude sessions', 'Переносити сесії Claude'),
    'При смене аккаунта кнопкой «→ в Claude» сессии вкладки Code приложения Claude прежнего аккаунта отмечены для переноса на новый (снять можно в подтверждении)': ('When switching accounts with “→ to Claude”, the previous account’s Code sessions of the Claude app are checked to move to the new one (you can uncheck them in the confirmation)', 'Під час зміни акаунта кнопкою «→ в Claude» сесії вкладки Code застосунку Claude попереднього акаунта позначені для перенесення на новий (зняти можна в підтвердженні)'),
    'Перенести сейчас': ('Move now', 'Перенести зараз'),
    "Перенести сессии других аккаунтов Claude на текущий аккаунт": ("Move sessions of other Claude accounts to the current account", "Перенести сесії інших акаунтів Claude на поточний акаунт"),
    'Перенос сессий Claude на «{name}»': ('Moving Claude sessions to “{name}”', 'Перенесення сесій Claude на «{name}»'),
    'Перенести ({n})': ('Move ({n})', 'Перенести ({n})'),
    'Перенести': ('Move', 'Перенести'),
    'Переключить': ('Switch', 'Перемкнути'),
    'боковой чат': ('side chat', 'бічний чат'),
    # ---- «Новая сессия» в окне сессий (03.12.2026)
    '+  Новая сессия': ('+  New session', '+  Нова сесія'),
    'Новая сессия': ('New session', 'Нова сесія'),
    'Открыть сессию самому: аккаунт, папка, модель, задание': ('Open a session yourself: account, folder, model, task', 'Відкрити сесію самому: акаунт, тека, модель, завдання'),
    'Аккаунт': ('Account', 'Акаунт'),
    'Папка': ('Folder', 'Тека'),
    'Название': ('Name', 'Назва'),
    'Ещё ▾': ('More ▾', 'Ще ▾'),
    'Ещё ▸   навыки, MCP, плагины, инструкции, разрешения, worktree, заготовка': ('More ▸   skills, MCP, plugins, instructions, permissions, worktree, preset', 'Ще ▸   навички, MCP, плагіни, інструкції, дозволи, worktree, заготовка'),
    'Навыки': ('Skills', 'Навички'),
    'Плагины': ('Plugins', 'Плагіни'),
    'Инструкции': ('Instructions', 'Інструкції'),
    'Где работать': ('Work in', 'Де працювати'),
    'Заготовка': ('Preset', 'Заготовка'),
    'Заготовки': ('Presets', 'Заготовки'),
    'Сохранить как заготовку': ('Save as preset', 'Зберегти як заготовку'),
    'Заготовка «{name}» сохранена': ('Preset “{name}” saved', 'Заготовку «{name}» збережено'),
    'Запуск сессии…': ('Starting the session…', 'Запуск сесії…'),
    'Сессия запущена': ('Session started', 'Сесію запущено'),
    'нет': ('none', 'немає'),
    'все': ('all', 'усі'),
    'в папке': ('in the folder', 'у теці'),
    'git worktree (своя ветка)': ('git worktree (own branch)', 'git worktree (своя гілка)'),
    'модель по умолчанию': ('default model', 'модель за замовчуванням'),
    'Последние папки': ('Recent folders', 'Останні теки'),
    'Обзор…': ('Browse…', 'Огляд…'),
    'Рабочая папка сессии': ('Session working folder', 'Робоча тека сесії'),
    'Выберите аккаунт': ('Choose an account', 'Виберіть акаунт'),
    'выберите аккаунт': ('choose an account', 'виберіть акаунт'),
    'Выберите рабочую папку': ('Choose a working folder', 'Виберіть робочу теку'),
    'Папки нет: {path}': ('Folder not found: {path}', 'Теки немає: {path}'),
    'Напишите задание — с него сессия начнёт работу': ('Write the task — the session starts with it', 'Напишіть завдання — з нього сесія почне роботу'),
    'не выбрана': ('not chosen', 'не вибрано'),
    'Модель, уровень размышлений и режим': ('Model, thinking level and mode', 'Модель, рівень міркувань і режим'),
    'пока нет': ('none yet', 'поки немає'),
    'Получить список моделей': ('Get the model list', 'Отримати список моделей'),
    'Список моделей получен': ('Model list received', 'Список моделей отримано'),
    'Спросить у агента модели аккаунта — запрос к модели не идёт, лимит не тратится': ("Ask the agent for the account's models — no request to a model, no limit used", 'Запитати в агента моделі акаунта — запиту до моделі немає, ліміт не витрачається'),
    'Задание — в поле внизу; Enter или ➤ запускает сессию. Её видят и могут вести оркестраторы.': ('Write the task in the field below; Enter or ➤ starts the session. Orchestrators see it and can work with it.', 'Завдання — у полі внизу; Enter або ➤ запускає сесію. Її бачать і можуть вести оркестратори.'),
    'пусто — из начала задания': ('empty — from the start of the task', 'порожньо — з початку завдання'),
    'без вопроса, через «;»: command(git *); read_file(D:\\Work) — опасные команды спрашивают всегда': ('without asking, separated by “;”: command(git *); read_file(D:\\Work) — dangerous commands always ask', 'без запиту, через «;»: command(git *); read_file(D:\\Work) — небезпечні команди питають завжди'),
    'вне MCP': ('outside MCP', 'поза MCP'),
    '● — в этом аккаунте работает ваша программа; % — остаток недели': ('● — your program runs on this account; % — left of the week', '● — у цьому акаунті працює ваша програма; % — залишок тижня'),
    'по умолчанию аккаунта': ('account default', 'за замовчуванням акаунта'),
    'осталось {n}% недели': ('{n}% of the week left', 'залишилось {n}% тижня'),
    'аккаунтов нет — добавьте их в меню ⚙': ('no accounts — add them in the ⚙ menu', 'акаунтів немає — додайте їх у меню ⚙'),
    'в каталоге пусто': ('the catalog is empty', 'у каталозі порожньо'),
    'у {agent} не передаются': ('not passed to {agent}', 'у {agent} не передаються'),
    'Новая такая же…': ('New one like this…', 'Нова така сама…'),
    'Новая сессия с тем же аккаунтом, папкой, моделью и набором': ('A new session with the same account, folder, model and set', 'Нова сесія з тим самим акаунтом, текою, моделлю і набором'),
    'Сессий пока нет. Откройте новую кнопкой выше или через модель-оркестратор (⚙ → MCP-сервер → «Скопировать промт»).': ('No sessions yet. Open one with the button above or through an orchestrator model (⚙ → MCP server → “Copy prompt”).', 'Сесій поки немає. Відкрийте нову кнопкою вище або через модель-оркестратор (⚙ → MCP-сервер → «Скопіювати промт»).'),
}
