"""AIP → DIP → 登録先（ArchivesSpace）の流れ。

ArchivesSpace は本物を立てずに、応答を真似る小さな偽物で確かめる。
本物（v4.2.1）での確認は手元の試験環境で行った（core/publish/archivesspace.py の注）。
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from PIL import Image

from archival_packager.core import aip_pipeline, dip, publish, sip_pipeline
from archival_packager.core.aip_models import AIPOptions
from archival_packager.core.models import SIPMetadata, SIPOptions
from archival_packager.core.publish import archivesspace


def _make_aip(tmp_path: Path, identifier: str | None) -> Path:
    src = tmp_path / "in"
    (src / "photos").mkdir(parents=True)
    Image.new("RGB", (4000, 1000), "#c96").save(src / "photos" / "p001.png")
    Image.new("RGB", (300, 200), "#69c").save(src / "photos" / "p002.jpg")
    (src / "memo.txt").write_text("メモ\n", encoding="utf-8")
    sip_out = tmp_path / "sip"
    sip_out.mkdir()
    sip = sip_pipeline.run(
        input_path=src, output_parent=sip_out,
        metadata=SIPMetadata(identifier=identifier or "", title="夏季講習会の参加者"),
        options=SIPOptions(), progress=lambda _m: None,
    ).sip_path
    aip_out = tmp_path / "aip"
    aip_out.mkdir()
    return aip_pipeline.run(
        sip_root=sip, output_parent=aip_out,
        options=AIPOptions(normalize=False), progress=lambda _m: None,
    ).aip_path


def _tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture
def aip(tmp_path: Path) -> Path:
    return _make_aip(tmp_path, "002-001")


class TestDip:
    def test_makes_access_jpegs_and_leaves_the_aip_untouched(self, aip: Path, tmp_path: Path):
        """AIP は保存用。DIP を作るときに 1 バイトでも書き換えると完全性の記録と食い違う。"""
        before = _tree_digest(aip)
        d = dip.build_dip(dip.read_aip(aip), tmp_path / "dip")
        assert _tree_digest(aip) == before

        assert d.identifier == "002-001"
        assert sorted(f.path for f in d.files) == ["objects/photos/p001.jpg", "objects/photos/p002.jpg"]
        big = next(f for f in d.files if f.source.endswith("p001.png"))
        assert max(big.width, big.height) == dip.ACCESS_MAX_SIDE

    def test_non_images_are_reported_not_dropped(self, aip: Path, tmp_path: Path):
        """閲覧用を作れないものを黙って落とすと、「全部載った」と誤解される。"""
        d = dip.build_dip(dip.read_aip(aip), tmp_path / "dip")
        assert [s.source for s in d.skipped] == ["objects/memo.txt"]
        saved = json.loads((d.root / dip.MANIFEST_NAME).read_text(encoding="utf-8"))
        assert saved["skipped"][0]["source"] == "objects/memo.txt"

    def test_refuses_to_overwrite(self, aip: Path, tmp_path: Path):
        summary = dip.read_aip(aip)
        dip.build_dip(summary, tmp_path / "dip")
        with pytest.raises(dip.DipError):
            dip.build_dip(summary, tmp_path / "dip")

    def test_round_trips_through_the_manifest(self, aip: Path, tmp_path: Path):
        d = dip.build_dip(dip.read_aip(aip), tmp_path / "dip")
        again = dip.load_dip(d.root)
        assert again.aip_uuid == d.aip_uuid and again.files == d.files


class FakeArchivesSpace:
    """ArchivesSpace の API のうち、登録で使う所だけを真似る。"""

    def __init__(self) -> None:
        self.resources = {"/repositories/2/resources/1": "PH-001", "/repositories/2/resources/2": "AD-001"}
        self.records: dict[str, dict] = {
            "/repositories/2/archival_objects/6": {
                "uri": "/repositories/2/archival_objects/6", "title": "夏季講習会の参加者",
                "component_id": "002-001", "resource": {"ref": "/repositories/2/resources/1"},
                "instances": [],
            },
            "/repositories/2/archival_objects/12": {
                "uri": "/repositories/2/archival_objects/12", "title": "理事会議事録",
                "component_id": "002-001", "resource": {"ref": "/repositories/2/resources/2"},
                "instances": [],
            },
        }
        self.digital_objects: dict[str, dict] = {}
        self.posts: list[str] = []
        #: 受け口（dip_files プラグイン）に置かれた画像。None なら受け口が無い。
        self.images: dict[str, dict[int, bytes]] | None = {}

    def __call__(self, req):
        url = urlparse(req.full_url)
        path = url.path.removeprefix("/staff/api")
        q = parse_qs(url.query)
        is_json = req.get_header("Content-type") == "application/json"
        body = json.loads(req.data) if req.data and is_json else None
        if req.method in ("POST", "DELETE"):
            self.posts.append(f"{req.method} {path}" if req.method == "DELETE" else path)
        if path == "/dip_files/info":
            if self.images is None:
                return 404, b'{"error": "not found"}'
            return 200, b'{"version": "0.1.0", "base_url": "http://as.test/dip/", "public_url": "http://as.test"}'
        if path.startswith("/repositories/2/dip_files/") and self.images is not None:
            aip_uuid = path.rsplit("/", 1)[1]
            if req.method == "DELETE":
                return 200, json.dumps({"deleted": len(self.images.pop(aip_uuid, {}))}).encode()
            if req.method == "POST":
                position = int(re.search(rb'name="position"\r\n\r\n(\d+)', req.data).group(1))
                self.images.setdefault(aip_uuid, {})[position] = req.data
                return 200, json.dumps({"uri": f"http://as.test/dip/2/{aip_uuid}/{position:04d}.jpg"}).encode()
            names = sorted(self.images.get(aip_uuid, {}))
            files = [f"http://as.test/dip/2/{aip_uuid}/{n:04d}.jpg" for n in names]
            return 200, json.dumps({"files": files}).encode()
        if req.method == "DELETE" and path in self.digital_objects:
            # 本物と同じく、消したデジタルオブジェクトへの結びつきも資料から外れる。
            del self.digital_objects[path]
            for r in self.records.values():
                r["instances"] = [i for i in r["instances"]
                                  if i.get("digital_object", {}).get("ref") != path]
            return 200, b'{"status": "Deleted"}'
        if path == "/users/admin/login":
            return 200, b'{"session": "s"}'
        if path == "/repositories/2/find_by_id/archival_objects":
            hits = [r for r in self.records.values() if r["component_id"] == q["component_id[]"][0]]
            return 200, json.dumps({"archival_objects": [{"ref": r["uri"]} for r in hits]}).encode()
        if path == "/repositories/2/find_by_id/resources":
            want = json.loads(q["identifier[]"][0])[0]
            hits = [u for u, i in self.resources.items() if i == want]
            return 200, json.dumps({"resources": [{"ref": u} for u in hits]}).encode()
        if path == "/repositories/2/find_by_id/digital_objects":
            want = q["digital_object_id[]"][0]
            hits = [u for u, d in self.digital_objects.items() if d["digital_object_id"] == want]
            return 200, json.dumps({"digital_objects": [{"ref": u} for u in hits]}).encode()
        if path == "/repositories/2/digital_objects" and req.method == "POST":
            uri = f"/repositories/2/digital_objects/{len(self.digital_objects) + 1}"
            self.digital_objects[uri] = {**body, "uri": uri}
            return 200, json.dumps({"uri": uri}).encode()
        for table in (self.records, self.digital_objects):
            if path in table:
                if req.method == "POST":
                    table[path] = body
                rec = dict(table[path])
                if table is self.digital_objects:
                    rec["linked_instances"] = [
                        {"ref": r["uri"]} for r in self.records.values()
                        if any(i.get("digital_object", {}).get("ref") == path for i in r["instances"])
                    ]
                return 200, json.dumps(rec).encode()
        return 404, b'{"error": "not found"}'


def _settings(tmp_path: Path, **extra) -> dict:
    return {
        "api_url": "http://as.test/staff/api", "repository": 2,
        "username": "admin", "password": "x", **extra,
    }


@pytest.fixture
def built(aip: Path, tmp_path: Path) -> dip.Dip:
    return dip.build_dip(dip.read_aip(aip), tmp_path / "dip")


class TestArchivesSpace:
    def test_duplicate_identifiers_stop_without_writing(self, built, tmp_path):
        """component_id は資料群をまたぐと重なる（手元の試験データで実際に起きた）。勝手に選ばない。"""
        fake = FakeArchivesSpace()
        with pytest.raises(publish.PublishError, match="2 件"):
            archivesspace.publish(built, _settings(tmp_path), transport=fake)
        assert fake.posts == ["/users/admin/login"]

    def test_links_to_the_record_in_the_given_resource(self, built, tmp_path):
        fake = FakeArchivesSpace()
        archivesspace.publish(built, _settings(tmp_path, resource="PH-001"), transport=fake)
        (do,) = fake.digital_objects.values()
        assert do["digital_object_id"] == built.aip_uuid
        assert len(do["file_versions"]) == 2
        assert do["file_versions"][0]["file_uri"] == f"http://as.test/dip/2/{built.aip_uuid}/0001.jpg"
        linked = fake.records["/repositories/2/archival_objects/6"]["instances"]
        assert linked[0]["digital_object"]["ref"] == do["uri"]
        assert fake.records["/repositories/2/archival_objects/12"]["instances"] == []
        assert sorted(fake.images[built.aip_uuid]) == [1, 2]

    def test_publishing_again_updates_instead_of_duplicating(self, built, tmp_path):
        """登録し直すたびにデジタルオブジェクトが増えると、同じ画像が何組も並ぶ。"""
        fake = FakeArchivesSpace()
        s = _settings(tmp_path, resource="PH-001")
        archivesspace.publish(built, s, transport=fake)
        archivesspace.publish(built, s, transport=fake)
        assert len(fake.digital_objects) == 1
        assert len(fake.records["/repositories/2/archival_objects/6"]["instances"]) == 1

    def test_dry_run_writes_nothing(self, built, tmp_path):
        fake = FakeArchivesSpace()
        result = archivesspace.publish(
            built, _settings(tmp_path, resource="PH-001"), dry_run=True, transport=fake,
        )
        assert fake.posts == ["/users/admin/login"]
        assert fake.images == {}
        assert "archival_objects/6" in result.actions[0]

    def test_missing_record_is_an_error(self, built, tmp_path):
        fake = FakeArchivesSpace()
        fake.records.clear()
        with pytest.raises(publish.PublishError, match="見つかりません"):
            archivesspace.publish(built, _settings(tmp_path), transport=fake)

    def test_aip_without_identifier_cannot_be_published(self, tmp_path):
        """識別子はアプリ全体では任意。登録するときだけ要る。

        識別子が空だと、SIP の記述シートはタイトルを識別子の欄に入れ、AIP の
        dc:identifier にもタイトルが入る。それで資料を探しに行っていたのを捕まえた。
        """
        aip = _make_aip(tmp_path, None)
        d = dip.build_dip(dip.read_aip(aip), tmp_path / "dip")
        with pytest.raises(publish.PublishError, match="識別子がありません"):
            archivesspace.publish(d, _settings(tmp_path), transport=FakeArchivesSpace())


    def test_republishing_with_fewer_images_leaves_no_stale_ones(self, built, tmp_path):
        """前の登録の画像が残ると、デジタルオブジェクトに載っていない画像が置き場に溜まる。"""
        fake = FakeArchivesSpace()
        s = _settings(tmp_path, resource="PH-001")
        fake.images[built.aip_uuid] = {1: b"", 2: b"", 3: b""}
        archivesspace.publish(built, s, transport=fake)
        assert sorted(fake.images[built.aip_uuid]) == [1, 2]

    def test_server_without_the_image_service_is_a_clear_error(self, built, tmp_path):
        """AP はストレージの鍵を持たない。受け口が無いサーバーには、画像を置く手段が無い。"""
        fake = FakeArchivesSpace()
        fake.images = None
        with pytest.raises(publish.PublishError, match="dip_files"):
            archivesspace.publish(built, _settings(tmp_path, resource="PH-001"), transport=fake)
        assert not fake.digital_objects


class TestUnpublish:
    def _published(self, built, tmp_path):
        fake = FakeArchivesSpace()
        s = _settings(tmp_path, resource="PH-001")
        archivesspace.publish(built, s, transport=fake)
        return fake, s

    def test_removes_the_digital_object_and_images_but_keeps_the_record(self, built, tmp_path):
        """取り消しで消すのは登録したものだけ。目録（資料）まで消すと、人が書いた記述が失われる。"""
        fake, s = self._published(built, tmp_path)
        result = archivesspace.unpublish(built.aip_uuid, s, transport=fake)
        assert fake.digital_objects == {}
        assert fake.records["/repositories/2/archival_objects/6"]["instances"] == []
        assert "/repositories/2/archival_objects/6" in fake.records
        assert built.aip_uuid not in fake.images
        assert any("archival_objects/6" in a for a in result.actions)

    def test_dry_run_only_shows_what_would_go(self, built, tmp_path):
        """元に戻せない操作なので、画面ではまず dry_run で見せる。そこで消えてはいけない。"""
        fake, s = self._published(built, tmp_path)
        posts = list(fake.posts)
        result = archivesspace.unpublish(built.aip_uuid, s, dry_run=True, transport=fake)
        assert len(fake.digital_objects) == 1
        assert len(fake.images[built.aip_uuid]) == 2
        assert fake.posts == [*posts, "/users/admin/login"]
        assert "消します" in result.actions[0]

    def test_unregistered_aip_is_an_error(self, built, tmp_path):
        with pytest.raises(publish.PublishError, match="登録されていません"):
            archivesspace.unpublish(built.aip_uuid, _settings(tmp_path), transport=FakeArchivesSpace())

    def test_refuses_anything_but_a_uuid(self, tmp_path):
        """画像を UUID の名前で消させる。".." などを通すと置き場の外を消しうる。"""
        with pytest.raises(publish.PublishError, match="UUID"):
            archivesspace.unpublish("..", _settings(tmp_path), transport=FakeArchivesSpace())


class TestSettings:
    def test_secrets_must_not_be_written_in_the_file(self, tmp_path):
        """設定ファイルにパスワードを書かせない（環境変数の名前だけを書く）。"""
        config = tmp_path / "p.toml"
        config.write_text(
            '[archivesspace]\napi_url="u"\nrepository=2\nusername="a"\npassword="secret"\n',
            encoding="utf-8",
        )
        with pytest.raises(publish.PublishError, match="直接書かないで"):
            publish.load_settings(config, "archivesspace")

    def test_secret_comes_from_the_environment(self, tmp_path, monkeypatch):
        config = tmp_path / "p.toml"
        config.write_text(
            '[archivesspace]\napi_url="u"\nrepository=2\nusername="a"\n'
            'password_env="T_PW"\n', encoding="utf-8",
        )
        monkeypatch.setenv("T_PW", "pw")
        assert publish.load_settings(config, "archivesspace")["password"] == "pw"
        monkeypatch.delenv("T_PW")
        with pytest.raises(publish.PublishError, match="T_PW"):
            publish.load_settings(config, "archivesspace")

    def test_unknown_target_lists_the_known_ones(self):
        with pytest.raises(publish.PublishError, match="archivesspace"):
            publish.get_target("resourcespace")


class TestDryRunThenPublish:
    def test_cli_dry_run_does_not_block_real_publish(self, aip: Path, tmp_path: Path, monkeypatch):
        """「確認だけ」のあとそのまま「登録する」を実行しても、既存フォルダで止まらない。"""
        from archival_packager import cli

        fake = FakeArchivesSpace()
        orig_publish = archivesspace.publish
        monkeypatch.setattr(
            archivesspace,
            "publish",
            lambda d, s, *, dry_run=False, progress=None: orig_publish(
                d, s, dry_run=dry_run, progress=progress, transport=fake
            ),
        )
        monkeypatch.setenv("TEST_AS_PW", "x")
        cfg = tmp_path / "publish.toml"
        cfg.write_text(
            '[archivesspace]\n'
            'api_url = "http://as.test/staff/api"\n'
            'repository = 2\n'
            'resource = "PH-001"\n'
            'username = "admin"\n'
            'password_env = "TEST_AS_PW"\n',
            encoding="utf-8",
        )
        out = tmp_path / "dip_out"
        out.mkdir()

        rc_dry = cli.main([
            "publish", "--target", "archivesspace", "--config", str(cfg),
            "--aip", str(aip), "--output", str(out), "--dry-run", "--quiet",
        ])
        assert rc_dry == 0
        # dry-run では出力先に DIP フォルダを残さない。
        assert list(out.iterdir()) == []

        rc_real = cli.main([
            "publish", "--target", "archivesspace", "--config", str(cfg),
            "--aip", str(aip), "--output", str(out), "--quiet",
        ])
        assert rc_real == 0
        assert (out / "002-001-DIP").is_dir()
        assert len(fake.digital_objects) == 1
