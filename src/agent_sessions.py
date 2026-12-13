"""Сессии агентов agy (Antigravity CLI) под сохранёнными Google-аккаунтами AI Limits (1.7.0) — без браузера,
параллельно, у каждой сессии свой набор навыков, MCP-серверов, плагинов и разрешений. Ими пользуется MCP-сервер
(mcp_server.py, внутри окна AI Limits); из исходников — и вручную:

  python src\\agent_sessions.py catalog [--json]   что есть у владельца: навыки, MCP, плагины, его разрешения
  python src\\agent_sessions.py list               аккаунты, модель по умолчанию, открытые сессии
  python src\\agent_sessions.py sessions [--json]  сессии: номер, аккаунт, открыта или закрыта, набор
  python src\\agent_sessions.py run   <аккаунт> "<запрос>" [набор] [--session N] [--json] [-- ключи agy]
  python src\\agent_sessions.py start <аккаунт> [набор] [--session N] [--window] [-- ключи agy]
  python src\\agent_sessions.py profile save <имя> [набор] | profile list | profile show <имя> | profile delete <имя>
  python src\\agent_sessions.py default <аккаунт|*> [--model M] [--effort E]
  python src\\agent_sessions.py clean [--days N] [номер ...]

[набор] — что получает сессия (всё остальное ей не видно):
  --profile ИМЯ            заготовка из data\\profiles\\ИМЯ.json; параметры ниже дополняют её
  --skill ИМЯ              навык (несколько раз; «*» — все)
  --mcp ИМЯ                MCP-сервер из настроек владельца (несколько раз; «*» — все)
  --plugin ИМЯ             плагин (несколько раз; «*» — все)
  --allow ПРАВИЛО          разрешение agy, например command(git), mcp(siemens-toolkit/*) (несколько раз)
  --model M --effort E --mode default|accept-edits|auto|plan
  --cwd ПАПКА              рабочая папка (сама становится доверенной)
  --rules ФАЙЛ|ТЕКСТ       инструкции сессии (GEMINI.md); без него — GEMINI.md владельца
--session N — продолжить закрытую сессию N (тот же дом и диалог, agy --continue); набор — её прежний, параметры
дополняют его. <аккаунт> — имя из AI Limits, email или часть email до «@».

Как устроено: у каждой сессии своя папка %APPDATA%\\ai-limits\\agents\\sessions\\<номер>\\home; agy запускается с
USERPROFILE = ей и AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1 (не документирована) — вход из файла
.gemini\\antigravity-cli\\antigravity-oauth-token, который программа пишет перед запуском из refresh-токена аккаунта
(тот же JSON, что AI Limits пишет в Credential Manager при «→ в Antigravity») и удаляет после выхода. HOME —
настоящий (git, ssh). Настройки agy владельца только читаются. Токены, ключи и адреса MCP никуда не выводятся.
Python из Microsoft Store перенаправляет %APPDATA%, а agy — нет: из исходников под ним сессии не работают
(для проверок — AGY_SESSIONS_DATA с папкой вне AppData); собранный exe этого не касается.
"""
import argparse
import ctypes
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import cloud
import storage

DATA = os.environ.get("AGY_SESSIONS_DATA") or os.path.join(storage.APPDIR, "agents")
REAL_HOME = os.environ.get("USERPROFILE") or os.path.expanduser("~")
MCP_SELF = "ai-limits"  # сам MCP-сервер AI Limits субагентам не даётся (иначе субагент запускает субагентов)
TOKEN_URL = "https://oauth2.googleapis.com/token"
CLI = os.path.join(".gemini", "antigravity-cli")
CONFIG = os.path.join(".gemini", "config")
TOKEN_FILE = os.path.join(CLI, "antigravity-oauth-token")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
MODES = ("default", "accept-edits", "auto", "plan")
DEFAULT_MODE = "auto"  # сессия без заданного режима (владелец 02.12.2026); у Codex «Авто» — не «всё подряд»
DEFAULTS = {"model": "gemini-4-neon", "effort": "medium"}  # уровень по умолчанию — medium (владелец 29.11.2026)
# из настоящей папки agy в дом сессии — настройки (без разрешений), а не вход и не диалоги;
# onboarding.json — пройдена ли первоначальная настройка (иначе новый дом показывает выбор цветовой схемы)
CLI_COPY = ("settings.json", "keybindings.json", os.path.join("cache", "onboarding.json"))
CONFIG_LINK_DIRS = ("node_modules", "sidecars")  # служебное agy — ссылками на папки владельца
CONFIG_COPY_FILES = ("settings.json", ".migrated")
RULE_RE = re.compile(r"^[a-z_]+\(.+\)$")
# служебные процессы (cmd, icacls, agy -p) — без окна консоли: из оконного AI Limits.exe оно мелькало бы
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIST_KEYS = ("skills", "mcp", "plugins", "allow")
SCALAR_KEYS = ("model", "effort", "mode", "cwd", "rules")


