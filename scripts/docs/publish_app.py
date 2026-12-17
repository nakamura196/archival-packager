"""登録の手順の動画を録るために、アプリをブラウザ向けに起動する。

`record_publish.py` から子プロセスとして呼ばれる。単独では使わない。
`guide_app.py` の差し替え（フォルダ選択・言語設定）に、次の 2 つを足す。

**登録先の設定を、開発者の手元の設定に書かない。** 実物は publish.json を
アプリの設定の置き場に書く。保存先を一時ディレクトリへ向け、空の状態から
入れるところを映す。

**パスワードを OS のキーチェーンに書かない。** 録画の間だけのメモリ上の
保管庫に差し替える（プロセスが終われば消える）。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import flet as ft
import guide_app  # フォルダ選択と言語設定の差し替え（画面はこれが言語を決めてから読む）
import keyring
from keyring.backend import KeyringBackend

from archival_packager.core.publish import store

app = guide_app.app

_settings = Path(tempfile.mkdtemp(prefix="publish-settings-")) / "publish.json"
store.settings_path = lambda: _settings  # type: ignore[assignment]


class _MemoryKeyring(KeyringBackend):
    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self._values: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self._values.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._values[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self._values.pop((service, username), None)


keyring.set_keyring(_MemoryKeyring())

if __name__ == "__main__":
    os.environ["FLET_FORCE_WEB_SERVER"] = "1"
    ft.run(app.main, port=int(os.environ.get("GUIDE_PORT", "8551")))
