# Types des valeurs de `config.yml`, générés par `uv run poe stub`

class _ViewerAnimation:
    dial_duration: int
    step_pause: float
    final_pause: int
    end_pause: int
    votes: tuple[int, ...]
    booklet_pages_travel_angle: int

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
    x_gap: int
    y_gap: int

class _MaterialsCardboard:
    thickness: int
    label: str
    color: str

class _MaterialsPaper:
    grammage: int
    label: str
    color: str

class _MaterialsColoredPaper:
    labels: tuple[str, ...]
    colors: tuple[str, ...]
    sizes: tuple[dict[str, int], ...]

class _MaterialsRivets:
    label: str
    color: str
    diam: int
    head_diam: int
    head_thickness: int

class _ConstructionFillet:
    large: float
    light: float

class _ConstructionBend:
    radius: float

class _MeritProfileGeneral:
    group_label: str
    amount: int
    rivet_length: int

class _MeritProfileDisplayStand:
    group_label: str
    width: int
    window_margin: int

class _MeritProfileFoot:
    width: int
    tab_width: int
    tab_depth: int
    x: int
    y: int

class _MeritProfileWedge:
    width: int
    height: int
    inset: int
    angle: int
    notch_position: int

class _MeritProfileDials:
    group_label: str
    travel: int
    diameter: int
    disc_diameter: int
    cut_angle: int
    tab_height: int
    smiley_size: int
    outer_angle: int
    window_width: int
    window_angle: int
    window_margin: int

class _MeritProfileBackdrop:
    group_label: str
    slot_margin: int

class _MeritProfileStrip:
    right_width: int
    left_width: int
    left_offset: int
    stop: float
    barb: int
    overhang: int
    notch_size: int
    corner_window: int
    corner_play: int
    corner_gap: int

class _MeritProfileBackText:
    size: int
    height: int
    template: str
    date_format: str
    spacing: int

class _MeritProfileProposalSlots:
    spacing: int
    y: int
    width: int
    arc_width: int
    arc_offset: int

class _MeritProfileDipstickSlots:
    diameter: int
    tail: int

class _BookletGeneral:
    group_label: str
    amount: int
    width: int
    height: int
    rivet_inset: float
    rivet_length: int

class _BookletCover:
    group_label: str
    notch_rib: int

class _BookletPages:
    group_label: str
    smiley_size: int
    smiley_gap: int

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
    bottom_depth: int
    notch_width: int
    tick_length: float
    digit_size: float
    digit_gap: float
    digit_step_from: int

class _AccessoriesProposalSheets:
    group_label: str
    floor_group_label: str
    propositions: tuple[str, ...]
    width: int
    height: float
    text_size: int
    corner_size: int

class _AccessoriesTestBoard:
    group_label: str
    amount: int
    width: int
    height: int
    margin: int
    fold_gap: int
    fold_angle: int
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
    by_color: bool
    double_sided: bool

class _ExportPdf:
    enable: bool
    line_thickness: float
    label_size: int

class _ExportNesting:
    margin: int
    gap: int

class _ExportCutLine:
    thickness: float
    color: str
    dashes: str

class _ExportValleyLine:
    thickness: float
    color: str
    dashes: str
    gap: int

class _ExportMountainLine:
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
