# Types des valeurs de `config.yml`, générés par `uv run poe stub`

class _ViewerAnimation:
    dial_duration: float
    step_pause: float
    final_pause: float
    end_pause: float
    votes: tuple[int, ...]
    booklet_pages_travel_angle: float

class _ViewerUi:
    theme: str

class _AssemblyGeneral:
    group_label: str

class _AssemblyCut:
    label: str
    color: str

class _AssemblyEngraving:
    label: str
    color: str

class _AssemblyPositions:
    x_gap: float
    y_gap: float

class _MaterialsCardboard:
    thickness: float
    width: float
    height: float
    label: str
    color: str

class _MaterialsPaper:
    grammage: float
    width: float
    height: float
    label: str
    color: str

class _MaterialsColoredPaper:
    width: float
    height: float
    mentions: tuple[dict[str, str], ...]

class _MaterialsRivets:
    label: str
    color: str
    diam: float
    head_diam: float
    head_thickness: float

class _ConstructionFillet:
    large: float
    light: float

class _ConstructionBend:
    radius: float

class _MeritProfileGeneral:
    group_label: str
    amount: int
    rivet_length: float

class _MeritProfileDisplayStand:
    group_label: str
    width: float
    window_margin: float

class _MeritProfileFoot:
    width: float
    tab_width: float
    tab_depth: float
    x: float
    y: float

class _MeritProfileWedge:
    width: float
    height: float
    inset: float
    angle: float
    notch_position: float

class _MeritProfileFlap:
    width: float
    height: float
    angle: float
    y: float
    hole_diameter: float
    hole_distance: float

class _MeritProfileDials:
    group_label: str
    travel: float
    diameter: float
    disc_diameter: float
    cut_angle: float
    tab_height: float
    smiley_size: float
    outer_angle: float
    window_width: float
    window_angle: float
    window_margin: float

class _MeritProfileBackdrop:
    group_label: str
    slot_margin: float

class _MeritProfileStrip:
    right_width: float
    stop: float
    barb: float
    overhang: float
    notch_play: float
    corner_window: float
    corner_play: float
    corner_gap: float

class _MeritProfileBackText:
    size: float
    y: float
    template: str
    date_format: str
    spacing: float

class _MeritProfileProposalSlots:
    gap: float
    y: float
    width: float
    arc_width: float
    arc_offset: float

class _MeritProfileDipstickSlots:
    diameter: float
    tail: float

class _BookletGeneral:
    group_label: str
    amount: int
    width: float
    height: float
    rivet_inset: float
    rivet_length: float

class _BookletCover:
    group_label: str
    notch_rib: float

class _BookletPages:
    group_label: str
    smiley_size: float
    smiley_gap: float

class _BookletTabs:
    height: float
    position: float

class _AccessoriesGeneral:
    group_label: str

class _AccessoriesDipsticks:
    group_label: str
    floor_group_label: str
    participants: tuple[int, ...]
    ear_length: float
    bottom_depth: float
    notch_width: float
    tick_length: float
    digit_size: float
    digit_gap: float
    digit_step_from: int

class _AccessoriesProposalSheets:
    group_label: str
    floor_group_label: str
    propositions: tuple[str, ...]
    width: float
    height: float
    text_size: float
    corner_size: float

class _AccessoriesTestBoard:
    group_label: str
    amount: int
    width: float
    height: float
    margin: float
    fold_gap: float
    fold_angle: float
    zigzag_step: float
    zigzag_amplitude: float

class _ExportCardboardSheet:
    enable: bool
    mirror: bool

class _ExportPaperSheet:
    enable: bool
    by_color: bool
    double_sided: bool

class _ExportPdf:
    enable: bool
    line_thickness: float
    label_size: float

class _ExportNesting:
    margin: float
    gap: float

class _ExportLines:
    thickness: float
    dashes: str

class _ExportCutLine:
    color: str

class _ExportValleyLine:
    color: str
    gap: float

class _ExportMountainLine:
    color: str
    dashes: str
    gap: float

class _ExportEngraveLine:
    color: str

class _ExportEndLine:
    color: str
    min_free: float

class _Viewer:
    animation: _ViewerAnimation
    ui: _ViewerUi

class _Assembly:
    general: _AssemblyGeneral
    cut: _AssemblyCut
    engraving: _AssemblyEngraving
    positions: _AssemblyPositions

class _Materials:
    cardboard: _MaterialsCardboard
    paper: _MaterialsPaper
    colored_paper: _MaterialsColoredPaper
    rivets: _MaterialsRivets

class _Construction:
    fillet: _ConstructionFillet
    bend: _ConstructionBend

class _MeritProfile:
    general: _MeritProfileGeneral
    display_stand: _MeritProfileDisplayStand
    foot: _MeritProfileFoot
    wedge: _MeritProfileWedge
    flap: _MeritProfileFlap
    dials: _MeritProfileDials
    backdrop: _MeritProfileBackdrop
    strip: _MeritProfileStrip
    back_text: _MeritProfileBackText
    proposal_slots: _MeritProfileProposalSlots
    dipstick_slots: _MeritProfileDipstickSlots

class _Booklet:
    general: _BookletGeneral
    cover: _BookletCover
    pages: _BookletPages
    tabs: _BookletTabs

class _Accessories:
    general: _AccessoriesGeneral
    dipsticks: _AccessoriesDipsticks
    proposal_sheets: _AccessoriesProposalSheets
    test_board: _AccessoriesTestBoard

class _Export:
    cardboard_sheet: _ExportCardboardSheet
    paper_sheet: _ExportPaperSheet
    pdf: _ExportPdf
    nesting: _ExportNesting
    lines: _ExportLines
    cut_line: _ExportCutLine
    valley_line: _ExportValleyLine
    mountain_line: _ExportMountainLine
    engrave_line: _ExportEngraveLine
    end_line: _ExportEndLine

viewer: _Viewer
assembly: _Assembly
materials: _Materials
construction: _Construction
merit_profile: _MeritProfile
booklet: _Booklet
accessories: _Accessories
export: _Export

def compute(overrides: dict[str, object]) -> dict[str, object]: ...
def apply(values: dict[str, object]) -> None: ...
def current() -> dict[str, object]: ...
