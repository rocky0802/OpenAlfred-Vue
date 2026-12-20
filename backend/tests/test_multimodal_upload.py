import io
import unittest

from docx import Document
from fastapi import HTTPException, UploadFile

from routers.multimodal import parse_file_api


class TestFileUploads(unittest.IsolatedAsyncioTestCase):
    async def test_parse_word_document(self):
        document = Document()
        document.add_paragraph("复习课程里的关键概念。")
        content = io.BytesIO()
        document.save(content)
        content.seek(0)

        uploaded = UploadFile(file=content, filename="lecture.docx")
        result = await parse_file_api(file=uploaded, user={"id": "upload-test"})

        self.assertEqual(result["text"], "复习课程里的关键概念。")

    async def test_invalid_pdf_keeps_client_error_status(self):
        uploaded = UploadFile(file=io.BytesIO(b"not a PDF"), filename="lecture.pdf")

        with self.assertRaises(HTTPException) as raised:
            await parse_file_api(file=uploaded, user={"id": "upload-test"})

        self.assertEqual(raised.exception.status_code, 400)

    async def test_oversized_upload_keeps_payload_limit_status(self):
        class OversizedFile:
            async def read(self, size):
                return b"x" * (size + 1)

        uploaded = UploadFile(file=io.BytesIO(), filename="lecture.txt")
        uploaded.read = OversizedFile().read

        with self.assertRaises(HTTPException) as raised:
            await parse_file_api(file=uploaded, user={"id": "upload-test"})

        self.assertEqual(raised.exception.status_code, 413)
