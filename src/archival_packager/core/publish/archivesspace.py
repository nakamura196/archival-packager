"""ArchivesSpace への登録。

## 何をするか

1. AIP の識別子（dc:identifier）と同じ番号を持つ資料を探す
   - まず資料（archival object）の component_id、無ければ資料群（resource）の識別子
   - **component_id は資料群をまたぐと重なりうる**（ArchivesSpace は資料群の中でしか
     重複を気にしない。手元の試験データでも「002-001」が 2 つの資料群にあった）。
     `resource` を設定すると、その資料群の中だけで探す
   - 見つからない・2 件以上 → **登録せずに止める**（勝手に作らない・勝手に選ばない）
2. 閲覧用の画像を ArchivesSpace に送る（dip_files プラグインの受け口）
   - AP はストレージの鍵を持たない。置き場はサーバーの設定で決まり、
     画像は公開画面の /dip/ から、公開のデジタルオブジェクトの分だけ返される
3. デジタルオブジェクトを作る。digital_object_id は **AIP の UUID**
   - 同じ AIP を登録し直したときは、新しく作らずに同じものを更新する
4. 見つけた資料に、そのデジタルオブジェクトを結びつける（instance を足す）

AIP には何も書き戻さない。AIP と ArchivesSpace の対応は ArchivesSpace 側
（digital_object_id = AIP の UUID）に持たせる。

API の確認先: https://archivesspace.github.io/archivesspace/api/
（find_by_id の 3 種と login は v4.2.1 の手元環境で応答を確かめた）
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..dip import Dip
from . import Field, Progress, PublishError, PublishResult

KIND = "archivesspace"
LABEL = "ArchivesSpace"

FIELDS = (
    Field("api_url", "API の URL", hint="例: http://localhost:8090/staff/api"),
    Field("repository", "リポジトリの番号", hint="URL の /repositories/<番号> の数字"),
    Field("resource", "探す資料群の識別子", required=False,
          hint="空なら全資料群から探す。同じ番号が別の資料群にあるときは指定する"),
    Field("username", "ユーザー名"),
    Field("password", "パスワード", secret=True),
    # Cloudflare Access などの前に置いたサーバー向け。無ければ空でよい。
    Field("access_client_id", "Access のクライアント ID", required=False, secret=True),
    Field("access_client_secret", "Access のクライアントシークレット", required=False, secret=True),
)

#: HTTP を送る関数。テストで差し替える。
Transport = Callable[[Request], tuple[int, bytes]]


def _urlopen(req: Request) -> tuple[int, bytes]:
    try:
        with urlopen(req, timeout=60) as resp:  # noqa: S310 — URL は利用者の設定
            return resp.status, resp.read()
    except HTTPError as exc:
        return exc.code, exc.read()


class HttpError(PublishError):
    """ArchivesSpace がエラーを返した。状態コードで分けたいとき（404 など）に使う。"""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def _multipart(fields: dict[str, str], name: str, filename: str, content: bytes,
               content_type: str) -> tuple[bytes, str]:
    boundary = f"----ap{uuid.uuid4().hex}"
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode() + content + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class Client:
    def __init__(self, settings: dict[str, Any], transport: Transport = _urlopen) -> None:
        self.base = str(settings["api_url"]).rstrip("/")
        self.repo = f"/repositories/{int(settings['repository'])}"
        self.settings = settings
        self.transport = transport
        self.session: str | None = None

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if self.settings.get("access_client_id"):
            h["CF-Access-Client-Id"] = self.settings["access_client_id"]
            h["CF-Access-Client-Secret"] = self.settings.get("access_client_secret", "")
        if self.session:
            h["X-ArchivesSpace-Session"] = self.session
        return h

    def call(self, method: str, path: str, *, query: dict | list | None = None,
             body: Any = None, form: dict | None = None,
             multipart: tuple[bytes, str] | None = None) -> Any:
        url = self.base + path + (f"?{urlencode(query, doseq=True)}" if query else "")
        headers = self._headers()
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif form is not None:
            data = urlencode(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif multipart is not None:
            data, headers["Content-Type"] = multipart
        try:
            status, raw = self.transport(Request(url, data=data, headers=headers, method=method))
        except URLError as exc:
            raise PublishError(f"ArchivesSpace に接続できません: {self.base}（{exc.reason}）") from exc
        text = raw.decode("utf-8", "replace")
        if status >= 400:
            raise HttpError(
                f"ArchivesSpace がエラーを返しました（{status} {method} {path}）: {text[:300]}", status
            )
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            # ログイン画面（Cloudflare Access など）の HTML が返ってきたとき。
            raise PublishError(
                f"ArchivesSpace の API の応答ではありません（{path}）。"
                "API の URL か、前に置いた認証（Access など）の設定を確かめてください。"
            ) from exc

    def login(self) -> None:
        user = self.settings["username"]
        res = self.call("POST", f"/users/{user}/login", form={"password": self.settings["password"]})
        self.session = res.get("session")
        if not self.session:
            raise PublishError("ArchivesSpace にログインできませんでした（session が返りません）")

    def refs(self, kind: str, query: dict | list) -> list[str]:
        res = self.call("GET", f"{self.repo}/find_by_id/{kind}", query=query)
        return [r["ref"] for r in res.get(kind, [])]

    def image_service(self) -> dict[str, Any]:
        """画像の受け口（dip_files プラグイン）の情報。無ければ利用者向けの文で止める。"""
        try:
            return self.call("GET", "/dip_files/info")
        except HttpError as exc:
            if exc.status != 404:
                raise
            raise PublishError(
                "この ArchivesSpace には、閲覧用画像の受け口（dip_files プラグイン）が入っていません。"
                "サーバーの管理者に入れてもらってください。"
            ) from exc

    def images_path(self, aip_uuid: str) -> str:
        return f"{self.repo}/dip_files/{aip_uuid}"

    def upload_image(self, aip_uuid: str, position: int, path: Path) -> str:
        """画像を 1 枚送り、公開画面での URL を返す。ファイル名はサーバーが付ける。"""
        kind = "png" if path.suffix.lower() == ".png" else "jpeg"
        body = _multipart({"position": str(position)}, "file", f"{position:04d}{path.suffix.lower()}",
                          path.read_bytes(), f"image/{kind}")
        return self.call("POST", self.images_path(aip_uuid), multipart=body)["uri"]


def check(settings: dict[str, Any], transport: Transport = _urlopen) -> list[str]:
    client = Client(settings, transport)
    client.login()
    repo = client.call("GET", client.repo)
    lines = [f"ログインできました（{settings['username']}）",
             f"リポジトリ: {repo.get('repo_code')} {repo.get('name', '')}".rstrip()]
    try:
        info = client.image_service()
    except PublishError as exc:
        lines.append(str(exc))
    else:
        lines.append(f"閲覧用画像の受け口があります。画像は {info.get('base_url')} で公開されます")
    return lines


def find_record(client: Client, identifier: str, resource: str | None) -> dict[str, Any]:
    """識別子が一致する資料（または資料群）を 1 件だけ返す。0 件・複数件は例外。"""
    resource_uri = None
    if resource:
        hits = client.refs("resources", {"identifier[]": json.dumps([resource])})
        if len(hits) != 1:
            raise PublishError(f"探す資料群「{resource}」が {len(hits)} 件見つかりました（1 件のはず）")
        resource_uri = hits[0]

    aos = [client.call("GET", ref) for ref in client.refs("archival_objects", {"component_id[]": identifier})]
    if resource_uri:
        aos = [a for a in aos if a.get("resource", {}).get("ref") == resource_uri]
    if len(aos) == 1:
        return aos[0]
    if len(aos) > 1:
        listing = "、".join(f"{a['uri']}（{a.get('title', '')}）" for a in aos)
        raise PublishError(
            f"識別子「{identifier}」の資料が {len(aos)} 件あり、どれに付けるか決められません: {listing}。"
            "設定の「探す資料群の識別子」で絞ってください。"
        )
    if not resource_uri:
        res = client.refs("resources", {"identifier[]": json.dumps([identifier])})
        if len(res) == 1:
            return client.call("GET", res[0])
    scope = f"資料群「{resource}」の中に" if resource else ""
    raise PublishError(
        f"{scope}識別子「{identifier}」の資料が見つかりません。"
        "先に ArchivesSpace に目録を登録するか、AIP の識別子を確かめてください。"
    )


def publish(dip: Dip, settings: dict[str, Any], *, dry_run: bool = False,
            progress: Progress = lambda _m: None,
            transport: Transport = _urlopen) -> PublishResult:
    if not dip.identifier:
        raise PublishError(
            "この AIP には識別子がありません。識別子が無いと、ArchivesSpace の資料と結びつけられません。"
        )
    if not dip.files:
        raise PublishError("DIP に閲覧用の画像が 1 件もありません。登録するものがありません。")

    result = PublishResult(target=KIND)
    client = Client(settings, transport)
    progress("ArchivesSpace にログインしています")
    client.login()
    progress(f"識別子「{dip.identifier}」の資料を探しています")
    record = find_record(client, dip.identifier, settings.get("resource") or None)
    result.actions.append(f"結びつける資料: {record['uri']}（{record.get('title', '')}）")

    existing = client.refs("digital_objects", {"digital_object_id[]": dip.aip_uuid})
    info = client.image_service()

    if dry_run:
        result.actions.append(
            f"デジタルオブジェクトを{'更新' if existing else '新しく作成'}（ID = AIP の UUID {dip.aip_uuid}）"
        )
        result.actions.append(f"閲覧用画像 {len(dip.files)} 件を ArchivesSpace に送る")
        return result

    # 登録し直しで枚数が減ったとき、前の画像が残らないように先に片付ける。
    client.call("DELETE", client.images_path(dip.aip_uuid))
    urls: dict[str, str] = {}
    for i, f in enumerate(dip.files, start=1):
        progress(f"閲覧用画像を送っています（{i}/{len(dip.files)}）")
        urls[f.path] = client.upload_image(dip.aip_uuid, i, dip.root / f.path)
    result.actions.append(f"閲覧用画像 {len(dip.files)} 件を送りました")

    file_versions = [
        {
            "jsonmodel_type": "file_version",
            "file_uri": urls[f.path],
            "publish": True,
            "caption": f.label,
            "file_size_bytes": f.size,
            "checksum": f.sha256,
            "checksum_method": "sha-256",
            "is_representative": i == 0,
        }
        for i, f in enumerate(dip.files)
    ]
    title = dip.title or dip.identifier
    if existing:
        do = client.call("GET", existing[0])
        do.update(title=title, file_versions=file_versions, publish=True)
        client.call("POST", existing[0], body=do)
        do_uri = existing[0]
        result.actions.append(f"デジタルオブジェクトを更新しました: {do_uri}")
    else:
        created = client.call("POST", f"{client.repo}/digital_objects", body={
            "jsonmodel_type": "digital_object",
            "title": title,
            "digital_object_id": dip.aip_uuid,
            "publish": True,
            "file_versions": file_versions,
        })
        do_uri = created["uri"]
        result.actions.append(f"デジタルオブジェクトを作成しました: {do_uri}")

    instances = record.get("instances", [])
    if any(i.get("digital_object", {}).get("ref") == do_uri for i in instances):
        result.actions.append("資料とは既に結びついています")
    else:
        progress("資料にデジタルオブジェクトを結びつけています")
        record["instances"] = [*instances, {
            "jsonmodel_type": "instance",
            "instance_type": "digital_object",
            "digital_object": {"ref": do_uri},
        }]
        client.call("POST", record["uri"], body=record)
        result.actions.append(f"資料 {record['uri']} に結びつけました")

    public = str(info.get("public_url") or "").rstrip("/")
    if public:
        result.links += [public + record["uri"], public + do_uri]
    if dip.skipped:
        result.warnings += [f"閲覧用を作らなかったもの: {s.source}（{s.reason}）" for s in dip.skipped]
    return result


def unpublish(aip_uuid: str, settings: dict[str, Any], *, dry_run: bool = False,
              progress: Progress = lambda _m: None,
              transport: Transport = _urlopen) -> PublishResult:
    """登録を取り消す。AIP の UUID のデジタルオブジェクトを消し、閲覧用画像も片付ける。

    資料（目録）そのものは消さない。デジタルオブジェクトを消すと、資料との
    結びつき（instance）は ArchivesSpace が一緒に外す（v4.2.1 の手元環境で確かめた）。
    画像は受け口（dip_files プラグイン）に消させる。AIP にも DIP にも触れない。
    """
    try:
        aip_uuid = str(uuid.UUID(aip_uuid))
    except ValueError as exc:
        # 画像は UUID の名前で消すので、UUID でないものは受け付けない（サーバー側でも検査する）。
        raise PublishError(f"AIP の UUID ではありません: {aip_uuid}") from exc

    result = PublishResult(target=KIND)
    client = Client(settings, transport)
    progress("ArchivesSpace にログインしています")
    client.login()
    progress(f"AIP（{aip_uuid}）のデジタルオブジェクトを探しています")
    refs = client.refs("digital_objects", {"digital_object_id[]": aip_uuid})
    client.image_service()
    images = client.call("GET", client.images_path(aip_uuid)).get("files", [])
    if not refs and not images:
        raise PublishError(f"この AIP（{aip_uuid}）は登録されていません。取り消すものがありません。")

    verb = "消します" if dry_run else "消しました"
    for ref in refs:
        do = client.call("GET", ref)
        linked = [i.get("ref", "") for i in do.get("linked_instances", [])]
        if not dry_run:
            progress(f"デジタルオブジェクト {ref} を消しています")
            client.call("DELETE", ref)
        result.actions.append(f"デジタルオブジェクトを{verb}: {ref}（{do.get('title', '')}）")
        if linked:
            result.actions.append(
                f"資料との結びつきも{'外れます' if dry_run else '外れました'}: "
                f"{'、'.join(linked)}（資料そのものは残ります）"
            )
    if images:
        if not dry_run:
            progress("閲覧用画像を片付けています")
            client.call("DELETE", client.images_path(aip_uuid))
        result.actions.append(f"閲覧用画像 {len(images)} 件を{verb}")
    return result
