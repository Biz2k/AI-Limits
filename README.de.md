# AI Limits

🌐 [🇬🇧 English](README.md) | **🇩🇪 Deutsch** | [🇫🇷 Français](README.fr.md) | [🇺🇦 Українська](README.ua.md) | [🇨🇳 中文](README.zh.md) | [🇷🇺 Русский](README.ru.md)

[![Version](https://img.shields.io/badge/version-v1.8.2-2f7de1.svg)](https://github.com/Biz2k/AI-Limits/releases/tag/v1.8.2)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2011-0078D6.svg)](https://github.com/Biz2k/AI-Limits)
[![Python](https://img.shields.io/badge/Python-3.13-orange.svg)](https://www.python.org)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-10b981.svg)](src/limits_gui.pyw)

Eine kleine Desktop-App für Windows 11 zum **Wechseln zwischen mehreren Konten mit einem Klick** in **Claude Code**
(Claude-Abo), **Codex** (ChatGPT-Abo) und **Google Antigravity** (Gemini-Modelle), die zugleich ihre Wochen- und
5-Stunden-Limits nebeneinander anzeigt. Sie übernimmt automatisch die Konten, mit denen Ihre Programme bereits
angemeldet sind, und verwaltet und wechselt die Konten aller drei Programme in einem kompakten Fenster.

> Inoffizielles Projekt, ohne Verbindung zu Anthropic, OpenAI oder Google. Das Fenster gibt es auf Englisch, Deutsch,
> Französisch, Ukrainisch, Chinesisch und Russisch (⚙ → Sprache); die Konsolenversion ist russisch.

<p>
  <img src="docs/screenshot-main.png" alt="Hauptfenster" width="361">
  <img src="docs/screenshot-settings.png" alt="Einstellungsmenü" width="192">
</p>

---

## ✨ Funktionen

**Konten**
- Beim ersten Start erscheint jedes Konto, mit dem Ihre Programme schon angemeldet sind, von selbst: je eine Karte
  für **Claude Code**, **Codex** und **Antigravity** mit dem Namen des Programms. Eine Karte folgt immer dem Konto,
  mit dem ihr Programm gerade angemeldet ist.
- ⚙ → **Konto hinzufügen**: Claude, ChatGPT oder Google. Claude- und ChatGPT-Konten melden sich über Claude Code
  (`claude auth login`) und Codex (`codex login`) in einem eigenen Profilordner von AI Limits an — Ihre eigenen
  Anmeldungen von Claude Code und Codex bleiben unberührt; Google meldet sich im Browser an (die OAuth-Schlüssel
  werden automatisch aus der installierten Antigravity übernommen). Fehlt das nötige Programm (und gibt es keinen
  gespeicherten Google-Schlüssel), bittet ein Fenster, es zu installieren. Ist das neue Konto das, mit dem ein
  Programm angemeldet ist, übernimmt einfach dessen Karte den Namen.
- Jedes Konto hat einen frei wählbaren, im Programm eindeutigen Namen (standardmäßig der Teil der E-Mail vor «@»;
  ist er vergeben, mit dem Dienst davor: „Codex alex“). Umbenennen per Doppelklick auf den Namen in der Karte oder
  unter ⚙ → **Konten verwalten**: dort stehen die Konten nach Dienst, unter dem Namen die E-Mail, Konten lassen sich
  löschen; ↻ meldet ein hinzugefügtes Konto erneut an, um die Anmeldung zu erneuern (nur dasselbe Konto).

**Limits**
- Wochen- und 5-Stunden-Limits für Claude Code, Codex (ChatGPT-Abo) und jedes Google-Konto (Gemini) mit Zeitpunkt
  der Zurücksetzung und Countdown.
- Die eigenen Anmeldungen von Claude Code und Codex werden nur gelesen (ersetzt nur bei „→ in Codex“ oder „→ in
  Claude“); die Token der Profile, die AI Limits selbst angemeldet hat, werden verschlüsselt gespeichert und von AI
  Limits erneuert.
- Die Limits einer geschlossenen Antigravity kommen aus der Cloud über die gespeicherte Anmeldung von Antigravity.
- Die genauesten Werte liest die App direkt aus einer laufenden Antigravity, sonst über die Cloud-API.
- Das Konto mit dem meisten verbleibenden Wochenlimit — gleich welcher Dienst — steht oben rechts („max. … 100%“).
- Verlauf (60 Tage): Klick auf eine Limitzeile zeigt das Verbrauchsdiagramm und eine Prognose, wie lange das Limit
  beim aktuellen Tempo reicht.
- Klare Kennzeichen: gelbes **OFFLINE** (die letzten Werte bleiben, blass), wenn das Netz fehlt, und rotes
  **LOGOUT**, wenn Google eine Bestätigung des Kontos verlangt.

**Antigravity-Konto**
- **Schaltfläche „→ in Antigravity“**: meldet Antigravity ohne Google-Anmeldeseite bei einem anderen gespeicherten
  Konto an (Antigravity wird neu gestartet; die bisherigen Anmeldedaten werden gesichert und bei einem Fehler
  wiederhergestellt).
- Funktioniert auch bei geschlossener Antigravity: Nur die Anmeldung wird geändert, Antigravity wird nicht gestartet
  (ist sie schon mit diesem Konto angemeldet, ändert sich nichts). Ohne Antigravity wird die Anmeldung der Konsole `agy` geändert.

**Codex-Konto**
- **Schaltfläche „→ in Codex“** bei hinzugefügten ChatGPT-Konten: Codex nutzt dieses Konto. Eine geöffnete
  Codex-App wird geschlossen und neu gestartet (eine geschlossene wird nicht gestartet); die aktuelle Codex-Anmeldung wird gesichert und in AI Limits als Konto behalten, zu
  dem Sie zurückwechseln können (es wird automatisch hinzugefügt). Codex in einem Terminal wird nicht geschlossen —
  Sie werden gebeten, es zu schließen.

**Claude-Code-Konto**
- **Schaltfläche „→ in Claude“** bei hinzugefügten Claude-Konten: Claude Code arbeitet mit diesem Konto. Ersetzt
  wird nur die Anmeldung (das Token in `~/.claude/.credentials.json` und das Konto in `~/.claude.json`; andere
  Einstellungen bleiben); Claude wird nicht geschlossen. Neue Claude-Code-Sitzungen nutzen das neue Konto, offene
  behalten bis zum Neustart das bisherige — eine offene Sitzung kann die alte Anmeldung sogar zurückholen, dann erneut
  wechseln. Die bisherige Anmeldung wird gesichert und in AI Limits als Konto behalten, zu dem Sie zurückwechseln
  können.
- **Claude-App (Claude for Windows)**: Ist sie installiert, wechselt „→ in Claude“ auch die App. AI Limits schließt sie mit allen Fenstern und Claude-Code-Sitzungen (laufende Arbeit bricht ab — die Bestätigung sagt es), setzt die gespeicherte Anmeldung des gewählten Kontos ein und öffnet sie wieder. Die App-Anmeldung jedes Kontos wird gespeichert (verschlüsselt, `desktop.dat` im Profil), wenn die App zum ersten Mal mit diesem Konto geschlossen wird; ein Konto, mit dem die App noch nicht angemeldet war, öffnet einmal die Anmeldung. Abmelden in der App beendet diese Anmeldung auf dem Server — wechseln Sie stattdessen mit der Schaltfläche.
- **Stiller Wechsel**: Sind Antigravity, Codex oder die Claude-App geschlossen (oder nur im Infobereich), ändern die „→“-Schaltflächen nur die Anmeldung und starten das Programm nicht; ein Programm mit offenem Fenster wird unter dem neuen Konto neu gestartet.
- **Code-Sitzungen der Claude-App verschieben**: Die Bestätigung von „→ in Claude“ listet die Sitzungen des bisherigen Kontos mit Kästchen („Alle verschieben“ oben; archivierte grau). Markierte wechseln zum neuen Konto und behalten ihre Gespräche. Ob sie anfangs markiert sind, bestimmt „Claude-Sitzungen verschieben“ im Menü ⚙; dessen Schaltfläche „Jetzt verschieben“ holt Sitzungen anderer Konten auf das aktuelle. Gibt es eine Sitzung dort schon, wählen Sie Ersetzen oder Überspringen (mit „für alle“). Seitenchats wandern mit ihrer Sitzung; Forks stehen darunter mit eigenem Häkchen, das dem der Sitzung folgt. Lange Namen werden gekürzt, der volle Name steht im Tooltip. Vor jedem Verschieben werden beide Sitzungsordner nach `claude_backups` kopiert; ein fehlgeschlagenes Verschieben wird zurückgesetzt, „Letztes Verschieben rückgängig machen“ bringt genau das Verschobene zurück. Cloud-Sitzungen (ohne Ordner) bleiben auf dem Server. Hinweis: Eine verschobene Sitzung läuft ohne Prompt-Cache weiter — die erste Nachricht unter dem neuen Konto liest das ganze Gespräch erneut ein, das kostet Tokens und Limits. In einer langen Sitzung vorher `/compact` ausführen.

**Fenster**
- Karten lassen sich zuklappen (eine zugeklappte Karte zeigt, wie viel vom Wochenlimit übrig ist), durch Ziehen am
  farbigen Streifen links umsortieren (die anderen Karten weichen aus) und in zwei Spalten anordnen (⚙ → Karten in
  zwei Spalten). Jede Spalte ist ein eigener Stapel: Eine Karte ist so hoch wie ihr Inhalt und lässt sich in jede der beiden Spalten ziehen.
- Merkt sich Größe und Position des Fensters; zeigt eine schmale Bildlaufleiste im Stil der App, wenn die Karten
  oder das ⚙-Menü nicht auf den Bildschirm passen.
- Automatische Aktualisierung (1 / 5 / 15 Min), immer im Vordergrund. Karten und ⚙-Menü werden ohne Flackern an Ort
  und Stelle aktualisiert.
- Symbol im Infobereich mit Mini-Fenster beim Überfahren (gleiche Kartenreihenfolge), dunklem Kontextmenü,
  Minimieren/Schließen in den Infobereich, Start mit Windows. Ein Klick auf das Symbol holt das Fenster nach vorn
  oder versteckt es, wenn es schon im Fokus ist.
- Warnfenster über der Uhr, wenn ein Limit die gewählte Schwelle überschreitet (70–95 % oder aus).
  Prognose-Warnungen sind standardmäßig aus (⚙ → Prognose-Warnungen).

**MCP-Server für KI-Agenten** (neu in 1.7.0, ⚙ → MCP-Server, standardmäßig aus)
- Solange AI Limits läuft, stellt es den MCP-Server `ai-limits` unter einem lokalen Link bereit
  (`http://127.0.0.1:47811/mcp?key=…`, nur dieser PC, mit Zugangsschlüssel). AI Limits ändert keine Einstellungen
  anderer Programme: die Schaltfläche **Prompt kopieren** neben ⚙ → MCP-Server legt einen fertigen Prompt mit dem
  Link in die Zwischenablage — einfügen in **Claude Code**, **Codex** oder **Antigravity**, und das Modell verbindet
  den Server selbst.
- Ein Modell (der Orchestrator) kann dann Gemini-Subagenten über die Antigravity-Konsole (`agy`) unter jedem
  gespeicherten Google-Konto starten — ohne Browser-Anmeldung und mehrere gleichzeitig, jeden in seiner Sitzung.
- Auch Codex-Subagenten (`codex app-server`) unter gespeicherten ChatGPT-Konten und dem Konto, mit dem Codex selbst
  angemeldet ist: jede Sitzung erhält von AI Limits nur ein kurzlebiges Zugriffstoken — die Anmeldung wird nicht
  kopiert, Sitzungen stören sich nicht gegenseitig und nicht Ihr Codex. Modelle und Limits jedes Kontos sieht der
  Orchestrator selbst (`list_models`, `get_limits`) und wählt.
- Und Claude-Code-Subagenten (`claude -p`) unter gespeicherten Claude-Konten und dem Konto, mit dem Claude Code
  angemeldet ist — genauso: nur ein kurzlebiges Zugriffstoken von AI Limits, in Ihr Claude Code wird nichts
  geschrieben. Befehle laufen in PowerShell oder Git Bash; Sie oder der Orchestrator erlauben sie.
- Für jede Sitzung wählt der Orchestrator Skills, MCP-Server, Plugins, Berechtigungsregeln, Modell, Denkstufe, Modus,
  Arbeitsordner (automatisch vertrauenswürdig) und Anweisungen; sonst wird nichts aus Ihren Einstellungen
  weitergegeben. Ihre Skills und MCP-Server sieht er nur mit Namen (`catalog`), er kann Sets speichern und eine
  Sitzung später fortsetzen.
- **Sitzungen starten im Modus Auto**, sofern der Orchestrator keinen anderen setzt: agy und Claude Code entscheiden selbst, was sicher ist; bei Codex genehmigt AI Limits Änderungen im Arbeitsordner und reine Lesebefehle (lesen, suchen, `git status/log/diff`, Builds und Tests aus einer Liste), alles andere wird gefragt. Gefährliche Befehle — rekursives Löschen oder Löschen außerhalb des Ordners, `git push`, `git reset --hard`, Registry, Dienste — warten immer auf Sie oder den Orchestrator, auch mit allow-Regeln.
- **Orchestrator-Skill**: Der Server gibt dem Orchestrator eigene Regeln für die Koordination mehrerer Sitzungen — Aufgabe so teilen, dass Sitzungen nicht dieselben Dateien bearbeiten, Konten nach verbleibenden Limits wählen und verteilen, jede Sitzung vollständig instruieren, parallel arbeiten lassen, prüfen, berichten. In Claude Code ist das der Prompt `/mcp__ai-limits__orchestrate`; jeder Client kann ihn mit dem Werkzeug `orchestration_guide` lesen. Lässt sich eine Aufgabe in unabhängige Teile zerlegen oder ist sie groß, lässt der Server das Modell anbieten, sie über Sitzungen auszuführen — „Ja, diese Aufgabe“, „Ja, in diesem Chat“, „Orchestrator-Modus“ (das Modell koordiniert dann nur) oder „Nein“; ohne Ihr Ja startet nichts. `wait_sessions` wartet auf die erste fertige von mehreren Sitzungen; in Claude Code (Terminal und Claude-App) läuft es im Hintergrund — der Orchestrator beendet seinen Zug, bleibt für Sie frei und wird mit dem Ergebnis geweckt, sobald eine Sitzung anhält, ohne Timer und Abfragen. `link_sessions` verkettet Sitzungen, sodass AI Limits Antworten selbst weitergibt — den Bericht des Autors an den Prüfer und die Befunde zurück an den Autor, Runde um Runde, bis der Prüfer mit `[approved]` antwortet (oder die Runden aufgebraucht sind, jemand `[blocked]` meldet, eine Genehmigung nötig ist); der Orchestrator wird nur einmal geweckt, mit dem Ergebnis. `send_message` mit `include_answers` reicht die Antwort einer Sitzung an eine andere weiter, ohne dass der Orchestrator sie abtippt. Mit `workspace: "worktree"` bekommt eine Sitzung einen eigenen Git-Worktree auf einem Branch `ai/<Titel>` neben dem Repository, sodass gleichzeitig arbeitende Autoren nie dieselben Dateien anfassen; beim Schließen meldet die Sitzung ihre Commits und nicht committeten Änderungen, und der Worktree wird nur auf Wunsch entfernt. Der Skill lässt den Orchestrator für jedes Teilstück Modell und Denkstufe wählen, vorher die Limits prüfen (`get_limits` liefert auch eine Prognose: aktuelles Tempo und wann ein Limit dabei aufgebraucht ist) und vor und nach jedem Stück messen, was es wirklich gekostet hat. `list_accounts` und `get_limits` zeigen, welches Konto gerade in welchem Programm ist, und markieren das, unter dem der Orchestrator wahrscheinlich selbst läuft (`you_run_on_it`): Es wird nicht als bestes vorgeschlagen, eine Sitzung darauf öffnet mit einer Warnung, und laut Skill nutzt der Orchestrator es nur mit Ihrer Zustimmung. Konten, unter denen Sie selbst in Claude Code, Codex oder Antigravity arbeiten, teilen ihre Limits mit Ihnen: Laut Skill wählt der Orchestrator bei sonst gleicher Wahl freie Konten (auch beim Verschieben von Sitzungen) und sagt Ihnen, wenn er eines Ihrer Konten nehmen muss. `move_session` verschiebt eine Sitzung auf ein anderes Konto desselben Agenten und behält das Gespräch — für den Fall, dass ein Konto knapp wird (auch **Auf Konto verschieben…** im Rechtsklickmenü der Sitzung).
- **Fenster „Agenten-Sitzungen“** (Schaltfläche **Sitzungen** in der Kopfzeile oder Menü im Infobereich): jede offene
  Subagenten-Sitzung — ihr Live-Verlauf (Nachrichten, Überlegungen, Befehle mit ✓ / ✕ und Exit-Code), wer sie
  gestartet hat und ihr Zustand. Sie können in eine Sitzung schreiben, Text des Agenten zitieren, eine vom Agenten
  erbetene Aktion **erlauben / ablehnen** (auch der Orchestrator kann antworten — wer zuerst kommt), den aktuellen
  Schritt stoppen oder die Sitzung schließen. Rechtsklick auf eine Sitzung bietet mehr: fortsetzen, umbenennen,
  Arbeitsordner öffnen, ID kopieren, löschen (mit Rückfrage). Ein Klick auf die Modellzeile unter einer Sitzung (oder **Modell und Modus…** in diesem Menü) ändert Modell, Denkstufe oder Berechtigungsmodus — ab der nächsten Nachricht; der Orchestrator kann das mit `configure_session`. **Alle schließen** neben „Sitzungen N“ (oder **Sitzungen
  schließen** im Menü im Infobereich) schließt alle, mit Rückfrage, wenn ein Agent arbeitet. Geschlossene Sitzungen
  kommen in die zugeklappte Gruppe **Geschlossen (N)** unten in der Liste (dort fortsetzen oder löschen) und werden nach 7 Tagen gelöscht. Die Kopfzeile zeigt Agent · Modell · Stufe · Modus der Sitzung (Klick zum Ändern), ihren Ordner (Klick öffnet den Explorer) und das Konto. **Enter** sendet, **Umschalt+Enter** beginnt eine neue Zeile; 📎 oder Dateien ins Fenster ziehen fügt ihre Pfade ein. Antworten des Agenten sind formatiert (Markdown, Codeblöcke mit **Kopieren**); die Ausgabe eines Befehls ist zugeklappt — Klick auf die Befehlszeile.
- **Neue Sitzung**: Öffnen Sie selbst eine Sitzung mit **+ Neue Sitzung** im Sitzungsfenster — wählen Sie das Konto (nach Dienst gruppiert, mit dem Rest der Woche; ● markiert das Konto, unter dem Ihr Claude Code, Codex oder Antigravity läuft), den Arbeitsordner (zuletzt verwendete oder **Durchsuchen…**), Modell, Denkstufe und Modus; unter **Mehr** gibt es Skills, MCP-Server, Plugins, Berechtigungen, Anweisungen, einen Git-Worktree und Vorlagen. Schreiben Sie die Aufgabe ins Eingabefeld und drücken Sie **Enter** — der Name kommt vom Anfang der Aufgabe. **Neue wie diese…** im Rechtsklickmenü einer Sitzung füllt das Formular mit ihrem Satz. Orchestratoren können mit Ihren Sitzungen arbeiten.
- Die Sitzungsnummern stehen auf dem farbigen Streifen jeder Kontokarte (1, 2, 3…, Farbe je nach Zustand); passen sie
  in eine zugeklappte Karte nicht hinein, zeigt ein Quadrat ihre Anzahl (gelb, wenn eine auf Erlaubnis wartet). Ein
  Klick öffnet die Sitzung. Sitzungen laufen weiter, wenn das Orchestrator-Programm neu startet, und werden nach
  einem Neustart von AI Limits fortgesetzt. Farben der Quadrate:

  <img src="docs/session-marks-de.svg" alt="Sitzungsquadrate: grün — arbeitet, gelb — wartet auf Erlaubnis, grau — wartet (auf eine Nachricht oder pausiert), rot — Fehler; eine zugeklappte Karte zeigt ein Quadrat mit der Anzahl der Sitzungen" width="680">

- Token, Schlüssel, E-Mails und MCP-Adressen werden dem Modell nie gezeigt.

**Sonstiges**
- Konsolenversion mit Text- und JSON-Ausgabe.
- Version im Einstellungsmenü und in den Eigenschaften der exe; prüft einmal am Tag GitHub Releases (oder über ⚙ →
  Nach Updates suchen), zeigt ein Update-Kennzeichen in der Kopfzeile und kann die exe herunterladen, SHA-256 prüfen
  und automatisch aktualisieren. Unbehandelte Fehler landen in einer Protokolldatei.
- Token und Schlüssel werden verschlüsselt gespeichert (Windows DPAPI).
- Keine Fremdpakete: nur die Python-Standardbibliothek (tkinter + ctypes).

<p>
  <img src="docs/screenshot-accounts.png" alt="Konten verwalten" width="192">
  <img src="docs/screenshot-move-sessions.png" alt="Claude-Sitzungen verschieben" width="208">
</p>
<p>
  <img src="docs/screenshot-two-columns.png" alt="Zwei Spalten" width="691">
</p>
<p>
  <img src="docs/screenshot-sessions.png" alt="Agenten-Sitzungen" width="589">
</p>
<p>
  <img src="docs/screenshot-chart.png" alt="Verbrauchsdiagramm" width="275">
  <img src="docs/screenshot-alert.png" alt="Warnung bei Schwelle" width="200">
</p>

---

## ⚡ Installation

Jeder [Release](https://github.com/Biz2k/AI-Limits/releases) enthält eine fertige `AI.Limits.exe` — Python ist nicht
nötig.

1. `AI.Limits.exe` aus dem neuesten Release herunterladen, in einen beliebigen Ordner kopieren und starten.
   - Die Datei ist nicht signiert, daher kann Windows SmartScreen beim ersten Start „Der Computer wurde durch Windows
     geschützt“ anzeigen: **Weitere Informationen → Trotzdem ausführen** wählen.
   - Jeder Release nennt die SHA-256 der exe. Zur Prüfung in PowerShell:
     `Get-FileHash "AI.Limits.exe" -Algorithm SHA256`.
2. Konten, mit denen Ihre Programme (**Claude Code**, **Codex**, **Antigravity**) angemeldet sind, erscheinen
   automatisch.
3. Weitere Konten: **⚙ → Konto hinzufügen** → Claude, ChatGPT oder Google.
   - Die exe enthält keine Schlüssel. Beim Hinzufügen eines Google-Kontos findet AI Limits automatisch die
     installierte **Antigravity**, entnimmt ihr OAuth-Client-ID und -Secret und speichert sie verschlüsselt in
     `%APPDATA%\ai-limits\keys.dat`. Ist Antigravity nicht installiert, nutzt es den gespeicherten Schlüssel aus
     `keys.dat` (oder die Umgebungsvariablen `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET`);
     gibt es weder Programm noch Schlüssel, bittet ein Fenster, das nötige Programm zu installieren (Antigravity,
     Claude Code oder Codex).
   - Karten von Claude Code und Codex (und hinzugefügte Claude- und ChatGPT-Konten) funktionieren ohne
     Google-Schlüssel.

---

## 💻 Konsolenversion

```
python src\limits.py                  alle Limits anzeigen
python src\limits.py -w 60            alle 60 Sekunden aktualisieren
python src\limits.py --json           Ausgabe als JSON
python src\limits.py --version        Version anzeigen
python src\limits.py add              Google-Konto hinzufügen
python src\limits.py accounts         gespeicherte Konten auflisten
python src\limits.py remove <email>   Konto entfernen
python src\limits.py switch-ide <email>    Antigravity bei diesem Konto anmelden
python src\limits.py switch-ide --browser  dasselbe über die Google-Anmeldeseite
python src\limits.py restore-ide           Anmeldedaten von Antigravity aus der letzten Sicherung zurückholen
python src\limits.py keys                  OAuth-Client-ID und -Secret von Antigravity eingeben
```

Im Fenster hinzugefügte Claude- und ChatGPT-Konten zeigt auch die Konsolenversion (`--json`: `profiles`).

---

## 🛠️ Start aus dem Quellcode und Bau der exe

**Voraussetzungen:**
- Windows 11
- Python 3.13 (die Version aus dem Microsoft Store funktioniert)
- Claude Code (`~/.claude/.credentials.json`) — optional, für die Claude-Karte und Claude-Konten
- Codex (`~/.codex/auth.json`) — optional, für die Codex-Karte und ChatGPT-Konten
- Antigravity — optional, für Live-Daten, Kontowechsel und das automatische Finden der Google-OAuth-Schlüssel
- PyInstaller 6.x — nur zum Bau der exe

**Start aus dem Quellcode:**

```
pythonw src\limits_gui.pyw
```

OAuth-Schlüssel für Antigravity sind **weder** im Repository **noch** in der exe: beim Hinzufügen eines Google-Kontos
liest AI Limits sie automatisch aus der installierten Antigravity und speichert sie verschlüsselt in
`%APPDATA%\ai-limits\keys.dat`. Ist Antigravity auf dem Rechner nicht installiert, können Sie sie mit
`python src\limits.py keys`, über `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET` oder durch
Kopieren von `src\local_keys.example.py` nach `src\local_keys.py` angeben (dieselben öffentlichen Client-Werte stehen
auch im Open-Source-npm-Paket [`antigravity-usage`](https://www.npmjs.com/package/antigravity-usage)).

**Bau der exe:**

```
python -m pip install --user pyinstaller
src\build_exe.cmd
```

Das Skript führt die Prüfungen aus `tests\` aus (mit erfundenen Daten; das App-Fenster öffnet sich für einige
Sekunden), baut dann eine einzelne `AI Limits.exe` mit Fenster und legt sie in den übergeordneten Ordner, daneben
ihre SHA-256 in `AI Limits.exe.sha256`. Die exe enthält weder Schlüssel noch Token.

Nur die Prüfungen ausführen: `python tests\run_tests.py`.

---

## 📁 Wo die Daten liegen

Alles liegt in `%APPDATA%\ai-limits\`:

| Datei | Inhalt |
| --- | --- |
| `accounts.json` | Google-Refresh-Token der hinzugefügten Konten (verschlüsselt) |
| `profiles.json`, `profiles\` | hinzugefügte Claude- und ChatGPT-Konten: je ein Ordner, die Anmeldung in `creds.dat`, die Anmeldung der Claude-App in `desktop.dat` (beide verschlüsselt) |
| `keys.dat` | OAuth-Schlüssel (Client-ID und -Secret von Antigravity, automatisch aus der installierten Antigravity; verschlüsselt) |
| `cache.json` | zuletzt gesehene Limitwerte (bis zur jeweiligen Zurücksetzung) |
| `gui.json` | Fenstereinstellungen, Kontonamen |
| `history.csv` | Limitwerte im Zeitverlauf, 60 Tage (ohne Token) |
| `ide_backups\` | Kopien der Antigravity-Anmeldedaten vor jedem Kontowechsel (letzte 5, verschlüsselt) |
| `ide_switch.log` | Protokoll des Kontowechsels (Token maskiert) |
| `codex_backups\` | Kopien der Codex-Anmeldung vor jedem „→ in Codex“ (letzte 5, verschlüsselt) |
| `claude_backups\` | Kopien der Anmeldung von Claude Code und der Claude-App vor jedem „→ in Claude“ (letzte 5, verschlüsselt); Kopien der Sitzungsordner vor jedem Verschieben von Claude-Sitzungen (`sessions_*`, letzte 5) und das Protokoll des letzten Verschiebens |
| `agents\` | Sitzungen der Subagenten: Home-Ordner, Verlauf (`events.jsonl`) und Einstellungen jeder Sitzung; geschlossene werden nach 7 Tagen gelöscht |
| `app.log` | unbehandelte Fehler mit App-Version (tokenartige Zeichenketten maskiert) |

Token, Schlüssel und die Kopien der Anmeldedaten werden mit Windows DPAPI verschlüsselt: nur Ihr Windows-Konto auf
diesem Computer kann sie entschlüsseln, auf einem anderen Rechner oder für einen anderen Benutzer ist der Ordner
nutzlos (dort die Konten und Schlüssel neu hinzufügen). Programme unter Ihrem eigenen Konto können sie dennoch
entschlüsseln.

---

## 🔄 Wie der Kontowechsel in Antigravity funktioniert

Bei „→ in Antigravity“ holt die App ein frisches Zugriffstoken für das gewählte Konto, sichert die aktuellen
Anmeldedaten von Antigravity, schließt Antigravity, schreibt das Token in den Eintrag von Antigravity in der
Windows-Anmeldeinformationsverwaltung (`gemini:antigravity`) und in zwei Dateien in `%APPDATA%\Antigravity\`,
startet Antigravity neu und prüft über deren lokalen Server, dass das richtige Konto angemeldet ist. Zeigt
Antigravity ein anderes oder kein Konto, wird die Sicherung wiederhergestellt.

Ist Antigravity geschlossen, wird nur die Anmeldung geschrieben und Antigravity nicht gestartet (gehört die gespeicherte
Anmeldung schon zum gewählten Konto, ändert sich nichts). Ist Antigravity nicht installiert, nutzt die Konsole `agy`
denselben Eintrag der Anmeldeinformationsverwaltung; einen Antigravity-Server zum Prüfen des Kontos gibt es dann nicht.

Das ist kein offizieller Mechanismus. Er kann nach einem Update von Antigravity aufhören zu funktionieren; die Nutzung
erfolgt auf eigenes Risiko.

---

## ⚠️ Haftungsausschluss

- Die App nutzt undokumentierte Schnittstellen von Anthropic, OpenAI und Google sowie die OAuth-Clients von Claude
  Code, Codex und Antigravity (zusätzliche Claude- und ChatGPT-Konten melden Claude Code und Codex selbst an). Sie
  können sich jederzeit ändern oder gesperrt werden, und ihre Nutzung kann gegen die Bedingungen der Dienste
  verstoßen.
- Um beide Gemini-Limits auch für nicht in Antigravity angemeldete Konten zu erhalten, stellt sich die App bei Google
  als aktuelle Version von Antigravity vor.
- Sie liest und schreibt Anmeldedaten von Antigravity, Codex und Claude Code auf Ihrem Rechner (beim Kontowechsel,
  mit vorheriger automatischer Sicherung).
- Keinerlei Gewährleistung; siehe Lizenz.

---

## 📄 Lizenz

[GNU AGPL-3.0](LICENSE) — ab Version 1.7.0. Versionen bis 1.6.x erschienen unter der MIT-Lizenz.
