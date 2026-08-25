APP_STYLE = """
QMainWindow, QDialog { background: #f5f7fa; color: #172033; }
QWidget { font-size: 13px; color: #172033; }
QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid #dfe4ea; spacing: 8px; padding: 8px; }
QToolBar QToolButton { padding: 8px 12px; border-radius: 7px; }
QToolBar QToolButton:hover { background: #edf3ff; }
QToolBar::separator { background: #dfe4ea; width: 1px; margin: 5px 8px; }
QGroupBox { background: #ffffff; border: 1px solid #dfe4ea; border-radius: 10px; margin-top: 12px; padding: 14px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
QPushButton { background: #ffffff; border: 1px solid #cbd3df; border-radius: 7px; padding: 7px 12px; }
QPushButton:hover { border-color: #4777e6; background: #f3f7ff; }
QPushButton:pressed { background: #e7efff; }
QPushButton:disabled { color: #99a3b3; background: #f1f3f6; border-color: #e1e5eb; }
QPushButton[primary="true"] { color: white; background: #356ae6; border-color: #356ae6; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #2859cc; }
QPushButton[primary="true"]:disabled { color: #99a3b3; background: #e7eaf0; border-color: #d8dde5; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit { background: #ffffff; border: 1px solid #cbd3df; border-radius: 6px; padding: 6px; selection-background-color: #356ae6; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #356ae6; }
QTreeWidget { background: #ffffff; border: 1px solid #dfe4ea; border-radius: 9px; outline: 0; }
QTreeWidget::item { min-height: 34px; padding: 2px; }
QTreeWidget::item:selected { background: #dfe9ff; color: #172033; }
QHeaderView::section { background: #eef1f5; border: 0; border-bottom: 1px solid #d7dde6; padding: 8px; font-weight: 600; }
QStatusBar { background: #ffffff; border-top: 1px solid #dfe4ea; }
QProgressBar { border: 0; background: #e6eaf0; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #356ae6; border-radius: 3px; }
"""
