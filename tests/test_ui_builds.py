"""画面を最後まで組み立てられることを確かめる。

なぜ要るか
----------
0.1.4 は起動した瞬間に落ちた。原因は 2 つとも「画面を組み立てる途中」にあった。

  1. ft.ExpansionTile に、Flet 0.86 には無い引数を渡していた
  2. まだ画面に載っていないコントロールの .page を読んでいた
     （Flet 0.86 では None ではなく RuntimeError が返る）

どちらも、出力の正しさを見るテストでは触れない場所だった。
CI の起動確認も「窓が出たか」しか見ておらず、窓の中が Flet の
エラー画面になっていても通ってしまう。

ここでは偽の Page を渡して main() を最後まで走らせる。画面の描画は要らないので、
macOS でも Windows でも Linux でも同じように動く。
"""

from __future__ import annotations

from unittest.mock import MagicMock

from archival_packager.ui import about, app


def test_main_builds_the_whole_screen():
    page = MagicMock()
    app.main(page)
    assert page.add.call_count == 1, "画面を page に載せていない"


def test_about_screen_builds():
    control = about.build(on_close=lambda: None)
    assert control is not None


def test_main_does_not_touch_page_before_adding():
    """page.add より前に .update() を呼んでいないこと。

    呼ぶと Flet が「まだ画面に載っていない」と言って落ちる。
    順番を入れ替えたときに気づけるよう、ここで押さえる。
    """
    page = MagicMock()
    calls: list[str] = []
    page.add.side_effect = lambda *_a, **_k: calls.append("add")
    page.update.side_effect = lambda *_a, **_k: calls.append("update")
    app.main(page)
    assert "add" in calls
    assert calls.index("add") == 0 or "update" not in calls[: calls.index("add")]


