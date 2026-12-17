"""「登録（DIP）」モードの入力欄と処理。

AIP から閲覧用の写し（DIP）を作り、ArchivesSpace などに登録するまでを
画面から行う。コマンド（`publish --aip ... --output ...`）と同じ流れ。

## 作りの方針

- **設定欄は登録先モジュールの `FIELDS` から組み立てる。** 登録先を足しても
  ここは直さない（`core/publish/__init__.py` の `_TARGET_MODULES` に 1 行足すだけ）。
- **秘密は OS のキーチェーン、それ以外は設定ファイル**（`core/publish/store.py`）。
  キーチェーンが使えないときは、保存せずに理由を画面に出す。平文には逃がさない。
- 時間のかかる処理は別スレッドで走らせ、画面の変更は `ui()` 経由で渡す
  （app.py の worker と同じ。理由は app.py の `ui` の説明を参照）。
- **「確認だけ」を先に置く。** 登録は先方のシステムを書き換える。押す前に、
  何が起きるはずかを文で見せる。
"""

from __future__ import annotations

import tempfile
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import flet as ft

from ..core import dip
from ..core import publish as publishing
from ..core.publish import store
from ..i18n import raw, t
from . import platform as plat


@dataclass
class _State:
    aip: Path | None = None
    out: Path | None = None
    kind: str = ""
    fields: dict[str, ft.TextField] = field(default_factory=dict)


