import os
from pathlib import Path
import tempfile
import time
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PIL import Image
from studio import QApplication, Studio


class StudioTest(unittest.TestCase):
    def test_add_rotate_restore(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            paths = []
            for i in range(8):
                path = Path(directory) / f"{i}.png"
                Image.new("RGB", (150, 240), "navy").save(path)
                paths.append(path)
            window = Studio()
            errors = []
            window.failed = errors.append
            window.add(paths)
            until = time.monotonic() + 10
            while window.busy and time.monotonic() < until:
                app.processEvents()
            self.assertFalse(errors)
            self.assertEqual(len(window.pages()), 8)
            window.grid.item(2).setSelected(True)
            window.rotate.click()
            self.assertEqual(window.pages()[2].rotation, 90)
            window.remove.click()
            self.assertEqual(len(window.pages()),7)
            window.undo.click()
            window.undo.click()
            self.assertEqual(window.pages()[2].rotation, 0)
            window.redo.click()
            self.assertEqual(window.pages()[2].rotation, 90)
            window.links["upload"].click()
            self.assertEqual(window.mode, "upload")
            window.close()

    def test_reorder_then_export_all_modes(self):
        from unittest.mock import patch
        from PySide6.QtCore import QMimeData, QPointF, Qt
        from PySide6.QtGui import QDropEvent
        from documents import render, pages_for

        app = QApplication.instance() or QApplication([])
        window = Studio()
        window.show()
        errors, results = [], []
        window.failed = errors.append
        window.saved = results.append

        def finish():
            until = time.monotonic() + 15
            while window.busy and time.monotonic() < until:
                app.processEvents()
            app.processEvents()
            self.assertFalse(window.busy)
            self.assertFalse(errors)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = []
            for color in ("red","green","blue"):
                path = root / (color + ".png")
                Image.new("RGB", (180,240), color).save(path)
                paths.append(path)
            window.add(paths)
            finish()
            grid = window.grid
            grid.item(2).setSelected(True)
            point = grid.visualItemRect(grid.item(0)).center()
            mime = QMimeData()
            event = QDropEvent(QPointF(point), Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
            grid.dropEvent(event)
            self.assertEqual([p.path.stem for p in window.pages()], ["blue","red","green"])
            for mode in ("organize","extract","split","images","upload","compress"):
                window.links[mode].click()
                if mode == "extract":
                    window.ranges.setText("2, 1")
                window.chunk.setValue(2)
                dest = root / (mode if mode in ("split","images") else mode+".pdf")
                with patch("studio.QFileDialog.getSaveFileName", return_value=(str(dest),"")):
                    window.save.click()
                    finish()
                self.assertEqual(results[-1], dest)
            self.assertEqual(len(list((root/"images").glob("*.png"))),3)
            self.assertEqual(len(list((root/"split").glob("*.pdf"))),2)
            for mode in ("organize","upload","compress","extract"):
                pages = pages_for(root / (mode+".pdf"))
                self.assertEqual(len(pages),2 if mode=="extract" else 3)
                color = render(pages[0]).getpixel((100,140))
                self.assertGreater(color[0 if mode=="extract" else 2],245)
        window.close()
