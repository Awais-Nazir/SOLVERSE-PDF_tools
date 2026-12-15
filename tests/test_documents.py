import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
import pikepdf as pdf
from documents import export, pages_for, render, select_pages, Page


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "رسید example.pdf"
        with pdf.new() as doc:
            for i in range(8):
                doc.add_blank_page(page_size=(300+i,400))
            doc.save(self.source)
        self.pages = pages_for(self.source)

    def test_order(self):
        group = select_pages(self.pages, "8, 2-3, 2")
        path = export(group + [Page(self.source, 0, 90)], self.root / "copy.pdf")
        with pdf.open(path) as doc:
            self.assertEqual([p.MediaBox[2] for p in doc.pages], [307,301,302,301,300])
            self.assertEqual(doc.pages[-1].Rotate, 90)
        with self.assertRaises(FileExistsError):
            export(group, self.source)
        for spec in ["-2","0","1,","9","4-2","1 3"]:
            with self.assertRaises(ValueError):
                select_pages(group, spec)

    def test_chunks(self):
        folder = export(self.pages, self.root / "parts", "split", 3)
        self.assertEqual([len(pages_for(p)) for p in sorted(folder.iterdir())],[3,3,2])
        folder = export(self.pages[:2], self.root / "png", "images")
        self.assertEqual(len(list(folder.glob("*.png"))),2)

    def test_image_and_target(self):
        file = self.root / "scan.png"
        Image.effect_noise((1200,1600), 80).save(file)
        mix = pages_for(file) + self.pages[:1]
        dest = self.root / "small.pdf"
        for budget, flatten in [(100000,False),(50,True)]:
            with self.assertRaises(ValueError):
                export(mix,dest,"upload",limit=budget,flatten=flatten)
            self.assertFalse(dest.exists())
        export(mix,dest,"upload",limit=350000,flatten=True)
        self.assertLessEqual(dest.stat().st_size,350000)
        self.assertEqual(len(pages_for(dest)),2)
        self.assertLess(render(pages_for(dest)[0]).getextrema()[0][0],100)

    def test_corrupt(self):
        broken = self.root / "broken.pdf"
        broken.write_bytes(b"oops")
        with self.assertRaises(pdf.PdfError):
            pages_for(broken)