class SessionError(RuntimeError):
    pass


# ---------- аккаунты AI Limits ----------

def google_keys():
    """Ключи OAuth Antigravity — так же, как у самой программы (переменные окружения, keys.dat, local_keys.py)."""
    if not (cloud.G_CLIENT_ID and cloud.G_CLIENT_SECRET):
        cloud.load_google_keys()
    if not (cloud.G_CLIENT_ID and cloud.G_CLIENT_SECRET):
        raise SessionError("нет OAuth-ключей Antigravity — добавьте Google-аккаунт в AI Limits")
    return cloud.G_CLIENT_ID, cloud.G_CLIENT_SECRET


def load_accounts():
    """Google-аккаунты AI Limits: [{"email", "name", "refresh_token"}] (токен расшифрован; наружу не выводить)."""
    try:
        with open(os.path.join(storage.APPDIR, "gui.json"), encoding="utf-8") as f:
            gui = json.load(f)
    except Exception:
        gui = {}
    names, mcp_off = gui.get("names", {}), {e.lower() for e in gui.get("mcp_off") or []}
    out = []
    for a in cloud.load_accounts():
        email = (a.get("email") or "").strip()
        if email:
            out.append({"email": email, "name": names.get(email.lower()) or email.split("@")[0],
                        "refresh_token": a.get("refresh_token") or "", "client_id": a.get("client_id"),
                        "client_secret": a.get("client_secret"), "mcp": email.lower() not in mcp_off})
    return out


def find_account(query, accounts=None):
    accounts = load_accounts() if accounts is None else accounts
    q = (query or "").strip().lower()
    for key in ("email", "name"):
        hit = [a for a in accounts if a[key].lower() == q]
        if hit:
            return hit[0]
    hit = [a for a in accounts if a["email"].lower().split("@")[0] == q]
    if len(hit) == 1:
        return hit[0]
    known = ", ".join(f"{a['name']} ({a['email']})" for a in accounts) or "нет"
    raise SessionError(f"аккаунт «{query}» не найден среди Google-аккаунтов AI Limits; есть: {known}")


def fetch_access_token(acc):
    """Свежий access-токен по refresh-токену аккаунта (как при «→ в Antigravity» в AI Limits)."""
    if not acc.get("refresh_token"):
        raise SessionError(f"у аккаунта {acc['email']} нет расшифрованного входа — обновите вход в AI Limits (↻)")
    cid, sec = (acc.get("client_id"), acc.get("client_secret")) if acc.get("client_id") else google_keys()
    body = urllib.parse.urlencode({"client_id": cid, "client_secret": sec, "refresh_token": acc["refresh_token"],
                                   "grant_type": "refresh_token"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, body), timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode("utf-8")).get("error", "")
        except Exception:
            err = ""
        if err == "invalid_grant":
            raise SessionError(f"вход {acc['email']} устарел или отозван — войдите заново в AI Limits (↻)") from None
        raise SessionError(f"Google не выдал токен для {acc['email']}: HTTP {e.code} {err}".strip()) from None
    except urllib.error.URLError as e:
        raise SessionError(f"нет связи с Google: {e.reason}") from None
    if not d.get("access_token"):
        raise SessionError(f"Google не вернул access-токен для {acc['email']}")
    return d


# ---------- каталог: что есть у владельца (только чтение) ----------

def _load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _frontmatter(path):
    """Поля шапки SKILL.md (между «---»). Файл может начинаться с BOM; значение — и в несколько строк (>, |)."""
    meta, key = {}, None
    try:
        lines = open(path, encoding="utf-8-sig").read().splitlines()
    except Exception:
        return meta
    if not lines or lines[0].strip() != "---":
        return meta
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line[:1] in (" ", "\t") and key:  # продолжение значения
            meta[key] = (meta[key] + " " + line.strip()).strip()
        elif ":" in line:
            key, v = (s.strip() for s in line.split(":", 1))
            meta[key] = "" if v in (">", "|", ">-", "|-") else v.strip('"').strip("'")
    return meta


def skill_sources():
    """Папки, где agy владельца ищет навыки: ~\\.gemini\\config\\skills и пути из skills.json."""
    real = os.path.join(REAL_HOME, CONFIG)
    out = [os.path.join(real, "skills")]
    for e in (_load_json(os.path.join(real, "skills.json"), {}) or {}).get("entries", []):
        if isinstance(e, dict) and e.get("path"):
            out.append(os.path.normpath(e["path"]))
    return out


