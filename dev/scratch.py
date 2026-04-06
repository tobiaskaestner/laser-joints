import math
import FreeCAD
import FreeCADGui
import Part
import Sketcher
from PySide6 import QtWidgets, QtCore


# --- constants ---

MATERIAL_THICKNESS = 3.0


def validate_face(obj, face_name):
    face = obj.Shape.getElement(face_name)
    if len(face.Edges) != 4:
        FreeCAD.Console.PrintWarning(f"  not rectangular\n")
        return None
    lengths = sorted(e.Length for e in face.Edges)
    short, long_ = lengths[0], lengths[-1]
    if abs(short - MATERIAL_THICKNESS) > 0.1:
        FreeCAD.Console.PrintWarning(
            f"  short edge {short:.2f} != material_thickness {MATERIAL_THICKNESS}\n"
        )
        return None
    if long_ <= MATERIAL_THICKNESS:
        FreeCAD.Console.PrintWarning(f"  long edge {long_:.2f} too short\n")
        return None
    return face


def find_long_edge(face, obj):
    longest = max(face.Edges, key=lambda e: e.Length)
    inv = obj.Placement.inverse()
    p0 = inv * longest.Vertexes[0].Point
    p1 = inv * longest.Vertexes[1].Point
    direction = (p1 - p0).normalize()
    return longest.Length, p0, direction


def compute_tabs(edge_length, start_point, direction, n_tabs, tab_width, end_tabs):
    while n_tabs > 0 and n_tabs * tab_width > edge_length:
        FreeCAD.Console.PrintWarning(
            f"  {n_tabs} tabs of width {tab_width} don't fit in "
            f"{edge_length:.2f} mm — reducing to {n_tabs - 1}\n"
        )
        n_tabs -= 1

    if n_tabs == 0:
        FreeCAD.Console.PrintWarning("  no tabs fit — aborting\n")
        return []

    if n_tabs == 1:
        t_start = (edge_length - tab_width) / 2.0
        return [(t_start, t_start + tab_width)]

    if end_tabs:
        gap = (edge_length - n_tabs * tab_width) / (n_tabs - 1)
        starts = [i * (tab_width + gap) for i in range(n_tabs)]
    else:
        gap = (edge_length - n_tabs * tab_width) / (n_tabs + 1)
        starts = [gap + i * (tab_width + gap) for i in range(n_tabs)]

    return [(s, s + tab_width) for s in starts]


def create_tab_sketch(obj, face_name, tabs):
    doc = obj.Document
    body = obj.getParentGeoFeatureGroup()
    if body is None:
        FreeCAD.Console.PrintWarning("  object has no parent Body\n")
        return None

    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)

    sketch = doc.addObject("Sketcher::SketchObject", "Sketch_Tabs")
    body.addObject(sketch)
    sketch.AttachmentSupport = [(obj, face_name)]
    sketch.MapMode = "FlatFace"
    doc.recompute()

    # project face edges into sketch as external (construction) geometry
    face = obj.Shape.getElement(face_name)
    FreeCAD.Console.PrintMessage(f"  face has {len(face.Edges)} edges\n")
    FreeCAD.Console.PrintMessage(f"  obj has {len(obj.Shape.Edges)} edges\n")

    matched = []
    for i, shape_edge in enumerate(obj.Shape.Edges):
        for face_edge in face.Edges:
            if shape_edge.isEqual(face_edge):
                ename = f"Edge{i + 1}"
                FreeCAD.Console.PrintMessage(f"  matched {ename}\n")
                matched.append(ename)
                break

    FreeCAD.Console.PrintMessage(f"  matched {len(matched)} edges\n")

    for ename in matched:
        try:
            sketch.addExternal(obj.Name, ename)
            FreeCAD.Console.PrintMessage(f"  addExternal {ename} ok\n")
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"  addExternal {ename} failed: {e}\n")

    doc.recompute()

    # read back projected edges from ExternalGeometry
    # ExternalGeometry is a list of (object, [subname]) tuples
    FreeCAD.Console.PrintMessage(
        f"  ExternalGeometry count: {len(sketch.ExternalGeometry)}\n"
    )

    ext_edges = []
    for ref_obj, ref_subs in sketch.ExternalGeometry:
        for sub in ref_subs:
            edge = ref_obj.Shape.getElement(sub)
            # transform edge vertices into sketch local coords
            inv = sketch.Placement.inverse()
            p0 = inv * edge.Vertexes[0].Point
            p1 = inv * edge.Vertexes[1].Point
            ext_edges.append((p0, p1, edge.Length))
            FreeCAD.Console.PrintMessage(
                f"  ext edge {sub}: {p0} → {p1}  len={edge.Length:.2f}\n"
            )

    # longest projected edge = the 80mm edge
    longest = max(ext_edges, key=lambda e: e[2])
    p0, p1, _ = longest
    p0 = FreeCAD.Vector(p0.x, p0.y, 0)
    p1 = FreeCAD.Vector(p1.x, p1.y, 0)
    direction = (p1 - p0).normalize()
    # outward normal in sketch plane (90° CCW rotation of direction)
    normal = FreeCAD.Vector(-direction.y, direction.x, 0)

    FreeCAD.Console.PrintMessage(f"  projected edge: {p0} → {p1}  dir={direction}\n")

    # draw tab rectangles along the projected edge
    for t_start, t_end in tabs:
        c0 = p0 + direction * t_start
        c1 = p0 + direction * t_end
        c2 = c1 + normal * MATERIAL_THICKNESS
        c3 = c0 + normal * MATERIAL_THICKNESS

        sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(c0.x, c0.y, 0),
                FreeCAD.Vector(c1.x, c1.y, 0),
            )
        )
        sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(c1.x, c1.y, 0),
                FreeCAD.Vector(c2.x, c2.y, 0),
            )
        )
        sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(c2.x, c2.y, 0),
                FreeCAD.Vector(c3.x, c3.y, 0),
            )
        )
        sketch.addGeometry(
            Part.LineSegment(
                FreeCAD.Vector(c3.x, c3.y, 0),
                FreeCAD.Vector(c0.x, c0.y, 0),
            )
        )

    doc.recompute()
    FreeCAD.Console.PrintMessage(
        f"  sketch '{sketch.Label}' created with {len(tabs)} rectangles\n"
    )
    return sketch