class TestRunButtonBecomesPressable:
    """実行ボタンが押せるようになるまでを、実際に画面を動かして確かめる。

    「実行ボタンを押せない」という報告を受けた。仕様どおり（素材フォルダ・
    出力先・タイトルが揃うまで押せない）だったが、**なぜ押せないのかが
    画面に出ていなかった**。仕様が変わったときに気づけるよう、
    ここで順序ごと押さえる。
    """

    def _screen(self):
        import flet as ft

        page = MagicMock()
        app.main(page)

        picker = next(
            c[0][0]
            for c in page.services.append.call_args_list
            if isinstance(c[0][0], ft.FilePicker)
        )

        found: list = []

        def walk(control):
            found.append(control)
            for attr in ("controls", "content", "title", "subtitle", "leading", "trailing"):
                value = getattr(control, attr, None)
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, ft.Control):
                            walk(item)
                elif isinstance(value, ft.Control):
                    walk(value)

        walk(page.add.call_args[0][0])
        return picker, found

    def test_pressable_only_after_everything_is_chosen(self, tmp_path):
        import asyncio
        from unittest.mock import AsyncMock

        import flet as ft

        picker, found = self._screen()
        run = next(c for c in found if getattr(c, "content", None) == "実行")
        choosers = [c for c in found if getattr(c, "content", None) == "フォルダを選ぶ"]
        title = next(
            c
            for c in found
            if isinstance(c, ft.TextField) and c.label and "タイトル" in c.label
        )

        assert run.disabled, "何も選んでいないのに押せる"

        (tmp_path / "in").mkdir()
        (tmp_path / "out").mkdir()
        picker.get_directory_path = AsyncMock(
            side_effect=[str(tmp_path / "in"), str(tmp_path / "out")])
        for chooser in choosers:
            asyncio.run(chooser.on_click(MagicMock()))
        assert run.disabled, "タイトルが空でも押せてしまう"

        title.value = "テスト資料"
        title.on_change(MagicMock())
        assert not run.disabled, "すべて埋めても押せない"

    def test_destination_inside_the_input_is_not_pressable(self, tmp_path):
        """出力先に資料のフォルダ（の中）を選んだら押せないこと。

        押せてしまい、SIP が原本のフォルダの中に作られていた。
        押せない理由は、出力先の欄の下に出す。
        """
        import asyncio
        from unittest.mock import AsyncMock

        import flet as ft

        picker, found = self._screen()
        run = next(c for c in found if getattr(c, "content", None) == "実行")
        choosers = [c for c in found if getattr(c, "content", None) == "フォルダを選ぶ"]
        title = next(
            c
            for c in found
            if isinstance(c, ft.TextField) and c.label and "タイトル" in c.label
        )
        (tmp_path / "in" / "sub").mkdir(parents=True)
        picker.get_directory_path = AsyncMock(
            side_effect=[str(tmp_path / "in"), str(tmp_path / "in" / "sub")])
        for chooser in choosers:
            asyncio.run(chooser.on_click(MagicMock()))
        title.value = "テスト資料"
        title.on_change(MagicMock())
        assert run.disabled
        assert any(
            isinstance(c, ft.Text) and c.visible and "出力先が資料のフォルダの中" in (c.value or "")
            for c in found
        )

    def test_switching_to_aip_drops_the_source_folder(self, tmp_path):
        """素材のフォルダを選んだまま「AIP 作成」に切り替えたら、入力を外すこと。

        外さずにいたため、素材のフォルダを入力にしたまま AIP 作成を実行できた
        （処理を始めてから「objects/ が見つかりません」で落ちる）。
        入力ボタンの文字も「SIP のフォルダを選ぶ」に変わること
        （Flet 0.86 では text ではなく content。以前は変わっていなかった）。
        """
        import asyncio
        from unittest.mock import AsyncMock

        import flet as ft

        picker, found = self._screen()
        run = next(c for c in found if getattr(c, "content", None) == "実行")
        choosers = [c for c in found if getattr(c, "content", None) == "フォルダを選ぶ"]
        mode = next(c for c in found if isinstance(c, ft.RadioGroup))
        (tmp_path / "in").mkdir()
        (tmp_path / "out").mkdir()
        (tmp_path / "in" / "memo.txt").write_text("x")
        picker.get_directory_path = AsyncMock(
            side_effect=[str(tmp_path / "in"), str(tmp_path / "out")])
        for chooser in choosers:
            asyncio.run(chooser.on_click(MagicMock()))

        # 画面の無い page では Control.update() が使えないので、呼ばれても何もしない形にする
        for c in found:
            if isinstance(c, ft.Column):
                c.update = lambda: None
        mode.value = "aip"
        mode.on_change(MagicMock())
        assert run.disabled, "素材のフォルダのまま AIP 作成を押せる"
        assert choosers[0].content == "SIP のフォルダを選ぶ"

        # 素材のフォルダを選び直しても、SIP ではないと欄の下に出て押せない
        picker.get_directory_path = AsyncMock(return_value=str(tmp_path / "in"))
        asyncio.run(choosers[0].on_click(MagicMock()))
        assert run.disabled
        assert any(
            isinstance(c, ft.Text) and c.visible and "SIP ではありません" in (c.value or "")
            for c in found
        )

    def test_options_are_above_the_descriptive_metadata(self):
        """「オプション」を「記述メタデータ」より上に置くこと。

        既定のウィンドウ（1000x880）では、左の列は「担当者名」のあたりで
        切れる。記述メタデータは 5 欄あって縦に長く、その下にオプションを
        置くと**画面に出ない**。個人情報の走査もウイルス検査も、スクロール
        しないと存在に気づけない状態になっていた。

        高さを 880 に上げてこれを直した記録が app.py に残っているが、
        そのあと実行ボタンを下に固定した改修が入り、その高さぶんだけ
        押し戻されて元に戻っていた。**前の修正を後の修正が打ち消した。**
        並び順で押さえておけば、高さの取り合いで再発しない。
        """
        import flet as ft

        _, found = self._screen()
        headings = [
            i for i, c in enumerate(found)
            if isinstance(c, ft.Text) and c.value in ("オプション", "資料の説明")
        ]
        labels = [found[i].value for i in headings]
        assert labels == ["オプション", "資料の説明"], labels

    def test_says_what_is_missing(self, tmp_path):
        """押せない理由を画面に出すこと。灰色のボタンだけでは伝わらない。"""
        import asyncio
        from unittest.mock import AsyncMock

        import flet as ft

        picker, found = self._screen()
        hints = [
            c.value
            for c in found
            if isinstance(c, ft.Text) and c.value and "押せます" in c.value
        ]
        assert hints, "何が足りないのかを書いていない"
        assert "タイトル" in hints[0] and "出力先" in hints[0]

        picker.get_directory_path = AsyncMock(return_value=str(tmp_path))
        for chooser in [c for c in found if getattr(c, "content", None) == "フォルダを選ぶ"]:
            asyncio.run(chooser.on_click(MagicMock()))
        title = next(
            c for c in found
            if isinstance(c, ft.TextField) and c.label and "タイトル" in c.label
        )
        title.value = "テスト資料"
        title.on_change(MagicMock())

        remaining = [
            c.value
            for c in found
            if isinstance(c, ft.Text) and c.value and "押せます" in c.value
        ]
        assert not remaining, f"すべて埋めたのに案内が残っている: {remaining}"


