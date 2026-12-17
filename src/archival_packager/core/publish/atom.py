"""AtoM への登録。

## 何をするか

1. AIP の識別子（dc:identifier）と同じ識別子を持つ記述（information object）を探す
   - AtoM の検索 API は語で探すうえ、識別子ではなく上位から継いだ参照コードを返すので、
     完全一致では探せない。受け口（apDipFilesPlugin）の照会を使う
   - 同じ識別子が別の資料群にもありうるので、`fonds` を設定するとその中だけで探す
   - 見つからない・2 件以上 → **登録せずに止める**（勝手に作らない・勝手に選ばない）
2. 閲覧用の画像を 1 枚ずつ AtoM に送る（apDipFilesPlugin の受け口）
   - AtoM は 1 記述に画像を 1 枚しか持てないので、1 枚ごとに子の記述（item）ができる
     （Archivematica の DIP の取り込みと同じ形）。参照用とサムネイルは AtoM が作る
   - 子には AIP の UUID の印が付き、取り消しではこの印のあるものだけが消える
   - AP が持つのは利用者の API 鍵だけ。サーバーへの SSH などの秘密は持たない

AIP には何も書き戻さない。AIP と AtoM の対応は AtoM 側（子の記述の印）に持たせる。

API の確認先: 手元の AtoM 2.10.2（arRestApiPlugin と apDipFilesPlugin 0.2.0）で応答を確かめた。
"""

from __future__ import annotations

import json
import uuid
from typing import Any
from urllib.error import URLError
from urllib.parse import quote, urlencode
from urllib.request import Request

from ..dip import Dip
from . import Field, Progress, PublishError, PublishResult
from .archivesspace import HttpError, Transport, _multipart, _urlopen

KIND = "atom"
LABEL = "AtoM"

FIELDS = (
    Field("url", "AtoM の URL", hint="例: https://atom.example.org（末尾の / は不要）"),
    Field("fonds", "探す資料群の識別子", required=False,
          hint="空なら全体から探す。同じ識別子が別の資料群にあるときは指定する"),
    Field("api_key", "API 鍵", secret=True,
          hint="AtoM の利用者の画面（ユーザー → 編集 → REST API 鍵）で作る"),
    # Cloudflare Access などの前に置いたサーバー向け。無ければ空でよい。
    Field("access_client_id", "Access のクライアント ID", required=False, secret=True),
    Field("access_client_secret", "Access のクライアントシークレット", required=False, secret=True),
)


class Client:
    def __init__(self, settings: dict[str, Any], transport: Transport = _urlopen) -> None:
        self.base = str(settings["url"]).rstrip("/")
        self.settings = settings
        self.transport = transport

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/json", "REST-API-Key": self.settings["api_key"]}
        if self.settings.get("access_client_id"):
            h["CF-Access-Client-Id"] = self.settings["access_client_id"]
            h["CF-Access-Client-Secret"] = self.settings.get("access_client_secret", "")
        return h

    def call(self, method: str, path: str, *, query: dict | None = None,
             multipart: tuple[bytes, str] | None = None) -> Any:
        url = self.base + path + (f"?{urlencode(query)}" if query else "")
        headers = self._headers()
        data = None
        if multipart is not None:
            data, headers["Content-Type"] = multipart
        try:
            status, raw = self.transport(Request(url, data=data, headers=headers, method=method))
        except URLError as exc:
            raise PublishError(f"AtoM に接続できません: {self.base}（{exc.reason}）") from exc
        text = raw.decode("utf-8", "replace")
        if status == 401:
            raise HttpError(
                "AtoM に API 鍵を受け付けてもらえませんでした。"
                "鍵と、その利用者の権限を確かめてください。", status
            )
        if status >= 400:
            raise HttpError(f"AtoM がエラーを返しました（{status} {method} {path}）: {text[:300]}", status)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            # ログイン画面（Cloudflare Access など）の HTML が返ってきたとき。
            raise PublishError(
                f"AtoM の API の応答ではありません（{path}）。"
                "AtoM の URL か、前に置いた認証（Access など）の設定を確かめてください。"
            ) from exc

    def image_service(self) -> dict[str, Any]:
        """画像の受け口（apDipFilesPlugin）の情報。無ければ利用者向けの文で止める。"""
        try:
            info = self.call("GET", "/api/dipfiles")
        except HttpError as exc:
            if exc.status != 404:
                raise
            info = {}
        if info.get("plugin") != "apDipFilesPlugin":
            # 受け口が無いと、AtoM は /api/* の残りに 404 か画面の HTML を返す。
            raise PublishError(
                "この AtoM には、閲覧用画像の受け口（apDipFilesPlugin）が入っていません。"
                "サーバーの管理者に入れてもらってください（REST API のプラグインも要ります）。"
            )
        return info

    def records_by_identifier(self, identifier: str) -> list[dict[str, Any]]:
        return self.call("GET", "/api/dipfiles", query={"identifier": identifier})["records"]

    def records_by_aip(self, aip_uuid: str) -> list[dict[str, Any]]:
        return self.call("GET", "/api/dipfiles", query={"aip_uuid": aip_uuid})["records"]

    def items_path(self, slug: str) -> str:
        return f"/api/dipfiles/{quote(slug)}"


def check(settings: dict[str, Any], transport: Transport = _urlopen) -> list[str]:
    client = Client(settings, transport)
    info = client.image_service()
    version = info.get("version", "")
    lines = ["API 鍵で接続できました",
             f"閲覧用画像の受け口があります（apDipFilesPlugin {version}）".replace(" ）", "）")]
    limit = info.get("max_upload_bytes")
    if limit:
        lines.append(f"1 枚あたり {limit / 1024 / 1024:.0f} MB まで送れます")
    return lines


