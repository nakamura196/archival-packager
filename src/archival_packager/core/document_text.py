"""PII 走査用のテキスト抽出。

退役した Swift 実装の `Sources/SIP/DocumentText.swift` に由来する。

既定では PII 走査はプレーンテキストだけが対象で、PDF はバイナリとしてスキップされて
いた（PDF 中のメール・電話番号等が検査されなかった）。PDF はテキストを抽出してから
走査する。画像 PDF・暗号化 PDF は抽出不可で None。

macOS 専用の PDFKit の代わりに pypdf を使う（これも Python を選んだ理由の一つ）。
"""

from __future__ import annotations

import email
import email.policy
import html as _html
import re
import zipfile
from pathlib import Path

from lxml import etree

from .models import ScannedFile

_SAFE_XML = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
_HTML_TAG_RE = re.compile(r"<[^>]+>")

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

_OOXML_SUFFIXES: frozenset[str] = frozenset({".docx", ".xlsx", ".pptx"})
_OOXML_PUIDS: frozenset[str] = frozenset({"fmt/412", "fmt/214", "fmt/215"})
_EML_SUFFIXES: frozenset[str] = frozenset({".eml"})
_EML_PUIDS: frozenset[str] = frozenset({"fmt/278"})

# PRONOM の PDF 系 PUID（PDF 1.x / PDF/A / PDF/X の主要どころ）。
_PDF_PUIDS: frozenset[str] = frozenset(
    {
        "fmt/14", "fmt/15", "fmt/16", "fmt/17", "fmt/18", "fmt/19", "fmt/20",  # PDF 1.0-1.6
        "fmt/95", "fmt/354", "fmt/476", "fmt/477", "fmt/478",
        "fmt/479", "fmt/480", "fmt/481",                                        # PDF/A
        "fmt/144", "fmt/145", "fmt/146", "fmt/147", "fmt/148",
        "fmt/157", "fmt/158",                                                   # PDF/X
        "fmt/276",                                                              # PDF 1.7
    }
)

# 走査に使う文字コードの候補。日本の現場では Shift_JIS の資料が現役なので必ず試す。
_ENCODINGS = ("utf-8", "cp932", "euc_jp")


def is_pdf(f: ScannedFile) -> bool:
    """拡張子・MIME・PUID のいずれかで PDF と判定する（siegfried 未同梱でも拡張子で拾う）。"""
    if f.absolute_path.suffix.lower() == ".pdf":
        return True
    if f.mime_type and "pdf" in f.mime_type.lower():
        return True
    if f.puid and f.puid in _PDF_PUIDS:
        return True
    return False


def is_ooxml(f: ScannedFile) -> bool:
    """Word / Excel / PowerPoint（OOXML）か。"""
    if f.absolute_path.suffix.lower() in _OOXML_SUFFIXES:
        return True
    if f.puid and f.puid in _OOXML_PUIDS:
        return True
    return False


def is_eml(f: ScannedFile) -> bool:
    """RFC 5322 メール（.eml）か。"""
    if f.absolute_path.suffix.lower() in _EML_SUFFIXES:
        return True
    if f.mime_type and "message/rfc822" in f.mime_type.lower():
        return True
    if f.puid and f.puid in _EML_PUIDS:
        return True
    return False


def is_structured_document(f: ScannedFile) -> bool:
    """中身を取り出して PII 走査すべき文書形式か（読めなかったら未走査として警告する）。"""
    return is_pdf(f) or is_ooxml(f) or is_eml(f)


def scannable(f: ScannedFile, *, max_bytes: int) -> str | None:
    """PII 走査対象のテキストを取り出す。取得できなければ None。"""
    if is_pdf(f):
        return pdf_text(f.absolute_path, max_bytes=max_bytes)
    if is_ooxml(f):
        return ooxml_text(f.absolute_path, max_bytes=max_bytes)
    if is_eml(f):
        return eml_text(f.absolute_path, max_bytes=max_bytes)
    return plain_text(f.absolute_path, max_bytes=max_bytes)


def plain_text(path: Path, *, max_bytes: int) -> str | None:
    """テキストとして復号できれば返す。バイナリなら None。"""
    try:
        raw = path.read_bytes()[:max_bytes]
    except OSError:
        return None

    # NUL を含むものはバイナリと見なす（テキスト判定の実用的な近似）。
    if b"\x00" in raw:
        return None

    for encoding in _ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def pdf_text(path: Path, *, max_bytes: int) -> str | None:
    """PDF からテキストを抽出する。暗号化で開けない/本文が無ければ None。"""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            # 空パスワードで開けることがある。試して駄目なら諦める。
            try:
                if reader.decrypt("") == 0:
                    return None
            except Exception:
                return None

        parts: list[str] = []
        size = 0
        for page in reader.pages:
            try:
                text = page.extract_text() or ""
            except Exception:
                # 1 ページの抽出失敗で全体を諦めない。
                continue
            parts.append(text)
            size += len(text.encode("utf-8"))
            if size >= max_bytes:
                break
    except Exception:
        # 壊れた PDF は珍しくない。走査できないだけで、受入自体は続ける。
        return None

    joined = "\n".join(parts).strip()
    return joined or None


