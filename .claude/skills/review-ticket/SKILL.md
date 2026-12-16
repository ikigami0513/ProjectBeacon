---
name: review-ticket
description: Revue complète d'un ticket ProjectBeacon exécuté en mode autonome (branche agent/NNN-…) - vérifications, cas limites, mutations, log d'exécution, brouillon suivant, rapport en français. À utiliser quand l'utilisateur demande la revue d'un ticket ou tape /review-ticket NNN.
argument-hint: "NNN [consignes supplémentaires]"
---

# Revue d'un ticket autonome

Demande : `$ARGUMENTS`. Le premier mot est le numéro du ticket ; le reste, s'il existe, est une consigne
de l'utilisateur, prioritaire sur ce document. Sans numéro, prends le ticket de
`tasks/logs/latest_summary.md` et annonce-le.

**Lecture seule** : ne fusionne rien, ne commite rien, ne modifie ni la branche, ni `main`, ni le
brouillon. Le livrable est un rapport en français. Les corrections ne viennent qu'après, si
l'utilisateur les demande.

Dans la suite, `<slug>` est le nom de la fiche sans `.md` (ex. `031-lore-entity-model`) et la branche est
`agent/<slug>`.

## 1. Cadre à lire
1. `CLAUDE.md`, puis `tasks/done/<slug>.md` : **la fiche exécutée est la référence de la revue**. Sa
   section « Points de revue », si elle existe, donne les priorités.
2. Les sections de `SPEC.md` et les décisions de `docs/DECISIONS.md` citées par la fiche. En cas de
   désaccord, `docs/DECISIONS.md` l'emporte.
3. `tasks/logs/latest_summary.md` s'il porte sur ce ticket, sinon le dernier
   `tasks/logs/<slug>_*_summary.md`. C'est le point de vue de l'agent : à vérifier, pas à croire.

Arrête-toi et explique la situation si la fiche est dans `tasks/failed/` ou si la branche n'existe pas
(plafond de tours, délai dépassé, tests en échec, déjà fusionnée…). Si elle est déjà fusionnée, propose
de faire la revue du commit correspondant.

## 2. Worktree de revue
- `git merge-base main agent/<slug>` doit valoir le sommet de `main`. Sinon, signale-le : le
  `--ff-only` échouera.
- Diff : `git diff main...agent/<slug>`, vue d'ensemble avec `--stat`.
- Depuis la racine du dépôt (`NNN` = numéro du ticket) :
  ```bash
  git worktree add .claude/worktrees/review-NNN agent/<slug>
  ln -s "$PWD/.venv" .claude/worktrees/review-NNN/.venv
  ```
  Lance tout depuis ce dossier.
- Scripts, bases et médias temporaires dans ton scratchpad. N'utilise jamais `db.sqlite3` ni `media/` du
  dépôt principal.

## 3. Vérifications
Lance chaque commande séparément et rapporte ce que **toi** tu obtiens :
```bash
poetry run python manage.py check
poetry run python manage.py makemigrations --check --dry-run
poetry run ruff check .
poetry run ruff format --check .
poetry run pytest
```
- Compare le nombre de tests à celui de `main` et ventile l'écart par fichier
  (`pytest --collect-only -q`). Chaque écart doit s'expliquer. `tests/test_login_required.py` gagne tout
  seul 2 cas par route nommée sans argument, soit 4 par modèle ajouté à l'admin.
- Après `pytest`, `git status --short` ne montre que `.venv`, et aucun fichier n'est écrit dans `media/`.

## 4. Garde-fous (un manquement bloque la fusion)
- **Périmètre** : seuls changent les fichiers autorisés par la fiche. Signale aussi tout **ajout non
  demandé** dans un fichier autorisé, même utile.
- **Dépendances** (règle 1) et écritures par `services/` (règle 2). `tests/test_architecture.py` passe
  sans avoir été affaibli.
- **Modèles** (règle 3) : compare chaque champ à la spec, dans le modèle **et** dans la migration.
- **Langue** (règle 4) : code et tests en anglais, tout texte visible en français, erreurs comprises.
- **Données** (règle 5) : ni seed, ni fixture, ni `RunPython` qui crée du contenu, ni donnée personnelle.
- **Sécurité** (règle 6) : `|safe`, `mark_safe`, `csrf_exempt`, `login_not_required`, JavaScript inline.
  Compare les résultats de `grep` avec ceux de `main` : seules les nouveautés comptent. Pour toute vue
  ou tout sélecteur, vérifie lecteur, auteur, auteur en « Aperçu Lecteur » et anonyme. Un champ masqué par
  `defer()` reste lisible : cela ne protège rien.

## 5. Chercher les défauts
**Ne te limite ni à la fiche ni à ses points de revue.** Pars du diff et demande-toi ce qui casserait :
instance périmée ou partielle (`only`, `defer`), transaction annulée, savepoint, appels concurrents,
valeurs vides, répétées, inconnues ou très longues, caractères spéciaux, fichier absent, erreur
d'entrée-sortie, mauvais rôle.

1. **Critères d'acceptation** : vérifie chacun toi-même, sans te contenter du test de l'agent.
2. **Cas limites** : écris des tests jetables dans le worktree et supprime-les avant les mutations. Pour
   `on_commit`, utilise `django_db(transaction=True)`.
3. **Mutations** : casse chaque règle importante, une à la fois, et lance la suite. Un test doit échouer
   **pour la bonne raison**. Annule chaque mutation avec `git checkout -- <fichier>`. Pour chaque
   survivante, nomme le test manquant ou explique pourquoi elle est équivalente.

