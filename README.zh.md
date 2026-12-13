# AI Limits

🌐 [🇬🇧 English](README.md) | [🇩🇪 Deutsch](README.de.md) | [🇫🇷 Français](README.fr.md) | [🇺🇦 Українська](README.ua.md) | **🇨🇳 中文** | [🇷🇺 Русский](README.ru.md)

[![Version](https://img.shields.io/badge/version-v1.8.3-2f7de1.svg)](https://github.com/Biz2k/AI-Limits/releases/tag/v1.8.3)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2011-0078D6.svg)](https://github.com/Biz2k/AI-Limits)
[![Python](https://img.shields.io/badge/Python-3.13-orange.svg)](https://www.python.org)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-10b981.svg)](src/limits_gui.pyw)

一个小巧的 Windows 11 桌面应用，可以在 **Claude Code**（Claude 订阅）、**Codex**（ChatGPT 订阅）和
**Google Antigravity**（Gemini 模型）中**一键切换多个账号**，同时并排显示它们的每周限额和 5 小时限额。
它会自动识别各个应用当前已登录的账号，让你在一个紧凑的窗口里管理和切换三个工具的账号。

> 非官方项目，与 Anthropic、OpenAI 或 Google 无关。窗口界面提供英语、德语、法语、乌克兰语、中文和俄语
> （⚙ → 语言）；控制台版本为俄语。

<p>
  <img src="docs/screenshot-main.png" alt="主窗口" width="361">
  <img src="docs/screenshot-settings.png" alt="设置菜单" width="192">
</p>

---

## ✨ 功能

**账号**
- 首次启动时，各应用已登录的账号会自动出现：**Claude Code**、**Codex** 和 **Antigravity** 各一张卡片，标题为应用名。
  卡片始终对应该应用当前登录的账号。
- ⚙ → **添加账号**：Claude、ChatGPT 或 Google。Claude 和 ChatGPT 账号通过 Claude Code（`claude auth login`）和 Codex
  （`codex login`）登录到 AI Limits 单独的配置文件夹中，你自己的 Claude Code 和 Codex 登录不受影响；Google 在浏览器中
  登录（OAuth 密钥会自动从已安装的 Antigravity 中获取）。如果缺少所需的应用（且没有已保存的 Google 密钥），会弹出窗口
  提示安装。如果新账号正是某个应用已登录的账号，该应用的卡片会直接使用这个名称。
- 每个账号都有你自定义、在应用内唯一的名称（默认是邮箱中「@」之前的部分；若已被占用，则在前面加上服务名：
  「Codex alex」）。在卡片上双击名称即可重命名，也可以在 ⚙ → **管理账号** 中操作：这里按服务列出账号，名称下方显示
  邮箱，可以删除账号；↻ 会重新登录已添加的账号以更新登录（只接受同一个账号）。

**限额**
- Claude Code、Codex（ChatGPT 订阅）和每个 Google 账号（Gemini）的每周限额与 5 小时限额，附带重置时间和倒计时。
- Claude Code 和 Codex 自身的登录只读取（只有按「→ 用于 Codex」或「→ 用于 Claude」时才会替换）；AI Limits 自己登录的
  配置的令牌会加密保存，并由 AI Limits 负责更新。
- Antigravity 关闭时，限额通过 Antigravity 已保存的登录从云端获取。
- 最准确的数值直接从正在运行的 Antigravity 读取，否则通过云端 API 获取。
- 右上角显示每周剩余限额最多的账号（不分服务）：「最多 … 100%」。
- 用量历史（保留 60 天）：点击某一行限额，可查看用量图表，以及按当前速度限额还能用多久的预测。
- 清晰的状态标记：断网时显示黄色 **OFFLINE**（保留最后的数值并变淡），Google 要求验证账号时显示红色 **LOGOUT**。

**Antigravity 账号**
- **「→ 用于 Antigravity」按钮**：无需 Google 登录页，即可让 Antigravity 登录另一个已保存的账号（Antigravity 会重启；
  之前的凭据会先备份，切换失败时恢复）。
- Antigravity 关闭时也可使用：只更换登录，不启动 Antigravity（如果它已登录该账号，则不做任何更改）。未安装 Antigravity
  时，更换的是控制台 `agy` 的登录。

**Codex 账号**
- 已添加的 ChatGPT 账号上的 **「→ 用于 Codex」按钮**：让 Codex 使用该账号。已打开的 Codex 应用会关闭并重新启动（已关闭的不会启动）；当前的 Codex
  登录会备份，并作为可切换回去的账号保存在 AI Limits 中（如果之前没有添加，会自动添加）。在终端中运行的 Codex 不会被
  关闭——会提示你自行关闭。

**Claude Code 账号**
- 已添加的 Claude 账号上的 **「→ 用于 Claude」按钮**：让 Claude Code 使用该账号工作。只替换登录信息
  （`~/.claude/.credentials.json` 中的令牌和 `~/.claude.json` 中的账号；其他设置保持不变），不会关闭 Claude。新的
  Claude Code 会话使用新账号，已打开的会话在重启前仍用原账号——已打开的会话甚至可能把原登录恢复回来，那时请再切换一次。
  原登录会备份，并作为可切换回去的账号保存在 AI Limits 中。
- **Claude 应用（Claude for Windows）**：如果已安装，「→ 用于 Claude」也会切换该应用。AI Limits 会关闭它及其所有窗口和 Claude Code 会话（正在进行的工作会中断——确认窗口会提示），放入所选账号已保存的登录，然后重新打开。每个账号的应用登录会在应用首次以该账号登录状态关闭时保存（加密，存于配置文件夹的 `desktop.dat`）；应用尚未登录过的账号会打开一次登录界面。在应用内退出登录会在服务器端结束该登录——请改用按钮切换。
- **静默切换**：如果 Antigravity、Codex 或 Claude 应用已关闭（或只在托盘中），「→」按钮只更换登录，不启动程序；窗口已打开的程序会以新账号重新启动。
- **转移 Claude 应用的 Code 会话**：「→ 用于 Claude」的确认窗口会列出原账号的会话并带复选框（顶部「全部转移」；已归档的为灰色）。勾选的会话转到新账号并保留对话。默认是否勾选由 ⚙ 菜单中的「转移 Claude 会话」决定；其「立即转移」按钮可把其他账号的会话转到当前账号。若目标已有同一会话，可选择替换或跳过（可「适用于所有」）。侧边聊天随其会话一起转移；分叉列在会话下方，有自己的复选框，并跟随会话的复选框。过长的名称会被缩短，完整名称显示在提示中。每次转移前，两个会话文件夹会复制到 `claude_backups`；转移失败会回滚，「撤销上一次转移」只退回被转移的内容。云端会话（无文件夹）留在服务器上。 注意：转移后的会话不带提示缓存继续——在新账号下的第一条消息会重新读取整个对话，消耗令牌和限额。长会话请在转移前执行 `/compact`。

**窗口**
- 卡片可以折叠（折叠后显示每周限额还剩多少），拖动左侧的彩色条可调整顺序（其他卡片会让开），也可以两列显示
  （⚙ → 卡片两列显示）。每列是独立的一摞：卡片高度随内容而定，可拖到任意一列。
- 记住窗口大小和位置；当卡片或 ⚙ 设置菜单超出屏幕时，显示与应用风格一致的细滚动条。
- 自动刷新（1 / 5 / 15 分钟），可始终置顶。卡片和 ⚙ 设置菜单原地更新，不闪烁。
- 托盘图标：悬停时显示迷你窗口（卡片顺序相同），深色右键菜单，最小化/关闭到托盘，随 Windows 启动。点击图标会把窗口
  置前，若窗口已获得焦点则隐藏到托盘。
- 当某项限额超过你设定的阈值（70–95%，或关闭）时，在时钟上方弹出提醒。预测提醒默认关闭（⚙ → 预测提醒）。

**面向 AI 智能体的 MCP 服务器**（1.7.0 新增，⚙ → MCP 服务器，默认关闭）
- AI Limits 运行期间，会在本地地址提供 MCP 服务器 `ai-limits`（`http://127.0.0.1:47811/mcp?key=…`，仅限本机，带访问
  密钥）。AI Limits 不会修改其他应用的设置：⚙ → MCP 服务器旁的 **复制提示词** 按钮会把带有地址的现成提示词放进剪贴板
  ——把它粘贴到 **Claude Code**、**Codex** 或 **Antigravity**，模型会自行连接服务器。
- 之后，一个模型（编排器）就可以通过 Antigravity 控制台（`agy`）在任意已保存的 Google 账号下运行 Gemini 子智能体——
  无需浏览器登录，可同时运行多个，每个在自己的会话中。
- 也可以运行 Codex 子智能体（`codex app-server`），使用已保存的 ChatGPT 账号以及 Codex 本身登录的账号：每个会话只从
  AI Limits 获得短期访问令牌——登录不会被复制，会话之间互不干扰，也不影响你的 Codex。编排器能看到每个账号的模型和限额
  （`list_models`、`get_limits`）并自行选择。
- 还可以运行 Claude Code 子智能体（`claude -p`），使用已保存的 Claude 账号以及 Claude Code 登录的账号——方式相同：只有
  来自 AI Limits 的短期访问令牌，不会写入你的 Claude Code。命令在 PowerShell 或 Git Bash 中运行，由你或编排器批准。
- 编排器为每个会话选择技能、MCP 服务器、插件、权限规则、模型、思考等级、模式、工作文件夹（自动信任）和指令；你的其他
  设置不会被传递。它只能看到你的技能和 MCP 服务器的名称（`catalog`），可以保存可复用的组合，之后还能继续某个会话。
- **会话默认以 Auto 模式启动**（除非编排器另行指定）：agy 和 Claude Code 自行判断什么是安全的；对 Codex，AI Limits 自动批准工作文件夹内的修改和只读命令（读取、搜索、`git status/log/diff`、列表中的构建和测试），其余需询问。危险命令——递归删除或删除文件夹外的内容、`git push`、`git reset --hard`、注册表、服务——即使有 allow 规则，也总是等待你或编排器确认。
- **编排器技能**：服务器为编排器提供协调多个会话的规则——拆分任务使各会话不改同一批文件、按剩余限额选择并分配账号、给每个会话完整的任务说明、并行运行、检查、汇报。在 Claude Code 中是提示 `/mcp__ai-limits__orchestrate`；任何客户端都可以用工具 `orchestration_guide` 读取。如果任务可拆分为独立部分或规模较大，服务器会让模型提议通过会话执行——「是，此任务」「是，在此聊天中」「编排器模式」（模型此后只做协调）或「否」；未经您同意不会启动任何会话。`wait_sessions` 等待多个会话中最先完成的一个；在 Claude Code（终端和 Claude 应用）中它在后台运行——编排器结束本轮、可随时与您交流，一旦有会话停止便带着结果被唤醒，无需定时器或轮询。`link_sessions` 把会话串联起来，由 AI Limits 自行传递回答——作者的报告交给审查者，审查意见再交回作者，一轮又一轮，直到审查者以 `[approved]` 回复（或轮数用完、有人回复 `[blocked]`、需要授权）；编排器只被唤醒一次并获得结果。`send_message` 的 `include_answers` 可把一个会话的回答交给另一个会话，无需编排器重新输入。使用 `workspace: "worktree"` 时，会话在仓库旁获得自己的 git worktree 和分支 `ai/<标题>`，同时工作的作者互不改动对方的文件；关闭会话时会报告其提交和未提交的修改，worktree 仅在要求时删除。技能要求编排器为每块工作选择模型和思考等级，启动前先查看限额（`get_limits` 还给出预测：当前速度以及按此速度限额何时用完），并根据前后限额自行测算每块工作的实际消耗。`list_accounts` 和 `get_limits` 会显示各账号当前在哪个程序中，并标出编排器自己很可能使用的账号（`you_run_on_it`）：它不会被推荐为最佳账号，在其上打开会话时会给出警告，按技能规定只有经您同意才使用。您自己在 Claude Code、Codex 或 Antigravity 中正在使用的账号与您共享限额：按技能规定，在其他条件相同时编排器优先选择空闲账号（移动会话时也是如此），不得不使用您的账号时会告诉您。`move_session` 可把会话移到同一智能体的其他账号并保留对话——用于账号限额将尽时（会话右键菜单中也有 **移到账号…**）。
- **「智能体会话」窗口**（标题栏中的 **会话** 按钮，或托盘菜单）：显示每个打开的子智能体会话——实时记录（消息、思考、
  带 ✓ / ✕ 和退出码的命令）、由谁启动以及当前状态。你可以在会话中输入内容、引用智能体的文字、**允许 / 拒绝**智能体请求
  的操作（编排器也可以回答——谁先答算谁的）、停止当前这一轮或关闭会话。在会话上点右键还有更多操作：继续、重命名、打开
  工作文件夹、复制 ID、删除（会先确认）。点击会话下方的模型行（或该菜单中的 **模型和模式…**）可更改模型、思考等级或权限模式——从下一条消息起生效；编排器可通过 `configure_session` 做同样的事。「会话 N」旁的 **全部关闭**（或托盘菜单中的 **关闭会话**）会关闭全部会话，如有智能体
  正在工作会先询问。已关闭的会话会进入列表底部折叠的 **已关闭（N）** 分组（可在那里恢复或删除），并在 7 天后删除。标题栏显示会话的智能体 · 模型 · 等级 · 模式（点击可更改）、工作文件夹（点击在资源管理器中打开）和账号。**Enter** 发送消息，**Shift+Enter** 换行；点击 📎 或把文件拖到窗口中即可添加文件路径。智能体的回复带格式显示（Markdown、带 **复制** 的代码块）；命令输出默认折叠——点击命令所在行展开。
- **新会话**：在会话窗口中点击 **+ 新会话** 自行打开会话——选择账号（按服务分组，显示本周剩余；● 标出您的 Claude Code、Codex 或 Antigravity 正在使用的账号）、工作文件夹（最近使用的或 **浏览…**）、模型、思考等级和模式；**更多** 中可设置技能、MCP 服务器、插件、权限、指令、git worktree 和预设。在输入框中写下任务并按 **Enter**——名称取自任务开头。会话右键菜单中的 **新建同样的…** 会用该会话的配置填写表单。编排器也可以操作您打开的会话。
- 会话编号显示在每张账号卡片的彩色条上（1、2、3…，颜色表示状态）；折叠的卡片放不下时，只显示一个方块，标出会话数量
  （有会话在等待许可时为黄色）。点击即可打开会话。编排器应用重启时会话继续运行，AI Limits 重启后会话会恢复。方块的颜色：

  <img src="docs/session-marks-zh.svg" alt="会话方块：绿色——工作中，黄色——等待许可，灰色——等待中（等待消息或已暂停），红色——错误；折叠的卡片只显示一个标有会话数量的方块" width="680">

- 令牌、密钥、邮箱和 MCP 地址永远不会显示给模型。

**其他**
- 控制台版本，支持纯文本和 JSON 输出。
- 版本号显示在设置菜单和 exe 属性中；每天检查一次 GitHub Releases（也可通过 ⚙ → 检查更新），在标题栏显示更新标记，并可
  自动下载 exe、校验 SHA-256 并完成更新。未处理的错误会写入日志文件。
- 令牌和密钥加密保存（Windows DPAPI）。
- 不依赖第三方包：只用 Python 标准库（tkinter + ctypes）。

<p>
  <img src="docs/screenshot-accounts.png" alt="管理账号" width="192">
  <img src="docs/screenshot-move-sessions.png" alt="转移 Claude 会话" width="208">
</p>
<p>
  <img src="docs/screenshot-two-columns.png" alt="两列显示" width="691">
</p>
<p>
  <img src="docs/screenshot-sessions.png" alt="智能体会话" width="589">
</p>
<p>
  <img src="docs/screenshot-chart.png" alt="用量图表" width="275">
  <img src="docs/screenshot-alert.png" alt="阈值提醒" width="200">
</p>

---

## ⚡ 安装

每个[发布版本](https://github.com/Biz2k/AI-Limits/releases)都附有现成的 `AI.Limits.exe`，无需安装 Python。

1. 从最新版本下载 `AI.Limits.exe`，复制到任意文件夹后运行。
   - 该文件没有代码签名，首次启动时 Windows SmartScreen 可能显示「Windows 已保护你的电脑」：选择 **更多信息 → 仍要运行**。
   - 每个版本都列出了 exe 的 SHA-256。要校验下载的文件，可在 PowerShell 中运行：
     `Get-FileHash "AI.Limits.exe" -Algorithm SHA256`。
2. 你的应用（**Claude Code**、**Codex**、**Antigravity**）已登录的账号会自动出现。
3. 要添加更多账号，打开 **⚙ → 添加账号** → Claude、ChatGPT 或 Google。
   - exe 中不包含任何密钥。添加 Google 账号时，AI Limits 会自动找到已安装的 **Antigravity**，从中取出 OAuth 客户端 ID 和
     密钥，并加密保存到 `%APPDATA%\ai-limits\keys.dat`。如果没有安装 Antigravity，则使用 `keys.dat` 中已保存的密钥（或环境
     变量 `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET`）；如果既没有应用也没有密钥，会弹出窗口提示安装
     所需的应用（Antigravity、Claude Code 或 Codex）。
   - Claude Code 和 Codex 的卡片（以及添加的 Claude 和 ChatGPT 账号）不需要 Google 密钥。

---

## 💻 控制台版本

```
python src\limits.py                  显示所有限额
python src\limits.py -w 60            每 60 秒刷新一次
python src\limits.py --json           JSON 输出
python src\limits.py --version        显示版本
python src\limits.py add              添加 Google 账号
python src\limits.py accounts         列出已保存的账号
python src\limits.py remove <email>   移除账号
python src\limits.py switch-ide <email>    让 Antigravity 登录此账号
python src\limits.py switch-ide --browser  同上，但通过 Google 登录页
python src\limits.py restore-ide           从最近的备份恢复 Antigravity 凭据
python src\limits.py keys                  输入 Antigravity 的 OAuth 客户端 ID 和密钥
```

在窗口中添加的 Claude 和 ChatGPT 账号，控制台版本也会显示（`--json`：`profiles`）。

---

## 🛠️ 从源码运行和构建 exe

**要求：**
- Windows 11
- Python 3.13（Microsoft Store 版本可用）
- Claude Code（`~/.claude/.credentials.json`）——可选，用于 Claude 卡片和添加/切换 Claude 账号
- Codex（`~/.codex/auth.json`）——可选，用于 Codex 卡片和添加/切换 ChatGPT 账号
- Antigravity——可选，用于实时数据、账号切换以及自动获取 Google OAuth 密钥
- PyInstaller 6.x——仅构建 exe 时需要

**从源码运行：**

```
pythonw src\limits_gui.pyw
```

Antigravity 的 OAuth 密钥**不在**仓库中，也**不在** exe 中：添加 Google 账号时，AI Limits 会自动从已安装的 Antigravity
读取并加密保存到 `%APPDATA%\ai-limits\keys.dat`。如果该机器上没有安装 Antigravity，可以用 `python src\limits.py keys`、
环境变量 `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET`，或把 `src\local_keys.example.py` 复制为
`src\local_keys.py` 来提供（同样的公开客户端值也在开源 npm 包
[`antigravity-usage`](https://www.npmjs.com/package/antigravity-usage) 中）。

**构建 exe：**

```
python -m pip install --user pyinstaller
src\build_exe.cmd
```

脚本会先运行 `tests\` 中的检查（使用虚构数据；应用窗口会打开几秒钟），然后构建单个带窗口的 `AI Limits.exe`，放到上一级
文件夹，旁边的 `AI Limits.exe.sha256` 中是它的 SHA-256。exe 中不含任何密钥和令牌。

只运行检查：`python tests\run_tests.py`。

---

## 📁 数据存放位置

全部数据都在 `%APPDATA%\ai-limits\`：

| 文件 | 内容 |
| --- | --- |
| `accounts.json` | 已添加账号的 Google 刷新令牌（加密） |
| `profiles.json`、`profiles\` | 已添加的 Claude 和 ChatGPT 账号：每个账号一个文件夹，登录信息在 `creds.dat` 中，Claude 应用的登录在 `desktop.dat` 中（均加密） |
| `keys.dat` | OAuth 密钥（Antigravity 客户端 ID 和密钥，自动从已安装的 Antigravity 获取；加密） |
| `cache.json` | 最近一次看到的限额数值（保留到各自重置为止） |
| `gui.json` | 窗口设置、账号名称 |
| `history.csv` | 限额随时间变化的数值，保留 60 天（不含令牌） |
| `ide_backups\` | 每次切换账号前 Antigravity 凭据的副本（最近 5 份，加密） |
| `ide_switch.log` | 账号切换日志（令牌已遮盖） |
| `codex_backups\` | 每次「→ 用于 Codex」前 Codex 登录的副本（最近 5 份，加密） |
| `claude_backups\` | 每次「→ 用于 Claude」前 Claude Code 和 Claude 应用登录的副本（最近 5 份，加密）；每次转移 Claude 会话前会话文件夹的副本（`sessions_*`，最近 5 份）和上一次转移的日志 |
| `agents\` | 子智能体会话：每个会话的主文件夹、动态（`events.jsonl`）和设置；已关闭的会话 7 天后删除 |
| `app.log` | 未处理的错误及应用版本（类似令牌的字符串已遮盖） |

令牌、密钥和凭据副本都用 Windows DPAPI 加密：只有这台电脑上你的 Windows 账号能解密，因此该文件夹在其他机器上或对其他
用户毫无用处（需要在那里重新添加账号和密钥）。不过以你本人账号运行的程序仍然可以解密它们。

---

## 🔄 Antigravity 账号切换的原理

按下「→ 用于 Antigravity」后，应用会为所选账号获取新的访问令牌，备份 Antigravity 当前的凭据，关闭 Antigravity，把令牌写入
Windows 凭据管理器中 Antigravity 的条目（`gemini:antigravity`）以及 `%APPDATA%\Antigravity\` 中的两个文件，再重新启动
Antigravity，并通过它的本地服务器确认登录的是正确的账号。如果 Antigravity 显示的是其他账号或没有登录，就恢复备份。

如果 Antigravity 已关闭，只写入登录，不启动 Antigravity（如果其保存的登录已属于所选账号，则不做任何更改）。如果没有安装
Antigravity，控制台 `agy` 使用凭据管理器中的同一条目；此时没有 Antigravity 服务器可用来核对账号。

这不是官方机制，Antigravity 更新后可能失效，使用风险自负。

---

## ⚠️ 免责声明

- 本应用依赖 Anthropic、OpenAI 和 Google 未公开的接口，以及 Claude Code、Codex 和 Antigravity 的 OAuth 客户端（额外的
  Claude 和 ChatGPT 账号由 Claude Code 和 Codex 自己登录）。这些接口随时可能变化或被封禁，使用它们也可能违反相关服务的条款。
- 为了获取未登录 Antigravity 的账号的两项 Gemini 限额，发给 Google 的请求会把本应用标识为较新版本的 Antigravity。
- 它会读取和写入你机器上 Antigravity、Codex 和 Claude Code 的凭据（切换账号时，会先自动备份）。
- 不提供任何形式的担保；详见许可证。

---

## 📄 许可证

[GNU AGPL-3.0](LICENSE)——自 1.7.0 版起。1.6.x 及更早版本以 MIT 许可证发布。
