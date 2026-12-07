from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image, PngImagePlugin

from qa.compare_screenshots import compare_arrays, compare_images, describe, difference_image, inventory_gaps


class ScreenshotComparisonTests(unittest.TestCase):
    def test_missing_platforms_and_entire_missing_cases_are_reported(self):
        inventory = [{'variant': 'linux-package', 'name': 'psg-plot.png'}]
        missing = inventory_gaps(inventory, ['linux-package', 'mac-package'], ['psg-plot.png', 'offline-help.png'])
        self.assertEqual(missing['psg-plot.png'], ['mac-package'])
        self.assertEqual(missing['offline-help.png'], ['linux-package', 'mac-package'])

    def test_one_pixel_or_alpha_change_is_detected_exactly(self):
        left = np.full((2, 2, 4), 255, dtype=np.uint8)
        for channel in [0, 3]:
            right = left.copy()
            right[0, 0, channel] -= 1
            result = compare_arrays(left, right)
            self.assertFalse(result['pixel_identical'])
            self.assertEqual(result['changed_pixels'], 1)
            self.assertEqual(result['changed_percent'], 25)
            self.assertEqual(result['overlap_max_channel_error'], 1)
            self.assertEqual(result['overlap_mae_rgba'], 1 / 16)

    def test_unequal_extents_use_union_and_do_not_resize(self):
        left = np.zeros((2, 3, 4), dtype=np.uint8)
        right = np.zeros((3, 2, 4), dtype=np.uint8)
        right[0, 0, 0] = 1
        result = compare_arrays(left, right)
        self.assertFalse(result['same_dimensions'])
        self.assertEqual(result['compared_pixels'], 8)
        self.assertEqual(result['changed_pixels'], 5)
        self.assertEqual(result['changed_percent'], 62.5)

    def test_last_strip_does_not_compare_beyond_common_height(self):
        left = np.zeros((129, 2, 4), dtype=np.uint8)
        right = np.zeros((130, 2, 4), dtype=np.uint8)
        result = compare_arrays(left, right)
        self.assertEqual(result['changed_pixels'], 2)
        self.assertEqual(result['overlap_max_channel_error'], 0)

    def test_png_metadata_and_compression_do_not_change_pixel_identity(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            a, b = root / 'a.png', root / 'b.png'
            image = Image.new('RGBA', (8, 8), (60, 90, 120, 255))
            image.save(a, compress_level=0)
            metadata = PngImagePlugin.PngInfo()
            metadata.add_text('Comment', 'Different metadata, same pixels')
            image.save(b, compress_level=9, pnginfo=metadata)
            first, second = describe(a, root), describe(b, root)
            self.assertNotEqual(first['file_sha256'], second['file_sha256'])
            self.assertEqual(first['pixel_sha256'], second['pixel_sha256'])
            self.assertTrue(compare_images(first, second)['pixel_identical'])

    def test_difference_image_marks_changes_and_missing_extents(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            a, b, diff = root / 'a.png', root / 'b.png', root / 'diff.png'
            Image.new('RGBA', (3, 2), 'white').save(a)
            changed = Image.new('RGBA', (2, 3), 'white')
            changed.putpixel((0, 0), (0, 0, 0, 255))
            changed.save(b)
            difference_image(describe(a, root), describe(b, root), diff)
            with Image.open(diff) as image:
                self.assertEqual(image.getpixel((0, 0)), (210, 0, 125))
                self.assertEqual(image.getpixel((1, 0)), (255, 255, 255))
                self.assertEqual(image.getpixel((2, 0)), (255, 170, 35))
                self.assertEqual(image.getpixel((0, 2)), (255, 170, 35))
                self.assertEqual(image.getpixel((2, 2)), (255, 255, 255))


if __name__ == '__main__':
    unittest.main()
