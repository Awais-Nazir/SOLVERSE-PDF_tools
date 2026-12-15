"""Solverse desktop editor."""
from dataclasses import replace
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QSize, QThread, Signal, QSettings
from PySide6.QtGui import QIcon, QPixmap, QImage, QShortcut, QTransform
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QAbstractItemView, QHBoxLayout, QVBoxLayout, QFileDialog,
    QMessageBox, QLineEdit, QSpinBox, QDoubleSpinBox, QCheckBox, QDialog,
    QButtonGroup, QStackedWidget,
)
from documents import check_sources, export, pages_for, render, select_pages
from version import VERSION, APP_NAME

TOOLS = {
    "organize": ("Organize & merge", "Drag pages into order or double-click a page to preview it.", "Save PDF"),
    "extract": ("Extract pages", "Enter page numbers below, or select thumbnails with Ctrl or Shift.", "Extract PDF"),
    "split": ("Split PDF", "Save consecutive groups of pages in a new folder.", "Split PDF"),
    "compress": ("Compress PDF", "Choose a file size limit. Your originals stay untouched.", "Compress PDF"),
    "upload": ("Prepare for upload", "Combine PDFs and photos into one file under your upload limit.", "Save for upload"),
    "images": ("Export images", "Save each page as a numbered PNG in a new folder.", "Export PNGs"),
}
LOGO = str(Path(__file__).with_name("logo.png"))
ROLE = Qt.ItemDataRole.UserRole


def theme(dark):
    bg, panel, fg, muted, line, selected = (
        ("#16171d", "#23252c", "#fafafb", "#bec0cd", "#41434e", "#59232d") if dark else
        ("#f4f5f8", "#ffffff", "#1c1e28", "#626777", "#dfe1e8", "#ffe7e9"))
    return f"""
    QWidget {{font: 10.5pt 'Segoe UI'; color:{fg};}}
    QLabel,QCheckBox {{background:transparent}}
    QCheckBox::indicator {{border:1px solid {muted};border-radius:4px;background:{panel};width:15px;height:15px}}
    QCheckBox::indicator:checked {{background:#d41b34;border:2px solid {fg}}}
    QMainWindow,QDialog,QMessageBox {{background:{panel}}}
    #work, QListWidget {{background:{bg}; border:none}}
    #side {{background:#181921}}
    #side QLabel {{color:#bfc1cf}}
    #side #brand {{font:bold 15pt 'Segoe UI';color:white}}
    #side QPushButton {{text-align:left; color:#dedee7; padding:12px; border:none;background:transparent}}
    #side QPushButton:hover {{background:#292b35}}
    #side QPushButton:checked {{background:#383943;color:white;font-weight:600;border-left:3px solid #ff5363}}
    #title {{font: bold 19pt 'Segoe UI'}}
    #muted {{color:{muted}}}
    #foot {{border-top:1px solid {line};background:{panel}}}
    QPushButton,QLineEdit,QSpinBox,QDoubleSpinBox,QComboBox {{
        border:1px solid {line};background:{panel};border-radius:7px;padding:8px 11px}}
    QPushButton {{font-weight:600}}
    QPushButton:hover,QPushButton:focus,QLineEdit:focus {{border-color:#e43849}}
    QPushButton:disabled {{color:{muted}}}
    #primary {{background:#d41b34;color:white;border:none;padding:11px 20px}}
    #primary:hover {{background:#b21229}}
    #primary:disabled {{background:#858793}}
    QListWidget::item {{border:1px solid {line};border-radius:9px;background:{panel};padding:7px;}}
    QListWidget::item:hover {{border-color:#e43849}}
    QListWidget::item:selected {{background:{selected};color:{fg};border:2px solid #dc253d}}
    QComboBox QAbstractItemView,QToolTip {{background:{panel};color:{fg}}}
    """


def row(layout):
    sub = QHBoxLayout()
    sub.setSpacing(9)
    layout.addLayout(sub)
    return sub


def label(layout, text, name="muted"):
    obj = QLabel(text)
    obj.setTextFormat(Qt.PlainText)
    obj.setObjectName(name)
    layout.addWidget(obj)
    return obj


def button(layout, text, action, name=""):
    obj = QPushButton(text)
    obj.setObjectName(name)
    obj.setCursor(Qt.PointingHandCursor)
    obj.clicked.connect(lambda: action())
    layout.addWidget(obj)
    return obj


