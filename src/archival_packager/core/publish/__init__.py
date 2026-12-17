"""DIP を外部のシステム（ArchivesSpace・AtoM など）に登録する部品。

## 登録先は差し替え式

登録先 1 つにつき 1 モジュールを置き、下の `_TARGET_MODULES` に 1 行足すだけで
増やせる（外すときは 1 行消す）。各モジュールは次を持つ:

- `KIND`   … 設定ファイルで使う名前（例: "archivesspace"）
- `LABEL`  … 画面に出す名前
- `FIELDS` … 設定項目の一覧（`Field`）。画面の設定欄はここから組み立てる
- `check(settings) -> list[str]`  … 接続の確認。分かったことを文で返す
- `publish(dip, settings, *, dry_run, progress) -> PublishResult`
- `unpublish(aip_uuid, settings, *, dry_run, progress) -> PublishResult`
  … 登録の取り消し。目録は消さず、登録したもの（画像など）だけを外す

## 秘密情報（パスワード・API キー）の扱い

設定ファイルに値を書かせない。`secret=True` の項目は、設定ファイルには
**値を入れた環境変数の名前**（`<項目名>_env`）を書く。1Password なら
`op run` で環境変数として渡せる。

画面からは `store.py` が、秘密を OS のキーチェーン（keyring）に、それ以外を
利用者ごとの設定ファイルに保存する。どちらでも秘密は設定ファイルに平文で残らない。
"""

from __future__ import annotations

import importlib
import os
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

#: 登録先のモジュール。**足す・外すはここだけ。**
_TARGET_MODULES: dict[str, str] = {
    "archivesspace": "archival_packager.core.publish.archivesspace",
    "atom": "archival_packager.core.publish.atom",
}


class PublishError(Exception):
    """登録を始められない・途中で止まったときの例外（利用者向けの文言を持つ）。"""


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    label: str
    required: bool = True
    secret: bool = False
    hint: str = ""


@dataclass(slots=True)
class PublishResult:
    target: str
    #: 登録・更新したものの URL（画面で開けるもの）。
    links: list[str] = field(default_factory=list)
    #: 何をしたか（dry_run なら、するはずだったこと）を文で。
    actions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


Progress = Callable[[str], None]


def target_kinds() -> list[str]:
    return list(_TARGET_MODULES)


def get_target(kind: str) -> ModuleType:
    if kind not in _TARGET_MODULES:
        raise PublishError(
            f"登録先「{kind}」は使えません。使えるのは: {', '.join(_TARGET_MODULES)}"
        )
    return importlib.import_module(_TARGET_MODULES[kind])


def load_settings(config_path: Path, kind: str) -> dict[str, Any]:
    """設定ファイル（TOML）から登録先 1 つ分を読み、秘密は環境変数から埋める。

    書式:

        [archivesspace]
        api_url = "http://localhost:8090/staff/api"
        password_env = "AP_AS_PASSWORD"
    """
    try:
        raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise PublishError(f"設定ファイルを読めません: {config_path}（{exc}）") from exc
    section = raw.get(kind)
    if not isinstance(section, dict):
        raise PublishError(f"設定ファイルに [{kind}] の節がありません: {config_path}")
    return resolve_settings(get_target(kind), section)


def resolve_settings(target: ModuleType, section: dict[str, Any]) -> dict[str, Any]:
    settings: dict[str, Any] = {}
    missing: list[str] = []
    for f in target.FIELDS:
        if f.secret:
            if f.name in section:
                raise PublishError(
                    f"{f.label}（{f.name}）を設定ファイルに直接書かないでください。"
                    f"値を入れた環境変数の名前を {f.name}_env に書きます。"
                )
            env = section.get(f"{f.name}_env")
            value = os.environ.get(env, "") if env else ""
            if env and not value and f.required:
                missing.append(f"{f.label}（環境変数 {env} が空です）")
                continue
        else:
            value = section.get(f.name, "")
        if f.required and value in ("", None):
            missing.append(f"{f.label}（{f.name}{'_env' if f.secret else ''}）")
            continue
        settings[f.name] = value
    if missing:
        raise PublishError("設定が足りません: " + "、".join(missing))
    return settings


def settings_from_values(target: ModuleType, values: dict[str, Any]) -> dict[str, Any]:
    """画面で入力された値（秘密を含む）から、登録に渡す設定を作る。

    `resolve_settings` は TOML 用で、秘密が直接書かれていたら**拒む**。
    画面では秘密を値のまま持つので、同じ関数は使えない。拒む規則を緩めると
    CLI の安全装置が弱まるため、画面用は別の入口にして、必須項目の確認だけを共有する。
    """
    settings: dict[str, Any] = {}
    missing: list[str] = []
    for f in target.FIELDS:
        value = values.get(f.name, "")
        if isinstance(value, str):
            value = value.strip()
        if f.required and value in ("", None):
            missing.append(f.label)
            continue
        settings[f.name] = value
    if missing:
        raise PublishError("入力が足りません: " + "、".join(missing))
    return settings
