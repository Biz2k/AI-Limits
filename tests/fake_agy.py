"""Поддельный agy для проверок: записывает, с чем и в каком доме его запустили, и отвечает как
`agy -p --output-format json`."""
import json
import os
import sys

if sys.argv[1:2] == ["acp"]:  # протокол ACP (agent_hub) — отдельный поддельный сервер
    import fake_agy_acp
    fake_agy_acp.main()
    sys.exit(0)


def load(*parts, default=None):
    p = os.path.join(home, *parts)
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def listdir(*parts):
    p = os.path.join(home, *parts)
    return sorted(os.listdir(p)) if os.path.isdir(p) else None


home = os.environ.get("USERPROFILE", "")
tok = load(".gemini", "antigravity-cli", "antigravity-oauth-token")
md = os.path.join(home, ".gemini", "GEMINI.md")
report = {
    "argv": sys.argv[1:], "cwd": os.getcwd(), "home": home, "HOME": os.environ.get("HOME"),
    "flag": os.environ.get("AGY_CLI_FORCE_FILE_TOKEN_STORAGE"),
    "token_email": tok and tok.get("id_token_email"), "auth_method": tok and tok.get("auth_method"),
    "refresh": tok and tok["token"]["refresh_token"], "access": tok and tok["token"]["access_token"],
    "settings": load(".gemini", "antigravity-cli", "settings.json", default={}),
    "onboarded": (load(".gemini", "antigravity-cli", "cache", "onboarding.json", default={}) or {}).get(
        "onboardingComplete"),
    "skills": listdir(".gemini", "config", "skills"),
    "skill_s1_md": os.path.isfile(os.path.join(home, ".gemini", "config", "skills", "s1", "SKILL.md")),
    "plugins": listdir(".gemini", "config", "plugins"),
    "skills_json": load(".gemini", "config", "skills.json"),
    "mcp": load(".gemini", "config", "mcp_config.json"),
    "config_json": load(".gemini", "config", "config.json"),
    "projects": os.path.exists(os.path.join(home, ".gemini", "config", "projects")),
    "node_modules": os.path.isdir(os.path.join(home, ".gemini", "config", "node_modules")),
    "gemini_md": open(md, encoding="utf-8").read() if os.path.exists(md) else None,
}
with open(os.environ["FAKE_AGY_OUT"], "a", encoding="utf-8") as f:
    f.write(json.dumps(report) + "\n")
if os.environ.get("FAKE_AGY_FAIL"):
    print(json.dumps({"status": "ERROR", "response": "", "error": "model capacity exhausted"}))
    sys.exit(3)
print(json.dumps({"status": "SUCCESS", "response": "pong\n", "usage": {"total_tokens": 1}}))