class TestPackageContentsViews:
    """「パッケージの中身」の表・画像・テキストの表示を組み立てられること。

    表示は人が目で見て確かめた（2026-10-27）。ここでは 0.1.4 のように
    Flet に無い引数を渡して落ちることがないか、組み立てだけを見る。
    """

    def test_each_kind_builds(self, tmp_path):
        from PIL import Image

        from archival_packager.ui import viewer

        csv_path = tmp_path / "a.csv"
        csv_path.write_text("識別子,タイトル\nD-001,大仙市 文書\n", encoding="utf-8")
        img_path = tmp_path / "a.tif"
        Image.new("RGB", (20, 10), "red").save(img_path)
        broken = tmp_path / "b.png"
        broken.write_bytes(b"\x89PNG\r\n\x1a\nxx")
        xml_path = tmp_path / "a.xml"
        xml_path.write_text("<a b='c'/>", encoding="utf-8")

        assert viewer._table_view(csv_path, on_text=lambda: None) is not None
        assert viewer._image_view(img_path) is not None
        assert viewer._image_view(broken) is not None  # 落ちずに「表示できません」を返す
        assert viewer._text_view(xml_path) is not None
        assert viewer._file_header(csv_path) is not None

    def test_long_tree_names_are_cut_not_overlapping(self, tmp_path):
        """長いフォルダ名が、隣の内容の欄に重なって描かれた（2026-10-29、0.1.9）。

        AIP の transfer-<SIP の名前>-<UUID>/ がツリーの幅に収まらなかった。
        名前は行の残り幅に収め、1 行で「…」で切り、全体はツールチップで見せる。
        """
        import flet as ft

        from archival_packager.ui import viewer

        long_name = "transfer-2026-10-29 2-b2d4d0ac-93c3-4a48-b439-a65c685811d6"
        (tmp_path / long_name).mkdir()
        (tmp_path / long_name / "METS.xml").write_text("<a/>", encoding="utf-8")

        labels = []
        stack = [viewer._raw_browser(tmp_path)]
        while stack:
            c = stack.pop()
            if isinstance(c, ft.Text) and c.value in (long_name, "METS.xml"):
                labels.append(c)
            for attr in ("controls", "content"):
                child = getattr(c, attr, None)
                if isinstance(child, list):
                    stack.extend(child)
                elif child is not None:
                    stack.append(child)
        assert len(labels) == 2
        for label in labels:
            assert label.expand and label.max_lines == 1
            assert label.overflow == ft.TextOverflow.ELLIPSIS
            assert label.tooltip == label.value

    def test_column_width_counts_japanese_as_wide(self):
        """表の部品に列幅を任せたら、日本語の列が 1 字ぶん狭く測られて「昭和2年」が切れた。"""
        from archival_packager.ui import viewer

        narrow, wide = viewer._column_widths([["h", "h"], ["1234", "昭和2年"]])
        assert wide > narrow
        (capped,) = viewer._column_widths([["h"], ["長" * 200]])
        assert capped == viewer._CELL_MAX_WIDTH

    def test_bagit_option_is_enabled_by_default_in_gui(self):
        """GUI では BagIt 梱包を既定でオンにする（2026-11-27 研究会での指摘）。"""
        import flet as ft

        _, found = TestRunButtonBecomesPressable()._screen()
        bag_cb = next(
            c for c in found
            if isinstance(c, ft.Checkbox) and c.data == "BagIt 形式でまとめる"
        )
        assert bag_cb.value is True

    def test_overview_shows_date_and_description(self, tmp_path):
        """ビューアの「概要」に、手入力した年代と内容・範囲も表示されること。"""
        import flet as ft

        from archival_packager.core import sip_pipeline
        from archival_packager.core.models import SIPMetadata, SIPOptions
        from archival_packager.ui import viewer

        src = tmp_path / "in"
        src.mkdir()
        (src / "a.txt").write_text("hello\n", encoding="utf-8")
        out = tmp_path / "out"
        out.mkdir()
        sip = sip_pipeline.run(
            input_path=src,
            output_parent=out,
            metadata=SIPMetadata(
                identifier="ID-2026",
                title="勤務状況",
                date_note="2026年9月",
                scope_note="9月の勤務表一式",
            ),
            options=SIPOptions(),
        ).sip_path

        texts: list[str] = []
        stack = [viewer.build(sip, on_close=lambda: None)]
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
        assert "2026年9月" in texts
        assert "9月の勤務表一式" in texts
