"""画面からの登録設定の保存と、「登録（DIP）」モードの組み立て。

なぜこのテストがあるか
----------------------
パスワードを画面から保存できるようにすると、**平文のファイルに残す事故**が
いちばん怖い。CLI は「設定ファイルに秘密を直接書くと拒む」ことで守っているが、
画面の保存は別の入口なので、同じ約束を別に固定する。
実機のキーチェーンを汚さないよう、偽の裏側（メモリ上の辞書）に差し替えて試す。
"""

from __future__ import annotations

import json
import threading
from unittest.mock import MagicMock

import keyring
import keyring.backend
import keyring.errors
import pytest

from archival_packager.core import dip
from archival_packager.core import publish as publishing
from archival_packager.core.publish import store
from archival_packager.ui.publish_panel import PublishPanel

SECRET = "秘密のパスワード-s3cr3t"


class MemoryKeyring(keyring.backend.KeyringBackend):
    priority = 1  # type: ignore[assignment]

    def __init__(self):
        super().__init__()
        self.data: dict[tuple[str, str], str] = {}

    def set_password(self, service, username, password):
        self.data[(service, username)] = password

    def get_password(self, service, username):
        return self.data.get((service, username))

    def delete_password(self, service, username):
        if (service, username) not in self.data:
            raise keyring.errors.PasswordDeleteError("無い")
        del self.data[(service, username)]


@pytest.fixture
def backend(tmp_path, monkeypatch):
    """設定ファイルの置き場とキーチェーンを、テスト用に差し替える。"""
    monkeypatch.setattr(store, "settings_path", lambda: tmp_path / "publish.json")
    previous = keyring.get_keyring()
    fake = MemoryKeyring()
    keyring.set_keyring(fake)
    yield fake
    keyring.set_keyring(previous)


def _values(target):
    out = {}
    for f in target.FIELDS:
        out[f.name] = SECRET if f.secret else f"値-{f.name}"
    return out


class TestStore:
    def test_secret_goes_to_keychain_and_never_to_json(self, backend, tmp_path):
        """秘密がファイルに平文で残らないこと。この仕組みの存在理由。"""
        target = publishing.get_target("archivesspace")
        store.save(target, _values(target))
        text = (tmp_path / "publish.json").read_text(encoding="utf-8")
        assert SECRET not in text
        assert "password" not in json.loads(text)["targets"]["archivesspace"]
        assert backend.data[("archival-packager:archivesspace", "password")] == SECRET

    def test_round_trip(self, backend):
        """保存した値が、次の起動で欄に戻ること（一度入れれば済む、という約束）。"""
        target = publishing.get_target("archivesspace")
        store.save(target, _values(target))
        assert store.load_plain(target)["username"] == "値-username"
        secrets = store.load_secrets(target)
        assert secrets["password"] == SECRET
        assert set(secrets) == {f.name for f in target.FIELDS if f.secret}
        assert store.last_kind() == "archivesspace"

    def test_clearing_a_secret_removes_it(self, backend):
        """空にして保存したら、キーチェーンからも消えること（消したつもりで残さない）。"""
        target = publishing.get_target("archivesspace")
        store.save(target, _values(target))
        store.save(target, {**_values(target), "password": ""})
        assert "password" not in store.load_secrets(target)

    def test_keychain_unavailable_stops_without_plaintext_fallback(self, tmp_path, monkeypatch):
        """キーチェーンが無い環境で、平文に逃がさず、理由を返して止まること。"""
        from keyring.backends.fail import Keyring as FailKeyring

        monkeypatch.setattr(store, "settings_path", lambda: tmp_path / "publish.json")
        previous = keyring.get_keyring()
        keyring.set_keyring(FailKeyring())
        try:
            target = publishing.get_target("archivesspace")
            with pytest.raises(store.SecretStoreError) as exc:
                store.save(target, _values(target))
            assert "キーチェーン" in str(exc.value)
            assert not (tmp_path / "publish.json").exists(), "半端に設定だけ保存された"
            with pytest.raises(store.SecretStoreError):
                store.load_secrets(target)
        finally:
            keyring.set_keyring(previous)

    def test_broken_json_does_not_stop_the_screen(self, backend, tmp_path):
        """壊れた設定ファイルで画面が開かなくなると、直す手段も無くなる。"""
        (tmp_path / "publish.json").write_text("{ 壊れている", encoding="utf-8")
        target = publishing.get_target("archivesspace")
        assert store.load_plain(target) == {}
        assert store.last_kind() == ""


