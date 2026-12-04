"""
Liste des valeurs utilisées dans le projet.

Unités exprimées en mm, sauf si indiqué.

Chaque valeur est aussi une option de la ligne de commande, de même nom avec des tirets
(`base_size` est `--base-size`), et son commentaire en est l'aide. Un tuple s'y écrit avec
des tirets ou des x : `--animated-votes=5-5-5-5-5`. Une valeur de longueur libre se
déclare par son type : `tuple[int, ...]`.
"""

from .options import apply_overrides

# === Rendu 3D ===

# --- Affichage ---
viewer_theme = "dark"  # thème du viewer ("light", "dark" ou "browser")

# --- Animation ---
animated_dial_duration = 2  # durée de chaque déplacement des cadrans
animated_step_pause = 0.5  # pause entre deux étapes de l'animation
animated_final_pause = 2  # pause en position finale, avant le retour des cadrans
animated_end_pause = 2  # toute dernière pause, à la fin de l'animation
animated_page_angle = 90  # course des feuillets du livret

# --- Scrutin ---
animated_votes: tuple[int, ...] = 5, 5, 5, 5, 5  # participants par mention
proposal_text_content: tuple[str, ...] = ("Pizza", "Burger", "Sushis")  # propositions

# === Export SVG ===

# --- Contenu ---
export_sheets: tuple[str, ...] = "cardboard", "paper", "pdf"  # cardboard, paper, pdf
export_booklets_amount = 1  # nombre d'exemplaires du livret exportés
export_test_pieces_amount = 1  # nombre de platines de test exportées sur la 1ère feuille

# --- Feuille ---
export_cardboard_sheet_size = (650, 500)  # longueur et largeur de la feuille de carton
export_paper_sheet_size = (700, 500)  # longueur et largeur de la feuille de papier
export_cardboard_mirror = False  # SVG du carton en miroir, pour le poser verso vers le haut

# --- Marges ---
export_margin = 5  # marge entre les pièces et le bord de la feuille
export_gap = 4  # écart minimal entre deux pièces
export_end_line_min_free = 5  # % de feuille libre à partir duquel tracer la ligne de fin

# --- export PDF ---
export_pdf_line_width = 0.5  # épaisseur de tous les traits du PDF, en mm
export_pdf_label_size = 30  # taille du nom de la feuille dans le PDF, en points

# --- Lignes du SVG : épaisseur, couleur, pointillés en mm ---
export_cut_line = 0.001, "red", ""  # découpe
export_fold_line = 0.001, "blue", ""  # pliage
export_fold_gap = 1  # écart entre les 2 lignes parallèles d'un pli (0 pour une seule ligne)
export_engrave_line = 0.001, "lime", ""  # gravure
export_end_line = 0.001, "black", ""  # ligne verticale où le rangement des pièces s'arrête

# === Global ===

cardboard_thickness = 1  # épaisseur du carton
paper_weight = 270  # grammage du papier, en g/m²
fillet = 2.5  # rayon des arrondis des angles
light_fillet = 0.75  # rayon des petits arrondis
bend_radius = 0.5  # rayon de courbure intérieur des pliages
line_width = 0.4  # largeur des traits de gravure représentés sur le modèle 3D
text_font = "futural"  # police Hershey du texte du libellé

# === Labels et couleurs ===

# --- Général ---
cardboard_label = "Carton"  # label par défaut des éléments en carton
cardboard_color = "bbb"  # couleur par défaut du carton, en hexa ("aaa" ou "b3b3b3")
paper_label = "Papier"  # label par défaut des éléments en papier
paper_color = "ffd"  # couleur par défaut du papier
engraving_label = "Gravure"  # label de toutes les gravures
engraving_color = "555"  # couleur de toutes les gravures
cut_line_label = "Trait de découpe"  # label des fentes sans épaisseur
cut_line_color = "999"  # couleur des fentes sans épaisseur
rivet_label = "Rivet"  # label du rivet
rivet_color = "444"  # couleur du rivet

# --- Cadrans ---
dials_group_label = "Cadrans"  # label du groupe contenant les cadrans
dials_labels: tuple[str, ...] = (
    "Excellent",
    "Bien",
    "Passable",
    "Mauvais",
    "À rejeter",
)  # labels
dials_colors: tuple[str, ...] = "061", "8c4", "fe1", "f80", "d11"  # couleurs

# --- Livret ---
booklet_group_label = "Livret"  # label du groupe du livret
booklet_cover_group_label = "Couverture"  # label du groupe de la couverture
booklet_pages_group_label = "Feuillets"  # label du groupe des feuillets du livret

# --- Autres labels ---
assembly_label = "Kijuma"  # label de l'assemblage
merit_profile_label = "Profil de mérite"  # label du groupe du profil de mérite
base_group_label = "Présentoir"  # label du groupe du présentoir
card_group_label = "Jauge"  # label du groupe de la jauge
proposal_group_label = "Proposition"  # label du groupe des propositions

# === Présentoir ===

# --- Panneaux ---
base_size = 210  # largeur et hauteur du présentoir
base_top_arc_margin = 25  # écart entre le rayon des cadrans et l'arc du haut du présentoir

# --- Texte gravé à l'intérieur du pied ---
base_foot_text = "{{description}}\n{{title}} v{{version}}\n{{url}}\n{{date}}"  # gabarit
base_foot_text_size = 2.5  # taille du texte du pied, qui doit tenir dans sa largeur
base_foot_text_spacing = 5  # écart entre deux lignes du texte du pied
base_foot_text_offset = 75  # décalage du texte vers le bout, depuis le milieu du pied
base_foot_date_format = "%d/%m/%Y"  # format de la date de l'export dans le texte