Adapte l'effort au risque, et dis dans le rapport ce que tu n'as pas fait :

| Le ticket touche à… | Ajoute |
|---|---|
| suppression ou remplacement de données ou de fichiers | transactions réelles, concurrence, témoin qui ne doit pas bouger ; commence par là |
| droits d'accès, visibilité | matrice rôles × méthodes HTTP, CSRF avec `enforce_csrf_checks=True` |
| modèles, migrations | migration appliquée puis annulée sur une base temporaire ; une erreur coûte plus cher après la fusion |
| gabarits, admin, CSS | captures en clair, en sombre et en largeur mobile (§6) ; parcours réel dans le navigateur |
| services purs | mutations et cas limites suffisent |

## 6. Pièges connus
- **zsh** : un motif sans correspondance est une erreur. Lance les `grep` et `ls` avec globs dans
  `bash -c '…'`, et vérifie qu'un résultat vide ne vient pas d'une commande en échec.
- **Ports** : 8000 est pris par un autre projet, 8001 par `manage.py tailwind dev`. Choisis-en un autre et
  n'arrête que les processus que tu as lancés.
- **Tailwind** n'explore pas correctement un dossier ignoré par git. Compile dans une copie :
  `git archive` vers le scratchpad, `git init`, lien vers `theme/static_src/node_modules`. L'admin Unfold
  n'en a pas besoin.
- **Réglages `dev`** : passe par un module de réglages du scratchpad qui importe `config.settings.dev` et
  remplace `DATABASES` et `MEDIA_ROOT`.
- **Navigateur** : `chromium-browser --headless --remote-debugging-port=…`, piloté depuis Node
  (`WebSocket` natif), permet de se connecter, cliquer, télécharger et capturer.
- **Jetons CSRF** : la barre de navigation en contient déjà. Cherche le jeton dans le bon `<form>`.
- **Assertions sur les logs** : Django journalise lui-même les erreurs d'un `on_commit(robust=True)`.
  Vérifie le nom du logger et le niveau, pas seulement un texte présent dans le message.
- **`is_author`** traite tout superutilisateur comme un auteur : un lecteur de test ne doit pas l'être. À
  l'inverse, un auteur `is_staff` non superutilisateur n'a aucune permission sur les modèles.
- **Contrainte et migration** : pour une mutation de modèle, modifie aussi la migration, sinon
  `tests/test_migrations.py` échoue et masque le résultat.
- Une longue série de mutations dépasse le délai d'une commande : lance-la en arrière-plan.

## 7. Exécution de l'agent
- Dans le dernier `tasks/logs/<slug>_*_claude.json` : `num_turns`, `subtype`, `terminal_reason`,
  `total_cost_usd`, `permission_denials`, `session_id`.
- Pour chaque refus : ce que l'agent voulait faire, comment il s'est rabattu, et si le travail en souffre.
  Les autorisations sont dans `ALLOWED_TOOLS` (`scripts/run_queue.py`).
- Dans `~/.claude/projects/*worktrees-<slug>/<session_id>.jsonl` : l'agent a-t-il lancé les cinq commandes
  après sa dernière modification de code, et avec quel résultat ? `num_turns` vaut en général le nombre
  d'`id` de `tool_use` distincts plus un ; signale un écart.
- `docs/ROADMAP.md` sur la branche : ticket coché, « État actuel » exact, bon ticket suivant.

## 8. Brouillon suivant
Dans `tasks/drafts/`, `next_after_<slug>_*.md`. Compare-le à `docs/ROADMAP.md`, à la spec, aux décisions, à
`tasks/TEMPLATE.md` et au code réellement livré. Vérifie qu'il est précis, limité à son périmètre, relisible
en 5 à 10 minutes, et que sa section « Points de revue » vise les vrais risques. Propose les corrections et
un `--max-turns`, en te fondant sur les tours des tickets comparables.

## 9. Nettoyage, même si la revue s'interrompt
Arrête tes serveurs et navigateurs, supprime les tests jetables, annule les mutations. Retire le lien
`.venv`, vérifie que `git status` est vide dans le worktree, puis
`git -C <racine du dépôt> worktree remove .claude/worktrees/review-NNN`. N'utilise pas `--force` : un refus
signale un reste à examiner.

## 10. Rapport, en français
1. **Verdict** : « fusionnable », « fusionnable après corrections mineures » ou « à refaire ». Si une seule
   partie pose problème, dis laquelle.
2. **Vérifications** : sorties résumées, cas testés, mutations, et ce qui n'a pas été vérifié.
3. **Constats** par gravité (bloquant / important / mineur) : fichier et ligne, problème, scénario concret,
   correction proposée. Distingue ce que tu as **reproduit** de ce que tu **déduis**, et signale une
   correction non testée. Une perte possible de données ou une fuite vers un lecteur est bloquante ; si un
   cas limite te fait hésiter, expose-le et laisse l'utilisateur trancher.
4. **Permissions refusées et tours**.
5. **Brouillon suivant** : corrections à apporter.
6. **À regarder dans le navigateur** : ce que ni les tests ni les captures ne prouvent, à vérifier après
   fusion avec `poetry run python manage.py tailwind dev` (http://127.0.0.1:8001/). Préviens si une action
   est définitive.
7. **Commandes de fusion**, si le verdict le permet, que l'utilisateur lancera lui-même :
   `git merge --ff-only agent/<slug>`, `git branch -d agent/<slug>`, et
   `poetry run python manage.py migrate` s'il y a une migration. Si `main` a avancé :
   `git rebase main agent/<slug>`, une nouvelle passe de `pytest`, puis `git checkout main` avant la fusion.
