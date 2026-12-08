# Kijuma

**Kit de jugement majoritaire**

/!\ Travail en cours : considéré comme non fonctionnel pour le moment.

Un outil en carton permettant d'effectuer des scrutins au [jugement majoritaire](https://fr.wikipedia.org/wiki/Jugement_majoritaire), pour 3 à 40 participant.es avec 1 à 7 propositions et 5 mentions.

Ce dépôt contient un module Python basé sur [build123d](https://github.com/gumyr/build123d) permetant de dessiner les pièces à découper pour réaliser le kit.

Le projet est entièrement paramétrable via un fichier de config afin de customiser le kit si nécessaire (taille, nombre de mentions, etc.).

Un viewer permet de visualiser le modèle 3D afin d'observer les changements avant découpe.

## Fabrication

### Matériaux nécessaires

Quantités à titre indicatif pour 7 profils de mérites et 40 participants :

- 5 feuilles de carton, en 65x50cm et ~1mm ;
- 1 feuille de papier blanc, en 70x50cm et ~300g ;
- 2 feuilles de papier coloré par mention, en 70x50cm et ~300g ;
- 47 rivets M5 (vis chicago, rivets plastique ou attaches parisiennes).

Valeurs recommandées. Si nécessaire, changez l'épaisseur des matériaux et la taille des trous du rivet dans le fichier de config.

### Préparation des éléments

Une machine de découpe laser est nécessaire : raprochez-vous de votre fablab préféré.

Réglages machine suggérés (testés sur une Trotec Speedy 500) :

Carton :

- gravure : puissance 40%, vitesse 50%, offset 10mm
- découpe : puissance 75%, vitesse 5%, offset 0mm
- pliage : idem que découpe

Papier :

- gravure : puissance 35%, vitesse 70%, offset 10mm
- découpe : puissance 100%, vitesse 15%, offset 0mm
- pliage : idem que découpe

Ces paramètres varient d'une machine à l'autre : faites des tests avant de lancer la découpe (une pièce est dédiée pour ça dans les fichiers svg).

La gravure est simplement cosmétique et n'est pas nécessaire pour utiliser le kit.

### Montage

Après avoir effectué la gravure, découpe et traits de pliage à la machine, pliez le carton en suivant les traits de pliage. Vous pouvez l'humidifier avec un pinceau imbibé d'eau pour éviter de le déchirer.

Ensuite, installez à l'aide des rivets :
- les cadrans dans les présentoirs ;
- les feuillets dans les livrets.

## Installation

Via git et uv :

    git clone https://github.com/lypwig/kijuma.git
    cd kijuma
    uv sync

Si vous utilisez Nix, `nix-shell` activera un environnement contenant les dépendances systèmes nécessaires.

Vous pouvez ensuite activer l'environnement Python (`source .venv/bin/activate`) ou lancer les commandes via uv (`uv run <commande>`).

Vérifiez l'installation avec `kijuma --version`.

## Usage

### Configuration

Pour obtenir une copie du fichier de config utilisé par défaut :

    kijuma config [fichier]

Le fichier sera écrit dans `./kijuma.yml` (ou *fichier* s'il est renseigné), dont vous pouvez modifier les valeurs. Il est recommandé de visualiser le modèle 3D après avoir changé les valeurs du fichier de config (voir plus bas).

Par la suite, vous pouvez transmettre un fichier de config spécifique au lieu de `./kijuma.yml` via l'option `--config` :

    kijuma --config kijuma.yml [commande]

### Visualisation

Pour lancer le viewer (basé sur [OCP Viewer](https://github.com/bernhard-42/ocp_viewer)) :

    kijuma show

La commande intègre un watcher qui met le viewer à jour dès qu'un fichier du module Python ou le fichier de config est sauvegardé.

L'interface web du viewer apparaît sur `http://127.0.0.1:3939/viewer` (si un viewer tourne déjà sur ce port, il est réutilisé).

Si vous voyez le logo OCP, attendez quelques secondes le temps de la génération du modèle.

Si vous ne voyez rien, vous devez peut-être accepter l'exécution de canvas sur la page (bouton à gauche de la barre d'url) et actualiser la page.

Options CLI (`kijuma show --help`) :

- `--port` port du viewer (défaut : 3939)
- `--host` adresse d'écoute du viewer (défaut : 127.0.0.1) ; `--host 0.0.0.0` l'ouvre à toutes les interfaces, pour travailler depuis un conteneur Docker (publier aussi le port : `docker run -p 3939:3939 ...`), puis ouvrir `http://localhost:3939/viewer` sur l'hôte
- `--open` : ouvre le navigateur web par défaut avec l'url du viewer

### Export

Pour exporter les fichiers SVG pour la découpe du papier et carton :

    kijuma export [dossier]

Les fichiers svg pour sont alors générés dans le dossier de sortie (`./export` par défaut), ainsi qu'un document PDF de prévisualisation.

## Paternité

Auteur : Nathanaël Jourdane

Licence : [MIT](https://mit-license.org/)
