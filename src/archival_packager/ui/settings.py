"""設定画面（組織ごとのメタデータ・テンプレート管理）。

標準項目は Dublin Core（dc / dcterms）に絞り、機関独自の項目（原課レコード番号など）だけを
key-value として定義する。保存先は rules.toml と同じフォルダの `metadata-templates.toml`。
このファイル 1 枚を組織内で配れば、全員が同じ入力項目で運用できる。
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import flet as ft

from ..core import metadata_template as mt
from ..i18n import t
from . import platform as plat


def _dc_label(key: str) -> str:
    return {
        "creator": t("作成者（dc:creator）"),
        "language": t("言語（dc:language）"),
        "access_rights": t("公開条件（dcterms:accessRights）"),
    }.get(key, key)


def build(
    *,
    on_close: Callable[[], None],
    on_saved: Callable[[], None] = lambda: None,
    config_path: Path | None = None,
) -> ft.Control:
    """設定画面を組み立てて返す。"""
    cfg = mt.load(config_path)
    state: dict[str, object] = {
        "default_id": cfg.default_id,
        "templates": list(cfg.templates),
        "selected_id": cfg.default_id,
    }

    status_text = ft.Text("", size=12, color=ft.Colors.PRIMARY)
    warning_text = ft.Text(
        "\n".join(cfg.warnings) if cfg.warnings else "",
        size=11,
        color=ft.Colors.ERROR,
        visible=bool(cfg.warnings),
    )

    def current_templates() -> list[mt.MetadataTemplate]:
        return list(state["templates"])  # type: ignore[arg-type]

    def find_selected() -> mt.MetadataTemplate:
        sid = str(state["selected_id"])
        for tmpl in current_templates():
            if tmpl.id == sid:
                return tmpl
        return current_templates()[0]

    # 既定テンプレート選択
    default_dd = ft.Dropdown(
        label=t("起動時に使う既定テンプレート"),
        value=cfg.default_id,
        options=[ft.DropdownOption(key=tmpl.id, text=tmpl.name) for tmpl in cfg.templates],
        dense=True,
        width=360,
    )

    # 編集対象の選択
    edit_dd = ft.Dropdown(
        label=t("編集するテンプレート"),
        value=cfg.default_id,
        options=[ft.DropdownOption(key=tmpl.id, text=tmpl.name) for tmpl in cfg.templates],
        dense=True,
        width=360,
    )

    id_field = ft.TextField(
        label=t("テンプレート ID（英数字・ハイフン・アンダースコア）"),
        dense=True,
        width=360,
    )
    name_field = ft.TextField(
        label=t("テンプレート名"),
        dense=True,
        width=360,
    )
    dc_checks: dict[str, ft.Checkbox] = {
        key: ft.Checkbox(label=_dc_label(key), value=False)
        for key in mt.OPTIONAL_DC_FIELDS
    }

    local_rows_col = ft.Column(spacing=6)
    local_row_inputs: list[tuple[ft.TextField, ft.TextField, ft.TextField]] = []

    def add_local_row(
        key: str = "", label: str = "", hint: str = "", *, update: bool = False
    ) -> None:
        k_in = ft.TextField(label=t("キー（英数字）"), value=key, dense=True, width=160)
        l_in = ft.TextField(label=t("表示名"), value=label, dense=True, expand=True)
        h_in = ft.TextField(label=t("入力例（任意）"), value=hint, dense=True, width=180)
        pair = (k_in, l_in, h_in)
        local_row_inputs.append(pair)

        row_ctrl = ft.Row(spacing=6)

        def _remove(_e: ft.ControlEvent) -> None:
            if pair in local_row_inputs:
                local_row_inputs.remove(pair)
            if row_ctrl in local_rows_col.controls:
                local_rows_col.controls.remove(row_ctrl)
            local_rows_col.update()

        row_ctrl.controls = [
            k_in,
            l_in,
            h_in,
            ft.IconButton(
                ft.Icons.DELETE_OUTLINE,
                icon_size=18,
                tooltip=t("この項目を削除"),
                on_click=_remove,
            ),
        ]
        local_rows_col.controls.append(row_ctrl)
        if update:
            local_rows_col.update()

    delete_button = ft.OutlinedButton(
        t("このテンプレートを削除"),
        icon=ft.Icons.DELETE_OUTLINE,
    )

    def load_editor(tmpl: mt.MetadataTemplate, *, update: bool = False) -> None:
        state["selected_id"] = tmpl.id
        id_field.value = tmpl.id
        id_field.read_only = tmpl.builtin
        name_field.value = tmpl.name
        for key, cb in dc_checks.items():
            cb.value = key in tmpl.dc_fields
        local_row_inputs.clear()
        local_rows_col.controls.clear()
        for f in tmpl.local_fields:
            add_local_row(f.key, f.label, f.hint, update=False)
        delete_button.disabled = tmpl.builtin
        if update:
            editor_panel.update()

    def refresh_dropdowns(*, update: bool = False) -> None:
        opts = [
            ft.DropdownOption(key=tmpl.id, text=tmpl.name)
            for tmpl in current_templates()
        ]
        default_dd.options = list(opts)
        default_dd.value = str(state["default_id"])
        edit_dd.options = list(opts)
        edit_dd.value = str(state["selected_id"])
        if update:
            default_dd.update()
            edit_dd.update()

    def on_select_edit(_e: ft.ControlEvent) -> None:
        if edit_dd.value:
            state["selected_id"] = edit_dd.value
            load_editor(find_selected(), update=True)

    edit_dd.on_select = on_select_edit

    def on_select_default(_e: ft.ControlEvent) -> None:
        if default_dd.value:
            state["default_id"] = default_dd.value

    default_dd.on_select = on_select_default

    def on_new_template(_e: ft.ControlEvent) -> None:
        existing_ids = {tmpl.id for tmpl in current_templates()}
        n = 1
        while f"custom-{n}" in existing_ids:
            n += 1
        new_id = f"custom-{n}"
        new_tmpl = mt.MetadataTemplate(
            id=new_id,
            name=t("新しいテンプレート {n}", n=n),
            dc_fields=(),
            local_fields=(
                mt.TemplateField(
                    key="original_record_id",
                    label=t("元の番号（原課レコード番号など）"),
                    hint="B01-2025-00123",
                ),
            ),
            builtin=False,
        )
        templates = current_templates()
        templates.append(new_tmpl)
        state["templates"] = templates
        state["selected_id"] = new_id
        refresh_dropdowns(update=True)
        load_editor(new_tmpl, update=True)
        status_text.value = t("新しいテンプレートを作成しました。編集後に「保存」を押してください。")
        status_text.color = ft.Colors.PRIMARY
        status_text.update()

    def on_delete_template(_e: ft.ControlEvent) -> None:
        cur = find_selected()
        if cur.builtin:
            return
        templates = [tmpl for tmpl in current_templates() if tmpl.id != cur.id]
        state["templates"] = templates
        if state["default_id"] == cur.id:
            state["default_id"] = templates[0].id
        state["selected_id"] = templates[0].id
        refresh_dropdowns(update=True)
        load_editor(templates[0], update=True)
        status_text.value = t("テンプレートを削除しました。「保存」を押すと確定します。")
        status_text.color = ft.Colors.PRIMARY
        status_text.update()

    delete_button.on_click = on_delete_template

    def on_save(_e: ft.ControlEvent) -> None:
        tid = (id_field.value or "").strip()
        tname = (name_field.value or "").strip()
        if not tid or not mt.is_valid_key(tid):
            status_text.value = t("テンプレート ID は英数字・ハイフン・アンダースコアで入力してください。")
            status_text.color = ft.Colors.ERROR
            status_text.update()
            return
        if not tname:
            status_text.value = t("テンプレート名を入力してください。")
            status_text.color = ft.Colors.ERROR
            status_text.update()
            return

        fields: list[mt.TemplateField] = []
        seen_keys: set[str] = set()
        for k_in, l_in, h_in in local_row_inputs:
            k = (k_in.value or "").strip()
            lbl = (l_in.value or "").strip()
            h = (h_in.value or "").strip()
            if not k and not lbl:
                continue
            if not mt.is_valid_key(k):
                status_text.value = t(
                    "キー「{key}」は英数字・ハイフン・アンダースコアで入力してください。",
                    key=k or lbl,
                )
                status_text.color = ft.Colors.ERROR
                status_text.update()
                return
            if k in seen_keys:
                continue
            seen_keys.add(k)
            fields.append(mt.TemplateField(key=k, label=lbl or k, hint=h))

        selected_dc = tuple(key for key, cb in dc_checks.items() if cb.value)
        old_id = str(state["selected_id"])
        updated = mt.MetadataTemplate(
            id=tid,
            name=tname,
            dc_fields=selected_dc,
            local_fields=tuple(fields),
            builtin=False,
        )
        templates = [
            updated if tmpl.id == old_id else tmpl for tmpl in current_templates()
        ]
        if all(tmpl.id != tid for tmpl in templates):
            templates.append(updated)
        state["templates"] = templates
        state["selected_id"] = tid
        if state["default_id"] == old_id:
            state["default_id"] = tid

        new_cfg = mt.TemplateConfig(
            default_id=str(state["default_id"]),
            templates=tuple(templates),
        )
        saved_path = mt.save(new_cfg, config_path)
        refresh_dropdowns(update=True)
        load_editor(updated, update=True)
        status_text.value = t("保存しました: {path}", path=saved_path.name)
        status_text.color = ft.Colors.GREEN_700
        status_text.update()
        on_saved()

    cfg_file = config_path if config_path is not None else mt.user_config_path()

    editor_panel = ft.Column(
        [
            ft.Row([id_field, name_field], wrap=True, spacing=10),
            ft.Text(
                t("追加表示する標準項目（Dublin Core / 他システム連携向け）"),
                weight=ft.FontWeight.BOLD,
                size=12,
            ),
            ft.Row(list(dc_checks.values()), wrap=True, spacing=12),
            ft.Text(
                t("機関独自の項目（METS の OTHER に出力）"),
                weight=ft.FontWeight.BOLD,
                size=12,
            ),
            local_rows_col,
            ft.Row(
                [
                    ft.OutlinedButton(
                        t("独自項目を追加"),
                        icon=ft.Icons.ADD,
                        on_click=lambda _e: add_local_row(update=True),
                    ),
                    delete_button,
                ],
                spacing=8,
            ),
        ],
        spacing=10,
    )

    load_editor(find_selected(), update=False)

    body = ft.Column(
        [
            ft.Text(
                t("基本項目は Dublin Core に揃え、機関独自の項目（原課レコード番号など）だけを"
                  "追加テンプレートとして管理します。"),
                size=12,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            warning_text,
            ft.Row([default_dd], wrap=True),
            ft.Divider(height=16),
            ft.Row(
                [
                    edit_dd,
                    ft.OutlinedButton(
                        t("新しいテンプレートを作る"),
                        icon=ft.Icons.ADD,
                        on_click=on_new_template,
                    ),
                ],
                wrap=True,
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            editor_panel,
            ft.Divider(height=16),
            ft.Row(
                [
                    ft.FilledButton(
                        t("保存"),
                        icon=ft.Icons.SAVE_OUTLINED,
                        on_click=on_save,
                    ),
                    ft.OutlinedButton(
                        t("設定ファイルの場所を開く"),
                        icon=ft.Icons.FOLDER_OPEN,
                        on_click=lambda _e: plat.reveal_in_file_manager(cfg_file.parent),
                    ),
                    ft.Text(
                        str(cfg_file),
                        size=11,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        selectable=True,
                        expand=True,
                    ),
                ],
                spacing=10,
                wrap=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            status_text,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    return ft.Column(
        [
            ft.Container(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.SETTINGS_OUTLINED, size=18),
                        ft.Text(
                            t("設定（メタデータ・テンプレート）"),
                            weight=ft.FontWeight.BOLD,
                            size=15,
                        ),
                        ft.Container(expand=True),
                        ft.TextButton(
                            t("閉じる"),
                            icon=ft.Icons.CLOSE,
                            on_click=lambda _e: on_close(),
                        ),
                    ],
                    spacing=8,
                ),
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            ),
            ft.Divider(height=1),
            ft.Container(body, padding=20, expand=True),
        ],
        expand=True,
        spacing=0,
    )
