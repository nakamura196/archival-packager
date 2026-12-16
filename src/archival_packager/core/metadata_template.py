"""組織ごとのメタデータ入力テンプレート（TOML で管理）。

設計の方針（core/rule_table.py と同じ流儀）:
  - 置き場所は `applog.log_path().parent / "metadata-templates.toml"`（rules.toml の隣）。
  - 組み込みテンプレートは Python 文字列定数として内蔵し、配布版でファイル欠落しないようにする。
  - 基本項目は Dublin Core（dc / dcterms）に絞り、機関独自の項目（原課レコード番号など）だけを
    key-value として持ち、METS の `MDTYPE="OTHER"` の dmdSec に書き出す（Archivematica と同じ流儀）。
  - 読めない・壊れた設定ファイルでもアプリは落とさず、警告を添えて組み込みで動く。
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

#: 追加表示を選べる Dublin Core 項目（タイトル・ID・年代・内容・範囲は常に表示）。
OPTIONAL_DC_FIELDS: tuple[str, ...] = ("creator", "language", "access_rights")

USER_FILE_NAME = "metadata-templates.toml"

_SAFE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")

BUILTIN_TOML = """\
default_template = "standard"

[[template]]
id = "standard"
name = "標準（基本項目のみ）"
dc_fields = []

[[template]]
id = "archives-original-id"
name = "文書館（元の番号・作成者・公開条件あり）"
dc_fields = ["creator", "access_rights"]

[[template.field]]
key = "original_record_id"
label = "元の番号（原課レコード番号など）"
hint = "例: B01-2025-00123"
required = false
"""


@dataclass(frozen=True, slots=True)
class TemplateField:
    """テンプレートで定義する独自メタデータ項目 1 件（METS の OTHER へ出力）。"""

    key: str
    label: str
    hint: str = ""
    required: bool = False


@dataclass(frozen=True, slots=True)
class MetadataTemplate:
    """組織・用途ごとの入力テンプレート。"""

    id: str
    name: str
    dc_fields: tuple[str, ...] = ()
    local_fields: tuple[TemplateField, ...] = ()
    builtin: bool = False


@dataclass(frozen=True, slots=True)
class TemplateConfig:
    """読み込み済みのテンプレート一覧と既定テンプレート ID。"""

    default_id: str
    templates: tuple[MetadataTemplate, ...]
    warnings: tuple[str, ...] = ()

    def get(self, template_id: str | None) -> MetadataTemplate:
        target = template_id or self.default_id
        for tmpl in self.templates:
            if tmpl.id == target:
                return tmpl
        return self.templates[0]


def user_config_path() -> Path:
    """利用者設定ファイルの置き場所（rules.toml と同じフォルダ）。"""
    from . import applog

    return applog.log_path().parent / USER_FILE_NAME


def is_valid_key(key: str) -> bool:
    """XML 属性・CSV キーとして安全な識別子か。"""
    return bool(_SAFE_KEY_RE.match(key.strip()))


def _parse_toml(
    text: str, *, builtin: bool
) -> tuple[str | None, list[MetadataTemplate], list[str]]:
    warnings: list[str] = []
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return None, [], [f"テンプレート設定の書式が正しくありません: {exc}"]

    default_id = raw.get("default_template")
    if not isinstance(default_id, str):
        default_id = None

    templates: list[MetadataTemplate] = []
    seen_ids: set[str] = set()
    for item in raw.get("template", []):
        if not isinstance(item, dict):
            warnings.append("template の項目がテーブルではありません。")
            continue
        tid = str(item.get("id", "")).strip()
        name = str(item.get("name", "")).strip()
        if not tid or not is_valid_key(tid):
            warnings.append(f"テンプレート ID が不正です（無視しました）: {tid!r}")
            continue
        if tid in seen_ids:
            warnings.append(f"テンプレート ID が重複しています（後を無視しました）: {tid}")
            continue
        seen_ids.add(tid)

        dc_raw = item.get("dc_fields", [])
        dc_fields: list[str] = []
        if isinstance(dc_raw, list):
            for f in dc_raw:
                if f in OPTIONAL_DC_FIELDS and f not in dc_fields:
                    dc_fields.append(f)

        fields: list[TemplateField] = []
        seen_keys: set[str] = set()
        for fitem in item.get("field", []):
            if not isinstance(fitem, dict):
                continue
            key = str(fitem.get("key", "")).strip()
            label = str(fitem.get("label", "")).strip() or key
            hint = str(fitem.get("hint", "")).strip()
            required = bool(fitem.get("required", False))
            if not key or not is_valid_key(key):
                warnings.append(f"テンプレート {tid} のキーが不正です（無視しました）: {key!r}")
                continue
            if key in seen_keys:
                continue
            seen_keys.add(key)
            fields.append(TemplateField(key=key, label=label, hint=hint, required=required))

        templates.append(
            MetadataTemplate(
                id=tid,
                name=name or tid,
                dc_fields=tuple(dc_fields),
                local_fields=tuple(fields),
                builtin=builtin,
            )
        )
    return default_id, templates, warnings


def load(user_path: Path | None = None) -> TemplateConfig:
    """組み込みと利用者設定を合わせて読み込む。"""
    b_default, builtins, _ = _parse_toml(BUILTIN_TOML, builtin=True)
    path = user_path if user_path is not None else user_config_path()

    user_default: str | None = None
    user_templates: list[MetadataTemplate] = []
    warnings: list[str] = []

    if path.is_file():
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            warnings.append(f"テンプレート設定を読めませんでした: {exc}")
        else:
            user_default, user_templates, w = _parse_toml(text, builtin=False)
            warnings.extend(w)

    # 同じ ID が利用者設定にあれば利用者側で上書きする。
    merged: dict[str, MetadataTemplate] = {t.id: t for t in builtins}
    for t in user_templates:
        merged[t.id] = t

    ordered = tuple(merged.values())
    default_id = user_default if user_default in merged else (b_default or ordered[0].id)
    return TemplateConfig(default_id=default_id, templates=ordered, warnings=tuple(warnings))


def _toml_quote(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
    return f'"{escaped}"'


def dumps(config: TemplateConfig, *, include_builtins: bool = False) -> str:
    """TemplateConfig を TOML 文字列に書き出す。

    既定では利用者定義のテンプレートだけを書き出す（組み込みはアプリ内蔵）。
    """
    lines: list[str] = [f"default_template = {_toml_quote(config.default_id)}", ""]
    for tmpl in config.templates:
        if tmpl.builtin and not include_builtins:
            continue
        lines.append("[[template]]")
        lines.append(f"id = {_toml_quote(tmpl.id)}")
        lines.append(f"name = {_toml_quote(tmpl.name)}")
        dc_list = ", ".join(_toml_quote(f) for f in tmpl.dc_fields)
        lines.append(f"dc_fields = [{dc_list}]")
        lines.append("")
        for f in tmpl.local_fields:
            lines.append("[[template.field]]")
            lines.append(f"key = {_toml_quote(f.key)}")
            lines.append(f"label = {_toml_quote(f.label)}")
            if f.hint:
                lines.append(f"hint = {_toml_quote(f.hint)}")
            if f.required:
                lines.append("required = true")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def save(config: TemplateConfig, user_path: Path | None = None) -> Path:
    """利用者設定ファイルへ保存する。"""
    path = user_path if user_path is not None else user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(config), encoding="utf-8")
    return path


def parse_imported(text: str) -> tuple[list[MetadataTemplate], list[str]]:
    """外部から読み込んだテンプレート TOML を解析する。"""
    _, templates, warnings = _parse_toml(text, builtin=False)
    return templates, warnings