def available_skills():
    """{имя: {"path", "description", "source"}}; при совпадении имён — первый источник."""
    found = {}
    for src in skill_sources():
        dirs = [src] if os.path.isfile(os.path.join(src, "SKILL.md")) else (
            [os.path.join(src, d) for d in sorted(os.listdir(src))] if os.path.isdir(src) else [])
        for d in dirs:
            md = os.path.join(d, "SKILL.md")
            if not os.path.isfile(md):
                continue
            meta = _frontmatter(md)
            name = meta.get("name") or os.path.basename(d)
            found.setdefault(name, {"path": d, "description": meta.get("description", ""), "source": src})
    return found


def owner_mcp():
    servers = (_load_json(os.path.join(REAL_HOME, CONFIG, "mcp_config.json"), {}) or {}).get("mcpServers") or {}
    # выключенные владельцем ("disabled": true) — не предлагать: «mcp: *» ждал их при каждом запуске все MCP_WAIT
    return {n: v for n, v in servers.items() if n != MCP_SELF and not (isinstance(v, dict) and v.get("disabled"))}


def available_plugins():
    d = os.path.join(REAL_HOME, CONFIG, "plugins")
    return {n: os.path.join(d, n) for n in sorted(os.listdir(d)) if os.path.isdir(os.path.join(d, n))} \
        if os.path.isdir(d) else {}


def catalog():
    cfg = _load_json(os.path.join(REAL_HOME, CONFIG, "config.json"), {}) or {}
    user = dict(cfg.get("userSettings") or {})
    grants = (user.pop("globalPermissionGrants", None) or {}).get("allow", [])
    settings_perm = ((_load_json(os.path.join(REAL_HOME, CLI, "settings.json"), {}) or {}).get("permissions")
                     or {}).get("allow", [])
    return {
        "skills": [{"name": n, "description": s["description"]} for n, s in available_skills().items()],
        "mcp": [{"name": n, "kind": "url" if "url" in v else "command"} for n, v in owner_mcp().items()],
        "plugins": list(available_plugins()),
        "owner_permissions": {"config.json": grants, "settings.json": settings_perm},
        "owner_config": user,
        "efforts": [e for e in EFFORTS if e != "max"], "modes": list(MODES),
        "models": "per account — list_models (models, their thinking levels; max is the same as xhigh)",
        "note": "сессия видит только то, что передано в --skill/--mcp/--plugin/--allow; разрешения владельца "
                "в сессию не переносятся; навыки и MCP самой рабочей папки (.agents) видны всегда",
    }


def cmd_catalog(a):
    c = catalog()
    if a.json:
        print(json.dumps(c, ensure_ascii=False, indent=2))
        return 0
    print("Навыки (--skill):")
    for s in c["skills"]:
        print(f"  {s['name']:<28} {s['description'][:110]}")
    print("MCP-серверы (--mcp):", ", ".join(m["name"] for m in c["mcp"]) or "нет")
    print("Плагины (--plugin):", ", ".join(c["plugins"]) or "нет")
    print("Разрешения владельца (для справки; в сессию не переносятся):")
    for src, rules in c["owner_permissions"].items():
        print(f"  {src}: {', '.join(rules) or 'нет'}")
    print("Уровни (--effort):", ", ".join(EFFORTS), "| режимы (--mode):", ", ".join(MODES))
    return 0


# ---------- набор сессии ----------

def profiles_dir():
    return os.path.join(DATA, "profiles")


def load_profile(name):
    p = _load_json(os.path.join(profiles_dir(), f"{name}.json"))
    if p is None:
        have = ", ".join(sorted(f[:-5] for f in os.listdir(profiles_dir()) if f.endswith(".json"))) \
            if os.path.isdir(profiles_dir()) else ""
        raise SessionError(f"заготовки «{name}» нет; есть: {have or 'нет'}")
    return p


def merge_spec(base, a):
    """Набор: base (заготовка или прежний набор сессии) + параметры команды. Списки дополняются,
    значения — заменяются."""
    spec = {k: list(base.get(k) or []) for k in LIST_KEYS}
    spec.update({k: base.get(k) for k in SCALAR_KEYS if base.get(k) is not None})
    for k in LIST_KEYS:
        for v in getattr(a, k, None) or []:
            if v not in spec[k]:
                spec[k].append(v)
    for k in SCALAR_KEYS:
        v = getattr(a, k, None)
        if v is not None:
            spec[k] = v
    return spec


