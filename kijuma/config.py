"""
Liste des valeurs utilisées dans le projet.

Unités exprimées en mm, sauf si indiqué.
"""

# === Rendu 3D ===

# --- Affichage ---
viewer_theme = "dark"  # thème du viewer : "light", "dark" ou "browser"

# --- Animation ---
animated_votes = (5, 5, 5, 5, 5)  # participants par mention, de la 1re à la dernière
animated_dial_duration = 2  # durée de chaque déplacement des cadrans
animated_step_pause = 0.5  # pause entre deux étapes de l'animation
animated_final_pause = 2  # pause en position finale, avant le retour des cadrans
animated_end_pause = 2  # toute dernière pause, à la fin de l'animation
animated_page_angle = -90  # course des feuillets du livret, en ° (négatif : vers la gauche)

# --- Plis ---
base_wrap_angle = 180  # angle total des 2 plis du rabat
base_cover_angle = 180  # angle du pli du battant
base_support_angle = 180  # angle du pli de la jambe

# --- Jauge et proposition ---
participants_amount = sum(animated_votes)  # nombre de participants sur la jauge
proposal_text_content = "Proposition"  # Contenu du texte par défaut à graver sur le libellé

# === Global ===

cardboard_thickness = 1  # épaisseur du carton
paper_thickness = 0.3  # épaisseur du papier
fillet = 2.5  # rayon des arrondis des angles
light_fillet = 0.75  # rayon des petits arrondis (rivet, entailles, tenons)
bend_radius = 0.5  # rayon de courbure intérieur des pliages
line_width = 0.4  # largeur des traits de gravure représentés sur le modèle 3D
text_font = "futural"  # police Hershey du texte du libellé

# === Labels et couleurs de l'assemblage ===

cardboard_color = (0.7, 0.7, 0.7)  # couleur (r, g, b) par défaut du carton

# --- Cadrans ---
dials_group_label = "Cadrans"  # label du groupe contenant les cadrans
dial_cardboard_label = "Carton"  # label du carton des cadrans, de la couleur de chacun
dial_engraving = "Gravure", (0.15, 0.15, 0.15)  # label et couleur de la gravure
dials = (  # label et couleur de chaque cadran, de l'arrière à l'avant
    ("Excellent", (0.0, 0.4, 0.1)),
    ("Bien", (0.5, 0.8, 0.3)),
    ("Passable", (1.0, 0.9, 0.1)),
    ("Mauvais", (1.0, 0.55, 0.0)),
    ("À rejeter", (0.85, 0.1, 0.1)),
)

# --- Proposition ---
proposal_group_label = "Proposition"
proposal_sheet = "Papier", (0.96, 0.94, 0.86)  # texte et couleur (blanc cassé) du libellé
proposal_text = "Texte", (0.15, 0.15, 0.15)  # contenu du texte du libellé et sa couleur

# --- Jauge ---
card_group_label = "Jauge"  # label du groupe de la jauge
card = "Papier", (0.96, 0.94, 0.86)  # label et couleur du papier de la jauge
card_ticks = "Graduations", (0.15, 0.15, 0.15)  # label et couleur des traits gravés

# --- Livret ---
booklet_group_label = "Livret"  # label du groupe du livret
booklet_cover_group_label = "Couverture"  # label du groupe de la couverture
booklet_cover = "Carton", cardboard_color  # label et couleur du carton de la couverture
booklet_smileys = "Smileys", (0.15, 0.15, 0.15)  # label et couleur des smileys gravés
booklet_pages_group_label = "Feuillets"  # label du groupe des feuillets du livret
booklet_rivet = "Rivet", (0.3, 0.3, 0.3)  # label et couleur du rivet du livret

# --- Autre ---
assembly_label = "Kijuma"
merit_profile_label = "Profil de mérite"  # label du groupe du présentoir, des cadrans, etc.
base_group_label = "Présentoir"  # label du groupe du présentoir
base = "Carton", cardboard_color  # label et couleur du carton du présentoir
rivet = "Rivet", (0.3, 0.3, 0.3)  # label et couleur du rivet

# === Présentoir ===

# --- Panneaux et fenêtre ---
base_size = 210  # largeur et hauteur du présentoir
base_view_width = 10  # largeur de la fenêtre en arc de cercle

# --- Tenons (fixation traversant le carton via une fenêtre) ---
base_right_strip_width = 20  # largeur de la base du tenon droit
base_left_strip_width = 20  # largeur du tenon du rabat, le long de la découpe à 45°
base_strip_stop = 2.5  # largeur des butées des tenons, de part et d'autre du bec
base_strip_clearance = 0  # jeu entre le bec des tenons et des fenêtres

# --- Jambe (arrière) ---
base_support_height = 50  # largeur de la jambe, entre ses bords haut et bas
base_support_length = 150  # longueur horizontale de la jambe, depuis le panneau arrière
base_support_tilt = 20  # inclinaison de la jambe

