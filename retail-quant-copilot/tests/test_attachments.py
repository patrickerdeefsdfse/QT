from src.agents.attachments import build_attachment_context


class FakeUpload:
    def __init__(self, name: str, payload: bytes):
        self.name = name
        self._payload = payload
        self.size = len(payload)

    def getvalue(self) -> bytes:
        return self._payload


def test_text_attachment_enters_context():
    context = build_attachment_context([FakeUpload("strategy.txt", "低于30买入".encode("utf-8"))])

    assert "低于30买入" in context.text
    assert context.summary.startswith("strategy.txt")


def test_image_attachment_has_clear_ocr_status():
    context = build_attachment_context([FakeUpload("paper.png", b"not-a-real-image")])

    assert context.summary.startswith("paper.png")
    assert context.warnings
    assert any("OCR" in warning or "图片" in warning for warning in context.warnings)
