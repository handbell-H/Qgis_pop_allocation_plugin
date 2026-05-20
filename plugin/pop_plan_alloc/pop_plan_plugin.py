from PyQt5.QtWidgets import QAction


class PopPlanPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None

    def initGui(self):
        self.action = QAction('계획인구 격자배분', self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu('계획인구 격자배분', self.action)

    def unload(self):
        self.iface.removePluginMenu('계획인구 격자배분', self.action)
        self.dialog = None

    def run(self):
        if self.dialog is None:
            from .main_dialog import MainDialog
            self.dialog = MainDialog(self.iface, self.iface.mainWindow())
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