def run(tab_width, n_tabs, end_tabs):
    sel = FreeCADGui.Selection.getSelectionEx()
    if not sel:
        FreeCAD.Console.PrintWarning("Nothing selected\n")
        return

    for sel_obj in sel:
        for sub_name in sel_obj.SubElementNames:
            if not sub_name.startswith("Face"):
                continue
            obj = sel_obj.Object
            FreeCAD.Console.PrintMessage(f"\n--- {sub_name} on '{obj.Label}' ---\n")
            face = validate_face(obj, sub_name)
            if face is None:
                continue
            length, start_pt, direction = find_long_edge(face, obj)
            FreeCAD.Console.PrintMessage(
                f"  length={length:.2f}  start={start_pt}  dir={direction}\n"
            )
            tabs = compute_tabs(
                length, start_pt, direction, n_tabs, tab_width, end_tabs
            )
            FreeCAD.Console.PrintMessage(f"  {len(tabs)} tabs computed\n")
            create_tab_sketch(obj, sub_name, tabs)


# --- dialog ---


class TabSlotDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setWindowTitle("Tab & slot parameters")
        self.setMinimumWidth(280)
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QFormLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        self.tab_width = QtWidgets.QDoubleSpinBox()
        self.tab_width.setRange(0.1, 500.0)
        self.tab_width.setDecimals(1)
        self.tab_width.setSuffix(" mm")
        self.tab_width.setValue(12.0)
        layout.addRow("Tab width:", self.tab_width)

        self.n_tabs = QtWidgets.QSpinBox()
        self.n_tabs.setRange(1, 100)
        self.n_tabs.setValue(4)
        layout.addRow("Number of tabs:", self.n_tabs)

        self.end_tabs = QtWidgets.QCheckBox("Tabs at ends")
        self.end_tabs.setChecked(True)
        layout.addRow("", self.end_tabs)

        buttons = QtWidgets.QHBoxLayout()
        self.btn_run = QtWidgets.QPushButton("Apply")
        self.btn_close = QtWidgets.QPushButton("Close")
        buttons.addWidget(self.btn_run)
        buttons.addWidget(self.btn_close)
        layout.addRow(buttons)

        self.btn_run.clicked.connect(self._on_apply)
        self.btn_close.clicked.connect(self.close)

    def _on_apply(self):
        run(
            tab_width=self.tab_width.value(),
            n_tabs=self.n_tabs.value(),
            end_tabs=self.end_tabs.isChecked(),
        )


# --- entry point ---

dlg = TabSlotDialog()
dlg.show()
