# AI Limits - Claude Code, Codex & Antigravity usage tracker

🌐 **🇬🇧 English** | [🇩🇪 Deutsch](README.de.md) | [🇫🇷 Français](README.fr.md) | [🇺🇦 Українська](README.ua.md) | [🇨🇳 中文](README.zh.md) | [🇷🇺 Русский](README.ru.md)

[![Version](https://img.shields.io/badge/version-v1.8.5-2f7de1.svg)](https://github.com/Biz2k/AI-Limits/releases/tag/v1.8.5)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2011-0078D6.svg)](https://github.com/Biz2k/AI-Limits)
[![Python](https://img.shields.io/badge/Python-3.13-orange.svg)](https://www.python.org)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-10b981.svg)](src/limits_gui.pyw)

A small Windows 11 desktop app for **one-click switching between multiple accounts** in **Claude Code**
(Claude subscription), **Codex** (ChatGPT subscription) and **Google Antigravity** (Gemini models), while
tracking their weekly and 5-hour usage limits side by side. It automatically picks up the accounts your apps
are already signed in to and lets you manage and switch accounts across all three tools from a single compact
window.

> Unofficial project. Not affiliated with Anthropic, OpenAI or Google. The window is available in English, German,
> French, Ukrainian, Chinese and Russian (⚙ → Language); the console version is in Russian.

<p>
  <img src="docs/screenshot-main.png" alt="Main window" width="361">
  <img src="docs/screenshot-settings.png" alt="Settings menu" width="192">
</p>

---

## ✨ Features

**Accounts**
- On the first start every account your apps are already signed in to shows up by itself: one card each for
  **Claude Code**, **Codex** and **Antigravity**, titled with the app name. A card always follows the
  account its app is signed in to right now.
- ⚙ → **Add account**: Claude, ChatGPT or Google. Claude and ChatGPT accounts sign in through Claude Code
  (`claude auth login`) and Codex (`codex login`) into a separate profile folder of AI Limits, so your own
  Claude Code and Codex sign-ins stay untouched; Google signs in in the browser (OAuth keys are picked up
  automatically from the installed Antigravity). If the required app is not installed (and no saved Google
  key is present), a pop-up prompts you to install it. If the new account is the one an app is signed in to,
  that app's card simply takes its name.
- Every account has a name of your choice, unique within the app (by default the part of the email before «@»; if
  taken, with the service in front: "Codex alex"). Rename it by double-clicking the name on its card or in
  ⚙ → **Manage accounts**, which lists the accounts by service with the email below the name and can delete them; ↻ signs in to an added account again to refresh its sign-in (only the same account is accepted).

**Limits**
- Weekly and 5-hour limits for Claude Code, Codex (ChatGPT subscription) and each Google account (Gemini), with
  reset time and countdown.
- The app's own sign-ins of Claude Code and Codex are only read (replaced only when you press "→ to Codex" or
  "→ to Claude"); the tokens of the profiles AI Limits signed in itself are kept encrypted and refreshed by AI Limits.
- The limits of a closed Antigravity come from the cloud using Antigravity's own saved sign-in.
- Reads the most accurate numbers straight from a running Antigravity; falls back to the cloud API otherwise.
- The account with the most weekly limit left, of any service, is shown at the top right ("max … 100%").
- Usage history (kept for 60 days): click a limit row to see its usage chart and a forecast of how long the limit
  will last at the current pace.
- Clear status badges: yellow **OFFLINE** (keeping the last known values dimmed) when the network is down, and
  red **LOGOUT** when Google requires account verification.

**Antigravity account**
- **"→ to Antigravity" button**: signs Antigravity in to another saved account without the Google sign-in page
  (Antigravity is restarted; the previous credentials are backed up and restored if the switch fails).
- Works when Antigravity is closed too: only its sign-in is changed and Antigravity is not started (nothing is done
  if it is already signed in to that account). Without Antigravity the switch changes the sign-in of the `agy` CLI.

**Codex account**
- **"→ to Codex" button** on added ChatGPT accounts: makes Codex use that account. An open Codex app is closed and
  started again (a closed one is not started); the current Codex sign-in is backed up and kept in AI Limits as an account you can switch back to
  (added automatically if it was not). Codex running in a terminal is not closed — you are asked to close it.

**Claude Code account**
- **"→ to Claude" button** on added Claude accounts: Claude Code starts working as that account. Only its sign-in is
  replaced (the token in `~/.claude/.credentials.json` and the account in `~/.claude.json`; other settings stay);
  Claude is not closed. New Claude Code sessions use the new account, open ones keep the previous one until restarted
  — an open session may even bring the previous sign-in back, then switch again. The previous sign-in is backed up and
  kept in AI Limits as an account you can switch back to.
- **Claude app (Claude for Windows)**: if it is installed, "→ to Claude" also switches the app. AI Limits closes it with all its windows and Claude Code sessions (work in progress stops — the confirmation says so), puts in the saved sign-in of the chosen account and opens it again. The app's sign-in of each account is saved (encrypted, `desktop.dat` in the profile) the first time the app is closed while signed in to it; an account the app has not signed in to yet opens on the sign-in screen once. Signing out inside the app ends that sign-in on the server — switch with the button instead.
- **Quiet switch**: if Antigravity, Codex or the Claude app is closed (or only in the tray), the "→" buttons change only the sign-in and do not start the program; a program with an open window is restarted under the new account.
- **Moving Code sessions of the Claude app**: the "→ to Claude" confirmation lists the previous account's sessions with checkboxes ("Move all" on top; archived ones are greyed). The checked ones move to the new account and keep their conversations. Whether they start checked is set by "Move Claude sessions" in the ⚙ menu; its "Move now" button moves sessions of other accounts to the current one. If a session already exists there, you choose Replace or Skip (with "for all"). Side chats move with their session; forks are listed under it with their own checkbox, which follows the session's. Long names are shortened, the full name is in a tooltip. Before each move both session folders are copied to `claude_backups`; a failed move is rolled back, and "Undo the last move" returns exactly what was moved. Cloud sessions (no folder) stay on the server. Note: a moved session continues without the prompt cache — the first message under the new account re-reads the whole conversation, which costs tokens and limits. In a long session run `/compact` before moving it.

**Window**
- Cards can be collapsed (a collapsed card shows how much of its weekly limit is left), reordered by dragging the
  colored strip on their left (the other cards slide aside), and laid out in two columns (⚙ → Cards in two columns). Each column is a stack of its own: a card is as tall as its content, and a card can be dragged into either column.
- Remembers window size and position; shows a thin scrollbar in the app's style when the cards or the ⚙ settings menu do not fit on screen.
- Auto refresh (1 / 5 / 15 min), always-on-top. Cards and the ⚙ settings menu update in place without flicker.
- Tray icon with a mini window on hover (same card order), a dark context menu, minimize/close to tray, start with
  Windows. Clicking the icon brings the window to the front, or hides it to the tray if it is already in focus.
- Pop-up warning above the clock when a limit crosses the threshold you chose (70–95 %, or off). Pop-up forecast
  warnings are off by default (⚙ → Forecast warnings).

**MCP server for AI agents** (new in 1.7.0, ⚙ → MCP server, off by default)
- While AI Limits is running it serves the MCP server `ai-limits` at a local link
  (`http://127.0.0.1:47811/mcp?key=…`, this PC only, with an access key). AI Limits does not change the settings of
  other apps: the **Copy prompt** button next to ⚙ → MCP server puts a ready prompt with the link on the clipboard — paste it to
  **Claude Code**, **Codex** or **Antigravity** and the model connects the server itself.
- A model (the orchestrator) can then run Gemini sub-agents through the Antigravity CLI (`agy`) under any saved
  Google account — without the browser sign-in and several at once, each in its own session.
- Codex sub-agents too (`codex app-server`), under saved ChatGPT accounts and the account Codex itself is signed in
  to: each session gets only a short-lived access token from AI Limits — the sign-in is not copied, sessions don't
  disturb each other or your Codex. The orchestrator sees models and limits of every account (`list_models`,
  `get_limits`) and picks one.
- And Claude Code sub-agents (`claude -p`), under saved Claude accounts and the account Claude Code is signed in to —
  the same way: only a short-lived access token from AI Limits, nothing written into your Claude Code. Commands run
  in PowerShell or Git Bash; you or the orchestrator approve them.
- For every session the orchestrator chooses the skills, MCP servers, plugins, permission rules, model, reasoning
  effort, mode, working folder (trusted automatically) and instructions; nothing else from your settings is passed
  on. It sees your skills and MCP servers by name (`catalog`), can save reusable sets and continue a session later.
- **Sessions start in Auto** unless the orchestrator sets another mode: agy and Claude Code decide themselves what is safe to run; for Codex, AI Limits approves edits inside the working folder and read-only commands (reading, searching, `git status/log/diff`, builds and tests from a list), the rest asks. Dangerous commands — recursive or outside-folder deletes, `git push`, `git reset --hard`, registry, services — always wait for you or the orchestrator, even with allow rules.
- **Orchestrator skill**: the server gives the orchestrator its own rules for coordinating several sessions — split the task so sessions don't touch the same files, choose and spread accounts by limits left, brief each session completely, run them in parallel, review, report. In Claude Code it is the `/mcp__ai-limits__orchestrate` prompt; any client can read it with the `orchestration_guide` tool. For a task that splits into independent pieces or is large, the server has the model offer to run it through sessions — "Yes, this task", "Yes, in this chat", "Orchestrator mode" (it then only coordinates) or "No"; nothing starts without your yes. `wait_sessions` waits for whichever of several sessions finishes first; in Claude Code (terminal and the Claude app) it runs in the background — the orchestrator ends its turn, stays free for you, and is woken with the result when a session stops, without timers or polling. `link_sessions` chains sessions so AI Limits passes answers between them by itself — the author's report to the reviewer and the findings back to the author, round after round, until the reviewer answers `[approved]` (or the rounds run out, someone is `[blocked]`, a permission is needed); the orchestrator wakes up once, with the outcome. `send_message` with `include_answers` hands one session's answer to another without the orchestrator retyping it. With `workspace: "worktree"` a session gets its own git worktree on a branch `ai/<title>` next to the repository, so authors working at the same time never touch each other's files; closing the session reports its commits and uncommitted changes, and the worktree is removed only on request. The skill has the orchestrator pick a model and thinking level for each piece, check the limits first (`get_limits` also gives a forecast: the current pace and when a limit runs out at it) and measure what each piece really costs before and after it. `list_accounts` and `get_limits` show which account is in which program now and mark the one the orchestrator most likely runs on (`you_run_on_it`): it is not offered as the best one, a session on it opens with a warning, and the skill has the orchestrator use it only with your agreement. Accounts you are working under in Claude Code, Codex or Antigravity share their limits with you: the skill has the orchestrator prefer free accounts when the choice is otherwise equal (also when moving sessions), and tell you when it has to take one of yours. `move_session` moves a session to another account of the same agent and keeps its conversation — for when an account runs low (also **Move to account…** in the session's right-click menu).
- **Agent sessions window** (the **Sessions** button in the header, or the tray menu): every open sub-agent session
  — its live feed (messages, thinking, commands with ✓ / ✕ and the exit code), who started it and its state. You can
  type into a session, quote the agent's text, **Allow / Reject** a tool call the agent asks for (the orchestrator can
  answer too — whoever is first), stop the current turn or close the session. Right-click a session for more:
  resume, rename, open its working folder, copy its ID, delete it (asks first). Click the model line under a session (or **Model and mode…** in that menu) to change its model, thinking level or permission mode — from the next message; the orchestrator can do it with `configure_session`. **Close all** next to "Sessions N" (or **Close sessions** in the
  tray menu) closes them all, asking first if an agent is working. Closed sessions go to the folded **Closed (N)** group at the bottom of the list (resume or delete them there) and are deleted after 7 days. The header shows the session's agent · model · level · mode (click to change), its folder (click opens Explorer) and account. **Enter** sends a message, **Shift+Enter** starts a new line; 📎 or dragging files into the window adds their paths. Agent replies are formatted (Markdown, code blocks with **Copy**); a command's output folds — click the command line.
- **New session**: open a session yourself with **+ New session** in the sessions window — choose the account (grouped by service, with the week left; ● marks the account your own Claude Code, Codex or Antigravity runs on), the working folder (recent ones or **Browse…**), the model, thinking level and mode; **More** adds skills, MCP servers, plugins, allow rules, instructions, a git worktree and presets. Write the task in the input field and press **Enter** — the name comes from the start of the task. **New one like this…** in a session's right-click menu fills the form with that session's set. Orchestrators can work with sessions you open.
- Session numbers sit on the colored strip of each account card (1, 2, 3…, colored by state); when they don't fit a
  folded card, a single square shows how many there are (yellow if one waits for permission). A click opens the
  session. Sessions keep running when the orchestrator app restarts and are resumed after AI Limits restarts.
  Colors of the squares:

  <img src="docs/session-marks-en.svg" alt="Session squares: green — working, yellow — waiting for permission, gray — waiting (for a message or paused), red — error; a folded card shows one square with the number of sessions" width="680">

- Tokens, keys, e-mails and MCP addresses are never shown to the model.

**Other**
- Console version with plain-text and JSON output.
- Version shown in the settings menu and in the exe properties; checks GitHub Releases once a day (or via ⚙ → Check for updates), shows an update badge in the window header, and can download, verify SHA-256, and update the exe automatically. Unhandled errors are written to a log file.
- Tokens and keys are stored encrypted (Windows DPAPI).
- No third-party packages: Python standard library only (tkinter + ctypes).

<p>
  <img src="docs/screenshot-accounts.png" alt="Manage accounts" width="192">
  <img src="docs/screenshot-move-sessions.png" alt="Move Claude sessions" width="208">
</p>
<p>
  <img src="docs/screenshot-two-columns.png" alt="Two columns" width="691">
</p>
<p>
  <img src="docs/screenshot-sessions.png" alt="Agent sessions" width="589">
</p>
<p>
  <img src="docs/screenshot-chart.png" alt="Usage chart" width="275">
  <img src="docs/screenshot-alert.png" alt="Threshold warning" width="200">
</p>

---

## ⚡ Installation

A ready-made `AI.Limits.exe` is attached to each [release](https://github.com/Biz2k/AI-Limits/releases) — Python is
not needed.

1. Download `AI.Limits.exe` from the latest release, copy it to any convenient folder and run it.
   - The file is not code-signed, so Windows SmartScreen may show "Windows protected your PC" on the first start:
     choose **More info → Run anyway**.
   - Each release lists the SHA-256 of the exe. To verify your download, run in PowerShell:
     `Get-FileHash "AI.Limits.exe" -Algorithm SHA256`.
2. Accounts your apps (**Claude Code**, **Codex**, **Antigravity**) are already signed in to appear automatically.
3. To add more accounts, open **⚙ → Add account** → Claude, ChatGPT or Google.
   - The exe contains no keys. When you add a Google account, AI Limits automatically finds the installed
     **Antigravity**, extracts its OAuth client id and secret, and saves them encrypted in
     `%APPDATA%\ai-limits\keys.dat`. If Antigravity is not installed, it uses the saved key from `keys.dat` (or
     the `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET` environment variables); if neither
     the app nor a key is found, a pop-up asks you to install the required app (Antigravity, Claude Code or Codex).
   - Claude Code and Codex cards (and added Claude and ChatGPT accounts) work without Google keys.

---

## 💻 Console version

```
python src\limits.py                  show all limits
python src\limits.py -w 60            refresh every 60 seconds
python src\limits.py --json           JSON output
python src\limits.py --version        show the version
python src\limits.py add              add a Google account
python src\limits.py accounts         list saved accounts
python src\limits.py remove <email>   remove an account
python src\limits.py switch-ide <email>    sign Antigravity in to this account
python src\limits.py switch-ide --browser  the same through the Google sign-in page
python src\limits.py restore-ide           put back Antigravity credentials from the latest backup
python src\limits.py keys                  enter Antigravity OAuth client id and secret
```

Claude and ChatGPT accounts added in the window are shown by the console version too (`--json`: `profiles`).

---

## 🛠️ Running from source and building the exe

**Requirements:**
- Windows 11
- Python 3.13 (the Microsoft Store build works)
- Claude Code (`~/.claude/.credentials.json`) — optional, for the Claude card and adding/switching Claude accounts
- Codex (`~/.codex/auth.json`) — optional, for the Codex card and adding/switching ChatGPT accounts
- Antigravity — optional, for live Antigravity data, account switching and automatic Google OAuth key discovery
- PyInstaller 6.x — only to build the exe

**Run from source:**

```
pythonw src\limits_gui.pyw
```

OAuth keys for Antigravity are **not included** in the repository or in the exe: when adding a Google account,
AI Limits reads them automatically from the installed Antigravity and stores them encrypted in
`%APPDATA%\ai-limits\keys.dat`. If Antigravity is not installed on that machine, you can provide them manually
with `python src\limits.py keys`, via `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET`, or by
copying `src\local_keys.example.py` to `src\local_keys.py` (the same public client values are also in the open-source
npm package [`antigravity-usage`](https://www.npmjs.com/package/antigravity-usage)).

**Build the exe:**

```
python -m pip install --user pyinstaller
src\build_exe.cmd
```

The script runs the checks from `tests\` (on made-up data; the app window opens for a few seconds), then builds a
single windowed `AI Limits.exe` and puts it into the parent folder, with its SHA-256 in `AI Limits.exe.sha256`
next to it. The exe contains no keys and no tokens.

To run the checks alone: `python tests\run_tests.py`.

---

## 📁 Where data is stored

Everything lives in `%APPDATA%\ai-limits\`:

| File | Contents |
| --- | --- |
| `accounts.json` | Google refresh tokens of the accounts you added (encrypted) |
| `profiles.json`, `profiles\` | Claude and ChatGPT accounts you added: one folder each, the sign-in in `creds.dat`, the Claude app's sign-in in `desktop.dat` (both encrypted) |
| `keys.dat` | OAuth keys (Antigravity client id and secret, filled automatically from installed Antigravity; encrypted) |
| `cache.json` | last seen limit values (kept until each limit resets) |
| `gui.json` | window settings, account names |
| `history.csv` | limit values over time, kept for 60 days (no tokens) |
| `ide_backups\` | copies of Antigravity credentials taken before each account switch (last 5, encrypted) |
| `ide_switch.log` | account switch log (tokens are masked) |
| `codex_backups\` | copies of the Codex sign-in taken before each "→ to Codex" (last 5, encrypted) |
| `claude_backups\` | copies of the Claude Code and Claude app sign-in taken before each "→ to Claude" (last 5, encrypted); copies of the session folders before each move of Claude sessions (`sessions_*`, last 5) and the journal of the last move |
| `agents\` | sub-agent sessions: a home folder, the feed (`events.jsonl`) and the settings of each session; closed sessions are deleted after 7 days |
| `app.log` | unhandled errors with the app version (token-like strings are masked) |

Tokens, keys and the credential copies are encrypted with Windows DPAPI: only your Windows account on this
computer can decrypt them, so the folder is useless on another machine or for another user (add the accounts and
keys again there). Programs running under your own account can still decrypt them.

---

## 🔄 How Antigravity account switching works

When you press "→ to Antigravity", the app gets a fresh access token for the chosen account, backs up the current Antigravity
credentials, closes Antigravity, writes the token into Antigravity's entry in Windows Credential Manager
(`gemini:antigravity`) and two files in `%APPDATA%\Antigravity\`, starts Antigravity again and checks through Antigravity's
local server that the right account is signed in. If Antigravity shows another account or no account, the backup is
restored.

If Antigravity is closed, only the sign-in is written and Antigravity is not started (nothing is done if its saved
sign-in already belongs to the chosen account). If Antigravity is not installed, the `agy` CLI uses the same Credential
Manager entry; there is no Antigravity server to check the account against in that case.

This is not an official mechanism. It may stop working after Antigravity update, and you use it at your own risk.

---

## ⚠️ Disclaimer

- The app relies on undocumented endpoints of Anthropic, OpenAI and Google and on the OAuth clients of Claude
  Code, Codex and Antigravity (extra Claude and ChatGPT accounts are signed in by Claude Code and Codex themselves).
  They can change or be blocked at any time, and using them may be against the services' terms.
- To get both Gemini limits for accounts that are not signed in to Antigravity, requests to Google identify the app
  as a recent version of Antigravity.
- It reads and writes credentials of Antigravity, Codex, and Claude Code on your machine (when switching
  accounts, with automatic backups beforehand).
- No warranty of any kind; see the license.

---

## 📄 License

[GNU AGPL-3.0](LICENSE) — from version 1.7.0. Versions up to 1.6.x were released under the MIT License.
