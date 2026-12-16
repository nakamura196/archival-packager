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

        # 2. 編成後に「前期.txt」だけを切り出して子 SIP を作成
        child_src = tmp_path / "child-in"
        child_src.mkdir()
        (child_src / "前期.txt").write_text("前期日程\n", encoding="utf-8")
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
        verdicts = {r["配列前パス"]: r["判定"] for r in rows}
        assert verdicts["前期.txt"] == "一致"
        assert verdicts["後期.txt"] == "他パッケージへ分割（未収録）"
        assert verdicts["推薦.txt"] == "他パッケージへ分割（未収録）"

        # 3. 子 SIP → 子 AIP を作成すると、元 SIP の UUID が PREMIS relationship に記録され XSD 適合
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
        rels = aip_doc.findall(".//premis:object/premis:relationship", pns)
        assert rels, "元受入 SIP への PREMIS relationship が記録されていない"
        assert any(
            r.findtext("premis:relationshipSubType", namespaces=pns) == "has source"
            and r.findtext(
                "premis:relatedObjectIdentifier/premis:relatedObjectIdentifierValue",
                namespaces=pns,
            )
            == orig_uuid
            for r in rels
        )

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
        )
        kwargs = {
            "aip_uuid": "aip-split",
            "files": [f],
            "agents": [],
            "descriptive": DescriptiveMetadata(title="分割後"),
            "created_iso": "2026-12-15T00:00:00Z",
            "source_sip_uuid": "11111111-2222-3333-4444-555555555555",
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