class TestSettingsFromValues:
    def test_missing_required_fields_are_named(self):
        """足りない項目を名指しで返すこと（画面で「何が足りないか」を言うため）。"""
        target = publishing.get_target("archivesspace")
        with pytest.raises(publishing.PublishError) as exc:
            publishing.settings_from_values(target, {"api_url": "http://x"})
        assert "パスワード" in str(exc.value)

    def test_accepts_secret_value_directly(self):
        """画面では秘密を値のまま渡せること。"""
        target = publishing.get_target("archivesspace")
        settings = publishing.settings_from_values(target, _values(target))
        assert settings["password"] == SECRET

    def test_toml_still_rejects_a_secret_written_directly(self):
        """画面用の入口を作っても、CLI の「秘密を直接書かせない」は緩めないこと。"""
        target = publishing.get_target("archivesspace")
        section = {f.name: "x" for f in target.FIELDS}
        with pytest.raises(publishing.PublishError):
            publishing.resolve_settings(target, section)


def _panel(backend):
    page = MagicMock()
    errors: list[str] = []
    panel = PublishPanel(
        page=page, picker=MagicMock(), ui=lambda mutate, target=None: mutate(),
        log=lambda _m: None, clear_log=lambda: None,
        show_error=lambda m, d="": errors.append(m), progress_bar=MagicMock(),
        result_panel=MagicMock(controls=[]), is_on_page=lambda: False,
    )
    return panel, errors


class TestPanel:
    def test_fields_come_from_the_target(self, backend):
        """欄が FIELDS から作られ、秘密の欄は伏せ字になること。"""
        panel, _ = _panel(backend)
        target = publishing.get_target("archivesspace")
        assert set(panel.state.fields) == {f.name for f in target.FIELDS}
        for f in target.FIELDS:
            assert panel.state.fields[f.name].password is f.secret

    def test_saved_values_are_filled_in(self, backend):
        """保存済みなら、開いたときに欄が埋まっていること。"""
        target = publishing.get_target("archivesspace")
        store.save(target, _values(target))
        panel, _ = _panel(backend)
        assert panel.state.fields["password"].value == SECRET
        assert panel.state.fields["username"].value == "値-username"

    def test_buttons_stay_disabled_until_everything_is_set(self, backend, tmp_path):
        """設定・AIP・出力先が揃うまで押せず、理由が出ること。"""
        panel, _ = _panel(backend)
        assert panel.run_button.disabled and panel.hint.value
        target = publishing.get_target("archivesspace")
        for name, tf in panel.state.fields.items():
            tf.value = _values(target)[name]
        panel.state.aip = tmp_path / "aip"
        panel.state.out = tmp_path / "out"
        panel._refresh()
        assert not panel.run_button.disabled and not panel.dry_button.disabled

    def test_destination_inside_the_aip_is_refused(self, backend, tmp_path):
        """DIP の出力先が AIP の中だと、AIP に書き込んでしまうので押せないこと。"""
        panel, _ = _panel(backend)
        target = publishing.get_target("archivesspace")
        for name, tf in panel.state.fields.items():
            tf.value = _values(target)[name]
        (tmp_path / "aip" / "x").mkdir(parents=True)
        panel.state.aip = tmp_path / "aip"
        panel.state.out = tmp_path / "aip" / "x"
        panel._refresh()
        assert panel.run_button.disabled

    def test_errors_are_shown_and_buttons_come_back(self, backend, tmp_path, monkeypatch):
        """登録が失敗したら平易な文で出し、ボタンを元に戻すこと（黙って終わらせない）。"""
        panel, errors = _panel(backend)
        target = publishing.get_target("archivesspace")
        for name, tf in panel.state.fields.items():
            tf.value = _values(target)[name]
        panel.state.aip = tmp_path / "aip"
        panel.state.out = tmp_path / "out"

        def boom(_path):
            raise dip.DipError("識別子がありません")

        monkeypatch.setattr(dip, "read_aip", boom)
        panel._publish_worker(dry_run=True)
        assert errors == ["識別子がありません"]
        assert not panel.run_button.disabled

    def test_worker_runs_off_the_ui_thread(self, backend):
        """重い処理を、ボタンの処理の中で直接走らせないこと（画面が固まる）。"""
        import inspect

        source = inspect.getsource(PublishPanel._start)
        assert "threading.Thread" in source
        assert threading  # import の目的を明示


def _walk(root) -> list:
    import flet as ft

    found: list = []

    def walk(c):
        found.append(c)
        for attr in ("controls", "content", "title", "subtitle", "destinations"):
            v = getattr(c, attr, None)
            if isinstance(v, list):
                [walk(i) for i in v if isinstance(i, ft.Control)]
            elif isinstance(v, ft.Control):
                walk(v)

    walk(root)
    return found