class Task(QThread):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(str)

    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(self.progress.emit))
        except Exception as exc:
            self.error.emit(str(exc) or "This file may be damaged or locked.")


class Grid(QListWidget):
    dropped = Signal(list)
    moving = Signal()

    def __init__(self):
        super().__init__()
        self.setViewMode(QListWidget.IconMode)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Snap)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setIconSize(QSize(145, 165))
        self.setSpacing(8)
        self.setWordWrap(False)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self.dropped.emit([u.toLocalFile() for u in event.mimeData().urls()])
            event.acceptProposedAction()
            return
        # Icon mode otherwise moves coordinates without changing export order.
        index = self.indexAt(event.position().toPoint()).row()
        if index < 0:
            index = self.count()
        indices = sorted(self.row(item) for item in self.selectedItems())
        self.moving.emit()
        index -= sum(i < index for i in indices)
        for item in [self.takeItem(i) for i in reversed(indices)]:
            self.insertItem(index, item)
            item.setSelected(True)
        event.ignore()
        self.reflow()

    def reflow(self):
        for i in range(self.count()):
            item = self.item(i)
            page = item.data(ROLE)
            stem = page.path.stem
            item.setText(f"{i+1}   {stem[:14]}" + ("…" if len(stem)>14 else ""))
            item.setToolTip(f"{page.path.name} · Page {page.index+1}")
        self.doItemsLayout()