def check_rules(rules):
    for r in rules:
        if r.lower().startswith("unsandboxed("):
            raise SessionError(f"«{r}»: разрешающие правила unsandboxed(…) не принимаются — используйте command(…)")
        if not RULE_RE.match(r):
            raise SessionError(f"«{r}» — не правило; пример: command(git), read_file(D:\\Work), mcp(server/*)")
        if r.startswith("deny(") and r[5:-1].strip() != "*" and not RULE_RE.match(r[5:-1].strip()):
            raise SessionError(f"«{r}»: в deny(…) — правило или *; пример: deny(command(*)), deny(*)")
    return rules


def _pick(wanted, available, what):
    if "*" in wanted:
        return list(available)
    unknown = [w for w in wanted if w not in available]
    if unknown:
        raise SessionError(f"нет {what}: {', '.join(unknown)}; есть: {', '.join(available) or 'нет'}")
    return list(wanted)


def resolve_spec(spec):
    """Проверяет набор и раскрывает «*»; возвращает его копию с точными именами."""
    s = dict(spec)
    s["skills"] = _pick(spec["skills"], available_skills(), "навыка")
    s["mcp"] = _pick(spec["mcp"], owner_mcp(), "MCP-сервера")
    s["plugins"] = _pick(spec["plugins"], available_plugins(), "плагина")
    s["allow"] = check_rules(spec["allow"])
    if s.get("mode") and s["mode"] not in MODES:
        raise SessionError(f"режим — один из: {', '.join(MODES)}")
    return s


def model_for(email, model=None, effort=None):
    cfg = load_config()
    base = dict(DEFAULTS, **cfg.get("default", {}))
    base.update(cfg.get("accounts", {}).get(email.lower(), {}))
    if model:  # модель задана — уровень только заданный (у «…-low» уровень уже в имени)
        base = {"model": model, "effort": effort}
    elif effort:
        base["effort"] = effort
    return model_args(base.get("model"), base.get("effort"))


def model_args(model, effort):
    if effort and effort not in EFFORTS:
        raise SessionError(f"уровень размышления — один из: {', '.join(EFFORTS)}")
    if model and effort and re.search(r"-(%s)$" % "|".join(EFFORTS), model):
        raise SessionError(f"уровень уже в имени модели «{model}» — уберите --effort или возьмите «{model.rsplit('-', 1)[0]}»")
    out = ["--model", model] if model else []
    return out + (["--effort", effort] if effort else [])


# ---------- дом сессии ----------

def _is_link(path):
    return os.path.islink(path) or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def _link_dir(dst, src):
    if os.path.lexists(dst):
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", dst, src], capture_output=True, creationflags=NO_WINDOW)
    else:
        os.symlink(src, dst)


def safe_rmtree(path):
    """Удалить папку, не заходя в ссылки (junction): в домах сессий они ведут в папки владельца."""
    if _is_link(path):
        os.rmdir(path) if os.path.isdir(path) else os.unlink(path)
        return
    if not os.path.isdir(path):
        if os.path.lexists(path):
            os.remove(path)
        return
    for e in os.scandir(path):
        safe_rmtree(e.path)
    os.rmdir(path)


def _restrict(path):
    """Папка сессий — только текущему пользователю (в домах лежат файлы входа)."""
    if os.name == "nt" and os.environ.get("USERNAME"):
        subprocess.run(["icacls", path, "/inheritance:r", "/grant:r", os.environ["USERNAME"] + ":(OI)(CI)F"],
                       capture_output=True, creationflags=NO_WINDOW)


_WRITE_LOCK = threading.Lock()


