# Kijuma

**Kit de jugement majoritaire**

/!\ Travail en cours : non fonctionnel pour le moment.

Un outil en carton permettant d'effectuer des scrutins au [jugement majoritaire](https://fr.wikipedia.org/wiki/Jugement_majoritaire), pour 3 à 40 participant.es avec 1 à 7 propositions et 5 mentions.

Ce dépôt contient un module Python basé sur [build123d](https://github.com/gumyr/build123d) permetant de dessiner les pièces à découper pour réaliser le kit.

Le projet est paramétrable via un fichier de config (`kijuma/config.py`) afin de customiser le kit si nécessaire (taille, nombre de mentions, etc.). Voir commentaires dans ce fichier pour plus de détails.

Un viewer (basé sur [OCP Viewer](https://github.com/bernhard-42/ocp_viewer)) permet de visualiser le modèle 3D afin d'observer les changements avant découpe (voir plus bas).

## Fabrication

### Matériaux nécessaires

- feuille carton ~1mm ;
- feuille papier ~300g ;
- rivets M5 (vis chicago, rivets plastique ou attaches parisiennes).

Valeurs recommandées. Si nécessaire, changez l'épaisseur des matériaux et la taille des trous du rivet dans le fichier de config.

### Découpe

Une machine de découpe laser est nécessaire : raprochez-vous de votre fablab préféré.

Réglages machine suggérés (testés sur Trotec 500) :

Carton :

- gravure : puissance 40%, vitesse 50%, offset 10mm
- découpe : puissance 70%, vitesse 5%, offset 0mm

Papier :

- gravure : puissance 35%, vitesse 70%, offset 10mm
- découpe : puissance 100%, vitesse 15%, offset 0mm

Ces paramètres varient souvent d'une machine à l'autre : faites des tests avant de lancer la découpe.

## Installation

Via git et uv :

    git clone https://codeberg.org/lipwig/kijuma.git
    cd kijuma
    uv sync

Si vous utilisez Nix, `nix-shell` activera un environnement contenant les dépendances systèmes nécessaires.

Vous pouvez ensuite activer l'environnement Python (`source .venv/bin/activate`) ou lancer les commandes via uv (`uv run <commande>`).

Vérifiez l'installation avec `kijuma --version`.

## Usage

### Visualisation

Il est recommandé de visualiser le modèle 3D après avoir changé les valeurs du fichier de config (et pour le développement). Une seule commande lance le viewer et le met à jour dès qu'un fichier du module Python (dont `config.py`) est sauvegardé :

    kijuma show

L'interface web du viewer apparaît sur `http://127.0.0.1:3939/viewer` (si un viewer tourne déjà sur ce port, il est réutilisé).

Si vous voyez le logo OCP, attendez quelques secondes le temps de la génération du modèle.

Si vous ne voyez rien, vous devez peut-être accepter l'exécution de canvas sur la page (bouton à gauche de la barre d'url) et actualiser la page.

Options CLI (`kijuma show --help`) :

- `--port` port du viewer (défaut : 3939)
- `--open` : ouvre le navigateur web par défaut avec l'url du viewer

### Export

Pour exporter les fichiers SVG pour la découpe du papier et carton :

    kijuma export [dossier]

Les fichiers svg pour sont alors générés dans le dossier de sortie (`./export` par défaut), ainsi qu'un document PDF de prévisualisation.

Options CLI (`kijuma export --help`) :

- `--proposals TEXTE` : noms des propositions, séparés par des virgules, un libellé chacune (`config.proposal_text_content` par défaut, qui accepte aussi des virgules)
- `--cards PLAGE` : nombres de participants, une jauge chacun, séparés par des virgules ou en plage avec un tiret, comme "5,10-12,25" (`config.card_participants` par défaut, qui accepte aussi des plages)
- `--cardboard-size LxL` : longueur et largeur des feuilles de carton en mm (`config.export_cardboard_sheet_size` par défaut)
- `--paper-size LxL` : longueur et largeur des feuilles de papier en mm (remplace `config.export_paper_sheet_size`  par défaut)
- `--export_sheets LISTE` : ce qui est exporté, séparé par des virgules : `cardboard` (SVG du carton), `paper` (SVG du papier) et `pdf` (aperçu des feuilles exportées), comme `cardboard,paper,pdf` (`config.export_sheets` par défaut)

## Développement

### Analyse statique

La commande [poe](https://poethepoet.natn.io) check lance [ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/) et [basedpyright](https://docs.basedpyright.com) :

    uv run poe check

### Execution des tests

Les tests [Pytest](https://docs.pytest.org/) permettent de vérifier la non-intersection des pièces, la non superposition du développé, etc :

    uv run pytest

### Tâches Zed

Par commodité, les tâches Zed suivantes sont fournies dans `.zed/tasks.json` :

- `show` (alt-s) : lance le viewer ;
- `export` (alt-e) : exporte les svg et pdf ;
- `patch` (alt-a) : copie le contenu du presse-papier dans `git.diff` et applique le patch ;
- `check` (alt-c) : lance l'analyse statique ;
- `test` (alt-t) : lance Pytest.

Le fichier `.zed/keymap.json` permet d'affecter des raccourcis clavier pour ces tâches, il doit être appliqué manuellement (Options / Keymap / Open Keymap / Edit in JSON).

## Paternité

Auteur : Nathanaël Jourdane

Licence : [MIT](https://mit-license.org/)
