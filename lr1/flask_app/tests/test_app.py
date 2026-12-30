import hashlib
import io
import re
import unittest
from unittest.mock import patch

from PIL import Image

from app import VERIFY_TOKEN, app
from image_processing import apply_watermark, color_histograms, draw_cross_on_image


def image_upload(size=(40, 30), color=(45, 80, 120), mode="RGB"):
    stream = io.BytesIO()
    Image.new(mode, size, color).save(stream, "PNG")
    stream.seek(0)
    return stream, "test.png"


class GalleryTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.client = app.test_client()

    def submit(self, **fields):
        with self.client.session_transaction() as state:
            state["captcha_answer"] = 0
            state["captcha_question"] = "12 - 12 = ?"
        data = {
            "image": image_upload(), "cross_type": "vertical", "cross_color": "red",
            "watermark": "none", "position": "bottom-right", "opacity": "60",
            "captcha_answer": "0",
        }
        data.update(fields)
        return self.client.post("/", data=data)

    def test_verify_response_matches_hash(self):
        response = self.client.get("/verify")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn(VERIFY_TOKEN, html)
        self.assertRegex(html, r"Date: \d{4}-\d{2}-\d{2}")
        normalized = "\n".join(" ".join(line.split()) for line in html.splitlines() if line.strip())
        self.assertEqual(response.headers["X-Verify-Hash"], hashlib.sha256(normalized.encode()).hexdigest())

    def test_corrupt_image_returns_form_error(self):
        response = self.submit(image=(io.BytesIO(b"broken"), "test.png"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("исправный JPEG или PNG", response.get_data(as_text=True))

    def test_excessive_dimensions_are_rejected(self):
        response = self.submit(image=image_upload((2001, 2000)))
        self.assertEqual(response.status_code, 400)
        self.assertIn("4 000 000", response.get_data(as_text=True))

    def test_excessive_request_body_returns_form_error(self):
        with patch.dict(app.config, {"MAX_CONTENT_LENGTH": 256}):
            response = self.submit()
        self.assertEqual(response.status_code, 413)
        self.assertIn("Размер запроса", response.get_data(as_text=True))

    def test_both_cross_orientations(self):
        original = Image.new("RGB", (81, 57), "white")
        for orientation, bar, outside in [
            ("vertical", (40, 0), (0, 28)),
            ("horizontal", (0, 28), (40, 0)),
        ]:
            with self.subTest(orientation=orientation):
                result = draw_cross_on_image(original, orientation, "red")
                self.assertEqual(result.getpixel(bar), (255, 0, 0))
                self.assertEqual(result.getpixel(outside), (255, 255, 255))
                self.assertGreater(color_histograms(result)[1][0], 0)
        self.assertEqual(original.getpixel((40, 28)), (255, 255, 255))

    def test_text_and_image_watermarks_render(self):
        for fields in [
            {"watermark": "text", "watermark_text": "Проверка"},
            {"watermark": "image", "watermark_image": image_upload((30, 30), (100, 200, 30, 128), "RGBA")},
        ]:
            with self.subTest(mode=fields["watermark"]):
                response = self.submit(**fields)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_data(as_text=True).count("data:image/png;base64,"), 4)

    def test_required_watermark_data(self):
        for mode in ("text", "image"):
            with self.subTest(mode=mode):
                self.assertEqual(self.submit(watermark=mode).status_code, 400)

    def test_watermark_opacity_and_position(self):
        original = Image.new("RGB", (40, 30), (0, 0, 0))
        mark = Image.new("RGBA", (8, 6), (255, 0, 0, 128))
        invisible = apply_watermark(original, mark, "top-left", 0)
        half = apply_watermark(original, mark, "top-left", 50)
        self.assertEqual(invisible.tobytes(), original.tobytes())
        self.assertEqual(half.getpixel((2, 2)), (64, 0, 0))
        self.assertEqual(half.getpixel((15, 15)), (0, 0, 0))

    def test_png_encoding_failure_is_handled(self):
        with self.assertLogs(app.logger, level="ERROR"), patch("app.image_url", side_effect=OSError("test")):
            response = self.submit()
        self.assertEqual(response.status_code, 500)
        self.assertIn("подготовить изображение PNG", response.get_data(as_text=True))

    def test_plot_failure_is_handled(self):
        with self.assertLogs(app.logger, level="ERROR"), patch("app.histogram_url", side_effect=RuntimeError("test")):
            response = self.submit()
        self.assertEqual(response.status_code, 500)
        self.assertIn("построить графики", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
