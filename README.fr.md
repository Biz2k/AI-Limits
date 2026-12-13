# AI Limits

🌐 [🇬🇧 English](README.md) | [🇩🇪 Deutsch](README.de.md) | **🇫🇷 Français** | [🇺🇦 Українська](README.ua.md) | [🇨🇳 中文](README.zh.md) | [🇷🇺 Русский](README.ru.md)

[![Version](https://img.shields.io/badge/version-v1.8.3-2f7de1.svg)](https://github.com/Biz2k/AI-Limits/releases/tag/v1.8.3)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2011-0078D6.svg)](https://github.com/Biz2k/AI-Limits)
[![Python](https://img.shields.io/badge/Python-3.13-orange.svg)](https://www.python.org)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-10b981.svg)](src/limits_gui.pyw)

Une petite application de bureau pour Windows 11 qui permet de **changer de compte en un clic** dans **Claude Code**
(abonnement Claude), **Codex** (abonnement ChatGPT) et **Google Antigravity** (modèles Gemini), tout en affichant côte
à côte leurs limites hebdomadaires et sur 5 heures. Elle reprend automatiquement les comptes auxquels vos applications
sont déjà connectées et permet de gérer et de changer les comptes des trois outils depuis une seule fenêtre compacte.

> Projet non officiel, sans lien avec Anthropic, OpenAI ou Google. La fenêtre existe en anglais, allemand, français,
> ukrainien, chinois et russe (⚙ → Langue) ; la version console est en russe.

<p>
  <img src="docs/screenshot-main.png" alt="Fenêtre principale" width="361">
  <img src="docs/screenshot-settings.png" alt="Menu des paramètres" width="192">
</p>

---

## ✨ Fonctionnalités

**Comptes**
- Au premier lancement, chaque compte auquel vos applications sont déjà connectées apparaît tout seul : une carte
  pour **Claude Code**, **Codex** et **Antigravity**, avec le nom de l’application. Une carte suit toujours le compte
  auquel son application est connectée à ce moment-là.
- ⚙ → **Ajouter un compte** : Claude, ChatGPT ou Google. Les comptes Claude et ChatGPT se connectent via Claude Code
  (`claude auth login`) et Codex (`codex login`) dans un dossier de profil séparé d’AI Limits — vos propres connexions
  de Claude Code et de Codex restent intactes ; Google se connecte dans le navigateur (les clés OAuth sont reprises
  automatiquement de l’Antigravity installée). Si l’application nécessaire n’est pas installée (et qu’aucune clé
  Google n’est enregistrée), une fenêtre propose de l’installer. Si le nouveau compte est celui auquel une application
  est connectée, la carte de cette application prend simplement son nom.
- Chaque compte a un nom de votre choix, unique dans l’application (par défaut la partie de l’e-mail avant « @ » ;
  s’il est pris, précédé du service : « Codex alex »). Renommez-le par double-clic sur le nom dans sa carte ou dans
  ⚙ → **Gérer les comptes**, qui liste les comptes par service avec l’e-mail sous le nom et permet de les supprimer ;
  ↻ reconnecte un compte ajouté pour renouveler sa connexion (seul le même compte est accepté).

**Limites**
- Limites hebdomadaires et sur 5 heures de Claude Code, de Codex (abonnement ChatGPT) et de chaque compte Google
  (Gemini), avec l’heure de réinitialisation et un compte à rebours.
- Les connexions propres de Claude Code et de Codex sont seulement lues (remplacées uniquement par « → vers Codex » ou
  « → vers Claude ») ; les jetons des profils connectés par AI Limits sont conservés chiffrés et renouvelés par AI
  Limits.
- Les limites d’une Antigravity fermée viennent du cloud grâce à la connexion enregistrée d’Antigravity.
- Les valeurs les plus précises sont lues directement dans une Antigravity en cours d’exécution, sinon via l’API cloud.
- Le compte qui a le plus de limite hebdomadaire restante, quel que soit le service, est affiché en haut à droite
  (« max. … 100% »).
- Historique (60 jours) : un clic sur une ligne de limite affiche le graphique de consommation et une prévision de la
  durée de la limite au rythme actuel.
- Indicateurs clairs : **OFFLINE** jaune (les dernières valeurs restent, estompées) sans réseau, et **LOGOUT** rouge
  quand Google demande de vérifier le compte.

**Compte Antigravity**
- **Bouton « → vers Antigravity »** : connecte Antigravity à un autre compte enregistré sans la page de connexion
  Google (Antigravity redémarre ; les identifiants précédents sont sauvegardés et restaurés en cas d’échec).
- Fonctionne aussi quand Antigravity est fermée : seule la connexion change, Antigravity n’est pas lancée (rien ne
  change si elle est déjà connectée à ce compte). Sans Antigravity, c’est la connexion de la console `agy` qui change.

**Compte Codex**
- **Bouton « → vers Codex »** sur les comptes ChatGPT ajoutés : Codex utilise ce compte. L’application Codex ouverte est
  fermée et relancée (fermée, elle n’est pas lancée) ; la connexion actuelle de Codex est sauvegardée et gardée dans AI Limits comme compte vers lequel
  revenir (ajouté automatiquement s’il ne l’était pas). Un Codex lancé dans un terminal n’est pas fermé — on vous
  demande de le fermer.

**Compte Claude Code**
- **Bouton « → vers Claude »** sur les comptes Claude ajoutés : Claude Code travaille avec ce compte. Seule la
  connexion est remplacée (le jeton dans `~/.claude/.credentials.json` et le compte dans `~/.claude.json` ; les autres
  paramètres restent) ; Claude n’est pas fermé. Les nouvelles sessions de Claude Code utilisent le nouveau compte,
  celles déjà ouvertes gardent l’ancien jusqu’au redémarrage — une session ouverte peut même rétablir l’ancienne
  connexion, basculez alors de nouveau. L’ancienne connexion est sauvegardée et gardée dans AI Limits comme compte vers
  lequel revenir.
- **Application Claude (Claude for Windows)** : si elle est installée, « → vers Claude » bascule aussi l’application. AI Limits la ferme avec toutes ses fenêtres et sessions Claude Code (le travail en cours s’arrête — la confirmation le dit), y place la connexion enregistrée du compte choisi et la rouvre. La connexion de l’application pour chaque compte est enregistrée (chiffrée, `desktop.dat` dans le profil) la première fois que l’application est fermée en étant connectée à ce compte ; un compte jamais connecté à l’application ouvre une fois l’écran de connexion. Se déconnecter dans l’application met fin à cette connexion sur le serveur — basculez plutôt avec le bouton.
- **Changement discret** : si Antigravity, Codex ou l’application Claude est fermé (ou seulement dans la zone de notification), les boutons « → » ne changent que la connexion et ne lancent pas le programme ; un programme dont la fenêtre est ouverte est redémarré sous le nouveau compte.
- **Déplacer les sessions Code de l’application Claude** : la confirmation de « → vers Claude » liste les sessions de l’ancien compte avec des cases (« Tout déplacer » en haut ; les archivées en gris). Les sessions cochées passent sur le nouveau compte et gardent leurs conversations. Leur état coché initial se règle par « Déplacer les sessions Claude » dans le menu ⚙ ; son bouton « Déplacer maintenant » amène les sessions des autres comptes sur le compte actuel. Si une session y existe déjà, vous choisissez Remplacer ou Ignorer (avec « pour toutes »). Les discussions annexes suivent leur session ; les forks sont listés en dessous avec leur propre case, qui suit celle de la session. Les noms longs sont raccourcis, le nom complet est dans une info-bulle. Avant chaque déplacement, les deux dossiers de sessions sont copiés dans `claude_backups` ; un déplacement échoué est annulé, et « Annuler le dernier déplacement » rend exactement ce qui a été déplacé. Les sessions cloud (sans dossier) restent sur le serveur. Remarque : une session déplacée continue sans le cache des prompts — le premier message sous le nouveau compte relit toute la conversation, ce qui coûte des tokens et des limites. Dans une longue session, lancez `/compact` avant de la déplacer.

**Fenêtre**
- Les cartes peuvent être repliées (une carte repliée montre ce qu’il reste de la limite hebdomadaire), réordonnées en
  faisant glisser la bande colorée à gauche (les autres cartes se décalent) et disposées sur deux colonnes (⚙ → Cartes
  sur deux colonnes). Chaque colonne est une pile indépendante : une carte a la hauteur de son contenu et peut être déplacée dans l’une ou l’autre colonne.
- Mémorise la taille et la position de la fenêtre ; affiche une fine barre de défilement dans le style de
  l’application quand les cartes ou le menu ⚙ ne tiennent pas à l’écran.
- Actualisation automatique (1 / 5 / 15 min), toujours au premier plan. Les cartes et le menu ⚙ se mettent à jour sur
  place, sans scintillement.
- Icône dans la zone de notification avec mini-fenêtre au survol (même ordre des cartes), menu contextuel sombre,
  réduction/fermeture dans la zone de notification, démarrage avec Windows. Un clic sur l’icône met la fenêtre au
  premier plan, ou la cache si elle a déjà le focus.
- Alerte au-dessus de l’horloge quand une limite franchit le seuil choisi (70–95 %, ou désactivé). Les alertes de
  prévision sont désactivées par défaut (⚙ → Alertes de prévision).

**Serveur MCP pour agents IA** (nouveau en 1.7.0, ⚙ → Serveur MCP, désactivé par défaut)
- Tant qu’AI Limits tourne, il sert le serveur MCP `ai-limits` à une adresse locale
  (`http://127.0.0.1:47811/mcp?key=…`, ce PC uniquement, avec une clé d’accès). AI Limits ne modifie pas les
  paramètres des autres applications : le bouton **Copier le prompt** à côté de ⚙ → Serveur MCP place un prompt prêt
  avec l’adresse dans le presse-papiers — collez-le dans **Claude Code**, **Codex** ou **Antigravity** et le modèle
  connecte le serveur lui-même.
- Un modèle (l’orchestrateur) peut alors lancer des sous-agents Gemini via la console Antigravity (`agy`) sous
  n’importe quel compte Google enregistré — sans connexion dans le navigateur et plusieurs à la fois, chacun dans sa
  session.
- Des sous-agents Codex aussi (`codex app-server`), sous les comptes ChatGPT enregistrés et le compte auquel Codex
  lui-même est connecté : chaque session ne reçoit d’AI Limits qu’un jeton d’accès de courte durée — la connexion n’est
  pas copiée, les sessions ne se gênent pas entre elles ni votre Codex. L’orchestrateur voit les modèles et les limites
  de chaque compte (`list_models`, `get_limits`) et choisit.
- Et des sous-agents Claude Code (`claude -p`), sous les comptes Claude enregistrés et le compte auquel Claude Code est
  connecté — de la même façon : seulement un jeton d’accès de courte durée d’AI Limits, rien n’est écrit dans votre
  Claude Code. Les commandes s’exécutent dans PowerShell ou Git Bash ; vous ou l’orchestrateur les autorisez.
- Pour chaque session, l’orchestrateur choisit les skills, les serveurs MCP, les plugins, les règles d’autorisation,
  le modèle, le niveau de réflexion, le mode, le dossier de travail (approuvé automatiquement) et les instructions ;
  rien d’autre de vos paramètres n’est transmis. Il voit vos skills et serveurs MCP par leur nom (`catalog`), peut
  enregistrer des ensembles réutilisables et reprendre une session plus tard.
- **Les sessions démarrent en mode Auto** sauf si l’orchestrateur en choisit un autre : agy et Claude Code décident eux-mêmes de ce qui est sûr ; pour Codex, AI Limits approuve les modifications dans le dossier de travail et les commandes en lecture seule (lecture, recherche, `git status/log/diff`, builds et tests d’une liste), le reste est demandé. Les commandes dangereuses — suppression récursive ou hors du dossier, `git push`, `git reset --hard`, registre, services — attendent toujours votre réponse ou celle de l’orchestrateur, même avec des règles allow.
- **Skill d’orchestrateur** : le serveur fournit à l’orchestrateur ses propres règles pour coordonner plusieurs sessions — découper la tâche pour que les sessions ne touchent pas aux mêmes fichiers, choisir et répartir les comptes selon les limites restantes, briefer chaque session complètement, les faire travailler en parallèle, vérifier, rendre compte. Dans Claude Code, c’est le prompt `/mcp__ai-limits__orchestrate` ; tout client peut le lire avec l’outil `orchestration_guide`. Pour une tâche qui se découpe en parties indépendantes ou qui est longue, le serveur fait proposer au modèle de l’exécuter via des sessions — « Oui, cette tâche », « Oui, dans ce chat », « Mode orchestrateur » (le modèle ne fait alors que coordonner) ou « Non » ; rien ne démarre sans votre accord. `wait_sessions` attend la première session terminée parmi plusieurs ; dans Claude Code (terminal et application Claude) il tourne en arrière-plan — l’orchestrateur termine son tour, reste disponible pour vous et est réveillé avec le résultat dès qu’une session s’arrête, sans minuteur ni interrogation. `link_sessions` enchaîne des sessions pour qu’AI Limits transmette lui-même les réponses — le rapport de l’auteur au relecteur et les remarques de retour à l’auteur, tour après tour, jusqu’à ce que le relecteur réponde `[approved]` (ou que les tours soient épuisés, que quelqu’un soit `[blocked]`, qu’une autorisation soit nécessaire) ; l’orchestrateur n’est réveillé qu’une fois, avec le résultat. `send_message` avec `include_answers` transmet la réponse d’une session à une autre sans que l’orchestrateur la recopie. Avec `workspace: "worktree"`, une session reçoit son propre worktree git sur une branche `ai/<titre>` à côté du dépôt : des auteurs travaillant en même temps ne touchent jamais aux mêmes fichiers ; à la fermeture, la session indique ses commits et ses modifications non validées, et le worktree n’est supprimé que sur demande. Le skill fait choisir à l’orchestrateur un modèle et un niveau de réflexion pour chaque morceau, vérifier d’abord les limites (`get_limits` donne aussi une prévision : le rythme actuel et quand une limite sera épuisée à ce rythme) et mesurer avant et après chaque morceau ce qu’il a réellement coûté. `list_accounts` et `get_limits` indiquent quel compte est dans quel programme et marquent celui sous lequel l’orchestrateur tourne probablement (`you_run_on_it`) : il n’est pas proposé comme le meilleur, une session dessus s’ouvre avec un avertissement, et le skill ne permet de l’utiliser qu’avec votre accord. Les comptes sous lesquels vous travaillez dans Claude Code, Codex ou Antigravity partagent leurs limites avec vous : à choix égal, le skill fait préférer à l’orchestrateur les comptes libres (aussi pour déplacer des sessions) et vous prévenir s’il doit prendre l’un des vôtres. `move_session` déplace une session vers un autre compte du même agent en gardant la conversation — quand un compte s’épuise (aussi **Déplacer vers un compte…** dans le menu clic droit de la session).
- **Fenêtre « Sessions d’agents »** (bouton **Sessions** dans l’en-tête, ou menu de la zone de notification) : chaque
  session de sous-agent ouverte — son fil en direct (messages, réflexions, commandes avec ✓ / ✕ et le code de sortie),
  qui l’a lancée et son état. Vous pouvez écrire dans une session, citer le texte de l’agent, **autoriser / refuser**
  une action demandée par l’agent (l’orchestrateur peut aussi répondre — le premier qui répond), arrêter le tour en
  cours ou fermer la session. Un clic droit sur une session offre plus : reprendre, renommer, ouvrir le dossier de
  travail, copier l’ID, supprimer (avec confirmation). Un clic sur la ligne du modèle sous une session (ou **Modèle et mode…** dans ce menu) change le modèle, le niveau de réflexion ou le mode d’autorisation — à partir du prochain message ; l’orchestrateur peut le faire avec `configure_session`. **Tout fermer** à côté de « Sessions N » (ou **Fermer les sessions**
  dans le menu de la zone de notification) les ferme toutes, en demandant d’abord si un agent travaille. Les sessions
  fermées passent dans le groupe replié **Fermées (N)** en bas de la liste (pour les reprendre ou les supprimer) et sont supprimées au bout de 7 jours. L’en-tête montre l’agent · le modèle · le niveau · le mode de la session (cliquez pour changer), son dossier (un clic ouvre l’Explorateur) et le compte. **Entrée** envoie le message, **Maj+Entrée** passe à la ligne ; 📎 ou un glisser-déposer de fichiers dans la fenêtre ajoute leurs chemins. Les réponses de l’agent sont mises en forme (Markdown, blocs de code avec **Copier**) ; la sortie d’une commande est repliée — cliquez sur la ligne de la commande.
- **Nouvelle session** : ouvrez vous-même une session avec **+ Nouvelle session** dans la fenêtre des sessions — choisissez le compte (groupé par service, avec le reste de la semaine ; ● marque le compte sur lequel tourne votre Claude Code, Codex ou Antigravity), le dossier de travail (récents ou **Parcourir…**), le modèle, le niveau de réflexion et le mode ; **Plus** ajoute skills, serveurs MCP, plugins, autorisations, instructions, un worktree git et des modèles. Écrivez la tâche dans le champ de saisie et appuyez sur **Entrée** — le nom vient du début de la tâche. **Nouvelle identique…** dans le menu clic droit d’une session remplit le formulaire avec son ensemble. Les orchestrateurs peuvent piloter les sessions que vous ouvrez.
- Les numéros de session figurent sur la bande colorée de chaque carte de compte (1, 2, 3…, couleur selon l’état) ;
  s’ils ne tiennent pas dans une carte repliée, un seul carré montre leur nombre (jaune si l’une attend une
  autorisation). Un clic ouvre la session. Les sessions continuent quand l’application orchestrateur redémarre et
  reprennent après un redémarrage d’AI Limits. Couleurs des carrés :

  <img src="docs/session-marks-fr.svg" alt="Carrés des sessions : vert — au travail, jaune — attend une autorisation, gris — en attente (d’un message ou suspendue), rouge — erreur ; une carte repliée montre un carré avec le nombre de sessions" width="680">

- Les jetons, clés, e-mails et adresses MCP ne sont jamais montrés au modèle.

**Divers**
- Version console avec sortie texte et JSON.
- Version affichée dans le menu des paramètres et dans les propriétés de l’exe ; vérifie GitHub Releases une fois par
  jour (ou via ⚙ → Rechercher des mises à jour), affiche un indicateur de mise à jour dans l’en-tête et peut
  télécharger l’exe, vérifier son SHA-256 et le mettre à jour automatiquement. Les erreurs non gérées sont écrites dans
  un journal.
- Les jetons et les clés sont stockés chiffrés (Windows DPAPI).
- Aucun paquet tiers : uniquement la bibliothèque standard de Python (tkinter + ctypes).

<p>
  <img src="docs/screenshot-accounts.png" alt="Gérer les comptes" width="192">
  <img src="docs/screenshot-move-sessions.png" alt="Déplacer les sessions Claude" width="208">
</p>
<p>
  <img src="docs/screenshot-two-columns.png" alt="Deux colonnes" width="691">
</p>
<p>
  <img src="docs/screenshot-sessions.png" alt="Sessions d’agents" width="589">
</p>
<p>
  <img src="docs/screenshot-chart.png" alt="Graphique de consommation" width="275">
  <img src="docs/screenshot-alert.png" alt="Alerte de seuil" width="200">
</p>

---

## ⚡ Installation

Chaque [version](https://github.com/Biz2k/AI-Limits/releases) contient un `AI.Limits.exe` prêt à l’emploi — Python
n’est pas nécessaire.

1. Téléchargez `AI.Limits.exe` depuis la dernière version, copiez-le dans un dossier de votre choix et lancez-le.
   - Le fichier n’est pas signé, Windows SmartScreen peut donc afficher « Windows a protégé votre ordinateur » au
     premier lancement : choisissez **Informations complémentaires → Exécuter quand même**.
   - Chaque version indique le SHA-256 de l’exe. Pour vérifier le téléchargement, dans PowerShell :
     `Get-FileHash "AI.Limits.exe" -Algorithm SHA256`.
2. Les comptes auxquels vos applications (**Claude Code**, **Codex**, **Antigravity**) sont connectées apparaissent
   automatiquement.
3. Pour ajouter d’autres comptes : **⚙ → Ajouter un compte** → Claude, ChatGPT ou Google.
   - L’exe ne contient aucune clé. Quand vous ajoutez un compte Google, AI Limits trouve automatiquement
     l’**Antigravity** installée, en extrait l’identifiant et le secret du client OAuth et les enregistre chiffrés dans
     `%APPDATA%\ai-limits\keys.dat`. Si Antigravity n’est pas installée, il utilise la clé enregistrée dans `keys.dat`
     (ou les variables d’environnement `ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET`) ; s’il ne
     trouve ni l’application ni de clé, une fenêtre demande d’installer l’application nécessaire (Antigravity, Claude
     Code ou Codex).
   - Les cartes de Claude Code et de Codex (et les comptes Claude et ChatGPT ajoutés) fonctionnent sans clés Google.

---

## 💻 Version console

```
python src\limits.py                  afficher toutes les limites
python src\limits.py -w 60            actualiser toutes les 60 secondes
python src\limits.py --json           sortie JSON
python src\limits.py --version        afficher la version
python src\limits.py add              ajouter un compte Google
python src\limits.py accounts         lister les comptes enregistrés
python src\limits.py remove <email>   retirer un compte
python src\limits.py switch-ide <email>    connecter Antigravity à ce compte
python src\limits.py switch-ide --browser  la même chose via la page de connexion Google
python src\limits.py restore-ide           restaurer les identifiants d’Antigravity depuis la dernière sauvegarde
python src\limits.py keys                  saisir l’identifiant et le secret du client OAuth d’Antigravity
```

Les comptes Claude et ChatGPT ajoutés dans la fenêtre apparaissent aussi dans la version console (`--json` :
`profiles`).

---

## 🛠️ Lancer depuis les sources et construire l’exe

**Prérequis :**
- Windows 11
- Python 3.13 (la version du Microsoft Store convient)
- Claude Code (`~/.claude/.credentials.json`) — facultatif, pour la carte Claude et les comptes Claude
- Codex (`~/.codex/auth.json`) — facultatif, pour la carte Codex et les comptes ChatGPT
- Antigravity — facultatif, pour les données en direct, le changement de compte et la découverte automatique des clés
  OAuth de Google
- PyInstaller 6.x — seulement pour construire l’exe

**Lancer depuis les sources :**

```
pythonw src\limits_gui.pyw
```

Les clés OAuth d’Antigravity **ne sont pas** dans le dépôt ni dans l’exe : à l’ajout d’un compte Google, AI Limits les
lit automatiquement dans l’Antigravity installée et les enregistre chiffrées dans `%APPDATA%\ai-limits\keys.dat`. Si
Antigravity n’est pas installée sur la machine, vous pouvez les fournir avec `python src\limits.py keys`, via
`ANTIGRAVITY_OAUTH_CLIENT_ID` / `ANTIGRAVITY_OAUTH_CLIENT_SECRET`, ou en copiant `src\local_keys.example.py` vers
`src\local_keys.py` (les mêmes valeurs publiques du client figurent dans le paquet npm open source
[`antigravity-usage`](https://www.npmjs.com/package/antigravity-usage)).

**Construire l’exe :**

```
python -m pip install --user pyinstaller
src\build_exe.cmd
```

Le script lance les vérifications de `tests\` (sur des données inventées ; la fenêtre de l’application s’ouvre
quelques secondes), puis construit un `AI Limits.exe` unique avec fenêtre et le place dans le dossier parent, avec son
SHA-256 dans `AI Limits.exe.sha256` à côté. L’exe ne contient ni clés ni jetons.

Pour lancer seulement les vérifications : `python tests\run_tests.py`.

---

## 📁 Où sont stockées les données

Tout se trouve dans `%APPDATA%\ai-limits\` :

| Fichier | Contenu |
| --- | --- |
| `accounts.json` | jetons d’actualisation Google des comptes ajoutés (chiffrés) |
| `profiles.json`, `profiles\` | comptes Claude et ChatGPT ajoutés : un dossier chacun, la connexion dans `creds.dat`, celle de l’application Claude dans `desktop.dat` (chiffrées) |
| `keys.dat` | clés OAuth (identifiant et secret du client Antigravity, repris automatiquement de l’Antigravity installée ; chiffrés) |
| `cache.json` | dernières valeurs de limites vues (jusqu’à la réinitialisation de chacune) |
| `gui.json` | paramètres de la fenêtre, noms des comptes |
| `history.csv` | valeurs des limites dans le temps, 60 jours (sans jetons) |
| `ide_backups\` | copies des identifiants d’Antigravity faites avant chaque changement de compte (5 dernières, chiffrées) |
| `ide_switch.log` | journal des changements de compte (jetons masqués) |
| `codex_backups\` | copies de la connexion de Codex faites avant chaque « → vers Codex » (5 dernières, chiffrées) |
| `claude_backups\` | copies de la connexion de Claude Code et de l’application Claude faites avant chaque « → vers Claude » (5 dernières, chiffrées) ; copies des dossiers de sessions avant chaque déplacement de sessions Claude (`sessions_*`, 5 dernières) et le journal du dernier déplacement |
| `agents\` | sessions des sous-agents : dossier personnel, fil (`events.jsonl`) et réglages de chaque session ; les sessions fermées sont supprimées après 7 jours |
| `app.log` | erreurs non gérées avec la version de l’application (chaînes ressemblant à des jetons masquées) |

Les jetons, les clés et les copies d’identifiants sont chiffrés avec Windows DPAPI : seul votre compte Windows sur cet
ordinateur peut les déchiffrer, le dossier est donc inutilisable sur une autre machine ou pour un autre utilisateur
(ajoutez-y de nouveau les comptes et les clés). Les programmes lancés sous votre propre compte peuvent toutefois les
déchiffrer.

---

## 🔄 Comment fonctionne le changement de compte d’Antigravity

Quand vous appuyez sur « → vers Antigravity », l’application obtient un jeton d’accès frais pour le compte choisi,
sauvegarde les identifiants actuels d’Antigravity, ferme Antigravity, écrit le jeton dans l’entrée d’Antigravity du
Gestionnaire d’identification Windows (`gemini:antigravity`) et dans deux fichiers de `%APPDATA%\Antigravity\`,
relance Antigravity et vérifie via son serveur local que le bon compte est connecté. Si Antigravity affiche un autre
compte ou aucun, la sauvegarde est restaurée.

Si Antigravity est fermée, seule la connexion est écrite et Antigravity n’est pas lancée (rien ne change si sa connexion
enregistrée appartient déjà au compte choisi). Si Antigravity n’est pas installée, la console `agy` utilise la même entrée
du Gestionnaire d’identification ; il n’y a alors pas de serveur Antigravity pour vérifier le compte.

Ce n’est pas un mécanisme officiel. Il peut cesser de fonctionner après une mise à jour d’Antigravity ; vous
l’utilisez à vos risques.

---

## ⚠️ Avertissement

- L’application s’appuie sur des points d’accès non documentés d’Anthropic, d’OpenAI et de Google et sur les clients
  OAuth de Claude Code, de Codex et d’Antigravity (les comptes Claude et ChatGPT supplémentaires sont connectés par
  Claude Code et Codex eux-mêmes). Ils peuvent changer ou être bloqués à tout moment, et leur utilisation peut être
  contraire aux conditions des services.
- Pour obtenir les deux limites Gemini des comptes non connectés à Antigravity, les requêtes envoyées à Google
  présentent l’application comme une version récente d’Antigravity.
- Elle lit et écrit les identifiants d’Antigravity, de Codex et de Claude Code sur votre machine (lors des changements
  de compte, avec une sauvegarde automatique préalable).
- Aucune garantie d’aucune sorte ; voir la licence.

---

## 📄 Licence

[GNU AGPL-3.0](LICENSE) — à partir de la version 1.7.0. Les versions jusqu’à 1.6.x ont été publiées sous licence MIT.
