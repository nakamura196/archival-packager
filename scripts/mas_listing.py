"""Mac App Store の掲載情報を App Store Connect に入れ、必要なら審査提出まで行う。

使い方:
  op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- \
    uv run -q --no-project --with pyjwt --with cryptography \
    python -I scripts/mas_listing.py [--build <ビルド番号>] [--init-pricing] [--submit]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import jwt

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "store/mac/listing.json").read_text(encoding="utf-8"))
APP_ID = DATA["appId"]
SHOT_DIR = {"ja": "ja", "en-US": "en"}


def make_token() -> str:
    kid = os.environ["APP_STORE_API_KEY"].strip()
    iss = os.environ["APP_STORE_API_ISSUER"].strip()
    key = Path(f"~/.private_keys/AuthKey_{kid}.p8").expanduser().read_text()
    now = int(time.time())
    return jwt.encode(
        {"iss": iss, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"},
        key,
        algorithm="ES256",
        headers={"kid": kid},
    )


def make_api(token: str):
    def api(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        req = urllib.request.Request(
            "https://api.appstoreconnect.apple.com" + path,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            sys.exit(f"{method} {path} -> {exc.code}\n{exc.read().decode()}")
        return json.loads(raw) if raw else {}

    return api


def upsert_localizations(
    api,
    kind: str,
    parent_rel: str,
    parent_type: str,
    parent_id: str,
    existing: list[dict],
    fields: list[str],
) -> None:
    by_locale = {x["attributes"]["locale"]: x["id"] for x in existing}
    for locale, src in DATA["locales"].items():
        attrs = {k: src[k] for k in fields if k in src}
        if locale in by_locale:
            api(
                "PATCH",
                f"/v1/{kind}/{by_locale[locale]}",
                {"data": {"type": kind, "id": by_locale[locale], "attributes": attrs}},
            )
            print(f"  {kind} {locale}: 更新")
        else:
            api(
                "POST",
                f"/v1/{kind}",
                {
                    "data": {
                        "type": kind,
                        "attributes": {"locale": locale, **attrs},
                        "relationships": {
                            parent_rel: {"data": {"type": parent_type, "id": parent_id}}
                        },
                    }
                },
            )
            print(f"  {kind} {locale}: 作成")


def upload_screenshots(api, loc_id: str, locale: str) -> None:
    files = sorted((ROOT / "store/mac/screenshots" / SHOT_DIR[locale]).glob("*.png"))
    if not files:
        print(f"  画面写真 {locale}: ファイルが無いので飛ばす")
        return
    sets = api("GET", f"/v1/appStoreVersionLocalizations/{loc_id}/appScreenshotSets")["data"]
    desk = next((x for x in sets if x["attributes"]["screenshotDisplayType"] == "APP_DESKTOP"), None)
    if desk:
        for old in api("GET", f"/v1/appScreenshotSets/{desk['id']}/appScreenshots")["data"]:
            api("DELETE", f"/v1/appScreenshots/{old['id']}")
    else:
        desk = api(
            "POST",
            "/v1/appScreenshotSets",
            {
                "data": {
                    "type": "appScreenshotSets",
                    "attributes": {"screenshotDisplayType": "APP_DESKTOP"},
                    "relationships": {
                        "appStoreVersionLocalization": {
                            "data": {"type": "appStoreVersionLocalizations", "id": loc_id}
                        }
                    },
                }
            },
        )["data"]
    for f in files:
        body = f.read_bytes()
        shot = api(
            "POST",
            "/v1/appScreenshots",
            {
                "data": {
                    "type": "appScreenshots",
                    "attributes": {"fileName": f.name, "fileSize": len(body)},
                    "relationships": {
                        "appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": desk["id"]}}
                    },
                }
            },
        )["data"]
        for op in shot["attributes"]["uploadOperations"]:
            part = body[op["offset"] : op["offset"] + op["length"]]
            req = urllib.request.Request(
                op["url"],
                data=part,
                method=op["method"],
                headers={h["name"]: h["value"] for h in op["requestHeaders"]},
            )
            urllib.request.urlopen(req).read()
        api(
            "PATCH",
            f"/v1/appScreenshots/{shot['id']}",
            {
                "data": {
                    "type": "appScreenshots",
                    "id": shot["id"],
                    "attributes": {
                        "uploaded": True,
                        "sourceFileChecksum": hashlib.md5(body).hexdigest(),  # noqa: S324
                    },
                }
            },
        )
    print(f"  画面写真 {locale}: {len(files)} 枚")


def init_pricing_and_availability(api) -> None:
    """初回のみ: 価格を無料（全地域）に設定し、全配信地域で公開可能にする。"""
    # 無料の pricePoint ID を日本 (JPN) 基準で取得
    pts = api("GET", f"/v1/apps/{APP_ID}/appPricePoints?filter[territory]=JPN&limit=200")["data"]
    free_pt = next((p for p in pts if float(p["attributes"]["customerPrice"]) == 0.0), None)
    if free_pt is None:
        sys.exit("無料の pricePoint が見つかりません")
    api(
        "POST",
        "/v1/appPriceSchedules",
        {
            "data": {
                "type": "appPriceSchedules",
                "relationships": {
                    "app": {"data": {"type": "apps", "id": APP_ID}},
                    "baseTerritory": {"data": {"type": "territories", "id": "JPN"}},
                    "manualPrices": {"data": [{"type": "appPrices", "id": "${free}"}]},
                },
            },
            "included": [
                {
                    "type": "appPrices",
                    "id": "${free}",
                    "attributes": {"startDate": None},
                    "relationships": {
                        "appPricePoint": {"data": {"type": "appPricePoints", "id": free_pt["id"]}}
                    },
                }
            ],
        },
    )
    print("  価格（無料・全地域）: 設定")

    territories = api("GET", "/v1/territories?limit=200")["data"]
    included = []
    rels = []
    for idx, terr in enumerate(territories):
        tid = terr["id"]
        ref_id = f"${{ta-{idx}}}"
        rels.append({"type": "territoryAvailabilities", "id": ref_id})
        included.append(
            {
                "type": "territoryAvailabilities",
                "id": ref_id,
                "attributes": {"available": True, "releaseDate": None, "preOrderEnabled": False},
                "relationships": {"territory": {"data": {"type": "territories", "id": tid}}},
            }
        )
    api(
        "POST",
        "/v2/appAvailabilities",
        {
            "data": {
                "type": "appAvailabilities",
                "attributes": {"availableInNewTerritories": True},
                "relationships": {
                    "app": {"data": {"type": "apps", "id": APP_ID}},
                    "territoryAvailabilities": {"data": rels},
                },
            },
            "included": included,
        },
    )
    print(f"  配信地域（{len(territories)} 地域＋新地域自動追加）: 設定")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", help="使うビルド番号（省略時は最新の VALID）")
    ap.add_argument("--wait-build", action="store_true", help="ビルドが VALID になるまで最大 10 分待つ")
    ap.add_argument("--init-pricing", action="store_true", help="価格（無料）と全配信地域を設定する")
    ap.add_argument("--submit", action="store_true", help="掲載情報設定後に審査へ提出する")
    args = ap.parse_args()

    api = make_api(make_token())

    if args.init_pricing:
        init_pricing_and_availability(api)

    plist = plistlib.loads((ROOT / "build/mas/archival-packager.app/Contents/Info.plist").read_bytes())
    version = plist["CFBundleShortVersionString"]

    max_tries = 20 if args.wait_build else 1
    builds: list[dict] = []
    for attempt in range(1, max_tries + 1):
        builds = api(
            "GET",
            f"/v1/builds?filter[app]={APP_ID}&filter[processingState]=VALID"
            f"&filter[preReleaseVersion.version]={version}&sort=-uploadedDate&limit=20",
        )["data"]
        if args.build:
            builds = [b for b in builds if b["attributes"]["version"] == args.build]
        if builds:
            break
        if attempt < max_tries:
            print(f"  ビルド処理待ち ({attempt}/{max_tries})… 30 秒後に再確認", flush=True)
            time.sleep(30)
    if not builds:
        sys.exit(f"版 {version} の VALID なビルドが見つかりません（アップロード処理完了を待ってください）")
    build = builds[0]
    print(f"版 {version} / ビルド {build['attributes']['version']}")

    versions = api(
        "GET",
        f"/v1/apps/{APP_ID}/appStoreVersions?filter[platform]=MAC_OS"
        "&filter[appStoreState]=PREPARE_FOR_SUBMISSION,DEVELOPER_REJECTED,REJECTED"
        "&include=appStoreVersionLocalizations",
    )
    if not versions["data"]:
        sys.exit("編集できる版（提出の準備中）がありません")
    ver = versions["data"][0]
    api(
        "PATCH",
        f"/v1/appStoreVersions/{ver['id']}",
        {
            "data": {
                "type": "appStoreVersions",
                "id": ver["id"],
                "attributes": {
                    "versionString": version,
                    "copyright": DATA["copyright"],
                    "releaseType": "AFTER_APPROVAL",
                },
                "relationships": {"build": {"data": {"type": "builds", "id": build["id"]}}},
            }
        },
    )
    print("  版の番号・著作権・ビルド・自動公開: 設定")

    locs = [x for x in versions.get("included", []) if x["type"] == "appStoreVersionLocalizations"]
    upsert_localizations(
        api,
        "appStoreVersionLocalizations",
        "appStoreVersion",
        "appStoreVersions",
        ver["id"],
        locs,
        ["description", "keywords", "promotionalText", "supportUrl", "marketingUrl"],
    )

    locs = api("GET", f"/v1/appStoreVersions/{ver['id']}/appStoreVersionLocalizations")["data"]
    for loc in locs:
        if loc["attributes"]["locale"] in SHOT_DIR:
            upload_screenshots(api, loc["id"], loc["attributes"]["locale"])

    infos = api("GET", f"/v1/apps/{APP_ID}/appInfos?include=appInfoLocalizations")
    info = next(x for x in infos["data"] if x["attributes"]["state"] != "READY_FOR_DISTRIBUTION")
    api(
        "PATCH",
        f"/v1/appInfos/{info['id']}",
        {
            "data": {
                "type": "appInfos",
                "id": info["id"],
                "relationships": {
                    "primaryCategory": {"data": {"type": "appCategories", "id": DATA["primaryCategory"]}},
                    "secondaryCategory": {
                        "data": {"type": "appCategories", "id": DATA["secondaryCategory"]}
                    },
                },
            }
        },
    )
    print("  カテゴリ: 設定")
    ilocs = [x for x in infos.get("included", []) if x["type"] == "appInfoLocalizations"]
    upsert_localizations(
        api,
        "appInfoLocalizations",
        "appInfo",
        "appInfos",
        info["id"],
        ilocs,
        ["name", "subtitle", "privacyPolicyUrl"],
    )

    age = api("GET", f"/v1/appInfos/{info['id']}/ageRatingDeclaration")["data"]
    attrs = {k: "NONE" for k in DATA["ageRating"]["enums_none"]}
    attrs |= {k: False for k in DATA["ageRating"]["booleans_false"]}
    api(
        "PATCH",
        f"/v1/ageRatingDeclarations/{age['id']}",
        {"data": {"type": "ageRatingDeclarations", "id": age["id"], "attributes": attrs}},
    )
    print("  年齢区分: 設定")

    api(
        "PATCH",
        f"/v1/apps/{APP_ID}",
        {
            "data": {
                "type": "apps",
                "id": APP_ID,
                "attributes": {"contentRightsDeclaration": DATA["contentRightsDeclaration"]},
            }
        },
    )
    print("  他者のコンテンツの権利: 設定")

    review = api("GET", f"/v1/appStoreVersions/{ver['id']}/appStoreReviewDetail")["data"]
    if review:
        api(
            "PATCH",
            f"/v1/appStoreReviewDetails/{review['id']}",
            {"data": {"type": "appStoreReviewDetails", "id": review["id"], "attributes": DATA["review"]}},
        )
    else:
        api(
            "POST",
            "/v1/appStoreReviewDetails",
            {
                "data": {
                    "type": "appStoreReviewDetails",
                    "attributes": DATA["review"],
                    "relationships": {
                        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": ver["id"]}}
                    },
                }
            },
        )
    print("  審査担当への連絡先とメモ: 設定")

    if args.submit:
        sub = api(
            "POST",
            "/v1/reviewSubmissions",
            {
                "data": {
                    "type": "reviewSubmissions",
                    "attributes": {"platform": "MAC_OS"},
                    "relationships": {"app": {"data": {"type": "apps", "id": APP_ID}}},
                }
            },
        )["data"]
        api(
            "POST",
            "/v1/reviewSubmissionItems",
            {
                "data": {
                    "type": "reviewSubmissionItems",
                    "relationships": {
                        "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sub["id"]}},
                        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": ver["id"]}},
                    },
                }
            },
        )
        res = api(
            "PATCH",
            f"/v1/reviewSubmissions/{sub['id']}",
            {"data": {"type": "reviewSubmissions", "id": sub["id"], "attributes": {"submitted": True}}},
        )["data"]
        print(f"  審査提出: 完了（id={sub['id']} state={res['attributes']['state']}）")
    else:
        print("掲載情報の設定が完了しました（--submit を付けると審査に提出します）。")


if __name__ == "__main__":
    main()
