# Types des valeurs de `config.yml`, générés par `uv run poe stub`

class _ViewerAnimation:
    dial_duration: int
    step_pause: float
    final_pause: int
    end_pause: int

class _ViewerUi:
    theme: str

class _ViewerBallot:
    votes: tuple[int, ...]
    propositions: tuple[str, ...]
    participants: tuple[int, ...]

class _ViewerPositions:
    booklet_distance: int
    dipsticks_distance: int
    dipsticks_gap: int
    proposals_distance: int
    proposals_gap: int

class _AssemblyGeneral:
    group_label: str

class _AssemblyCut:
    label: str
    color: str

class _AssemblyEngraving:
    label: str
    color: str
    thickness: float

class _MaterialsCardboard:
    thickness: int
    label: str
    color: str

class _MaterialsPaper:
    grammage: int
    label: str
    color: str

class _ConstructionFillet:
    large: float
    light: float

class _ConstructionBend:
    radius: float

class _ConstructionText:
    font: str

class _ConstructionRivets:
    label: str
    color: str
    diam: int
    head_diam: int
    head_thickness: int
    length: float

class _MeritProfileGeneral:
    group_label: str

class _MeritProfileDisplayStand:
    group_label: str
    size: int
    wrap_length: int
    top_arc_margin: int
    window_margin: int

class _MeritProfileStrip:
    right_width: int
    left_width: int
    left_offset: int
    stop: float
    barb: int
    overhang: int
    notch_size: int

class _MeritProfileFoot:
    width: int
    strip: int
    hole_diam: int
    notch_width: int
    notch_height: int
    notch_inset: int

class _MeritProfileWedge:
    width: int
    height: int
    inset: int
    tab_width: int
    tab_depth: int

class _MeritProfileFootText:
    size: float
    offset: int
    template: str
    date_format: str
    spacing: int

class _MeritProfileProposalSlots:
    spacing: int
    height: int
    tail: int

class _MeritProfileDipstickSlots:
    diameter: int
    tail: int

class _MeritProfileDials:
    group_label: str
    labels: tuple[str, ...]
    colors: tuple[str, ...]
    travel: int
    diameter: int
    disc_diameter: int
    tab_step: int
    tab_height: int
    smiley_size: int
    window_width: int
    window_angle: int
    window_margin: int

class _BookletGeneral:
    group_label: str
    size: float
    rivet_inset: int

class _BookletCover:
    group_label: str
    clearance: float
    notch_rib: float

class _BookletPages:
    group_label: str
    animation_angle: int
    smiley_size: float
    smiley_gap: float

class _BookletTabs:
    height: int
    position: int

class _AccessoriesDipsticks:
    group_label: str
    tick_length: float
    digit_size: float
    digit_gap: float
    digit_step_from: int
    ear_length: int
    bottom_depth: int
    notch_width: int

class _AccessoriesProposalSheets:
    group_label: str
    width: int
    height: float
    text_size: int

class _AccessoriesTestBoard:
    group_label: str
    width: int
    height: int
    margin: int
    zigzag_step: int
    zigzag_amplitude: int

class _ExportCardboardSheet:
    enable: bool
    width: int
    height: int
    mirror: bool

class _ExportPaperSheet:
    enable: bool
    width: int
    height: int

class _ExportPdf:
    enable: bool
    line_thickness: float
    label_size: int

class _ExportNesting:
    margin: int
    gap: int

class _ExportPiecesAmount:
    booklets: int
    test_pieces: int

class _ExportCutLine:
    thickness: float
    color: str
    dashes: str

class _ExportFoldLine:
    thickness: float
    color: str
    dashes: str
    gap: int

class _ExportEngraveLine:
    thickness: float
    color: str
    dashes: str

class _ExportEndLine:
    thickness: float
    color: str
    dashes: str
    min_free: int

class _Viewer:
    animation: _ViewerAnimation
    ui: _ViewerUi
    ballot: _ViewerBallot
    positions: _ViewerPositions

class _Assembly:
    general: _AssemblyGeneral
    cut: _AssemblyCut
    engraving: _AssemblyEngraving

class _Materials:
    cardboard: _MaterialsCardboard
    paper: _MaterialsPaper

class _Construction:
    fillet: _ConstructionFillet
    bend: _ConstructionBend
    text: _ConstructionText
    rivets: _ConstructionRivets

class _MeritProfile:
    general: _MeritProfileGeneral
    display_stand: _MeritProfileDisplayStand
    strip: _MeritProfileStrip
    foot: _MeritProfileFoot
    wedge: _MeritProfileWedge
    foot_text: _MeritProfileFootText
    proposal_slots: _MeritProfileProposalSlots
    dipstick_slots: _MeritProfileDipstickSlots
    dials: _MeritProfileDials

class _Booklet:
    general: _BookletGeneral
    cover: _BookletCover
    pages: _BookletPages
    tabs: _BookletTabs

class _Accessories:
    dipsticks: _AccessoriesDipsticks
    proposal_sheets: _AccessoriesProposalSheets
    test_board: _AccessoriesTestBoard

class _Export:
    cardboard_sheet: _ExportCardboardSheet
    paper_sheet: _ExportPaperSheet
    pdf: _ExportPdf
    nesting: _ExportNesting
    pieces_amount: _ExportPiecesAmount
    cut_line: _ExportCutLine
    fold_line: _ExportFoldLine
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
