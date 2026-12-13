@echo off
setlocal
rem Сборка "AI Limits.exe" в папку на уровень выше этого скрипта (рядом с папкой Source_code).
rem Пути относительные - папку проекта можно переносить куда угодно.
rem Нужен PyInstaller:  python -m pip install --user pyinstaller
rem Параметр - папка вывода (промежуточная сборка, например ..\build): exe и .sha256 туда, старые заменяются без
rem вопроса, запущенная программа не трогается, без паузы в конце; папкой рабочего exe быть не может.

rem папка вывода - от текущей папки вызова (до перехода в папку скрипта)
set "STAGE="
if not "%~1"=="" for %%I in ("%~1\.") do set "STAGE=%%~fI"
set "SRC=%~dp0"
set "SRC=%SRC:~0,-1%"
cd /d "%SRC%"
for %%I in ("%SRC%\..\..") do set "OUT=%%~fI"
set "EXE=%OUT%\AI Limits.exe"
set "TMPBUILD=%TEMP%\ai-limits-build"
set "PYTHONIOENCODING=utf-8"
set "RC=1"

if not defined STAGE goto :tests
if /I "%STAGE%"=="%OUT%" goto :badstage
set "EXE=%STAGE%\AI Limits.exe"
set "TMPBUILD=%TEMP%\ai-limits-build-stage"
if not exist "%STAGE%" mkdir "%STAGE%"
if not exist "%EXE%" goto :tests
2>nul (>>"%EXE%" call ) || goto :locked

:tests
echo Проверки (окно программы откроется на несколько секунд)...
python "%SRC%\..\tests\run_tests.py"
if errorlevel 1 (
  echo ОШИБКА: проверки не прошли, сборка отменена.
  goto :end
)

if defined STAGE goto :build
if exist "%EXE%" (
  echo Файл уже существует: "%EXE%"
  choice /C YN /M "Перезаписать"
  if not errorlevel 1 (
    echo Сборка отменена: нет ответа.
    goto :end
  )
  if errorlevel 2 (
    echo Сборка отменена.
    goto :end
  )
  tasklist /FI "IMAGENAME eq AI Limits.exe" | find /I "AI Limits.exe" >nul
  if not errorlevel 1 (
    echo AI Limits.exe сейчас запущен.
    choice /C YN /M "Закрыть его и продолжить"
    if not errorlevel 1 (
      echo Сборка отменена: нет ответа.
      goto :end
    )
    if errorlevel 2 (
      echo Сборка отменена.
      goto :end
    )
    taskkill /IM "AI Limits.exe" /F >nul
    timeout /t 1 /nobreak >nul
  )
)

:build
echo Сборка...
if not exist "%TMPBUILD%" mkdir "%TMPBUILD%"
python "%SRC%\version.py" "%TMPBUILD%\version_info.txt"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "AI Limits" ^
  --version-file "%TMPBUILD%\version_info.txt" ^
  --icon "%SRC%\ai_limits.ico" --paths "%SRC%" --hidden-import tray --hidden-import limits ^
  --hidden-import storage --hidden-import winapi --hidden-import cloud --hidden-import ide_local --hidden-import ide_switch ^
  --hidden-import ui_theme --hidden-import ui_cards --hidden-import ui_popups --hidden-import ui_tray --hidden-import autostart --hidden-import ui_history --hidden-import ui_layout --hidden-import ui_accounts --hidden-import accounts --hidden-import codex_switch --hidden-import claude_switch --hidden-import history --hidden-import i18n --hidden-import updater --hidden-import agent_sessions --hidden-import mcp_server --hidden-import agent_hub --hidden-import ui_sessions --hidden-import ui_transfer --hidden-import desktop_sessions ^
  --hidden-import agent_links --hidden-import agent_worktree --hidden-import claude_sessions --hidden-import codex_sessions --hidden-import i18n_extra --hidden-import orchestration --hidden-import ui_feed --hidden-import ui_new_session --hidden-import version ^
  --distpath "%TMPBUILD%\dist" --workpath "%TMPBUILD%\work" --specpath "%TMPBUILD%" ^
  "%SRC%\limits_gui.pyw"
if errorlevel 1 (
  echo ОШИБКА сборки, старый exe не тронут.
  goto :end
)

copy /Y "%TMPBUILD%\dist\AI Limits.exe" "%EXE%" >nul
if errorlevel 1 (
  echo Не удалось записать "%EXE%" - возможно, программа ещё запущена.
  goto :end
)
python -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest() + '  AI Limits.exe')" "%EXE%" > "%EXE%.sha256"
echo Готово: "%EXE%"
echo Контрольная сумма SHA-256: "%EXE%.sha256"
set "RC=0"
goto :end

:badstage
echo ОШИБКА: папка вывода "%STAGE%" - папка рабочего exe; для неё запускайте без параметра.
goto :end

:locked
echo ОШИБКА: "%EXE%" занят другой программой - сборка отменена.

:end
if not defined STAGE pause
endlocal & exit /b %RC%
