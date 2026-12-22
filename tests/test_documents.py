import io
import unittest
import zipfile
from unittest.mock import patch

from deskcheck import documents as docs
from deskcheck.commands import browser_plan


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.item = docs.Attachment("letter.docx", docs.render_text("# Update\nSample content", "docx"))

    @patch("deskcheck.planner.complete", side_effect=AssertionError("unexpected inference"))
    @patch("deskcheck.documents.word_pdf", return_value=None)
    def test_conversion_works_offline_and_waits_for_approval(self, export, model):
        import pymupdf
        from deskcheck.review import Reviews
        reviews = Reviews()
        actions = browser_plan("Convert this Word document to PDF", "local", 8080, self.item)
        ticket = reviews.start(None, actions)["review"]["ticket"]
        export.assert_not_called()
        reviews.decide(None, ticket, False)
        export.assert_not_called()
        data, notice = docs.convert(self.item, "pdf")
        self.assertIn("Text-based", notice)
        self.assertEqual(docs.extract(self.item), "Update\nSample content")
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            self.assertIn("Sample content", pdf[0].get_text())
        self.assertIn("Sample content", docs.extract(docs.Attachment("output.pdf", data)))
        with self.assertRaisesRegex(ValueError, "Attach"):
            browser_plan("convert word to pdf", "local", 8080)

    @patch("deskcheck.documents.word_pdf")
    def test_active_content_is_rejected_before_word(self, export):
        for name, data in [("word/vbaProject.bin", "bad"),
                           ("word/_rels/bad.rels", '<Relationship TargetMode="External" Target="https://example.org"/>'),
                           ("word/more.xml", '<instrText>DDEAUTO</instrText>')]:
            out = io.BytesIO(self.item.data)
            with zipfile.ZipFile(out, "a") as doc:
                doc.writestr(name, data)
            with self.assertRaises(ValueError):
                docs.convert(docs.Attachment("input.docx", out.getvalue()), "pdf")
        export.assert_not_called()

    def test_still_image_conversion(self):
        from PIL import Image
        data = io.BytesIO()
        Image.new("RGB", (12, 6), "blue").save(data, "PNG")
        jpg, _ = docs.convert(docs.Attachment("input.png", data.getvalue()), "jpg")
        with Image.open(io.BytesIO(jpg)) as result:
            self.assertEqual(result.size, (12, 6))
            self.assertEqual(result.format, "JPEG")
