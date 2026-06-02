"""Helpers for turning uploaded files into chat context."""

from __future__ import annotations

import os
import tempfile
from importlib import import_module
from io import BytesIO
from dataclasses import dataclass


TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg"}


@dataclass(frozen=True)
class AttachmentContext:
    """Extracted user attachment context."""

    summary: str
    text: str = ""
    warnings: tuple[str, ...] = ()


def _try_extract_image_text(raw: bytes, name: str) -> tuple[str, str | None]:
    """Extract OCR text when optional OCR dependencies are available."""
    try:
        image_module = import_module("PIL.Image")
        pytesseract = import_module("pytesseract")
    except ModuleNotFoundError:
        return "", f"{name} 已作为图片附件记录；如需自动识别图片文字，请安装 pillow、pytesseract 并配置 Tesseract OCR。"
    try:
        image = image_module.open(BytesIO(raw))
        lang = os.getenv("TIANYUAN_OCR_LANG", "chi_sim+eng")
        text = str(pytesseract.image_to_string(image, lang=lang)).strip()
    except Exception as exc:  # pragma: no cover - OCR runtime depends on local binaries/languages.
        return "", f"{name} 图片 OCR 未成功：{exc}"
    if not text:
        return "", f"{name} 图片 OCR 未识别到文字，请手动补一句策略或公司问题。"
    return text, None


def _try_extract_audio_text(raw: bytes, suffix: str, name: str) -> tuple[str, str | None]:
    """Extract speech text when optional local speech dependencies are available."""
    try:
        faster_whisper = import_module("faster_whisper")
    except ModuleNotFoundError:
        faster_whisper = None
    if faster_whisper is not None:
        path = ""
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(raw)
                path = tmp.name
            model_name = os.getenv("TIANYUAN_WHISPER_MODEL", "base")
            model = faster_whisper.WhisperModel(model_name, device=os.getenv("TIANYUAN_WHISPER_DEVICE", "cpu"))
            segments, _info = model.transcribe(path, language=os.getenv("TIANYUAN_WHISPER_LANG", "zh"))
            text = "".join(segment.text for segment in segments).strip()
            if text:
                return text, None
            return "", f"{name} 语音转文字未识别到内容，请手动补一句文字。"
        except Exception as exc:  # pragma: no cover - model files/audio codecs vary by machine.
            return "", f"{name} 语音转文字未成功：{exc}"
        finally:
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass

    return "", f"{name} 已作为音频附件记录；如需自动语音转文字，请安装 faster-whisper 并配置本地模型。"


def build_attachment_context(files: list[object], *, max_chars: int = 6000) -> AttachmentContext:
    """Extract simple context from Streamlit uploaded files."""
    if not files:
        return AttachmentContext(summary="无附件")

    summaries: list[str] = []
    text_parts: list[str] = []
    warnings: list[str] = []
    remaining = max_chars
    for file in files:
        name = getattr(file, "name", "uploaded_file")
        suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        size = getattr(file, "size", None)
        size_text = f"{size} bytes" if size is not None else "未知大小"
        summaries.append(f"{name}（{size_text}）")
        if suffix in TEXT_EXTENSIONS and remaining > 0:
            raw = file.getvalue()
            content = raw.decode("utf-8", errors="ignore")
            clipped = content[:remaining]
            text_parts.append(f"附件 {name} 内容：\n{clipped}")
            remaining -= len(clipped)
            if len(content) > len(clipped):
                warnings.append(f"{name} 内容较长，仅纳入前 {len(clipped)} 个字符。")
        elif suffix in IMAGE_EXTENSIONS:
            raw = file.getvalue()
            text, warning = _try_extract_image_text(raw, name)
            if text and remaining > 0:
                clipped = text[:remaining]
                text_parts.append(f"图片 {name} OCR 识别文本：\n{clipped}")
                remaining -= len(clipped)
                if len(text) > len(clipped):
                    warnings.append(f"{name} OCR 内容较长，仅纳入前 {len(clipped)} 个字符。")
            if warning:
                warnings.append(warning)
        elif suffix in AUDIO_EXTENSIONS:
            raw = file.getvalue()
            text, warning = _try_extract_audio_text(raw, suffix, name)
            if text and remaining > 0:
                clipped = text[:remaining]
                text_parts.append(f"音频 {name} 转写文本：\n{clipped}")
                remaining -= len(clipped)
                if len(text) > len(clipped):
                    warnings.append(f"{name} 转写内容较长，仅纳入前 {len(clipped)} 个字符。")
            if warning:
                warnings.append(warning)
        else:
            warnings.append(f"{name} 暂不支持内容抽取，仅记录文件名。")

    return AttachmentContext(
        summary="；".join(summaries),
        text="\n\n".join(text_parts),
        warnings=tuple(warnings),
    )
