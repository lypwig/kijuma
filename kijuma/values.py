"""
Liste des valeurs utilisées dans le projet.

Unités exprimées en mm, sauf si indiqué.
"""

# === Rendu 3D ===

animated_dial = 1  # numéro du cadran à animer, de 1 à len(dials)
base_support_angle = 180  # angle du pli du support par rapport au panneau arrière
base_cover_angle = 180  # angle du pli du volet par rapport au panneau avant (180° = replié)
base_wrap_angle = 180  # angle total des 2 plis du rabat (180° : replié, 0° : à plat)

# === Global ===

cardboard_thickness = 1  # épaisseur du carton
paper_thickness = 0.1  # épaisseur du papier
fillet = 2.5  # rayon des arrondis des angles
light_fillet = 0.75  # rayon des petits arrondis (rivet, entailles, languettes)
bend_radius = 0.5  # rayon de courbure intérieur des pliages
tolerance = 0.1  # distance maximale pour retrouver un sommet par sa position

# === Texte et traits ===

line_width = 0.4  # largeur des traits de gravure dans le modèle 3D
text_font = "futural"  # police Hershey du texte du label, à un seul trait
text_corner_angle = 50  # changement de direction d'un angle vif du texte, en °
text_straight_ratio = 2.5  # longueur, en fois la médiane, d'un segment qui reste droit

# === Labels et couleurs de l'assemblage ===

assembly_label = "Kijuma"

# --- Cadrans ---

dials_group_label = "Cadrans"  # label du groupe contenant les cadrans
dials = (  # label et couleur de chaque cadran, de l'arrière à l'avant
    ("Excellent", (0.0, 0.4, 0.1)),
    ("Bien", (0.5, 0.8, 0.3)),
    ("Passable", (1.0, 0.9, 0.1)),
    ("Mauvais", (1.0, 0.55, 0.0)),
    ("À rejeter", (0.85, 0.1, 0.1)),
)

# --- Proposition ---

proposal_group_label = "Proposition"
proposal_sheet = "Papier", (0.96, 0.94, 0.86)  # texte et couleur (blanc cassé) du label
proposal_text = "Texte", (0.15, 0.15, 0.15)  # contenu du texte label et sa couleur

# --- Autre ---

base = "Socle", (0.7, 0.7, 0.7)  # label et couleur (r, g, b) du socle
rivet = "Rivet", (0.3, 0.3, 0.3)  # label et couleur du rivet
card_group_label = "Carte"  # label du groupe de la carte graduée
card = "Papier", (0.96, 0.94, 0.86)  # label et couleur du papier de la carte graduée
card_ticks = "Graduations", (0.15, 0.15, 0.15)  # label et couleur des traits gravés

# === Socle ===

# --- Panneaux et fenêtre ---
base_size = 210  # largeur et hauteur du socle
base_view_width = 10  # largeur de la fenêtre en arc de cercle

# --- Languettes ---
base_left_strip_width = 15  # largeur de la base de la languette de gauche
base_right_strip_width = 20  # largeur de la base de la languette de droite
base_strip_stop = 2.5  # largeur des butées des languettes, de part et d'autre de la tête
base_strip_clearance = 0  # jeu entre la tête des languettes et des fenêtres

# --- Support (patte arrière) ---
base_support_height = 50  # largeur de la patte du support, entre ses bords haut et bas
base_support_length = 150  # longueur horizontale de la patte, depuis le panneau arrière
base_support_tilt = 20  # inclinaison du socle, vers l'arrière, une fois posé sur le support

# --- Couverture (volet replié sur la face avant, côté droit) ---
base_cover_height = base_size / 2  # hauteur du volet
base_cover_length = base_size / 2  # longueur du volet, depuis le bord droit du panneau
base_cover_disc_diam = 91  # diamètre du disque du volet, centré sur le rivet
base_cover_teeth_step = 3  # pas angulaire des dents, en °
base_cover_teeth_depth = 0.75  # profondeur des dents de l'arc du disque

