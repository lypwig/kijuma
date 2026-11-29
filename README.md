# Kijuma

**Kit de jugement majoritaire**

Un outil en carton permettant d'effectuer des scrutins au jugement majoritaire, pour 5 à 40 participant.es avec 1 à 7 propositions.

Ce dépôt contient un module Python basé sur build123d permetant de dessiner les pièces à découper.

## Développement

Lancez le viewer (qui devrait apparaitre sur `http://127.0.0.1:3939/viewer`) :

    nix-shell --run viewer

Dans un autre terminal, lancez le watcher :

    nix-shell --run watcher

Dans un autre terminal, lancez un shell nix :

    nix-shell

De là vous pouvez :

Lancez le linter et l'analyse de typage :

    uv run ruff check && uv run ty check

Lancer les tests (non-intersection des pièces, tôle dépliée sans superposition) :

    uv run pytest

Les tests s'exécutent en parallèle, un processus par cœur (`-n 0` pour les exécuter dans un seul processus, par exemple pour déboguer).

Exporter en SVG pour la découpe :

    uv run python -m kijuma.export [dossier] [--cardboard | --paper] [--proposals A,B,C] [--cards 5,10-12] [--cardboard-size 1000x700] [--paper-size 700x500]

Le dossier de sortie (`export` par défaut) reçoit `carton.svg` et `papier.svg` (`--cardboard` n'exporte que le carton, `--paper` que le papier). `--proposals` donne les noms des propositions, séparés par des virgules : le papier reçoit un label par proposition, à la place de celui défini par `proposal_text_content` dans `kijuma/config.py`. `--cards` donne les nombres de participants des cartes graduées, séparés par des virgules ou en plage avec un tiret (`5,10-12,25` : 5, 10, 11, 12 et 25), à la place de `participants_amount`.

`--cardboard-size` et `--paper-size` donnent la longueur et la largeur des feuilles, en mm, à la place de `export_cardboard_sheet_size` et `export_paper_sheet_size`.

Si les pièces ne tiennent pas sur une feuille, elles sont rangées sur plusieurs, et chacune a son fichier, numéroté (`carton-1.svg`, `carton-2.svg`, etc.).

Voir la section "Export SVG" dans `kijuma/config.py` pour paramétrer l'export (dimensions de la feuille, écart entre pièces, couleurs des lignes, etc).

## Paternité

Auteur: Nathanaël Jourdane

Licence: [MIT](https://mit-license.org/)