def find_record(client: Client, identifier: str, fonds: str | None) -> dict[str, Any]:
    """識別子が一致する記述を 1 件だけ返す。0 件・複数件は例外。"""
    records = client.records_by_identifier(identifier)
    if fonds:
        records = [r for r in records if r.get("top_identifier") == fonds]
    if len(records) == 1:
        return records[0]
    scope = f"資料群「{fonds}」の中に" if fonds else ""
    if not records:
        raise PublishError(
            f"{scope}識別子「{identifier}」の記述が見つかりません。"
            "先に AtoM に目録を登録するか、AIP の識別子を確かめてください。"
        )
    listing = "、".join(
        f"{r['slug']}（{r.get('title', '')}・資料群 {r.get('top_identifier')}）" for r in records
    )
    raise PublishError(
        f"{scope}識別子「{identifier}」の記述が {len(records)} 件あり、"
        f"どれに付けるか決められません: {listing}。"
        "設定の「探す資料群の識別子」で絞ってください。"
    )


def publish(dip: Dip, settings: dict[str, Any], *, dry_run: bool = False,
            progress: Progress = lambda _m: None,
            transport: Transport = _urlopen) -> PublishResult:
    if not dip.identifier:
        raise PublishError(
            "この AIP には識別子がありません。識別子が無いと、AtoM の記述と結びつけられません。"
        )
    if not dip.files:
        raise PublishError("DIP に閲覧用の画像が 1 件もありません。登録するものがありません。")

    result = PublishResult(target=KIND)
    client = Client(settings, transport)
    progress("AtoM に接続しています")
    info = client.image_service()
    limit = info.get("max_upload_bytes")
    too_big = [f.label for f in dip.files if limit and f.size > limit]
    if too_big:
        raise PublishError(
            f"AtoM が受け取れる大きさ（1 枚 {limit / 1024 / 1024:.0f} MB）を超える画像があります: "
            + "、".join(too_big)
        )

    progress(f"識別子「{dip.identifier}」の記述を探しています")
    record = find_record(client, dip.identifier, settings.get("fonds") or None)
    result.actions.append(f"結びつける記述: {record['slug']}（{record.get('title', '')}）")
    previous = client.records_by_aip(dip.aip_uuid)

    if dry_run:
        if previous:
            result.actions.append(
                "前に登録した画像を消してから送り直す: "
                + "、".join(f"{p['slug']}（{p['items']} 件）" for p in previous)
            )
        result.actions.append(f"閲覧用画像 {len(dip.files)} 件を、子の記述（item）として AtoM に送る")
        return result

    # 登録し直しで枚数が減ったとき・付け先が変わったとき、前の画像が残らないように先に片付ける。
    for p in previous:
        progress(f"前に登録した画像を片付けています（{p['slug']}）")
        client.call("DELETE", client.items_path(p["slug"]), query={"aip_uuid": dip.aip_uuid})
    if previous:
        result.actions.append(f"前に登録した画像 {sum(p['items'] for p in previous)} 件を消しました")

    for i, f in enumerate(dip.files, start=1):
        progress(f"閲覧用画像を送っています（{i}/{len(dip.files)}）")
        path = dip.root / f.path
        kind = "png" if path.suffix.lower() == ".png" else "jpeg"
        body = _multipart({"aip_uuid": dip.aip_uuid, "position": str(i), "title": f.label},
                          "file", f"{i:04d}{path.suffix.lower()}", path.read_bytes(), f"image/{kind}")
        client.call("POST", client.items_path(record["slug"]), multipart=body)
    result.actions.append(
        f"閲覧用画像 {len(dip.files)} 件を送りました（記述 {record['slug']} の下に子の記述として）"
    )

    result.links.append(f"{client.base}/{record['slug']}")
    if dip.skipped:
        result.warnings += [f"閲覧用を作らなかったもの: {s.source}（{s.reason}）" for s in dip.skipped]
    return result


def unpublish(aip_uuid: str, settings: dict[str, Any], *, dry_run: bool = False,
              progress: Progress = lambda _m: None,
              transport: Transport = _urlopen) -> PublishResult:
    """登録を取り消す。AIP の UUID の印が付いた子の記述（と画像）を消す。

    親の記述（目録）そのものは消さない。印の無い記述（人が作ったもの）にも触れない。
    AIP にも DIP にも触れない。
    """
    try:
        aip_uuid = str(uuid.UUID(aip_uuid))
    except ValueError as exc:
        raise PublishError(f"AIP の UUID ではありません: {aip_uuid}") from exc

    result = PublishResult(target=KIND)
    client = Client(settings, transport)
    progress("AtoM に接続しています")
    client.image_service()
    progress(f"AIP（{aip_uuid}）の画像を付けた記述を探しています")
    records = client.records_by_aip(aip_uuid)
    if not records:
        raise PublishError(f"この AIP（{aip_uuid}）は登録されていません。取り消すものがありません。")

    verb = "消します" if dry_run else "消しました"
    for r in records:
        if not dry_run:
            progress(f"記述 {r['slug']} の下の画像を消しています")
            client.call("DELETE", client.items_path(r["slug"]), query={"aip_uuid": aip_uuid})
        result.actions.append(
            f"記述 {r['slug']}（{r.get('title', '')}）の下の子の記述 {r['items']} 件を{verb}"
            "（親の記述は残ります）"
        )
    return result
