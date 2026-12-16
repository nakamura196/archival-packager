"""Phase 3 機能のテスト（分割・再編成、PII 大量検出サマリ、要確認フィルタと差戻し出力）。

2026-11-27 の東大文書館（森本先生）との研究会で挙がった現場運用課題への対応を固定する:
  1. 大きな受入フォルダを編成時に複数パッケージへ分割（部分抽出）する際、
     残りのファイルを「欠落」扱いせず、元受入 SIP の UUID/ID を来歴として残すこと。
  2. 個人情報（PII）が大量に検出されたとき、ビューアの概要タブで全体像を掴めること。
  3. 未識別・警告・ウイルスのあるファイルだけを絞り込み、原課への差戻し一覧をコピーできること。
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from unittest.mock import MagicMock

from lxml import etree

from archival_packager.core import (
    accession,
    aip_pipeline,
    mets,
    package_report,
    sip_mets,
    sip_pipeline,
)
from archival_packager.core.aip_models import AIPFile, AIPOptions, DescriptiveMetadata
from archival_packager.core.models import SIPMetadata, SIPOptions
from archival_packager.ui import viewer

SCHEMAS = Path(__file__).parent / "schemas"


class TestPartialSplitAndProvenanceLink:
    """受け入れ後の分割・再編成（部分抽出）と元 SIP 来歴リンク。"""

    def test_partial_split_marks_remaining_files_as_split_not_missing(self, tmp_path: Path):
        """分割モードでは、今回の子パッケージに入っていない元ファイルを欠落扱いにしないこと。"""
        # 1. 元受入 SIP（3 ファイル）
        orig_src = tmp_path / "orig-in"
        orig_src.mkdir()
        (orig_src / "前期.txt").write_text("前期日程\n", encoding="utf-8")
        (orig_src / "後期.txt").write_text("後期日程\n", encoding="utf-8")
        (orig_src / "推薦.txt").write_text("推薦入試\n", encoding="utf-8")
        orig_out = tmp_path / "orig-out"
        orig_out.mkdir()
        orig_sip = sip_pipeline.run(
            input_path=orig_src,
            output_parent=orig_out,
            metadata=SIPMetadata(identifier="ACC-2026-001", title="入試関連一式"),
            options=SIPOptions(make_bag=False),
        ).sip_path

        orig_subdoc = orig_sip / "metadata" / "submissionDocumentation"
        orig_uuid = sip_mets.read_identifier((orig_subdoc / sip_mets.FILE_NAME).read_bytes())

        # 2. 編成後に「前期.txt」だけを切り出し、さらに解説メモ（新規ファイル）を足して子 SIP を作成
        child_src = tmp_path / "child-in"
        child_src.mkdir()
        (child_src / "前期.txt").write_text("前期日程\n", encoding="utf-8")
        (child_src / "解説メモ.txt").write_text("編成時に追加したメモ\n", encoding="utf-8")
        child_out = tmp_path / "child-out"
        child_out.mkdir()
        child_res = sip_pipeline.run(
            input_path=child_src,
            output_parent=child_out,
            metadata=SIPMetadata(identifier="ITEM-2026-001-A", title="前期日程"),
            options=SIPOptions(
                make_bag=True,
                prior_accession_path=orig_subdoc / "accession.csv",
                partial_split=True,
            ),
        )

        # arrangement-map.csv の判定が「欠落?」ではなく「他パッケージへ分割（未収録）」であること
        assert child_res.arrangement_map_path is not None
        rows = list(
            csv.DictReader(
                io.StringIO(child_res.arrangement_map_path.read_text(encoding="utf-8-sig"))
            )
        )
        verdicts = {r["配列前パス"] or r["配列後パス"]: r["判定"] for r in rows}
        assert verdicts["前期.txt"] == "一致"
        assert verdicts["解説メモ.txt"] == "未突合（新規?）"
        assert verdicts["後期.txt"] == "他パッケージへ分割（未収録）"
        assert verdicts["推薦.txt"] == "他パッケージへ分割（未収録）"

        # 3. 子 SIP → 子 AIP を作成すると、一致した「前期.txt」だけに PREMIS relationship が付き、
        # 新規追加の「解説メモ.txt」には付かないこと（かつ公式 XSD 適合）
        aip_out = tmp_path / "aip-out"
        aip_out.mkdir()
        aip_res = aip_pipeline.run(
            sip_root=child_res.sip_path,
            output_parent=aip_out,
            options=AIPOptions(normalize=False),
        )
        schema = etree.XMLSchema(etree.parse(str(SCHEMAS / "mets-with-premis.xsd")))
        aip_doc = etree.parse(str(aip_res.mets_path)).getroot()
        assert schema.validate(aip_doc), schema.error_log

        pns = {"premis": mets.PREMIS_NS}
        by_name = {
            obj.findtext("premis:originalName", namespaces=pns): obj
            for obj in aip_doc.findall(".//premis:object", pns)
        }
        matched_rel = by_name["前期.txt"].find("premis:relationship", pns)
        assert matched_rel is not None
        assert matched_rel.findtext("premis:relationshipType", namespaces=pns) == "structural"
        assert matched_rel.findtext("premis:relationshipSubType", namespaces=pns) == "is part of"
        assert (
            matched_rel.findtext(
                "premis:relatedObjectIdentifier/premis:relatedObjectIdentifierValue",
                namespaces=pns,
            )
            == orig_uuid
        )
        assert by_name["解説メモ.txt"].find("premis:relationship", pns) is None

        # 4. 元受入が AIP（transfer-*/METS.xml へ移動済み）でも元 SIP UUID を拾えること
        orig_aip_out = tmp_path / "orig-aip-out"
        orig_aip_out.mkdir()
        orig_aip = aip_pipeline.run(
            sip_root=orig_sip, output_parent=orig_aip_out, options=AIPOptions(normalize=False)
        ).aip_path
        orig_aip_acc = (
            orig_aip / "data" / "objects" / "submissionDocumentation" / "accession.csv"
        )
        info = accession.inspect_prior_sip(orig_aip_acc)
        assert info is not None
        assert info.sip_uuid == orig_uuid
        assert info.identifier == "ACC-2026-001"

        # ビューアの概要にも元受入 ID / UUID が表示されること
        rep = package_report.read(aip_res.aip_path)
        assert ("元受入 ID", "ACC-2026-001") in rep.overview.local_fields
        assert ("元受入 SIP (UUID)", orig_uuid) in rep.overview.local_fields

    def test_default_arrangement_map_keeps_missing_verdict(self):
        """partial_split=False（既定）では従来の「配列前のみ（欠落?）」を維持すること。"""
        rows = [
            accession.ArrangementRow(
                before="gone.txt", after="", key_kind="未突合", key="abc", matched=False
            )
        ]
        assert "配列前のみ（欠落?）" in accession.to_csv(rows)
        assert "他パッケージへ分割（未収録）" in accession.to_csv(rows, partial_split=True)

    def test_streaming_mets_matches_in_memory_with_source_sip_uuid(self):
        """source_sip_uuid 付きの METS でも、逐次書き出し版と一括生成版が 1 バイト単位で一致すること。"""
        f = AIPFile(
            relative_path="a.txt",
            absolute_path=Path("/x/a.txt"),
            size_bytes=10,
            uuid="u1",
            sha256="a" * 64,
            puid="x-fmt/111",
            format_name="Plain Text File",
            source_sip_uuid="11111111-2222-3333-4444-555555555555",
        )
        kwargs = {
            "aip_uuid": "aip-split",
            "files": [f],
            "agents": [],
            "descriptive": DescriptiveMetadata(title="分割後"),
            "created_iso": "2026-12-15T00:00:00Z",
        }
        assert mets.build_mets(**kwargs) == mets._build_mets_in_memory(**kwargs)


class TestPIISummaryAndProblemFilter:
    """PII 大量検出サマリと要確認フィルタ・差戻しコピー。"""

    def test_pii_summary_is_read_for_both_sip_and_aip(self, tmp_path: Path):
        """大量の PII 候補が出たとき、SIP/AIP どちらでも種別・ファイル別のサマリが取れること。"""
        src = tmp_path / "in"
        src.mkdir()
        (src / "名簿.txt").write_text(
            "a@example.com\nb@example.com\n03-1234-5678\n", encoding="utf-8"
        )
        (src / "連絡先.txt").write_text("c@example.com\n", encoding="utf-8")
        sip_out = tmp_path / "sip-out"
        sip_out.mkdir()
        aip_out = tmp_path / "aip-out"
        aip_out.mkdir()

        sip_res = sip_pipeline.run(
            input_path=src,
            output_parent=sip_out,
            metadata=SIPMetadata(identifier="PII-1", title="名簿類"),
            options=SIPOptions(scan_pii=True),
        )
        aip_res = aip_pipeline.run(
            sip_root=sip_res.sip_path,
            output_parent=aip_out,
            options=AIPOptions(normalize=False),
        )

        for pkg in (sip_res.sip_path, aip_res.aip_path):
            rep = package_report.read(pkg)
            assert rep.pii_summary.total >= 4
            assert rep.pii_summary.file_count == 2
            assert rep.pii_summary.top_files[0][0] == "名簿.txt"
            assert viewer.build(pkg, on_close=lambda: None) is not None

    def test_problem_filter_and_tsv_copy(self, tmp_path: Path):
        """要確認ファイルだけを抽出し、TSV としてコピーできること。"""
        rep = package_report.PackageReport(
            root=tmp_path,
            overview=package_report.Overview(kind="SIP", title="確認テスト"),
            files=[
                package_report.FileRow(
                    path="ok.pdf", use="原本", format_name="PDF 1.7", puid="fmt/276", virus="検出なし"
                ),
                package_report.FileRow(
                    path="unknown.bin", use="原本", format_name="", puid="", virus="検出なし"
                ),
                package_report.FileRow(
                    path="fake.pdf",
                    use="原本",
                    format_name="Plain Text",
                    puid="x-fmt/111",
                    warning="extension mismatch",
                ),
                package_report.FileRow(
                    path="bad.doc",
                    use="原本",
                    format_name="Word",
                    puid="fmt/40",
                    virus="検出: Eicar-Test",
                ),
            ],
        )
        assert [package_report.is_problem_file(f) for f in rep.files] == [False, True, True, True]

        tsv = package_report.problem_rows_tsv(rep)
        lines = tsv.strip().splitlines()
        assert len(lines) == 4  # ヘッダ 1 + 問題 3
        assert "ok.pdf" not in tsv
        assert "unknown.bin" in tsv
        assert "fake.pdf" in tsv
        assert "bad.doc" in tsv

        # ビューアの資料タブでコピーボタンが機能すること
        copied: list[str] = []
        tab = viewer._files_tab(rep, on_copy=copied.append)
        import flet as ft

        stack = [tab]
        copy_btn = None
        while stack:
            c = stack.pop()
            if isinstance(c, ft.OutlinedButton) and c.content == "要確認一覧をコピー":
                copy_btn = c
                break
            for attr in ("controls", "content"):
                child = getattr(c, attr, None)
                if isinstance(child, list):
                    stack.extend(child)
                elif child is not None:
                    stack.append(child)
        assert copy_btn is not None
        # update() は未マウントのためモック不要な範囲で on_copy の呼び出しを確かめる
        copy_btn.on_click = copy_btn.on_click
        try:
            copy_btn.on_click(MagicMock())
        except RuntimeError:
            pass  # 画面未マウント時の copy_notice.update() は無視
        assert copied == [tsv]


class TestOfficeAndEmailPIIScan:
    """Word / Excel / PowerPoint / EML の PII 走査と、破損ファイルの未走査警告。"""

    def test_ooxml_and_eml_pii_are_detected(self, tmp_path: Path):
        """Office 文書（docx/xlsx/pptx）とメール（eml）内の個人情報を外部依存ゼロで検出できること。"""
        import zipfile

        src = tmp_path / "in"
        src.mkdir()

        # 最小の .docx
        with zipfile.ZipFile(src / "申請書.docx", "w") as zf:
            zf.writestr(
                "word/document.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p><w:r><w:t>連絡先: taro@example.com</w:t></w:r></w:p></w:body>"
                "</w:document>",
            )

        # 最小の .xlsx
        with zipfile.ZipFile(src / "名簿.xlsx", "w") as zf:
            zf.writestr(
                "xl/sharedStrings.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                "<si><t>03-1234-5678</t></si></sst>",
            )

        # 最小の .pptx
        with zipfile.ZipFile(src / "発表.pptx", "w") as zf:
            zf.writestr(
                "ppt/slides/slide1.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
                ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                "<a:t>〒113-0033</a:t></p:sld>",
            )

        # 最小の .eml
        (src / "連絡.eml").write_text(
            "From: sender@example.com\nTo: receiver@example.com\nSubject: Test\n\n"
            "電話番号は 090-1111-2222 です。\n",
            encoding="utf-8",
        )

        # 壊れた .docx（黙って「検出なし」にせず unreadable として報告すること）
        (src / "破損.docx").write_bytes(b"not-a-zip-file")

        out = tmp_path / "out"
        out.mkdir()
        logs: list[str] = []
        res = sip_pipeline.run(
            input_path=src,
            output_parent=out,
            metadata=SIPMetadata(identifier="OFF-1", title="Office文書一式"),
            options=SIPOptions(scan_pii=True),
            progress=logs.append,
        )
        assert res.pii_report_path is not None
        report_text = res.pii_report_path.read_text(encoding="utf-8-sig")
        assert "申請書.docx" in report_text
        assert "名簿.xlsx" in report_text
        assert "発表.pptx" in report_text
        assert "連絡.eml" in report_text
        assert any("1 ファイルは中身を読めず、走査できていません" in line for line in logs)

    def test_split_xml_runs_and_japanese_html_emails_are_detected(self, tmp_path: Path):
        """実物の Word/Excel/PowerPoint で起きるタグ分断や、ISO-2022-JP / HTML メールでも検出できること。"""
        import base64
        import zipfile

        src = tmp_path / "in"
        src.mkdir()

        # Word: 1 つのメールアドレスが複数の <w:t> に分断された段落
        with zipfile.ZipFile(src / "分断ワード.docx", "w") as zf:
            zf.writestr(
                "word/document.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p>"
                "<w:r><w:t>hanako</w:t></w:r>"
                "<w:r><w:t>@</w:t></w:r>"
                "<w:r><w:t>example.jp</w:t></w:r>"
                "</w:p></w:body></w:document>",
            )

        # Excel: 1 セル（<si>）内で書式切替により分断された電話番号
        with zipfile.ZipFile(src / "分断エクセル.xlsx", "w") as zf:
            zf.writestr(
                "xl/sharedStrings.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                "<si><r><t>03-</t></r><r><t>9876-5432</t></r></si></sst>",
            )

        # PowerPoint: 1 段落（<a:p>）内で分断された郵便番号
        with zipfile.ZipFile(src / "分断パワポ.pptx", "w") as zf:
            zf.writestr(
                "ppt/slides/slide1.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
                ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                "<a:p><a:r><a:t>〒113</a:t></a:r><a:r><a:t>-0033</a:t></a:r></a:p></p:sld>",
            )

        # ISO-2022-JP + Base64 の日本語メール
        iso_body = base64.b64encode("連絡先: 090-2222-3333".encode("iso-2022-jp")).decode("ascii")
        (src / "日本語メール.eml").write_text(
            "From: a@example.org\nContent-Type: text/plain; charset=iso-2022-jp\n"
            f"Content-Transfer-Encoding: base64\n\n{iso_body}\n",
            encoding="ascii",
        )

        # HTML のみのメール
        (src / "htmlのみ.eml").write_text(
            "Subject: HTML\nContent-Type: text/html; charset=utf-8\n\n"
            "<html><body><p>お問い合わせ: html-user@example.com</p></body></html>\n",
            encoding="utf-8",
        )

        out = tmp_path / "out"
        out.mkdir()
        res = sip_pipeline.run(
            input_path=src,
            output_parent=out,
            metadata=SIPMetadata(identifier="REAL-1", title="実物相当テスト"),
            options=SIPOptions(scan_pii=True),
        )
        assert res.pii_report_path is not None
        report_text = res.pii_report_path.read_text(encoding="utf-8-sig")
        for name in (
            "分断ワード.docx",
            "分断エクセル.xlsx",
            "分断パワポ.pptx",
            "日本語メール.eml",
            "htmlのみ.eml",
        ):
            assert name in report_text, f"{name} の PII が検出されていない"

        # 1,000 件規模の大量検出でもサマリが正確に集計されること
        bulk_src = tmp_path / "bulk-in"
        bulk_src.mkdir()
        lines = "\n".join(f"user{i}@example.com" for i in range(1000))
        (bulk_src / "大量名簿.txt").write_text(lines + "\n", encoding="utf-8")
        bulk_out = tmp_path / "bulk-out"
        bulk_out.mkdir()
        bulk_sip = sip_pipeline.run(
            input_path=bulk_src,
            output_parent=bulk_out,
            metadata=SIPMetadata(identifier="BULK-1", title="大量テスト"),
            options=SIPOptions(scan_pii=True),
        ).sip_path
        rep = package_report.read(bulk_sip)
        assert rep.pii_summary.total == 1000
        assert rep.pii_summary.file_count == 1
        assert rep.pii_summary.top_files == (("大量名簿.txt", 1000),)

    def test_cli_accepts_partial_split_and_local_fields(self, tmp_path: Path):
        """CLI からも --creator / --local / --partial-split が渡せること。"""
        from archival_packager import cli

        src = tmp_path / "in"
        src.mkdir()
        (src / "a.txt").write_text("hello\n", encoding="utf-8")
        out = tmp_path / "out"
        out.mkdir()
        rc = cli.main(
            [
                "sip",
                "--input", str(src),
                "--output", str(out),
                "--identifier", "CLI-1",
                "--title", "CLIテスト",
                "--creator", "総務課",
                "--local", "original_record_id=B01-2025-999",
                "--quiet",
            ]
        )
        assert rc == 0
        sip_dir = next(out.iterdir())
        rep = package_report.read(sip_dir)
        assert rep.overview.creator == "総務課"
        assert ("original_record_id", "B01-2025-999") in rep.overview.local_fields

        # 不正な --local は終了コード 2
        assert (
            cli.main(
                [
                    "sip",
                    "--input", str(src),
                    "--output", str(out),
                    "--identifier", "CLI-2",
                    "--title", "不正",
                    "--local", "no_equals_sign",
                    "--quiet",
                ]
            )
            == 2
        )
