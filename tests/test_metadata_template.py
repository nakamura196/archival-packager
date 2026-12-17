"""組織ごとのメタデータ・テンプレートと、機関独自メタデータ（METS OTHER）のテスト。

2026-11-27 の東大文書館（森本先生）との研究会を踏まえた設計の検証:
  - 基本項目は Dublin Core（dc / dcterms）に限定し、AtoM / Archivematica と相互運用する。
  - 機関独自の項目（原課レコード番号など）は key-value として持ち、METS の
    MDTYPE="OTHER"（dmdSec_local）に分離して書き出す。
  - 組織ごとのテンプレートは rules.toml と同じフォルダの TOML で管理し、壊れた設定でも
    黙って落とさず警告付きで組み込みテンプレートにフォールバックする。
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from lxml import etree

from archival_packager.core import (
    aip_pipeline,
    mets,
    package_report,
    sip_mets,
    sip_pipeline,
)
from archival_packager.core import metadata_template as mt
from archival_packager.core.aip_models import AIPFile, AIPOptions, DescriptiveMetadata
from archival_packager.core.models import LocalField, SIPMetadata, SIPOptions
from archival_packager.ui import settings, viewer

SCHEMAS = Path(__file__).parent / "schemas"


class TestTemplateConfig:
    """テンプレート TOML の読み書き・バリデーション・耐障害性。"""

    def test_builtin_templates_load_without_user_file(self, tmp_path: Path):
        """設定ファイルがまだ無くても組み込みテンプレート 2 種が読めること。"""
        cfg = mt.load(tmp_path / "missing.toml")
        ids = [t.id for t in cfg.templates]
        assert "standard" in ids
        assert "archives-original-id" in ids
        assert cfg.default_id == "standard"
        assert cfg.warnings == ()

        arch = cfg.get("archives-original-id")
        assert "creator" in arch.dc_fields
        assert "access_rights" in arch.dc_fields
        assert any(f.key == "original_record_id" for f in arch.local_fields)

    def test_save_and_reload_roundtrip(self, tmp_path: Path):
        """組織テンプレートを保存して読み戻しても、すべての定義が保たれること。"""
        cfg_path = tmp_path / "metadata-templates.toml"
        base = mt.load(cfg_path)
        custom = mt.MetadataTemplate(
            id="utokyo-archives",
            name="東京大学文書館（法人文書）",
            dc_fields=("creator", "language", "access_rights"),
            local_fields=(
                mt.TemplateField(
                    key="original_record_id",
                    label="元の番号（原課レコード番号）",
                    hint="B01-2025-00123",
                    required=True,
                ),
                mt.TemplateField(
                    key="transferring_office",
                    label="移管元部局",
                ),
            ),
            builtin=False,
        )
        new_cfg = mt.TemplateConfig(
            default_id="utokyo-archives",
            templates=(*base.templates, custom),
        )
        mt.save(new_cfg, cfg_path)

        reloaded = mt.load(cfg_path)
        assert reloaded.warnings == ()
        assert reloaded.default_id == "utokyo-archives"
        got = reloaded.get(None)
        assert got.id == "utokyo-archives"
        assert got.name == "東京大学文書館（法人文書）"
        assert got.dc_fields == ("creator", "language", "access_rights")
        assert len(got.local_fields) == 2
        assert got.local_fields[0].key == "original_record_id"
        assert got.local_fields[0].required is True
        assert got.local_fields[1].key == "transferring_office"

    def test_broken_toml_warns_and_falls_back_to_builtin(self, tmp_path: Path):
        """壊れた設定ファイルでアプリが落ちず、警告を出して組み込みで動くこと。"""
        cfg_path = tmp_path / "metadata-templates.toml"
        cfg_path.write_text("[[template\nbroken = [", encoding="utf-8")
        cfg = mt.load(cfg_path)
        assert cfg.warnings
        assert cfg.get(None).id == "standard"

    def test_invalid_keys_are_rejected_with_warnings(self, tmp_path: Path):
        """XML 属性に安全でないキー（空白や日本語キー等）は黙って通さず警告すること。"""
        cfg_path = tmp_path / "metadata-templates.toml"
        cfg_path.write_text(
            '[[template]]\nid = "org-1"\nname = "テスト"\n'
            '[[template.field]]\nkey = "bad key!"\nlabel = "不正"\n'
            '[[template.field]]\nkey = "valid_key"\nlabel = "正常"\n',
            encoding="utf-8",
        )
        cfg = mt.load(cfg_path)
        assert any("bad key!" in w for w in cfg.warnings)
        got = cfg.get("org-1")
        assert [f.key for f in got.local_fields] == ["valid_key"]

    def test_settings_screen_builds(self, tmp_path: Path):
        """設定画面が最後まで組み立てられること。"""
        ctrl = settings.build(
            on_close=lambda: None,
            on_saved=lambda: None,
            config_path=tmp_path / "metadata-templates.toml",
        )
        assert ctrl is not None


class TestLocalMetadataEndToEnd:
    """SIP 作成 → AIP 作成 → METS / CSV / ビューアまで独自メタデータが貫通すること。"""

    def test_dc_and_local_metadata_flow_through_sip_and_aip(self, tmp_path: Path):
        """追加 DC 項目と独自項目（OTHER）が SIP→AIP で継承され、公式 XSD と AtoM CSV にも適合すること。"""
        src = tmp_path / "in"
        src.mkdir()
        (src / "議事録.txt").write_text("議事録本文\n", encoding="utf-8")
        sip_out = tmp_path / "sip-out"
        sip_out.mkdir()
        aip_out = tmp_path / "aip-out"
        aip_out.mkdir()

        sip_res = sip_pipeline.run(
            input_path=src,
            output_parent=sip_out,
            metadata=SIPMetadata(
                identifier="AP-2026-001",
                title="入試実施記録",
                date_note="2025年度",
                scope_note="前期・後期日程の記録",
                creator="入試課",
                language="ja",
                access_rights="30年間非公開",
                local_fields=(
                    LocalField(
                        key="original_record_id",
                        value="B01-2025-00123",
                        label="元の番号（原課レコード番号）",
                    ),
                    LocalField(
                        key="office_note",
                        value="A&B <確認済>",
                        label="備考",
                    ),
                ),
            ),
            options=SIPOptions(make_bag=True),
        )

        # 1. atom-import.csv に追加 DC 項目が入っていること（AtoM 互換）
        subdoc = sip_res.sip_path / "data" / "metadata" / "submissionDocumentation"
        atom_rows = list(
            csv.DictReader(io.StringIO((subdoc / "atom-import.csv").read_text(encoding="utf-8")))
        )
        assert atom_rows[0]["eventActors"] == "入試課"
        assert atom_rows[0]["language"] == "ja"
        assert atom_rows[0]["accessConditions"] == "30年間非公開"

        # 2. local-metadata.csv が作られ、sip-mets.xml に dmdSec_whole + dmdSec_local が入り XSD 適合
        assert (subdoc / "local-metadata.csv").is_file()
        sip_mets_doc = etree.parse(str(subdoc / sip_mets.FILE_NAME)).getroot()
        schema = etree.XMLSchema(etree.parse(str(SCHEMAS / "mets-with-premis.xsd")))
        assert schema.validate(sip_mets_doc), schema.error_log
        mns = {"mets": mets.METS_NS, "local": mets.LOCAL_NS}
        assert sip_mets_doc.find("mets:dmdSec[@ID='dmdSec_local']", mns) is not None
        assert sip_mets_doc.find("mets:structMap/mets:div", mns).get("DMDID") == (
            "dmdSec_whole dmdSec_local"
        )

        # 3. SIP から AIP を作成すると、GUI で再入力しなくても継承されること
        aip_res = aip_pipeline.run(
            sip_root=sip_res.sip_path,
            output_parent=aip_out,
            options=AIPOptions(normalize=False),
        )
        aip_mets_doc = etree.parse(str(aip_res.mets_path)).getroot()
        assert schema.validate(aip_mets_doc), schema.error_log
        local_sec = aip_mets_doc.find("mets:dmdSec[@ID='dmdSec_local']", mns)
        assert local_sec is not None
        md_wrap = local_sec.find("mets:mdWrap", mns)
        assert md_wrap.get("MDTYPE") == "OTHER"
        assert md_wrap.get("OTHERMDTYPE") == "LOCAL"
        fields = {
            el.get("key"): (el.get("label"), el.text)
            for el in local_sec.iterfind(".//local:field", mns)
        }
        assert fields["original_record_id"] == ("元の番号（原課レコード番号）", "B01-2025-00123")
        assert fields["office_note"] == ("備考", "A&B <確認済>")

        # 4. package_report が SIP・AIP の両方から DC と独自項目を読み取れること
        for pkg in (sip_res.sip_path, aip_res.aip_path):
            rep = package_report.read(pkg)
            assert rep.overview.creator == "入試課"
            assert rep.overview.language == "ja"
            assert rep.overview.access_rights == "30年間非公開"
            assert ("元の番号（原課レコード番号）", "B01-2025-00123") in rep.overview.local_fields
            assert ("備考", "A&B <確認済>") in rep.overview.local_fields

        # 5. ビューアが落ちずに組み立てられ、独自項目が表示されること
        import flet as ft

        texts: list[str] = []
        stack = [viewer.build(aip_res.aip_path, on_close=lambda: None)]
        while stack:
            c = stack.pop()
            if isinstance(c, ft.Text) and c.value:
                texts.append(c.value)
            for attr in ("controls", "content", "tabs"):
                child = getattr(c, attr, None)
                if isinstance(child, list):
                    stack.extend(child)
                elif child is not None:
                    stack.append(child)
        assert "B01-2025-00123" in texts
        assert "入試課" in texts

    def test_no_local_files_or_dmdsec_when_empty(self, tmp_path: Path):
        """独自項目が空のときは local-metadata.csv も dmdSec_local も作らないこと（既存互換）。"""
        src = tmp_path / "in"
        src.mkdir()
        (src / "a.txt").write_text("hello\n", encoding="utf-8")
        out = tmp_path / "out"
        out.mkdir()
        sip_res = sip_pipeline.run(
            input_path=src,
            output_parent=out,
            metadata=SIPMetadata(identifier="ID-1", title="基本のみ"),
            options=SIPOptions(make_bag=False),
        )
        subdoc = sip_res.sip_path / "metadata" / "submissionDocumentation"
        assert not (subdoc / "local-metadata.csv").exists()
        doc = etree.parse(str(subdoc / sip_mets.FILE_NAME)).getroot()
        mns = {"mets": mets.METS_NS}
        assert doc.find("mets:dmdSec[@ID='dmdSec_local']", mns) is None
        assert doc.find("mets:structMap/mets:div", mns).get("DMDID") == "dmdSec_whole"

    def test_streaming_mets_matches_in_memory_with_local_fields(self):
        """独自項目を含む場合も、逐次書き出し版と一括生成版の METS が 1 バイト単位で一致すること。"""
        f = AIPFile(
            relative_path="a.txt",
            absolute_path=Path("/x/a.txt"),
            size_bytes=10,
            uuid="u1",
            sha256="a" * 64,
            puid="x-fmt/111",
            format_name="Plain Text File",
        )
        desc = DescriptiveMetadata(
            identifier="ID-1",
            title="一致検証",
            local_fields=(
                LocalField(key="original_record_id", value="B01-2025-999", label="元の番号"),
            ),
        )
        kwargs = {
            "aip_uuid": "aip-1",
            "files": [f],
            "agents": [],
            "descriptive": desc,
            "created_iso": "2026-12-15T00:00:00Z",
        }
        assert mets.build_mets(**kwargs) == mets._build_mets_in_memory(**kwargs)