# --- Rabat (contourne la tranche droite, recouvre le volet) ---
base_wrap_height = base_size / 2  # hauteur du rabat
base_wrap_length = 180  # longueur du rabat replié sur la face avant, après la tranche
base_wrap_slot_width = 2  # largeur des fentes du rabat, aux bouts arrondis
base_wrap_slot_arc_diam = 60  # diamètre de la fente circulaire autour du rivet
base_wrap_slot_arc_angle = 200  # angle de la fente circulaire, centrée vers le haut
base_wrap_slot_spacing = 100  # écart entre les fentes verticales, centrées sur le rivet
base_wrap_slot_v_height = 50  # hauteur du centre des fentes verticales, au-dessus du bas
base_wrap_slot_v_length = 60  # longueur des fentes verticales

# === Cadran ===

# --- Disque et fente ---
dial_disc_diam = base_size * 0.5  # diamètre du disque central
dial_diam = base_size - 5  # diamètre extérieur du cadran
dial_slot_width = 3  # largeur de la fente en arc de cercle du disque central
dial_slot_step = 18  # décalage de l'angle de la fente d'un cadran au suivant, en °

# --- Languettes de la couronne ---
dial_tab_step = 8  # décalage de l'angle des languettes d'un cadran au suivant
dial_tab_height = 5  # largeur des languettes des cadrans
dial_notch_size = 0.25  # jeu entre l'entaille cadran et la languette

# --- Butée ---
dial_stop_size = (5, 2)  # longueur et largeur de la petite butée oblongue des cadrans
dial_stop_loc = 5  # position de la butée depuis l'extérieur du cadran

# --- Languette intérieure ---
dial_flap_depth = 0.6  # hauteur de la languette pliée vers l'avant, depuis le cadran
dial_flap_fold = 5  # longueur du bout de la languette rabattu vers le centre
dial_flap_gap = 0.3  # retrait de la pliure à chaque bout, pour éviter tout chevauchement
dial_flap_teeth_step = 2.368  # pas des dents du bout de la languette intérieure
dial_flap_teeth_depth = 0.75  # profondeur des dents du bout de la languette intérieure

# === Fixations ===

# --- Rivet ---
rivet_diam = 5  # diamètre de la tige du rivet, et des trous qui la reçoivent
# Longueur du rivet : volet, panneaux, cadrans, jeu et dépassement
rivet_length = (3 + len(dials)) * cardboard_thickness + 2 * bend_radius + 1
rivet_head = 8, 1  # diamètre et épaisseur de la tête du rivet
rivet_head_hole = rivet_head[0] + 1  # diamètre du trou du rabat, pour la tête du rivet

# === Label ===

proposal_font_size = 12  # taille du texte du label
proposal_size = 150, 53  # largeur et hauteur du papier du label
proposal_text_content = "Proposition"  # Contenu du texte par défaut à graver sur le label

# --- Carte graduée ---
card_tick_count = 40 + 1  # nombre de traits de la graduation, répartis sur les 180° du haut
card_tick_length = 5  # longueur des traits, dirigés vers le rivet
card_digit_size = 4.5  # hauteur des chiffres gravés au bout intérieur des traits
card_digit_gap = 1.5  # distance entre le bout intérieur des traits et les chiffres
card_digit_step_from = 21 + 1  # nombre de traits dès lequel un seul chiffre sur 2 est gravé
card_tick_margin = 0  # distance entre le bout extérieur des traits et le bord de la carte

# === Export SVG ===

# --- Feuille de carton ---
export_cardboard_sheet_size = (1000, 700)  # longueur et largeur de la feuille de carton
export_paper_sheet_size = (420, 297)  # longueur et largeur de la feuille de papier
export_margin = 5  # marge entre les pièces et le bord de la feuille, et autour du cadre
export_gap = 4  # écart minimal entre deux pièces

# --- Positionnement des découpes ---
export_rotation_step = 15  # pas des rotations essayées pour ranger chaque pièce, en degrés
export_resolution = 1  # taille des pixels de la grille de rangement

# --- Lignes du SVG : épaisseur, couleur et type de trait (nom d'un `LineType`) ---
export_cut_line = 0.2, "red", "CONTINUOUS"  # découpe
export_fold_line = 0.2, "blue", "ISO_DASH"  # pliage
export_frame_line = 0.3, "gray", "CONTINUOUS"  # cadre autour des découpes
export_engrave_line = 0.1, "green", "CONTINUOUS"  # texte gravé