class PublishPanel:
    def __init__(
        self,
        *,
        page: ft.Page,
        picker: ft.FilePicker,
        ui: Callable,
        log: Callable[[str], None],
        clear_log: Callable[[], None],
        show_error: Callable[[str, str], None],
        progress_bar: ft.ProgressBar,
        result_panel: ft.Column,
        is_on_page: Callable[[], bool],
    ) -> None:
        self.page = page
        self.picker = picker
        self.ui = ui
        self.log = log
        self.clear_log = clear_log
        self.show_error = show_error
        self.progress_bar = progress_bar
        self.result_panel = result_panel
        self.is_on_page = is_on_page
        self.state = _State()

        self.launcher = ft.UrlLauncher()
        page.services.append(self.launcher)

        kinds = publishing.target_kinds()
        labels = {k: publishing.get_target(k).LABEL for k in kinds}
        self.target_dropdown = ft.Dropdown(
            label=t("登録先"),
            options=[ft.DropdownOption(key=k, text=labels[k]) for k in kinds],
            dense=True,
        )
        self.target_dropdown.on_select = self._on_target
        self.fields_column = ft.Column(spacing=6)
        self.settings_note = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT)
        self.check_button = ft.OutlinedButton(
            t("接続を確かめる"), icon=ft.Icons.WIFI_TETHERING, on_click=self._on_check,
        )
        self.save_button = ft.OutlinedButton(
            t("設定を保存"), icon=ft.Icons.SAVE, on_click=self._on_save,
        )
        self.aip_label = ft.Text(t("未選択"), size=12, selectable=True)
        self.out_label = ft.Text(t("未選択"), size=12, selectable=True)
        self.dry_button = ft.FilledTonalButton(
            t("確認だけ（登録しない）"), icon=ft.Icons.FACT_CHECK, on_click=self._on_dry,
            disabled=True,
        )
        self.run_button = ft.FilledButton(
            t("登録する"), icon=ft.Icons.CLOUD_UPLOAD, on_click=self._on_register,
            disabled=True,
        )
        self.hint = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT)
        self.unpublish_button = ft.TextButton(
            t("登録を取り消す"), icon=ft.Icons.DELETE_OUTLINE, on_click=self._on_unpublish_preview,
            disabled=True,
        )

        def heading(text: str) -> ft.Text:
            return ft.Text(text, weight=ft.FontWeight.BOLD, size=13)

        self.control = ft.Column(
            [
                heading(t("登録先の設定")),
                ft.Text(
                    t("一度入れて保存すれば、次からは入れ直す必要はありません。"
                      "パスワードはこの PC のキーチェーンに保存され、設定ファイルには書きません。"),
                    size=11, color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                self.target_dropdown,
                self.fields_column,
                ft.Row([self.check_button, self.save_button], wrap=True),
                self.settings_note,
                ft.Divider(height=1),
                heading(t("登録する AIP")),
                ft.OutlinedButton(
                    t("AIP のフォルダを選ぶ"), icon=ft.Icons.FOLDER, on_click=self._choose_aip,
                ),
                self.aip_label,
                heading(t("DIP の出力先")),
                ft.Text(
                    t("閲覧用の写しを作る場所です。AIP の中には書き込みません。"),
                    size=11, color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.OutlinedButton(
                    t("出力先を選ぶ"), icon=ft.Icons.FOLDER, on_click=self._choose_out,
                ),
                self.out_label,
                ft.Row([self.dry_button, self.run_button], wrap=True),
                self.hint,
                ft.Divider(height=1),
                heading(t("登録を取り消す")),
                ft.Text(
                    t("選んだ AIP の閲覧用画像を登録先から外します。目録（資料の記述）は残ります。"
                      "まず何が消えるかを示し、もう一度押すと消します。"),
                    size=11, color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.Row([self.unpublish_button], wrap=True),
            ],
            spacing=8,
        )

        last = store.last_kind()
        first = last if last in kinds else (kinds[0] if kinds else "")
        if first:
            self.target_dropdown.value = first
            self._load_target(first)

    # ------------------------------------------------------------------
    # 設定欄
    # ------------------------------------------------------------------

    def _target(self):
        return publishing.get_target(self.state.kind)

    def _on_target(self, _e: ft.ControlEvent) -> None:
        self._load_target(self.target_dropdown.value or "")
        self._update()

    def _load_target(self, kind: str) -> None:
        """登録先を選んだとき、項目から欄を作り、保存済みの値を入れる。"""
        self.state.kind = kind
        self.state.fields = {}
        controls: list[ft.Control] = []
        target = self._target()
        plain = store.load_plain(target)
        note = ""
        try:
            secrets = store.load_secrets(target)
        except store.SecretStoreError as exc:
            secrets = {}
            note = str(exc)
        for f in target.FIELDS:
            # 項目名・説明は登録先モジュール（core）が日本語で持つ。画面に出すときだけ
            # 今の言語にする（core の文字列そのものは変えない）。
            texts = _field_texts()
            label = texts.get(f.label, f.label) + ("" if not f.required else " *")
            tf = ft.TextField(
                label=label,
                hint_text=(texts.get(f.hint, f.hint) if f.hint else None),
                value=(secrets if f.secret else plain).get(f.name, ""),
                password=f.secret,
                can_reveal_password=f.secret,
                dense=True,
            )
            tf.on_change = lambda _e: self._refresh()
            self.state.fields[f.name] = tf
            controls.append(tf)
        self.fields_column.controls = controls
        self.settings_note.value = note
        self._refresh()

    def set_aip(self, path: Path) -> None:
        """作ったばかりの AIP を、登録する AIP として入れておく。

        「作る」ページの結果から渡される。選び直す手間を省くだけで、登録は
        このページで内容を確かめてから押す。
        """
        self.state.aip = path
        self.aip_label.value = str(path)
        self._refresh()

    def values(self) -> dict[str, str]:
        return {name: (tf.value or "") for name, tf in self.state.fields.items()}

    def _on_save(self, _e: ft.ControlEvent) -> None:
        try:
            store.save(self._target(), self.values())
        except store.SecretStoreError as exc:
            self.settings_note.value = str(exc)
        else:
            self.settings_note.value = t("設定を保存しました。")
        self._update()

    # ------------------------------------------------------------------
    # 入力の選択
    # ------------------------------------------------------------------

    async def _choose_aip(self, _e: ft.ControlEvent) -> None:
        chosen = await self.picker.get_directory_path(dialog_title=t("AIP のフォルダを選ぶ"))
        if chosen:
            self.state.aip = Path(chosen)
            self.aip_label.value = chosen
        self._refresh()

    async def _choose_out(self, _e: ft.ControlEvent) -> None:
        chosen = await self.picker.get_directory_path(dialog_title=t("DIP の出力先を選ぶ"))
        if chosen:
            self.state.out = Path(chosen)
            self.out_label.value = chosen
        self._refresh()

    def _refresh(self) -> None:
        """押せるかどうかと、押せない理由を更新する。"""
        missing: list[str] = []
        if self.state.kind:
            for f in self._target().FIELDS:
                tf = self.state.fields.get(f.name)
                if f.required and tf is not None and not (tf.value or "").strip():
                    missing.append(_field_texts().get(f.label, f.label))
        if self.state.aip is None:
            missing.append(t("AIP のフォルダ"))
        # 取り消しは DIP を作らないので、出力先は要らない。
        self.unpublish_button.disabled = bool(missing)
        if self.state.out is None:
            missing.append(t("DIP の出力先"))
        elif self.state.aip is not None and _inside(self.state.out, self.state.aip):
            missing.append(t("AIP の外の出力先"))
        disabled = bool(missing)
        self.dry_button.disabled = disabled
        self.run_button.disabled = disabled
        self.hint.value = (
            t("あと {items} を入れると登録できます", items=t("・").join(missing)) if missing else ""
        )
        self.hint.visible = bool(missing)
        self._update()

    def _update(self) -> None:
        if self.is_on_page():
            self.page.update()

    # ------------------------------------------------------------------
    # 接続の確認
    # ------------------------------------------------------------------

    def _on_check(self, _e: ft.ControlEvent) -> None:
        self._start(self._check_worker)

    def _check_worker(self) -> None:
        try:
            target = self._target()
            settings = publishing.settings_from_values(target, self.values())
            lines = target.check(settings)
            items: list[ft.Control] = [
                ft.Text(t("接続を確かめました"), weight=ft.FontWeight.BOLD, size=15),
                *[ft.Text(line, size=12, selectable=True) for line in lines],
            ]
            self.ui(lambda: self.result_panel.controls.extend(items))
        except (publishing.PublishError, dip.DipError) as exc:
            self.show_error(str(exc), "")
        except Exception as exc:  # noqa: BLE001
            self.show_error(f"{type(exc).__name__}: {exc}", traceback.format_exc())
        finally:
            self._finish()

    # ------------------------------------------------------------------
    # 登録
    # ------------------------------------------------------------------

    def _on_dry(self, _e: ft.ControlEvent) -> None:
        self._start(lambda: self._publish_worker(dry_run=True))

    def _on_register(self, _e: ft.ControlEvent) -> None:
        self._start(lambda: self._publish_worker(dry_run=False))

    def _start(self, work: Callable[[], None]) -> None:
        self.clear_log()
        self._set_busy(True)
        threading.Thread(target=work, daemon=True).start()

    def _set_busy(self, busy: bool) -> None:
        def _apply() -> None:
            self.progress_bar.visible = busy
            self.check_button.disabled = busy
            self.save_button.disabled = busy
            if busy:
                self.dry_button.disabled = True
                self.run_button.disabled = True
                self.unpublish_button.disabled = True

        if busy:
            _apply()
            self._update()
        else:
            self.ui(_apply)

    def _finish(self) -> None:
        """成功しても失敗しても、ボタンを元に戻す。固まったままにしない。"""
        self._set_busy(False)
        self.ui(self._refresh)

    def _publish_worker(self, *, dry_run: bool) -> None:
        try:
            assert self.state.aip and self.state.out
            target = self._target()
            settings = publishing.settings_from_values(target, self.values())
            self.log(t("AIP を読み、閲覧用の写しを作っています"))
            summary = dip.read_aip(self.state.aip)
            if dry_run:
                # **「確認だけ」では出力先にフォルダを残さない。**
                # ここで本番と同じ出力先に DIP を作ると、続けて「登録する」を押したときに
                # 「同じ名前のフォルダが既にあります」で止まってしまうため。
                with tempfile.TemporaryDirectory(prefix="ap-dip-dry-") as tmp:
                    built = dip.build_dip(summary, Path(tmp))
                    result = target.publish(built, settings, dry_run=True, progress=self.log)
            else:
                built = dip.build_dip(summary, self.state.out)
                result = target.publish(built, settings, dry_run=False, progress=self.log)
            self._show_result(built, result, dry_run)
        except (publishing.PublishError, dip.DipError) as exc:
            self.show_error(str(exc), "")
        except Exception as exc:  # noqa: BLE001
            self.show_error(f"{type(exc).__name__}: {exc}", traceback.format_exc())
        finally:
            self._finish()

    def _show_result(self, built: dip.Dip, result: publishing.PublishResult, dry_run: bool) -> None:
        """ワーカースレッドから呼ばれる。組み立ててから渡す（app.py の ui の説明を参照）。"""
        items: list[ft.Control] = [
            ft.Text(
                t("{target} への登録を試しました（登録はしていません）", target=self._target().LABEL)
                if dry_run else t("{target} への登録を行いました", target=self._target().LABEL),
                weight=ft.FontWeight.BOLD, size=15,
            ),
        ]
        if dry_run:
            items.append(
                ft.Text(
                    t("確認だけのため、出力先に DIP フォルダは作っていません。"),
                    size=12, color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )
        else:
            items.append(
                ft.Row(
                    [
                        ft.Text(str(built.root), size=12, selectable=True, expand=True),
                        ft.OutlinedButton(
                            t("場所を開く"), icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e, p=built.root: plat.reveal_in_file_manager(p),
                        ),
                    ]
                )
            )
        items.append(
            ft.Text(
                t("閲覧用の画像: {count} 件", count=len(built.files)), size=12,
            )
        )
        if built.skipped:
            items.append(ft.Text(
                t("閲覧用を作らなかったもの: {count} 件", count=len(built.skipped)),
                size=12, color=ft.Colors.ON_SURFACE_VARIANT,
            ))
        # 先方の文言は core が日本語で作る。そのまま出す。
        items += [ft.Text(a, size=12, selectable=True) for a in result.actions]
        for link in result.links:
            items.append(ft.Row([
                ft.Text(link, size=12, selectable=True, expand=True),
                ft.TextButton(t("開く"), on_click=lambda _e, u=link: self._open_link(u)),
            ]))
        if result.warnings:
            items.append(ft.Text(t("気をつけたい点"), weight=ft.FontWeight.BOLD, size=13))
            items += [
                ft.Text(f"• {w}", size=12, selectable=True, color=ft.Colors.ORANGE_700)
                for w in result.warnings
            ]
        self.ui(lambda: self.result_panel.controls.extend(items))

    # ------------------------------------------------------------------
    # 登録の取り消し
    # ------------------------------------------------------------------

    def _on_unpublish_preview(self, _e: ft.ControlEvent) -> None:
        self._start(lambda: self._unpublish_worker(dry_run=True))

    def _unpublish_worker(self, *, dry_run: bool) -> None:
        """取り消しは元に戻せない。まず dry_run で消えるものを見せ、確かめてから消す。"""
        try:
            assert self.state.aip
            target = self._target()
            settings = publishing.settings_from_values(target, self.values())
            aip_uuid = dip.read_aip(self.state.aip).uuid
            result = target.unpublish(aip_uuid, settings, dry_run=dry_run, progress=self.log)
            items: list[ft.Control] = [
                ft.Text(
                    t("取り消すと、次のものが消えます（まだ消していません）") if dry_run
                    else t("{target} の登録を取り消しました", target=self._target().LABEL),
                    weight=ft.FontWeight.BOLD, size=15,
                ),
                # 先方の文言は core が日本語で作る。そのまま出す。
                *[ft.Text(a, size=12, selectable=True) for a in result.actions],
            ]
            if dry_run:
                items.append(ft.FilledButton(
                    t("取り消す（元に戻せません）"), icon=ft.Icons.DELETE_FOREVER,
                    style=ft.ButtonStyle(bgcolor=ft.Colors.ERROR, color=ft.Colors.ON_ERROR),
                    on_click=lambda _e: self._start(
                        lambda: self._unpublish_worker(dry_run=False)),
                ))
            self.ui(lambda: self.result_panel.controls.extend(items))
        except (publishing.PublishError, dip.DipError) as exc:
            self.show_error(str(exc), "")
        except Exception as exc:  # noqa: BLE001
            self.show_error(f"{type(exc).__name__}: {exc}", traceback.format_exc())
        finally:
            self._finish()

    async def _open_link(self, url: str) -> None:
        await self.launcher.launch_url(url)


def _field_texts() -> dict[str, str]:
    """登録先の設定項目（core が日本語で持つ）の、今の言語での表示。

    t() には文字列リテラルしか渡せない（tests/test_i18n.py が辞書の残骸と
    未訳を突き合わせるため）。そこで原文をリテラルで並べ、core 側の文字列を
    鍵にして引く。言語は切り替えられるので、呼ぶたびに作る。
    """
    return {
        raw("API の URL"): t("API の URL"),
        raw("例: http://localhost:8090/staff/api"): t("例: http://localhost:8090/staff/api"),
        raw("リポジトリの番号"): t("リポジトリの番号"),
        raw("URL の /repositories/<番号> の数字"): t("URL の /repositories/<番号> の数字"),
        raw("探す資料群の識別子"): t("探す資料群の識別子"),
        raw("空なら全資料群から探す。同じ番号が別の資料群にあるときは指定する"):
            t("空なら全資料群から探す。同じ番号が別の資料群にあるときは指定する"),
        raw("ユーザー名"): t("ユーザー名"),
        raw("パスワード"): t("パスワード"),
        raw("AtoM の URL"): t("AtoM の URL"),
        raw("例: https://atom.example.org（末尾の / は不要）"):
            t("例: https://atom.example.org（末尾の / は不要）"),
        raw("空なら全体から探す。同じ識別子が別の資料群にあるときは指定する"):
            t("空なら全体から探す。同じ識別子が別の資料群にあるときは指定する"),
        raw("API 鍵"): t("API 鍵"),
        raw("AtoM の利用者の画面（ユーザー → 編集 → REST API 鍵）で作る"):
            t("AtoM の利用者の画面（ユーザー → 編集 → REST API 鍵）で作る"),
        raw("Access のクライアント ID"): t("Access のクライアント ID"),
        raw("Access のクライアントシークレット"): t("Access のクライアントシークレット"),
    }


def _inside(path: Path, parent: Path) -> bool:
    """path が parent の中（または同じ）か。AIP の中へ DIP を書かせないため。"""
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True