# --- Battant (replié sur la face avant, côté droit) ---
base_cover_disc_diam = 91  # diamètre du disque denté
teeth_count = 120  # nombre de crans sur 180° (disque denté et cadrans)
teeth_depth = 0.54  # profondeur des dents (disque denté et cadrans)

# --- Rabat (contourne la tranche droite, recouvre le battant) ---
base_wrap_length = 180  # longueur du rabat replié sur la face avant, après la tranche
base_wrap_chamfer = 18  # côté du chanfrein à 45° du coin haut gauche du rabat
base_wrap_slot_width = 2  # largeur des fentes verticales et circulaires (arrondis exclus)
base_wrap_slot_spacing = 110  # écart entre les fentes verticales
base_wrap_slot_v_height = 50  # hauteur du centre des fentes verticales en partant du bas
base_wrap_slot_v_radius = 10  # rayon des arcs des bouts des fentes verticales
base_wrap_slot_arc_diam = 60  # diamètre de la fente circulaire
base_wrap_slot_arc_angle = 200  # angle de la fente circulaire

# === Cadran ===

# --- Disque et fente ---
dial_disc_diam = base_size * 0.5  # diamètre du disque central
dial_diam = base_size - 5  # diamètre extérieur du cadran
dial_slot_width = 3  # largeur de la fente en arc de cercle
dial_slot_step = 18  # décalage de l'angle de la fente d'un cadran au suivant, en °

# --- Onglets ---
dial_tab_step = 7.4  # décalage de l'angle des onglets d'un cadran au suivant
dial_tab_height = 5  # largeur des onglets des cadrans
dial_smiley_size = 5  # diamètre du cercle des smileys gravés sur les onglets
dial_notch_size = 0.25  # jeu horizontal entre l'entaille cadran et l'onglet

# --- Butée (petite excroissance oblongue à droite des cadrans) ---
dial_stop_size = (5, 2)  # longueur et largeur de la butée
dial_stop_loc = 8  # position de la butée depuis l'extérieur du cadran

# --- Cliquets ---
dial_pawl_depth = 0.6  # hauteur du cliquet plié vers l'avant, depuis le cadran
dial_pawl_fold = 5  # longueur du bout du cliquet rabattu vers le centre
dial_pawl_gap = 0.3  # retrait du pli à chaque bout (pour éviter les chevauchements)

# === Fixations ===

# --- Rivet ---
rivet_diam = 5  # diamètre de la tige du rivet, et des trous qui la reçoivent
rivet_length = 10  # espace entre les 2 têtes du rivet
rivet_head = 8, 1  # diamètre et épaisseur de la tête du rivet

# === Livret ===

booklet_size = 60  # largeur et hauteur des couvertures et des pages
booklet_distance = 30  # écart entre le bord droit du présentoir et le bord gauche du livret
booklet_notch_height = 5  # hauteur de l'encoche des couvertures, en haut à droite
booklet_notch_inset = 20  # largeur de l'encoche : celle du livret, moins cette valeur
booklet_smiley_size = 6  # diamètre du cercle des smileys, sous les onglets
booklet_smiley_gap = 2  # écart entre le bas de l'encoche et le haut des smileys
booklet_clearance = 0.5  # jeu entre la couverture et les feuillets, de chaque côté
booklet_rivet_inset = 10  # distance du rivet à chaque bord du coin haut gauche

# === Papier de proposition ===

proposal_size = 150, 53  # largeur et hauteur du papier de la proposition
proposal_text_size = 12  # taille du texte de la proposition

# === Jauge ===

card_tick_length = 5  # longueur des petits traits
card_digit_size = 4.5  # hauteur des chiffres
card_digit_gap = 1.5  # distance entre le bout intérieur des traits et les chiffres
card_digit_step_from = 21  # nombre de participants dès lequel un chiffre sur 2 est gravé
card_tick_margin = 0  # distance entre le bout extérieur des traits et le bord de la jauge
card_ear_length = 3  # avancée des excroissances, de part et d'autre de la jauge

# === Export SVG ===

# --- Feuille de carton ---
export_cardboard_sheet_size = (1000, 700)  # longueur et largeur de la feuille de carton
export_paper_sheet_size = (700, 500)  # longueur et largeur de la feuille de papier
export_booklets_amount = 1  # nombre d'exemplaires du livret exportés
export_margin = 5  # marge entre les pièces et le bord de la feuille, et autour du cadre
export_gap = 4  # écart minimal entre deux pièces

# --- Positionnement des découpes ---
export_rotation_step = 15  # pas des rotations essayées pour ranger chaque pièce, en degrés
export_resolution = 1  # taille des pixels de la grille de rangement

# --- Lignes du SVG : épaisseur, couleur et type de trait (nom d'un `LineType`) ---
export_cut_line = 0.5, "red", "CONTINUOUS"  # découpe
export_fold_line = 0.5, "blue", "ISO_DASH"  # pliage
export_frame_line = 0.5, "gray", "CONTINUOUS"  # cadre autour des découpes
export_engrave_line = 0.5, "green", "CONTINUOUS"  # texte gravé
