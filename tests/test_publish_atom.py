"""DIP → 登録先（AtoM）の流れ。

AtoM は本物を立てずに、受け口（apDipFilesPlugin）の応答を真似る小さな偽物で確かめる。
本物（2.10.2）での確認は手元の試験環境で行った（core/publish/atom.py の注）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from archival_packager.core import dip, publish
from archival_packager.core.publish import atom

from .test_publish import _make_aip

UUID_OTHER = "11111111-2222-4333-8444-555555555555"


class FakeAtom:
    """apDipFilesPlugin の受け口だけを真似る（AP は AtoM のほかの API を使わない）。"""

    def __init__(self) -> None:
        self.records = [
            {"id": 6, "slug": "summer-course", "title": "夏季講習会の参加者",
             "identifier": "002-001", "top_identifier": "PH-001", "has_digital_object": False},
            {"id": 12, "slug": "board-minutes", "title": "理事会議事録",
             "identifier": "002-001", "top_identifier": "AD-001", "has_digital_object": False},
        ]
        #: (親の slug, AIP の UUID) → {位置: 送られた本文}
        self.items: dict[tuple[str, str], dict[int, bytes]] = {}
        self.calls: list[str] = []
        self.installed = True
        self.max_upload_bytes = 64 * 1024 * 1024

    def __call__(self, req):
        url = urlparse(req.full_url)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.calls.append(f"{req.method} {url.path}")
        if req.get_header("Rest-api-key") != "k":
            return 401, b'{"id": "not-authorized"}'
        if not self.installed:
            # 受け口が無いと、/api/* の残りは arRestApiPlugin の「何でも受ける経路」が 404 を返す。
            return 404, b'{"id": "not-found"}'
        if url.path == "/api/dipfiles":
            if "identifier" in q:
                hits = [r for r in self.records if r["identifier"] == q["identifier"]]
                return 200, json.dumps({"records": hits}).encode()
            if "aip_uuid" in q:
                hits = [
                    {**r, "items": len(self.items[(r["slug"], q["aip_uuid"])])}
                    for r in self.records if self.items.get((r["slug"], q["aip_uuid"]))
                ]
                return 200, json.dumps({"records": hits}).encode()
            return 200, json.dumps({"plugin": "apDipFilesPlugin", "version": "0.2.0",
                                    "max_upload_bytes": self.max_upload_bytes}).encode()
        slug = url.path.removeprefix("/api/dipfiles/")
        if req.method == "DELETE":
            return 200, json.dumps({"deleted": len(self.items.pop((slug, q["aip_uuid"]), {}))}).encode()
        if req.method == "POST":
            aip_uuid = re.search(rb'name="aip_uuid"\r\n\r\n([0-9a-f-]+)', req.data).group(1).decode()
            position = int(re.search(rb'name="position"\r\n\r\n(\d+)', req.data).group(1))
            got = self.items.setdefault((slug, aip_uuid), {})
            if position in got:
                return 403, b'{"message": "position already exists"}'
            got[position] = req.data
            return 201, json.dumps({"slug": f"{slug}-{position}"}).encode()
        return 404, b'{"id": "not-found"}'


def _settings(**extra) -> dict:
    return {"url": "http://atom.test/", "api_key": "k", **extra}


@pytest.fixture
def built(tmp_path: Path) -> dip.Dip:
    return dip.build_dip(dip.read_aip(_make_aip(tmp_path, "002-001")), tmp_path / "dip")


class TestPublish:
    def test_same_identifier_in_two_fonds_stops_without_sending(self, built: dip.Dip):
        """AtoM でも識別子は資料群をまたいで重なりうる。勝手に選ぶと別の資料に画像が付く。"""
        fake = FakeAtom()
        with pytest.raises(publish.PublishError, match="2 件"):
            atom.publish(built, _settings(), transport=fake)
        assert not any(c.startswith("POST") for c in fake.calls)

    def test_fonds_narrows_and_each_image_becomes_one_child(self, built: dip.Dip):
        fake = FakeAtom()
        result = atom.publish(built, _settings(fonds="PH-001"), transport=fake)
        assert sorted(fake.items[("summer-course", built.aip_uuid)]) == [1, 2]
        assert result.links == ["http://atom.test/summer-course"]

    def test_republish_clears_old_images_first(self, built: dip.Dip):
        """位置の重複は受け口が 403 で拒む。登録し直しで止まらないよう、先に消す。"""
        fake = FakeAtom()
        s = _settings(fonds="PH-001")
        atom.publish(built, s, transport=fake)
        result = atom.publish(built, s, transport=fake)
        assert len(fake.items[("summer-course", built.aip_uuid)]) == 2
        assert any("前に登録した画像 2 件" in a for a in result.actions)

    def test_dry_run_sends_nothing(self, built: dip.Dip):
        fake = FakeAtom()
        atom.publish(built, _settings(fonds="PH-001"), dry_run=True, transport=fake)
        assert not fake.items
        assert all(c.startswith("GET") for c in fake.calls)

    def test_missing_plugin_is_named(self, built: dip.Dip):
        """受け口が無いときに「404」だけを見せると、利用者には何が足りないか分からない。"""
        fake = FakeAtom()
        fake.installed = False
        with pytest.raises(publish.PublishError, match="apDipFilesPlugin"):
            atom.publish(built, _settings(fonds="PH-001"), transport=fake)

    def test_wrong_key_says_so(self, built: dip.Dip):
        with pytest.raises(publish.PublishError, match="API 鍵"):
            atom.publish(built, _settings(api_key="wrong"), transport=FakeAtom())

    def test_too_large_image_stops_before_sending(self, built: dip.Dip):
        """途中の 1 枚で止まると、半分だけ登録された状態が残る。送る前に全部の大きさを見る。"""
        fake = FakeAtom()
        fake.max_upload_bytes = 10
        with pytest.raises(publish.PublishError, match="超える"):
            atom.publish(built, _settings(fonds="PH-001"), transport=fake)
        assert not fake.items

    def test_unknown_identifier(self, built: dip.Dip):
        with pytest.raises(publish.PublishError, match="見つかりません"):
            atom.publish(built, _settings(fonds="XX"), transport=FakeAtom())


class TestUnpublish:
    def test_removes_only_this_aip(self, built: dip.Dip):
        fake = FakeAtom()
        atom.publish(built, _settings(fonds="PH-001"), transport=fake)
        fake.items[("summer-course", UUID_OTHER)] = {1: b"x"}
        result = atom.unpublish(built.aip_uuid, _settings(), transport=fake)
        assert ("summer-course", built.aip_uuid) not in fake.items
        assert fake.items[("summer-course", UUID_OTHER)]
        assert "2 件を消しました" in result.actions[0]

    def test_dry_run_keeps_everything(self, built: dip.Dip):
        fake = FakeAtom()
        atom.publish(built, _settings(fonds="PH-001"), transport=fake)
        atom.unpublish(built.aip_uuid, _settings(), dry_run=True, transport=fake)
        assert len(fake.items[("summer-course", built.aip_uuid)]) == 2

    def test_nothing_registered(self, built: dip.Dip):
        with pytest.raises(publish.PublishError, match="登録されていません"):
            atom.unpublish(built.aip_uuid, _settings(), transport=FakeAtom())

    def test_rejects_non_uuid(self):
        with pytest.raises(publish.PublishError, match="UUID"):
            atom.unpublish("..", _settings(), transport=FakeAtom())


def test_secret_key_must_not_be_written_in_the_config(tmp_path: Path):
    config = tmp_path / "publish.toml"
    config.write_text('[atom]\nurl="u"\napi_key="secret"\n', encoding="utf-8")
    with pytest.raises(publish.PublishError, match="api_key_env"):
        publish.load_settings(config, "atom")