def _extract_ooxml_member_text(member: str, root: etree._Element) -> list[str]:
    """OOXML の 1 XML ファイルから段落・セル単位でテキストを取り出す。

    Word や PowerPoint は、編集履歴や書式切替で 1 つのメールアドレスや電話番号を
    複数の <w:t> / <a:t> に分断して保存することがある。タグごとに改行で繋ぐと
    分断された PII を取りこぼすため、段落（<w:p> / <a:p>）やセル（<si>）単位で
    連結してから改行する。
    """
    if member.startswith("word/"):
        blocks = root.findall(f".//{{{_W_NS}}}p")
        if blocks:
            return [line for b in blocks if (line := "".join(b.itertext()).strip())]
    elif member.startswith("ppt/"):
        blocks = root.findall(f".//{{{_A_NS}}}p")
        if blocks:
            return [line for b in blocks if (line := "".join(b.itertext()).strip())]
    elif member == "xl/sharedStrings.xml":
        blocks = root.findall(f".//{{{_S_NS}}}si")
        if blocks:
            return [line for b in blocks if (line := "".join(b.itertext()).strip())]
    return [t.strip() for t in root.itertext() if t and t.strip()]


def ooxml_text(path: Path, *, max_bytes: int) -> str | None:
    """Word (.docx) / Excel (.xlsx) / PowerPoint (.pptx) から本文テキストを抽出する。

    Python 標準の zipfile と lxml だけで動き、外部依存を増やさない。
    暗号化（OLE コンテナになる）や破損した ZIP は None を返す。
    """
    try:
        with zipfile.ZipFile(path) as zf:
            names = sorted(zf.namelist())
            targets = [
                n
                for n in names
                if (
                    (n.startswith("word/") and n.endswith(".xml")
                     and (n == "word/document.xml" or "header" in n or "footer" in n
                          or "comment" in n))
                    or n == "xl/sharedStrings.xml"
                    or (n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
                    or (n.startswith("ppt/slides/slide") and n.endswith(".xml"))
                    or (n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
                )
            ]
            if not targets:
                return None

            parts: list[str] = []
            total = 0
            for member in targets:
                # Zip bomb 対策: 1 エントリごとに残り上限までしか読まない。
                remaining = max_bytes - total
                if remaining <= 0:
                    break
                with zf.open(member) as fp:
                    blob = fp.read(remaining + 1)
                if len(blob) > remaining:
                    continue
                try:
                    root = etree.fromstring(blob, _SAFE_XML)
                except etree.XMLSyntaxError:
                    continue
                text_chunks = _extract_ooxml_member_text(member, root)
                if text_chunks:
                    joined_part = "\n".join(text_chunks)
                    parts.append(joined_part)
                    total += len(joined_part.encode("utf-8"))
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return None

    joined = "\n".join(parts).strip()
    return joined or None


def _decode_mail_part(part: email.message.Message) -> str:
    """メールの 1 パートからテキストを取り出す。壊れた文字コードでもフォールバックする。"""
    try:
        content = part.get_content()
        if isinstance(content, str):
            return content
    except Exception:  # noqa: BLE001
        pass
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        return ""
    charset = part.get_content_charset()
    for enc in (*(c for c in (charset,) if c), "utf-8", "iso-2022-jp", "cp932"):
        try:
            return payload.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return ""


def eml_text(path: Path, *, max_bytes: int) -> str | None:
    """RFC 5322 メール（.eml）からヘッダ（From/To/Cc/Subject）と本文テキストを抽出する。

    text/plain パートを優先し、HTML のみのメールの場合は text/html からタグを落として拾う。
    """
    try:
        raw = path.read_bytes()[:max_bytes]
        msg = email.message_from_bytes(raw, policy=email.policy.default)
    except Exception:  # noqa: BLE001
        return None

    parts: list[str] = []
    for hdr in ("From", "To", "Cc", "Subject"):
        val = msg.get(hdr)
        if val:
            parts.append(f"{hdr}: {val}")

    plain_bodies: list[str] = []
    html_bodies: list[str] = []
    iter_parts = msg.walk() if msg.is_multipart() else [msg]
    for part in iter_parts:
        if part.is_multipart() or part.get_filename():
            continue
        ctype = part.get_content_type()
        if ctype == "text/plain":
            text = _decode_mail_part(part).strip()
            if text:
                plain_bodies.append(text)
        elif ctype == "text/html":
            text = _decode_mail_part(part).strip()
            if text:
                stripped = _html.unescape(_HTML_TAG_RE.sub(" ", text)).strip()
                if stripped:
                    html_bodies.append(stripped)

    parts.extend(plain_bodies or html_bodies)
    joined = "\n".join(parts).strip()
    return joined[:max_bytes] or None
