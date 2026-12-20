"""A different lossless encoding must be accepted only when its pixels match."""

import unittest
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image

from .bound_images import digest, equal_pixels

ROOT = Path(__file__).resolve().parents[1]
SHEETS = ROOT / "results/captures/boundary/sheets"


class TestBoundImages(unittest.TestCase):
    def test_published_png(self):
        path = SHEETS / "fw-1898-02-point.png"
        with NamedTemporaryFile(suffix=".png") as tmp, Image.open(path) as archive:
            again = Path(tmp.name)
            archive.save(again, compress_level=0)
            self.assertNotEqual(digest(again), digest(path))
            self.assertEqual(
                equal_pixels(again, path, digest(path)), equal_pixels(path, path, digest(path))
            )
            for edited in (archive.convert("RGB"), archive.crop((1, 0, *archive.size))):
                edited.save(again)
                with self.assertRaises(ValueError):
                    equal_pixels(again, path, digest(path))
            damaged = archive.copy()
            damaged.putpixel((1, 1), damaged.getpixel((1, 1)) ^ 1)
            damaged.save(again)
            with self.assertRaises(ValueError):
                equal_pixels(again, path, digest(path))
            with self.assertRaises(ValueError):
                equal_pixels(path, path, "a" * 64)