# --- Tenons (fixation traversant le carton via une fenêtre) ---
base_right_strip_width = 20  # largeur de la base du tenon horizontal à droite
base_left_strip_width = 20  # largeur du tenon à 45° à gauche
base_strip_stop = 2.5  # largeur des butées des tenons, de part et d'autre du bec
base_strip_barb = 1  # élargissement du bec dans la fenêtre, puis rétrécissement derrière
base_strip_overhang = 1  # dépassement du bec derrière le panneau arrière

# --- Pied (support repliable à l'arrière, plié depuis le haut) ---
base_foot_strip = 5  # longueur plane entre les 2 plis du pied
base_foot_width = 50  # largeur du pied, centré sur le rivet
base_foot_hole_diam = 10  # diamètre du trou du pied, au niveau du rivet
base_foot_notch_width = 20  # largeur de l'encoche horizontale, en bas du pied
base_foot_notch_height = 5  # épaisseur de l'encoche, selon la longueur du pied
base_foot_notch_inset = 10  # distance entre le bout du pied et son encoche

# --- Cale-pied (découpe en U en bas du panneau arrière, plié vers l'arrière) ---
base_wedge_width = 40  # largeur du cale-pied, centré sur la largeur du présentoir
base_wedge_height = 70  # hauteur du cale-pied, de son pli à son tenon
base_wedge_tab_width = 20  # largeur du tenon, qui se loge dans l'encoche du pied
base_wedge_tab_depth = 5  # profondeur du tenon, au-delà de la hauteur du cale-pied
base_wedge_inset = 20  # distance entre le bas du panneau arrière et le pli du cale-pied
base_wedge_slit = 1  # largeur de la découpe en U, autour du cale-pied

dial_travel = 160  # course des cadrans en °, centrée vers le haut

# --- Rabat (le panneau avant, plié par le bas) ---
base_wrap_length = 180  # largeur du rabat, depuis le bord droit du présentoir
base_wrap_slot_spacing = 110  # écart entre les fentes verticales, simples traits de découpe
base_wrap_slot_v_height = 50  # hauteur du centre des fentes verticales en partant du bas
base_wrap_slot_v_tail = 15  # longueur des traits horizontaux prolongeant les fentes
base_wrap_slot_arc_diam = 50  # diamètre de la fente circulaire, simple trait de découpe
base_wrap_slot_arc_tail = 10  # longueur des prolongements verticaux de la fente
base_wrap_slot_arc_angle = 180  # angle de la fente circulaire, centrée en haut

# === Cadran ===

# --- Disque et fente ---
dial_disc_diam = 85  # diamètre du disque central
dial_diam = base_size - 5  # diamètre extérieur du cadran

# --- Onglets ---
dial_tab_step = 15  # espace entre onglets en périphérie du cadran
dial_tab_height = 5  # largeur des onglets des cadrans
dial_smiley_size = 5  # taille des smileys gravés sur les onglets
dial_notch_size = 0.25  # jeu horizontal de l'échancrure du panneau, autour du tenon

# === Livret ===

booklet_size = 52.5  # largeur et hauteur des couvertures et des pages
booklet_distance = 30  # espace entre le présentoir et le livret
booklet_tab_depth = 3  # profondeur des onglets : le bord gauche que les pages perdent
booklet_notch_inset = 15  # distance entre le haut du livret et le 1er onglet, à gauche
booklet_notch_rib = 1.5  # carton laissé entre deux encoches, en mm
booklet_smiley_size = 2.7  # taille des smileys, gravés sur l'onglet de chaque page
booklet_smiley_gap = 0.1  # écart entre le bord de l'onglet et son smiley
booklet_clearance = 0.25  # jeu entre la couverture et les feuillets, de chaque côté
booklet_rivet_inset = 10  # distance du rivet au coin haut gauche

# === Papier de proposition ===

proposal_size = 150, 52.5  # largeur et hauteur du papier de la proposition
proposal_text_size = 12  # taille du texte de la proposition
proposal_floor_distance = 30  # écart entre le présentoir et les libellés posés au sol
proposal_floor_gap = 10  # écart entre deux libellés posés au sol

# === Jauge ===

card_tick_length = 1.5  # longueur des petits traits
card_digit_size = 3.5  # hauteur des chiffres
card_digit_gap = 1.5  # distance entre le bout intérieur des traits et les chiffres
card_digit_step_from = 21  # nombre de participants dès lequel un chiffre sur 2 est gravé
card_ear_length = 3  # avancée des excroissances, de part et d'autre de la jauge
card_bottom_depth = 5  # distance entre le centre du rivet et le bas de la jauge
card_notch_width = 10  # largeur de l'encoche en bas de la jauge
card_participants: tuple[int, ...] = 5, 10, 11, 12  # participants, une jauge chacun
card_floor_distance = 30  # écart entre le présentoir et les jauges posées au sol
card_floor_gap = 10  # écart entre deux jauges posées au sol

# === Rivet ===

rivet_diam = 5  # diamètre de la tige du rivet, et des trous qui la reçoivent
rivet_head = 8, 1  # diamètre et épaisseur de la tête du rivet
rivet_length = 3.7  # espace entre les 2 têtes du rivet

# === Platine de test (pour vérifier les paramètres de découpe) ===

test_piece_label = "Platine de test"  # label de la platine
test_piece_size = (20, 50)  # largeur et longueur de la platine, pliée sur sa longueur
test_piece_margin = 2  # marge entre les gravures et le bord de la platine
test_piece_zigzag_step = 4  # longueur d'un côté du zigzag, mesurée sur la longueur
test_piece_zigzag_amplitude = 3  # écart du zigzag de part et d'autre de son axe

# Les valeurs données en ligne de commande remplacent celles du fichier
apply_overrides(globals())
