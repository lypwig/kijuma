# Kijuma

**Kit de jugement majoritaire**

Un outil en carton permettant d'effectuer des scrutins au [jugement majoritaire](https://fr.wikipedia.org/wiki/Jugement_majoritaire), pour 3 à 40 participant.es avec 1 à 7 propositions et 5 mentions.

Ce dépôt contient un module Python basé sur [build123d](https://github.com/gumyr/build123d) permetant de dessiner les pièces à découper pour réaliser le kit.

Il est possible de le paramétrer (taille, nombre de mentions, etc.) en modifiant les valeurs dans un fichier de config, ainsi que de visualiser le modèle 3D pour observer les changements.

## Usage

Une commande permet d'exporter en SVG pour la découpe :

    uv run python -m kijuma.export [dossier]

Le dossier de sortie (`export` par défaut) reçoit alors `carton.svg` et `papier.svg`. Si les pièces ne tiennent pas sur une feuille, elles seront placées sur plusieurs, et chacune a son fichier numéroté (`carton-1.svg`, `carton-2.svg`, etc.).

### Options CLI

- `--proposals TEXTE` : noms des propositions, séparés par des virgules, un libellé chacune (`config.proposal_text_content` par défaut)
- `--cards PLAGE` : nombres de participants, une jauge chacun, séparés par des virgules ou en plage avec un tiret, comme "5,10-12,25" (`config.participants_amount` par défaut)
- `--cardboard-size LxL` : longueur et largeur des feuilles de carton en mm (`config.export_cardboard_sheet_size` par défaut)
- `--paper-size LxL` : longueur et largeur des feuilles de papier en mm (remplace `config.export_paper_sheet_size`  par défaut)
- `--cardboard` : n'exporter que le carton
- `--paper` : n'exporter que le papier

Tapez `uv run python -m kijuma.export --help` pour voir la liste complète des options disponibles.

## Développement

### Viewer

Basé sur [OCP Viewer](https://github.com/bernhard-42/ocp_viewer), il permet de visualiser le modèle en 3D (utile pour le développement et lorsqu'on change les valeurs du fichier de config). Une seule commande lance le viewer et met à jour la vue dès qu'un fichier du module Python est sauvegardé :

    nix-shell --run "uv run kijuma show"

Il apparaît sur `http://127.0.0.1:3939/viewer` (option `--port` pour en changer). Si vous voyez le logo OCP puis le modèle, c'est bon. Si vous ne voyez rien, vous devez peut-être accepter l'exécution de canvas sur la page (bouton à gauche de la barre d'url). Si un viewer tourne déjà sur ce port, il est réutilisé. `Ctrl+C` arrête le tout.

### Analyse statique

Dans un autre terminal, lancez un shell nix :

    nix-shell

De là vous pouvez lancer le linter et la vérification du typage :

    uv run ruff check && uv run ty check

### Execution des tests

Ils permettent de vérifier la non-intersection des pièces, la non superposition du développé, etc :

    uv run pytest

## Paternité

Auteur: Nathanaël Jourdane

Licence: [MIT](https://mit-license.org/)