class Studio(QMainWindow):
    def __init__(self, mode="organize"):
        super().__init__()
        self.settings = QSettings("Solverse", "PDF Tools")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(LOGO))
        self.resize(1010, 760)
        self.setAcceptDrops(True)
        self.setMinimumHeight(550)
        self.busy = False
        self.history = []
        self.future = []
        self.icons = {}
        self.root = QWidget()
        self.setCentralWidget(self.root)
        outer = QHBoxLayout(self.root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QWidget(objectName="side")
        side.setFixedWidth(210)
        outer.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(16, 25, 16, 20)
        nav.setSpacing(6)
        brand = row(nav)
        label(brand, "").setPixmap(QPixmap(LOGO).scaledToWidth(34, Qt.SmoothTransformation))
        label(brand, "Solverse", "brand")
        brand.addStretch()
        nav.addSpacing(28)
        label(nav, "   PDF TOOLS")
        nav.addSpacing(6)
        self.group = QButtonGroup(self)
        self.links = {}
        for key, (title, *_) in TOOLS.items():
            b = button(nav, title.replace("&", "&&"), lambda k=key: self.switch(k))
            b.setCheckable(True)
            self.group.addButton(b)
            self.links[key] = b
        nav.addStretch()
        self.dark = button(nav, "", self.toggle)
        label(nav, f"   Offline   ·   v{VERSION}")
        body = QVBoxLayout()
        body.setSpacing(0)
        outer.addLayout(body, 1)
        head = QVBoxLayout()
        head.setContentsMargins(26, 23, 26, 18)
        head.setSpacing(9)
        body.addLayout(head)
        top = row(head)
        self.title = label(top, "", "title")
        top.addStretch()
        button(top, "＋  Add files", self.choose)
        self.hint = label(head, "")
        head.addSpacing(8)
        actions = row(head)
        self.undo = button(actions, "Undo", lambda: self.restore(self.history, self.future))
        self.redo = button(actions, "Redo", lambda: self.restore(self.future, self.history))
        self.rotate = button(actions, "Rotate 90°", lambda: self.edit(True))
        self.remove = button(actions, "Remove", self.edit)
        actions.addStretch()
        self.clear = button(actions, "Clear all", self.reset)
        self.work = QStackedWidget(objectName="work")
        body.addWidget(self.work, 1)
        empty = QWidget()
        area = QVBoxLayout(empty)
        area.setAlignment(Qt.AlignCenter)
        area.setSpacing(15)
        label(area, "Drop PDFs or photos here", "title").setAlignment(Qt.AlignCenter)
        label(area, "PDF, JPG, PNG, WebP or BMP   •   Processed on this PC").setAlignment(Qt.AlignCenter)
        pick = row(area)
        pick.addStretch()
        button(pick, "Choose files", self.choose, "primary")
        pick.addStretch()
        self.work.addWidget(empty)
        self.grid = Grid()
        self.work.addWidget(self.grid)
        self.grid.itemSelectionChanged.connect(self.refresh)
        self.grid.itemDoubleClicked.connect(self.preview)
        self.grid.dropped.connect(self.add)
        self.grid.moving.connect(self.record)
        footer = QWidget(objectName="foot")
        body.addWidget(footer)
        foot = QVBoxLayout(footer)
        foot.setContentsMargins(24, 16, 24, 18)
        foot.setSpacing(12)
        inputs = row(foot)
        self.options = label(inputs, "")
        self.ranges = QLineEdit(placeholderText="All pages or e.g. 1, 3-6, 9")
        self.chunk = QSpinBox(minimum=1, maximum=100000)
        self.limit = QDoubleSpinBox(minimum=0.01, maximum=9999, suffix=" MB")
        self.limit.setValue(4)
        self.limit.setSingleStep(0.5)
        self.flatten = QCheckBox("Allow image-only PDF (loses text selection and links)")
        for obj in [self.ranges, self.chunk, self.limit, self.flatten]:
            inputs.addWidget(obj)
        inputs.addStretch()
        bottom = row(foot)
        self.status = label(bottom, "")
        bottom.addStretch()
        self.save = button(bottom, "", self.save_as, "primary")
        for shortcut, fn in [("Ctrl+O", self.choose), ("Ctrl+S", self.save.click),
                             ("Ctrl+Z", self.undo.click), ("Ctrl+Y", self.redo.click),
                             ("Ctrl+R", self.rotate.click)]:
            QShortcut(shortcut, self, activated=fn)
        delete = QShortcut("Delete", self.grid, activated=self.remove.click)
        delete.setContext(Qt.WidgetShortcut)
        self.apply_theme()
        self.switch(mode)

    def apply_theme(self):
        dark = self.settings.value("dark", False, type=bool)
        self.setStyleSheet(theme(dark))
        self.dark.setText("Light mode" if dark else "Dark mode")

    def toggle(self):
        self.settings.setValue("dark", not self.settings.value("dark", False, type=bool))
        self.apply_theme()

    def switch(self, mode):
        self.mode = mode
        self.links[mode].setChecked(True)
        title, hint, caption = TOOLS[mode]
        self.title.setText(title)
        self.hint.setText(hint)
        self.save.setText(caption)
        fit = mode in ("compress", "upload")
        self.ranges.setVisible(mode == "extract")
        self.chunk.setVisible(mode == "split")
        self.limit.setVisible(fit)
        self.flatten.setVisible(fit)
        self.options.setText("Target" if fit else {"split":"Pages per file", "extract":"Pages"}.get(mode,""))
        self.options.setVisible(fit or mode in ("split", "extract"))
        self.refresh()

    def items(self):
        return [self.grid.item(i) for i in range(self.grid.count())]

    def pages(self):
        return [item.data(ROLE) for item in self.items()]

    def refresh(self):
        n = self.grid.count()
        count = len(self.grid.selectedItems())
        self.work.setCurrentIndex(int(bool(n)))
        self.save.setEnabled(bool(n))
        self.clear.setEnabled(bool(n))
        self.remove.setEnabled(bool(count))
        self.rotate.setEnabled(bool(count))
        self.undo.setEnabled(bool(self.history))
        self.redo.setEnabled(bool(self.future))
        self.status.setText(f"{n} pages   ·   {count} selected" if n else "No files added")

    def record(self):
        self.history = self.history[-19:] + [self.pages()]
        self.future.clear()
        used = {(page.digest, page.index) for group in self.history for page in group}
        self.icons = {key: icon for key, icon in self.icons.items() if key in used}
        self.ranges.clear()
        self.refresh()

    def restore(self, stack, other):
        other.append(self.pages())
        self.grid.clear()
        self.ranges.clear()
        self.populate(stack.pop())

    def reset(self):
        self.record()
        self.grid.clear()
        self.refresh()

    def edit(self, rotate=False):
        self.record()
        for item in self.grid.selectedItems():
            if rotate:
                p = item.data(ROLE)
                item.setData(ROLE, replace(p, rotation=(p.rotation+90)%360))
                item.setIcon(self.icon(item.data(ROLE)))
            else:
                self.grid.takeItem(self.grid.row(item))
        self.grid.reflow()
        self.refresh()

    def icon(self, page):
        return QIcon(QPixmap.fromImage(self.icons[(page.digest, page.index)]).transformed(
            QTransform().rotate(page.rotation)))

    def populate(self, pages):
        for page in pages:
            item = QListWidgetItem(self.icon(page), "")
            item.setData(ROLE, page)
            item.setSizeHint(QSize(171, 219))
            self.grid.addItem(item)
        self.grid.reflow()
        self.refresh()

    def dragEnterEvent(self, event):
        if not self.busy and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add([u.toLocalFile() for u in event.mimeData().urls()])

    def choose(self):
        self.add(QFileDialog.getOpenFileNames(self, "Add files", "",
            "Documents (*.pdf *.jpeg *.jpg *.png *.webp *.bmp)")[0])

    def start(self, job, success):
        if self.busy:
            return
        self.busy = True
        self.root.setEnabled(False)
        self.task = Task(job, self)
        self.task.progress.connect(self.status.setText)
        self.task.done.connect(success)
        self.task.error.connect(self.failed)
        self.task.finished.connect(self.finish)
        self.task.start()

    def finish(self):
        self.busy = False
        self.root.setEnabled(True)
        self.refresh()
        self.task.deleteLater()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()

    def failed(self, message):
        QMessageBox.warning(self, APP_NAME, message)

    def add(self, paths):
        if not paths:
            return

        def load(progress):
            pages, icons = [], {}
            for path in paths:
                progress("Opening " + Path(path).name[:36])
                for page in pages_for(path):
                    image = render(page)
                    icons[(page.digest, page.index)] = QImage(
                        image.tobytes(), image.width, image.height, image.width*3,
                        QImage.Format_RGB888).copy()
                    pages.append(page)
            check_sources(pages)
            return pages, icons

        self.start(load, self.loaded)

    def loaded(self, result):
        pages, icons = result
        self.flatten.setChecked(False)
        self.record()
        self.icons.update(icons)
        self.populate(pages)

    def preview(self, item):
        page = item.data(ROLE)
        try:
            check_sources([page])
            im = render(page, 1550)
            dialog = QDialog(self)
            dialog.setWindowTitle(item.toolTip())
            bounds = self.screen().availableGeometry().size() * 0.82
            pix = QPixmap.fromImage(QImage(im.tobytes(), im.width, im.height,
                                          im.width*3, QImage.Format_RGB888))
            label(QVBoxLayout(dialog), "").setPixmap(pix.scaled(bounds, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            dialog.exec()
        except Exception as exc:
            self.failed(str(exc))

    def save_as(self):
        pages = self.pages()
        mode = self.mode
        if mode == "extract":
            try:
                if self.ranges.text().strip():
                    pages = select_pages(pages, self.ranges.text())
                else:
                    pages = [i.data(ROLE) for i in self.items() if i.isSelected()] or pages
            except ValueError as exc:
                return self.failed(str(exc))
        multi = mode in ("split", "images")
        base = pages[0].path
        suggestion = base.parent / (base.stem + "-" + mode + ("" if multi else ".pdf"))
        name = QFileDialog.getSaveFileName(self, "Name a new output folder" if multi else "Save a new PDF",
            str(suggestion), "New folder (*)" if multi else "PDF (*.pdf)",
            options=QFileDialog.DontConfirmOverwrite)[0]
        if not name:
            return
        if not multi and not name.lower().endswith(".pdf"):
            name += ".pdf"
        limit = round(self.limit.value()*1000000) if mode in ("upload", "compress") else 0
        chunk, flatten = self.chunk.value(), self.flatten.isChecked()
        self.start(lambda progress: export(pages, name, mode, chunk, limit, flatten, progress), self.saved)

    def saved(self, path):
        info = f"{path.stat().st_size/1000000:.3f} MB" if path.is_file() else f"{len(list(path.iterdir()))} files"
        QMessageBox.information(self, "Export complete", f"Saved {info}\n\n{path}")


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    args = sys.argv[1:]
    if args == ["--self-test"]:
        from tempfile import TemporaryDirectory
        from PIL import Image
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.png"
            Image.new("RGB", (400, 300), "navy").save(path)
            dest = export(pages_for(path), path.with_suffix(".pdf"))
            if render(pages_for(dest)[0]).width != 340:
                return 1
            window = Studio("upload")
            window.show()
            app.processEvents()
            return int(window.grab().isNull())
    mode = args.pop(0)[2:] if args and args[0][2:] in TOOLS and args[0].startswith("--") else "organize"
    window = Studio(mode)
    window.show()
    window.add(args)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
