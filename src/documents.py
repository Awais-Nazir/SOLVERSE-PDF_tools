"""Offline page assembly. PDFium calls must run on a single worker."""
from dataclasses import dataclass
from hashlib import file_digest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re

from PIL import Image, ImageOps
import pikepdf as pdf
import pypdfium2 as pdfium

IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


@dataclass(frozen=True)
class Page:
    path: Path
    index: int
    rotation: int = 0
    digest: bytes = b""


def fingerprint(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").digest()


def check_sources(pages):
    for path, digest in {(page.path, page.digest) for page in pages}:
        if digest and fingerprint(path) != digest:
            raise ValueError(f"{path.name} changed since it was added. Remove it and add it again.")


def pages_for(path):
    path = Path(path)
    digest = fingerprint(path)
    if path.suffix.lower() in IMAGES:
        with Image.open(path) as image:
            image.verify()
        return [Page(path, 0, digest=digest)]
    if path.suffix.lower() != ".pdf":
        raise ValueError("Choose PDF, JPG, PNG, WebP or BMP files.")
    with pdf.open(path) as doc:
        if doc.is_encrypted:
            raise ValueError("Unlock this PDF before adding it.")
        if "/AcroForm" in doc.Root:
            raise ValueError("Interactive forms and signed documents are unsupported. Use a flattened copy.")
        if not len(doc.pages):
            raise ValueError("This PDF has no pages.")
        return [Page(path, i, digest=digest) for i in range(len(doc.pages))]


def select_pages(pages, spec):
    if not spec.strip():
        return pages[:]
    result = []
    for token in spec.split(","):
        match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", token)
        if not match:
            raise ValueError("Enter page numbers like 1, 3-5, 8.")
        start, end = int(match[1]), int(match[2] or match[1])
        if not 1 <= start <= end <= len(pages):
            raise ValueError(f"Use ascending ranges between 1 and {len(pages)}.")
        result.extend(pages[start-1:end])
    return result


def photo(path):
    with Image.open(path) as src:
        image = ImageOps.exif_transpose(src).convert("RGBA")
        bg = Image.new("RGB", image.size, "white")
        bg.paste(image, mask=image.getchannel("A"))
        return bg


def render(page, edge=340):
    if page.path.suffix.lower() in IMAGES:
        image = photo(page.path)
        image.thumbnail((edge, edge))
        return image.rotate(-page.rotation, expand=True)
    with pdfium.PdfDocument(str(page.path)) as doc:
        src = doc[page.index]
        scale = min(4, edge / max(src.get_size()))
        return src.render(scale=scale, rotation=page.rotation).to_pil().convert("RGB")


def image_pdf(image, size, quality=92):
    # Use the encoded JPEG directly and fit it on the page without stretching.
    data = BytesIO()
    image.save(data, "JPEG", quality=quality, optimize=True)
    doc = pdf.new()
    page = doc.add_blank_page(page_size=size)
    stream = doc.make_stream(data.getvalue())
    stream.Type = pdf.Name.XObject
    stream.Subtype = pdf.Name.Image
    stream.Filter = pdf.Name.DCTDecode
    stream.Width, stream.Height = image.size
    stream.BitsPerComponent = 8
    stream.ColorSpace = pdf.Name.DeviceRGB
    page.Resources = pdf.Dictionary(XObject=pdf.Dictionary(Im=stream))
    w, h = size
    scale = min(w / image.width, h / image.height)
    a, b = image.width * scale, image.height * scale
    page.Contents = doc.make_stream(
        f"q {a:.5f} 0 0 {b:.5f} {(w-a)/2:.5f} {(h-b)/2:.5f} cm /Im Do Q".encode())
    return doc


def assemble(pages, dest):
    with pdf.new() as out:
        source = doc = None
        try:
            for item in pages:
                if source != item.path:
                    if doc is not None:
                        doc.close()
                    source = item.path
                    if source.suffix.lower() in IMAGES:
                        im = photo(source)
                        doc = image_pdf(im, (842, 595) if im.width > im.height else (595, 842))
                    else:
                        doc = pdf.open(source)
                out.pages.append(doc.pages[item.index])
                if item.rotation:
                    out.pages[-1].rotate(item.rotation, relative=True)
            out.save(dest, compress_streams=True, recompress_flate=True,
                     object_stream_mode=pdf.ObjectStreamMode.generate)
        finally:
            if doc is not None:
                doc.close()


def fit_size(path, limit, flatten, progress):
    if path.stat().st_size <= limit:
        return
    if not flatten:
        raise ValueError("Still over the limit. Raise the target or allow image-only output.")
    candidate = path.with_suffix(".candidate")
    with pdfium.PdfDocument(str(path)) as source:
        for dpi, quality in [(180, 88), (150, 80), (120, 72), (100, 60), (80, 48)]:
            progress(f"Trying {dpi} dpi · {quality}% JPEG quality")
            with pdf.new() as result:
                for idx in range(len(source)):
                    page = source[idx]
                    size = page.get_size()
                    scale = min(dpi / 72, 3600 / max(size))
                    image = page.render(scale=scale).to_pil().convert("RGB")
                    with image_pdf(image, size, quality) as single:
                        result.pages.append(single.pages[0])
                    page.close()
                result.save(candidate)
            if candidate.stat().st_size <= limit:
                break
        else:
            raise ValueError("Could not meet this limit. Try fewer pages or a larger size.")
    candidate.replace(path)


def export(pages, dest, mode="organize", chunk=1, limit=0, flatten=False,
           progress=lambda message: None):
    if not pages or chunk < 1:
        raise ValueError("Select at least one page per output.")
    dest = Path(dest)
    multi = mode in ("split", "images")
    if dest.exists():
        raise FileExistsError("Choose a new name. Solverse keeps existing files intact.")
    check_sources(pages)
    with TemporaryDirectory(dir=dest.parent, prefix=".solverse-") as temp:
        staged = Path(temp) / "output"
        if multi:
            staged.mkdir()
        step = 1 if mode == "images" else chunk if multi else len(pages)
        for i in range(0, len(pages), step):
            progress(f"Processing page {i+1} of {len(pages)}")
            name = f"{dest.name}-{i//step+1:03}"
            if mode == "images":
                render(pages[i], 2400).save(staged / (name + ".png"))
                continue
            path = staged / (name + ".pdf") if multi else staged
            group = pages[i:i+step]
            assemble(group, path)
            if limit:
                fit_size(path, limit, flatten, progress)
            with pdf.open(path) as verify:
                if len(verify.pages) != len(group):
                    raise ValueError("Output validation failed.")
        check_sources(pages)
        # Windows rename fails if another process claimed the name during export.
        if dest.exists():
            raise FileExistsError("This name is already in use.")
        os.rename(staged, dest)
    return dest
