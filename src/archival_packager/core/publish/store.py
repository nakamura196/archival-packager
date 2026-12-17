"""画面で入れた登録先の設定を、利用者ごとに保存する。

## 何をどこへ置くか

- **秘密でない値**（URL・ユーザー名など）… `publish.json`。置き場所は errors.log・
  言語設定と同じ（`applog.log_path()` の隣）。OS ごとの置き場の判断を一本化できる。
- **秘密の値**（パスワード・API キー）… OS のキーチェーン（macOS の Keychain、
  Windows の資格情報マネージャー）。サービス名は `archival-packager:<登録先>`、
  キーは項目名。**JSON には決して書かない。**

## キーチェーンが使えないとき

Linux の最小構成などでは、キーチェーンの裏側が無いことがある。
そのとき**平文のファイルに逃がさない**。保存せず、理由を文で返して止める
（保存できなかったことを黙って見せない、という方針）。入力した値はその回の
登録には使えるので、利用者は毎回入れれば作業は続けられる。
"""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType
from typing import Any

import keyring

from .. import applog

_FILE_NAME = "publish.json"
_SERVICE_PREFIX = "archival-packager:"


class SecretStoreError(Exception):
    """キーチェーンに読み書きできないときの例外（利用者向けの文言を持つ）。"""


def settings_path() -> Path:
    return applog.log_path().parent / _FILE_NAME


def service_name(kind: str) -> str:
    return _SERVICE_PREFIX + kind


def _read_file() -> dict[str, Any]:
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # 壊れていても起動を止めない。設定を直す画面そのものが開けなくなる。
        return {}
    return data if isinstance(data, dict) else {}


def last_kind() -> str:
    value = _read_file().get("last_kind")
    return value if isinstance(value, str) else ""


def load_plain(target: ModuleType) -> dict[str, str]:
    """秘密でない項目の保存値。"""
    section = _read_file().get("targets", {}).get(target.KIND, {})
    if not isinstance(section, dict):
        return {}
    names = {f.name for f in target.FIELDS if not f.secret}
    return {k: v for k, v in section.items() if k in names and isinstance(v, str)}


def load_secrets(target: ModuleType) -> dict[str, str]:
    """秘密の項目をキーチェーンから読む。無い項目は含めない。"""
    out: dict[str, str] = {}
    for f in target.FIELDS:
        if not f.secret:
            continue
        try:
            value = keyring.get_password(service_name(target.KIND), f.name)
        except Exception as exc:  # noqa: BLE001 - 裏側ごとに例外の型が違う
            raise SecretStoreError(_unavailable(exc)) from exc
        if value:
            out[f.name] = value
    return out


def save(target: ModuleType, values: dict[str, str]) -> None:
    """設定を保存する。秘密はキーチェーン、それ以外は JSON。

    先に秘密を書く。キーチェーンが使えなければ例外で止まり、JSON も更新しない
    （片方だけ保存された半端な状態にしない）。
    """
    for f in target.FIELDS:
        if not f.secret:
            continue
        value = values.get(f.name, "")
        try:
            if value:
                keyring.set_password(service_name(target.KIND), f.name, value)
            else:
                try:
                    keyring.delete_password(service_name(target.KIND), f.name)
                except keyring.errors.PasswordDeleteError:
                    pass  # 元から無い
        except Exception as exc:  # noqa: BLE001
            raise SecretStoreError(_unavailable(exc)) from exc

    data = _read_file()
    targets = data.setdefault("targets", {})
    if not isinstance(targets, dict):
        targets = data["targets"] = {}
    targets[target.KIND] = {
        f.name: str(values.get(f.name, "")).strip() for f in target.FIELDS if not f.secret
    }
    data["last_kind"] = target.KIND
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        raise SecretStoreError(f"設定ファイルに書けません: {path}（{exc}）") from exc


def _unavailable(exc: Exception) -> str:
    return (
        "この PC のキーチェーン（パスワードの保管庫）が使えないため、パスワードは"
        "保存しませんでした。安全のため、ファイルには書きません。"
        f"今回はそのまま使えますが、次回は入れ直してください。（{type(exc).__name__}）"
    )