def _write_json(path, data):
    """Атомарная запись. Сессии пишут из нескольких потоков (agent_hub): общий замок, свой временный файл и
    повтор — Windows на мгновение держит файл, пока его читает другой поток или антивирус."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{threading.get_ident()}.tmp"
    with _WRITE_LOCK:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        for i in range(20):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == 19:
                    raise
                time.sleep(0.05)


def build_home(home, spec):
    """Дом сессии по набору: настройки владельца без разрешений, только выбранные навыки, MCP, плагины."""
    real_cli, real_cfg = os.path.join(REAL_HOME, CLI), os.path.join(REAL_HOME, CONFIG)
    cli, cfg = os.path.join(home, CLI), os.path.join(home, CONFIG)
    os.makedirs(cli, exist_ok=True)
    for rel in CLI_COPY:
        if os.path.isfile(os.path.join(real_cli, rel)):
            os.makedirs(os.path.dirname(os.path.join(cli, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(real_cli, rel), os.path.join(cli, rel))
    settings = _load_json(os.path.join(cli, "settings.json"), {}) or {}
    settings.pop("permissions", None)  # разрешения сессии — только --allow (через --settings)
    cwd = os.path.abspath(spec["cwd"])
    trusted = [t for t in settings.get("trustedWorkspaces") or [] if isinstance(t, str)]
    if not any(os.path.normcase(os.path.abspath(t)) == os.path.normcase(cwd) for t in trusted):
        trusted.append(cwd)
    settings["trustedWorkspaces"] = trusted
    _write_json(os.path.join(cli, "settings.json"), settings)

    rules = spec.get("rules")
    gemini_md = os.path.join(home, ".gemini", "GEMINI.md")
    if rules:
        text = open(rules, encoding="utf-8").read() if os.path.isfile(rules) else rules
        with open(gemini_md, "w", encoding="utf-8") as f:
            f.write(text)
    elif os.path.isfile(os.path.join(REAL_HOME, ".gemini", "GEMINI.md")):
        shutil.copyfile(os.path.join(REAL_HOME, ".gemini", "GEMINI.md"), gemini_md)

    os.makedirs(cfg, exist_ok=True)
    for name in CONFIG_LINK_DIRS:
        if os.path.isdir(os.path.join(real_cfg, name)):
            _link_dir(os.path.join(cfg, name), os.path.join(real_cfg, name))
    for name in CONFIG_COPY_FILES:
        if os.path.isfile(os.path.join(real_cfg, name)):
            shutil.copyfile(os.path.join(real_cfg, name), os.path.join(cfg, name))
    conf = _load_json(os.path.join(real_cfg, "config.json"), {}) or {}
    if isinstance(conf.get("userSettings"), dict):
        conf["userSettings"].pop("globalPermissionGrants", None)
    _write_json(os.path.join(cfg, "config.json"), conf)

    # навыки, плагины — свои папки с копиями только выбранного (набор мог измениться при продолжении).
    # Копии, а не ссылки: agy не заходит в ссылку (junction) на папку навыка — проверено 28.11.2026.
    for sub, chosen, pool in (("skills", spec["skills"], {n: s["path"] for n, s in available_skills().items()}),
                              ("plugins", spec["plugins"], available_plugins())):
        d = os.path.join(cfg, sub)
        if os.path.lexists(d):
            safe_rmtree(d)
        os.makedirs(d)
        for n in chosen:
            shutil.copytree(pool[n], os.path.join(d, n))
    _write_json(os.path.join(cfg, "skills.json"), {"entries": []})  # внешние папки навыков — не подключать
    servers = owner_mcp()
    _write_json(os.path.join(cfg, "mcp_config.json"), {"mcpServers": {n: servers[n] for n in spec["mcp"]}})


def write_token(home, acc, tok):
    exp = int(tok.get("expires_in", 3599))
    data = {"token": {"access_token": tok["access_token"], "token_type": tok.get("token_type", "Bearer"),
                      "refresh_token": acc["refresh_token"],
                      "expiry": (dt.datetime.now().astimezone() + dt.timedelta(seconds=exp)).isoformat(),
                      "expires_in": exp},
            "auth_method": "consumer", "id_token_email": acc["email"],
            "writer_id": secrets.token_urlsafe(16)[:22]}
    path = os.path.join(home, TOKEN_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, path)


# ---------- сессии ----------

def _alive(pid):
    if not pid:
        return False
    if pid == os.getpid():
        return True
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    ok = k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return bool(ok) and code.value == 259  # STILL_ACTIVE


def sessions_root():
    return os.path.join(DATA, "sessions")


def session_dir(sid):
    return os.path.join(sessions_root(), sid)


def load_session(sid):
    info = _load_json(os.path.join(session_dir(sid), "session.json"))
    if not info:
        raise SessionError(f"сессии {sid} нет")
    return info


def all_sessions():
    root = sessions_root()
    out = []
    for sid in sorted(os.listdir(root), reverse=True) if os.path.isdir(root) else []:
        info = _load_json(os.path.join(root, sid, "session.json"))
        if info:
            info["live"] = _alive(info.get("pid"))
            out.append(info)
    return out


def open_session(a, kind):
    """Подготовка run и start: аккаунт, набор, дом, файл входа. Возвращает (сессия, ключи agy)."""
    if "--settings" in a.extra:
        raise SessionError("разрешения сессии — через --allow; --settings agy задаёт эта программа")
    acc = find_account(a.account)
    if a.session:
        info = load_session(a.session)
        if info["email"].lower() != acc["email"].lower():
            raise SessionError(f"сессия {a.session} — аккаунта {info['name']}, а не {acc['name']}")
        if _alive(info.get("pid")):
            raise SessionError(f"сессия {a.session} ещё открыта")
        base, sid, profile = info["spec"], a.session, info.get("profile")
    else:
        base = load_profile(a.profile) if a.profile else {}
        sid = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        profile = a.profile
    spec = merge_spec(base, a)
    spec["cwd"] = os.path.abspath(spec.get("cwd") or os.getcwd())
    spec = resolve_spec(spec)
    margs = model_for(acc["email"], spec.get("model"), spec.get("effort"))
    root = sessions_root()
    if not os.path.isdir(root):
        os.makedirs(root)
        _restrict(root)
    home = os.path.join(session_dir(sid), "home")
    build_home(home, spec)
    write_token(home, acc, fetch_access_token(acc))
    info = {"id": sid, "email": acc["email"], "name": acc["name"], "kind": kind, "pid": os.getpid(),
            "profile": profile, "spec": spec,
            "agy_model": margs, "started": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "ended": None}
    _write_json(os.path.join(session_dir(sid), "session.json"), info)
    # agy -p принимает только accept-edits | auto | plan; обычный режим — без ключа (1.7.0: «default» давал warning)
    agy = margs + (["--mode", spec["mode"]] if spec.get("mode") and spec["mode"] != "default" else [])
    agy += ["--settings", json.dumps({"permissions": {"allow": spec["allow"]}}, ensure_ascii=False)]
    agy += ["--continue"] if a.session else []
    return info, home, agy


def start_window(a):
    """Интерактивный agy в новом окне консоли из долгоживущего процесса (окно AI Limits, MCP-сервер): сессию
    закрывает поток-наблюдатель, когда agy выйдет."""
    info, home, agy = open_session(a, "start")
    try:
        p = subprocess.Popen(agy_command() + agy + list(a.extra or []), cwd=info["spec"]["cwd"], env=agy_env(home),
                             creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    except Exception:
        close_session(info)
        raise
    threading.Thread(target=lambda: (p.wait(), close_session(info)), name="agy-window", daemon=True).start()
    return info


def sweep():
    """Сессии, оставшиеся открытыми от завершившегося процесса (окно закрыли во время задачи): закрыть, удалив их
    файлы входа."""
    for s in all_sessions():
        if not s["live"] and not s.get("ended"):
            close_session(s)


def close_session(info):
    tok = os.path.join(session_dir(info["id"]), "home", TOKEN_FILE)
    if os.path.exists(tok):
        os.remove(tok)
    info = dict(info, pid=None, ended=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    info.pop("live", None)
    _write_json(os.path.join(session_dir(info["id"]), "session.json"), info)


# ---------- запуск agy ----------

def agy_command():
    exe = os.environ.get("AGY_EXE")
    if exe:
        return [sys.executable, exe] if exe.endswith(".py") else [exe]
    for p in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "agy", "bin", "agy.exe"), shutil.which("agy")):
        if p and os.path.isfile(p):
            return [p]
    raise SessionError("agy не найден — установите Antigravity CLI")


def agy_env(home):
    env = dict(os.environ)
    env["USERPROFILE"] = home
    env["HOME"] = env.get("HOME") or REAL_HOME  # git и ssh — с настоящими настройками владельца
    env["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"] = "1"
    return env


def describe(info):
    s = info["spec"]
    return (f"{info['name']} ({info['email']}), {' '.join(info['agy_model'])}"
            + (f", режим {s['mode']}" if s.get("mode") else "") + f", папка {s['cwd']}\n"
            f"  навыки: {', '.join(s['skills']) or 'нет'}\n  MCP: {', '.join(s['mcp']) or 'нет'}"
            + (f"\n  плагины: {', '.join(s['plugins'])}" if s["plugins"] else "")
            + f"\n  разрешения: {', '.join(s['allow']) or 'нет'}")


def execute(prepared, prompt, extra=()):
    """Задача agy -p в подготовленной сессии (open_session); ждёт конца, закрывает сессию.
    Результат (ответ agy + номер сессии) пишется и в data\\sessions\\<номер>\\result.json."""
    info, home, agy = prepared
    try:
        r = subprocess.run(agy_command() + ["-p", prompt] + agy + ["--output-format", "json"] + list(extra),
                           cwd=info["spec"]["cwd"], env=agy_env(home), capture_output=True,
                           stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        out = r.stdout.decode("utf-8", "replace")
        res = next((json.loads(line) for line in out.splitlines() if line.startswith("{")), None)
        if res is None:
            res = {"status": "ERROR",
                   "error": (r.stderr.decode("utf-8", "replace").strip() or out.strip())[-500:] or "agy не ответил"}
        res = dict(res, session=info["id"], account=info["name"], exit_code=r.returncode)
    except Exception as e:  # agy не запустился — тоже результат задачи, а не падение
        res = {"status": "ERROR", "error": str(e), "session": info["id"], "account": info["name"]}
    finally:
        close_session(info)
    _write_json(os.path.join(session_dir(info["id"]), "result.json"), res)
    return res


def cmd_run(a):
    res = execute(open_session(a, "run"), a.prompt, a.extra)
    ok = res.get("status") == "SUCCESS"
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    elif ok:
        print(res.get("response", "").rstrip())
        print(f"сессия: {res['session']}", file=sys.stderr)
    else:
        print(f"ошибка ({res['account']}, сессия {res['session']}): {res.get('error')}", file=sys.stderr)
    return 0 if ok else (res.get("exit_code") or 1)


def cmd_start(a):
    if a.window:  # новое окно консоли: в нём эта же команда без --window ждёт agy и прибирает за ним
        argv = [x for x in a.raw if x != "--window"]
        cwd = os.path.abspath(a.cwd or os.getcwd())
        if "--" in argv:
            i = argv.index("--")
            argv = argv[:i] + ["--cwd", cwd] + argv[i:]
        else:
            argv += ["--cwd", cwd]
        subprocess.Popen([sys.executable, os.path.abspath(__file__)] + argv, cwd=cwd,
                         creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        print("сессия открыта в новом окне")
        return 0
    info, home, agy = open_session(a, "start")
    print(f"сессия {info['id']}: {describe(info)}")
    print("не выполняйте /logout в этой сессии: он может отозвать вход аккаунта и в AI Limits")
    try:
        return subprocess.call(agy_command() + agy + a.extra, cwd=info["spec"]["cwd"], env=agy_env(home))
    except KeyboardInterrupt:
        return 130
    finally:
        close_session(info)


def cmd_sessions(a):
    ss = all_sessions()
    if a.json:
        print(json.dumps([{k: s.get(k) for k in ("id", "name", "email", "kind", "live", "started", "ended",
                                                  "profile", "spec")} for s in ss], ensure_ascii=False, indent=2))
        return 0
    for s in ss:
        sp = s["spec"]
        print(f"{s['id']}  {'открыта ' if s['live'] else 'закрыта '} {s['name']:<10} {s['kind']:<5} "
              f"{s['started']}  {sp['cwd']}\n    навыки: {len(sp['skills'])}, MCP: {', '.join(sp['mcp']) or 'нет'},"
              f" разрешений: {len(sp['allow'])}" + (f", заготовка {s['profile']}" if s.get("profile") else ""))
    if not ss:
        print("сессий нет")
    return 0


def cmd_clean(a):
    removed = 0
    targets = a.ids or [s["id"] for s in all_sessions()
                        if not s["live"] and s.get("ended")
                        and dt.datetime.now() - dt.datetime.strptime(s["ended"], "%Y-%m-%d %H:%M:%S")
                        > dt.timedelta(days=a.days)]
    for sid in targets:
        info = load_session(sid)
        if _alive(info.get("pid")):
            print(f"{sid}: открыта — не удаляю", file=sys.stderr)
            continue
        safe_rmtree(session_dir(sid))
        removed += 1
    legacy = os.path.join(DATA, "homes")  # дома аккаунтов прежней версии (до домов сессий)
    busy = [d for d in (os.listdir(legacy) if os.path.isdir(legacy) else [])
            if os.path.exists(os.path.join(legacy, d, TOKEN_FILE))]  # файл входа есть — там открыта сессия
    if busy:
        print(f"дома прежней версии не удалены: открыта сессия ({', '.join(busy)})", file=sys.stderr)
    elif os.path.isdir(legacy):
        safe_rmtree(legacy)
        print("удалены дома аккаунтов прежней версии")
    print(f"удалено сессий: {removed}")
    return 0


# ---------- заготовки и модель по умолчанию ----------

def cmd_profile(a):
    if a.action == "list":
        names = sorted(f[:-5] for f in os.listdir(profiles_dir()) if f.endswith(".json")) \
            if os.path.isdir(profiles_dir()) else []
        for n in names:
            p = load_profile(n)
            print(f"{n:<16} навыки: {', '.join(p.get('skills') or []) or 'нет'}; MCP: "
                  f"{', '.join(p.get('mcp') or []) or 'нет'}; разрешения: {', '.join(p.get('allow') or []) or 'нет'}")
        if not names:
            print("заготовок нет")
        return 0
    if not a.name:
        raise SessionError("укажите имя заготовки")
    path = os.path.join(profiles_dir(), f"{a.name}.json")
    if a.action == "show":
        print(json.dumps(load_profile(a.name), ensure_ascii=False, indent=2))
    elif a.action == "delete":
        load_profile(a.name)
        os.remove(path)
        print("удалена")
    else:  # save
        base = load_profile(a.profile) if a.profile else {}
        spec = merge_spec(base, a)
        if spec.get("cwd"):
            spec["cwd"] = os.path.abspath(spec["cwd"])
        resolve_spec(dict(spec, cwd=spec.get("cwd") or os.getcwd()))  # проверка имён и правил; «*» остаётся «*»
        if spec.get("model") or spec.get("effort"):
            model_args(spec.get("model"), spec.get("effort") if spec.get("model") else None)
        _write_json(path, {k: v for k, v in spec.items() if v not in (None, [])})
        print("сохранена:", a.name)
    return 0


def config_path():
    return os.path.join(DATA, "config.json")


def load_config():
    return _load_json(config_path(), {}) or {}


def cmd_list(a):
    cfg = load_config()
    live = {}
    for s in all_sessions():
        if s["live"]:
            live[s["email"].lower()] = live.get(s["email"].lower(), 0) + 1
    for acc in load_accounts():
        e = acc["email"].lower()
        m = dict(DEFAULTS, **cfg.get("default", {}), **cfg.get("accounts", {}).get(e, {}))
        state = "вход есть" if acc["refresh_token"] else "вход не расшифрован"
        print(f"{acc['name']:<16} {acc['email']:<32} {m.get('model')} {m.get('effort') or ''}  [{state}]"
              + (f"  открыто сессий: {live[e]}" if live.get(e) else ""))
    return 0


def cmd_default(a):
    cfg = load_config()
    if a.account == "*":
        slot = cfg.setdefault("default", {})
    else:
        slot = cfg.setdefault("accounts", {}).setdefault(find_account(a.account)["email"].lower(), {})
    if a.model is not None:
        slot["model"] = a.model
    if a.effort is not None:
        slot["effort"] = a.effort or None
    model_args(slot.get("model"), slot.get("effort"))
    _write_json(config_path(), cfg)
    print("сохранено:", json.dumps(slot, ensure_ascii=False))
    return 0


# ---------- разбор команды ----------

def _set_args(p, with_cwd=True):
    p.add_argument("--profile", metavar="ИМЯ")
    p.add_argument("--skill", dest="skills", action="append", metavar="ИМЯ")
    p.add_argument("--mcp", action="append", metavar="ИМЯ")
    p.add_argument("--plugin", dest="plugins", action="append", metavar="ИМЯ")
    p.add_argument("--allow", action="append", metavar="ПРАВИЛО")
    p.add_argument("--model")
    p.add_argument("--effort", choices=EFFORTS)
    p.add_argument("--mode", choices=MODES)
    p.add_argument("--rules", metavar="ФАЙЛ|ТЕКСТ")
    if with_cwd:
        p.add_argument("--cwd", metavar="ПАПКА")


def parse(argv):
    raw, extra = list(argv), []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(prog="agent_sessions", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("catalog").add_argument("--json", action="store_true")
    sub.add_parser("sessions").add_argument("--json", action="store_true")
    p = sub.add_parser("clean")
    p.add_argument("ids", nargs="*")
    p.add_argument("--days", type=float, default=7)
    for name in ("run", "start"):
        p = sub.add_parser(name)
        p.add_argument("account")
        if name == "run":
            p.add_argument("prompt")
            p.add_argument("--json", action="store_true")
        else:
            p.add_argument("--window", action="store_true")
        p.add_argument("--session", metavar="НОМЕР")
        _set_args(p)
    p = sub.add_parser("profile")
    p.add_argument("action", choices=("save", "list", "show", "delete"))
    p.add_argument("name", nargs="?")
    _set_args(p)
    p = sub.add_parser("default")
    p.add_argument("account")
    p.add_argument("--model")
    p.add_argument("--effort", choices=EFFORTS + ("",))
    a = ap.parse_args(argv)
    a.extra, a.raw = extra, raw
    return a


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = parse(sys.argv[1:] if argv is None else argv)
    cmds = {"list": cmd_list, "catalog": cmd_catalog, "sessions": cmd_sessions, "clean": cmd_clean,
            "run": cmd_run, "start": cmd_start, "profile": cmd_profile, "default": cmd_default}
    try:
        return cmds[a.cmd](a)
    except SessionError as e:
        print("ошибка:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
