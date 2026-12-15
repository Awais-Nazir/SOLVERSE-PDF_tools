from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
import pikepdf as pdf
from documents import export, pages_for, render, select_pages


class Workflows(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.src = self.root / "資料 café (1).pdf"
        self.out = self.root / "résultat.pdf"
        with pdf.new() as doc:
            for i in range(120):
                doc.add_blank_page(page_size=(300+i,500))
            doc.save(self.src)
        self.pages = pages_for(self.src)

    def test_120_pages_repeated_ranges(self):
        group = select_pages(self.pages, "120, 1-120, 33, 33")
        export(group,self.out)
        with pdf.open(self.out) as doc:
            self.assertEqual(len(doc.pages),123)
            self.assertEqual([doc.pages[i].MediaBox[2] for i in (0,1,-1)], [419,300,332])

    def test_partial_split_fails_cleanly(self):
        with patch("documents.assemble", side_effect=[None, OSError("disk full")]), patch("documents.pdf.open") as verify:
            verify.return_value.__enter__.return_value.pages = [1]
            with self.assertRaisesRegex(OSError, "disk full"):
                export(self.pages,self.out,"split",chunk=1)
        self.assertEqual(list(self.root.iterdir()), [self.src])

    def test_replacement_before_save(self):
        self.src.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed since"):
            export(self.pages,self.out)
        self.assertFalse(self.out.exists())

    def test_replacement_during_save(self):
        def modified(_):
            if not self.out.exists():
                with self.src.open("ab") as stream:
                    stream.write(b"\n%changed")
        with self.assertRaisesRegex(ValueError, "changed since"):
            export(self.pages,self.out,progress=modified)
        self.assertFalse(self.out.exists())

    def test_competing_destination(self):
        def claimed(_):
            self.out.write_bytes(b"other application")
        with self.assertRaises(FileExistsError):
            export(self.pages,self.out,progress=claimed)
        self.assertEqual(self.out.read_bytes(),b"other application")

    def test_empty_and_invalid(self):
        for group, chunk in [([],1),(self.pages,0),(self.pages,-1)]:
            with self.assertRaises(ValueError):
                export(group,self.out,"split",chunk)
        self.assertFalse(self.out.exists())

    def test_formats_and_transparency(self):
        group = []
        for suffix in (".jpg", ".jpeg", ".bmp", ".png", ".webp"):
            path = self.root / ("image" + suffix)
            Image.new("RGB",(240,120),"navy").save(path)
            group.extend(pages_for(path))
        transparent = self.root / "clear.png"
        Image.new("RGBA",(120,180),(0,0,0,0)).save(transparent)
        group.extend(pages_for(transparent))
        export(group,self.out)
        saved = pages_for(self.out)
        self.assertEqual(len(saved),6)
        self.assertEqual(render(saved[-1]).getpixel((100,120)),(255,255,255))
        self.assertGreater(render(saved[0]).width,render(saved[0]).height)

    def test_password_and_form(self):
        with pdf.new() as doc:
            doc.add_blank_page()
            doc.save(self.out,encryption=pdf.Encryption(owner="owner",user="reader"))
            with self.assertRaises(pdf.PasswordError):
                pages_for(self.out)
            doc.Root.AcroForm = pdf.Dictionary(Fields=pdf.Array())
            doc.save(self.out)
            with self.assertRaisesRegex(ValueError,"forms"):
                pages_for(self.out)

    def test_exact_boundary(self):
        export(self.pages,self.out)
        size = self.out.stat().st_size
        export(self.pages,self.root / "exact.pdf","upload",limit=size)
        with self.assertRaises(ValueError):
            export(self.pages,self.root / "small.pdf","upload",limit=size-1)

    def test_missing_source(self):
        self.src.rename(self.root / "moved.pdf")
        with self.assertRaises(FileNotFoundError):
            export(self.pages,self.out)
        self.assertFalse(self.out.exists())
