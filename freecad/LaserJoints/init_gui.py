# SPDX-License-Identifier: LGPL-3.0-or-later
import FreeCAD
import FreeCADGui


class LaserJointsWorkbench(FreeCADGui.Workbench):
    Label = "LaserJoints"
    MenuText = "LaserJoints"
    ToolTip = "Tools for laser-cutter joints and slots"
    Icon = ""

    def Initialize(self):
        self.list = []
        self.appendToolbar("LaserJoints", self.list)
        self.appendMenu("LaserJoints", self.list)

    def Activated(self):
        FreeCAD.Console.PrintMessage("LaserJoints: activated\n")

    def Deactivated(self):
        FreeCAD.Console.PrintMessage("LaserJoints: deactivated\n")

    def GetClassName(self):
        return "Gui::PythonWorkbench"


FreeCADGui.addWorkbench(LaserJointsWorkbench())
FreeCAD.Console.PrintLog("LaserJoints: init_gui.py loaded\n")