class TestNavigationWiring:
    """左のナビゲーションで「作る」と「登録先へ送る」を分けていること。

    登録（DIP）は SIP / AIP を作る流れの一部ではない。以前は「何を作るか」の
    ラジオに第 4 の選択肢として並べていたため、作る流れの続きに見えた。
    持ち主の判断で、登録先の設定は専用のページに置く形にした。
    """

    def _screen(self):
        from archival_packager.ui import app

        page = MagicMock()
        app.main(page)
        return app, page, _walk(page.add.call_args[0][0])

    def test_default_destination_is_create(self):
        """起動直後は「作る」。主な用途に余計な 1 クリックを足さないため。"""
        import flet as ft

        app, page, found = self._screen()
        nav = next(c for c in found if isinstance(c, ft.NavigationRail))
        assert nav.selected_index == app.NAV_CREATE
        assert any(getattr(c, "content", None) == "実行" for c in found)
        assert not any(getattr(c, "content", None) == "登録する" for c in found)

    def test_dip_is_not_in_the_sip_aip_switch(self):
        """SIP / AIP の切り替えに DIP が混ざっていないこと。"""
        import flet as ft

        app, page, found = self._screen()
        radio = next(c for c in found if isinstance(c, ft.RadioGroup))
        values = {r.value for r in _walk(radio) if isinstance(r, ft.Radio)}
        assert values == {app.MODE_SIP, app.MODE_AIP, app.MODE_FULL}
        assert not hasattr(app, "MODE_DIP")

    def test_publish_destination_shows_the_panel(self):
        """「登録先へ送る」に切り替えると登録用の欄が出て、作るの実行ボタンは出ない。"""
        import flet as ft

        app, page, found = self._screen()
        nav = next(c for c in found if isinstance(c, ft.NavigationRail))
        nav.selected_index = app.NAV_PUBLISH
        nav.on_change(MagicMock(control=nav))
        found = _walk(page.add.call_args[0][0])
        assert any(getattr(c, "content", None) == "登録する" for c in found)
        assert not any(getattr(c, "content", None) == "実行" for c in found)

    def test_after_aip_the_button_routes_to_publish_with_the_path(self, tmp_path, monkeypatch):
        """AIP を作ったあとのボタンで、その AIP を入れた状態で登録先のページに移ること。

        AIP の場所を選び直させない。ただし送信そのものはそのページで確かめてから行う。
        """
        import asyncio
        from unittest.mock import AsyncMock

        import flet as ft
        from flet.controls.base_control import BaseControl

        from archival_packager.ui import app

        # 画面の無い環境では個々のコントロールの update() が使えない
        monkeypatch.setattr(BaseControl, "update", lambda self: None)
        page = MagicMock()
        page.run_task.side_effect = lambda f: asyncio.run(f())  # ui() をその場で実行する

        class Now:
            def __init__(self, target=None, **_k):
                self.target = target

            def start(self):
                self.target()

        monkeypatch.setattr(app.threading, "Thread", Now)
        aip = tmp_path / "out" / "AIP-1"
        fake = MagicMock(aip_path=aip, original_count=1, derivative_count=0, warnings=[],
                         mets_path=None, zip_path=None)
        monkeypatch.setattr(app.aip_pipeline, "run", lambda **_k: fake)
        monkeypatch.setattr(app.sip_reader, "looks_like_sip", lambda _p: True)
        app.main(page)
        found = _walk(page.add.call_args[0][0])
        picker = next(
            c[0][0] for c in page.services.append.call_args_list
            if isinstance(c[0][0], ft.FilePicker)
        )
        (tmp_path / "sip").mkdir()
        (tmp_path / "out").mkdir()
        picker.get_directory_path = AsyncMock(
            side_effect=[str(tmp_path / "sip"), str(tmp_path / "out")])
        choosers = [c for c in found if getattr(c, "content", None) == "フォルダを選ぶ"]
        radio = next(c for c in found if isinstance(c, ft.RadioGroup))
        radio.value = app.MODE_AIP
        radio.on_change(MagicMock())
        for chooser in choosers:
            asyncio.run(chooser.on_click(MagicMock()))
        run = next(c for c in found if getattr(c, "content", None) == "実行")
        assert not run.disabled
        run.on_click(MagicMock())

        found = _walk(page.add.call_args[0][0])
        send = next(c for c in found if getattr(c, "content", None) == "この AIP を登録先へ送る")
        send.on_click(MagicMock())

        nav = next(c for c in _walk(page.add.call_args[0][0]) if isinstance(c, ft.NavigationRail))
        assert nav.selected_index == app.NAV_PUBLISH
        found = _walk(page.add.call_args[0][0])
        assert any(getattr(c, "value", None) == str(aip) for c in found), "AIP の場所が入っていない"

    def test_field_labels_are_translated_in_english(self):
        """登録先の設定欄の名前が、英語の画面で日本語のままにならないこと。

        項目名は core（日本語）が持つので、画面に出すときに引き直す。
        """
        from archival_packager import i18n

        before = i18n.current_language()
        try:
            i18n.set_language("en")
            from archival_packager.ui.publish_panel import _field_texts

            texts = _field_texts()
            for f in publishing.get_target("archivesspace").FIELDS:
                for original in (f.label, f.hint):
                    if original:
                        assert texts[original] != original, f"未訳: {original}"
        finally:
            i18n.set_language(before)
