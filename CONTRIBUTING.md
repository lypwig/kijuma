# Contribution au développement

L'IDE recommandé est [Zed](https://zed.dev/) car des tâches et configurations spécifiques au projet sont fournies sur le dépôt (dans `.zed`).

## Tâches Zed

Par commodité, les tâches Zed suivantes sont fournies dans `.zed/tasks.json` :

- `show` (alt-s) : lance le viewer ;
- `export` (alt-e) : exporte les svg et pdf ;
- `patch` (alt-a) : copie le contenu du presse-papier dans `git.diff` et applique le patch ;
- `check` (alt-c) : lance l'analyse statique ;
- `test` (alt-t) : lance Pytest.

Le fichier `.zed/keymap.json` permet d'affecter des raccourcis clavier pour ces tâches, il doit être appliqué manuellement (Options / Keymap / Open Keymap / Edit in JSON).

## Analyse statique

La commande [poe](https://poethepoet.natn.io) check lance [ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/) et [basedpyright](https://docs.basedpyright.com) :

    uv run poe check

## Execution des tests

Les tests [Pytest](https://docs.pytest.org/) permettent de vérifier la non-intersection des pièces, la non superposition du développé, etc :

    uv run pytest

## Stubs

Le typage de la config (`config.pyi`) se régénère avec `uv run poe stub` quand `config.yml` change ; `uv run poe check` le régénère aussi avant de vérifier les types.
