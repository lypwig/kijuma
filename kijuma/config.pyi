# Types des valeurs de `config.yml`, générés par `uv run poe stub`

viewer_theme: str
animated_dial_duration: int
animated_step_pause: float
animated_final_pause: int
animated_end_pause: int
animated_page_angle: int
animated_votes: tuple[int, ...]
proposal_text_content: tuple[str, ...]
proposal_group_label: str
proposal_size: tuple[int, float]
proposal_text_size: int
proposal_floor_distance: int
proposal_floor_gap: int
export_sheets: tuple[str, ...]
export_booklets_amount: int
export_test_pieces_amount: int
export_cardboard_sheet_size: tuple[int, int]
export_paper_sheet_size: tuple[int, int]
export_cardboard_mirror: bool
export_margin: int
export_gap: int
export_end_line_min_free: int
export_pdf_line_width: float
export_pdf_label_size: int
export_cut_line: tuple[float, str, str]
export_fold_line: tuple[float, str, str]
export_fold_gap: int
export_engrave_line: tuple[float, str, str]
export_end_line: tuple[float, str, str]
cardboard_thickness: int
cardboard_label: str
cardboard_color: str
paper_weight: int
paper_label: str
paper_color: str
fillet: float
light_fillet: float
bend_radius: float
line_width: float
text_font: str
engraving_label: str
engraving_color: str
cut_line_label: str
cut_line_color: str
rivet_label: str
rivet_color: str
rivet_diam: int
rivet_head: tuple[int, int]
rivet_length: float
dials_group_label: str
dials_labels: tuple[str, ...]
dials_colors: tuple[str, ...]
booklet_group_label: str
booklet_cover_group_label: str
booklet_pages_group_label: str
booklet_size: float
booklet_distance: int
booklet_tab_depth: int
booklet_notch_inset: int
booklet_notch_rib: float
booklet_smiley_size: float
booklet_smiley_gap: float
booklet_clearance: float
booklet_rivet_inset: int
assembly_label: str
merit_profile_label: str
base_group_label: str
base_size: int
base_top_arc_margin: int
base_foot_text: str
base_foot_text_size: float
base_foot_text_spacing: int
base_foot_text_offset: int
base_foot_date_format: str
base_right_strip_width: int
base_left_strip_width: int
base_strip_stop: float
base_strip_barb: int
base_strip_overhang: int
base_foot_strip: int
base_foot_width: int
base_foot_hole_diam: int
base_foot_notch_width: int
base_foot_notch_height: int
base_foot_notch_inset: int
base_wedge_width: int
base_wedge_height: int
base_wedge_tab_width: int
base_wedge_tab_depth: int
base_wedge_inset: int
base_wedge_slit: int
base_wrap_length: int
base_wrap_slot_spacing: int
base_wrap_slot_v_height: int
base_wrap_slot_v_tail: int
base_wrap_slot_arc_diam: int
base_wrap_slot_arc_tail: int
base_wrap_slot_arc_angle: int
card_group_label: str
card_tick_length: float
card_digit_size: float
card_digit_gap: float
card_digit_step_from: int
card_ear_length: int
card_bottom_depth: int
card_notch_width: int
card_participants: tuple[int, ...]
card_floor_distance: int
card_floor_gap: int
dial_travel: int
dial_diam: int
dial_disc_diam: int
dial_window_width: int
dial_window_angle: int
dial_window_margin: int
dial_tab_step: int
dial_tab_height: int
dial_smiley_size: int
dial_notch_size: float
test_piece_label: str
test_piece_size: tuple[int, int]
test_piece_margin: int
test_piece_zigzag_step: int
test_piece_zigzag_amplitude: int

def compute(overrides: dict[str, object]) -> dict[str, object]: ...
