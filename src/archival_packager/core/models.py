"""SIP 生成パイプラインの共有データモデル。

退役した Swift 実装の `Sources/SIP/Pipeline.swift` に由来する。各処理段
（フォーマット識別 / チェックサム / PII 走査 / ウイルス検査）が
`ScannedFile` を順に埋めていき、最後に `SIPBuilder` がパッケージを組む。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path


@dataclass(frozen=True, slots=True)
class LocalField:
    """機関独自の記述メタデータ 1 件（METS では MDTYPE="OTHER" に書き出す）。"""

    key: str  # 機械名（例: original_record_id）
    value: str  # 値（例: B01-2025-00123）
    label: str = ""  # 人間向けの表示名（空なら key を使う）


@dataclass(slots=True)
class SIPMetadata:
    """記述メタデータ。記述スプレッドシートと METS に書き出される。"""

    identifier: str  # 資料群/移管の識別子（例: 2026-移管-総務課）
    title: str  # タイトル（必須）
    scope_note: str = ""  # 内容・範囲（scope and content）
    date_note: str = ""  # 年代（例: 2024–2025）
    creator: str = ""  # 作成者（dc:creator / Archive Creator）
    language: str = ""  # 言語（dc:language / Language of material）
    access_rights: str = ""  # 公開条件（dcterms:accessRights / Conditions governing access）
    local_fields: tuple[LocalField, ...] = ()  # 機関独自の key-value（MDTYPE="OTHER"）


@dataclass(slots=True)
class SIPOptions:
    """パッケージ化オプション。"""

    make_bag: bool = False  # BagIt bag として梱包するか
    prior_accession_path: Path | None = None  # 前回の accession.csv（指定時は arrangement-map.csv を出力）
    partial_split: bool = False  # 分割・一部切り出しとして突合するか（残りを欠落扱いにしない）
    scan_pii: bool = False  # 個人情報(PII)候補を走査するか
    scan_virus: bool = False  # ウイルス検査（同梱 clamscan＋取得済み DB があれば実行）
    sanitize_filenames: bool = False  # 受入時にファイル名を安全化するか
    serialize_zip: bool = False  # 生成した SIP を無圧縮 zip に固めて単一ファイル化するか

    # NFC 正規化の独立オプションは置かない（検討の結果、危険と判断した）。
    #
    # macOS が readdir で返すファイル名は分解形(NFD)になることがあり、Windows は
    # 合成形(NFC)が普通。同じ資料から作った SIP の記録文字列が OS で揺れる。
    # そこで「記録する文字列だけ NFC に直す」案を検討したが、これは採らない。
    # 実ファイル名が NFD のままマニフェストに NFC を書くと、正規化に鈍感でない
    # ファイルシステム（NTFS / ext4）では記載パスのファイルが見つからず、
    # **作った macOS でだけ検証が通る bag** ができる。長期保存で最も避けたい形。
    #
    # NFC 化は「実ファイルをその名前で書き出す」ことと必ず対にする。それは既に
    # sanitize_filenames が行っている（filenames.apply(..., normalize_nfc=True)）。
    # sanitize が OFF のときは NFD のまま記録し、代わりに警告を出す
    # （sip_builder.check_unicode_normalization）。黙って揃えないことより、
    # 揃っていないと知らせることを選ぶ。


@dataclass(slots=True)
class PIIFinding:
    """PII 走査の検出結果。値はマスク済みで保持する（原文は残さない）。"""

    kind: str  # 種別（email / phone / mynumber など）
    masked: str  # マスク済みの検出値
    line: int | None = None  # 行番号（分かる場合）


@dataclass(slots=True)
class ImageCharacteristics:
    """画像そのものの性質（フォーマット固有の技術的特性）。

    DFXML が持っているのは「ファイルとしての事実」（サイズ・ハッシュ・日時）だけで、
    **中身が画像であることに由来する性質は 1 つも残っていなかった**。画素数の分からない
    画像は、後から見た人に「これで原本の代わりになるのか」を判断させられない。

    値は Pillow がヘッダから返したものだけを入れる。取れなかった項目は None のままにし、
    推測で埋めない（例: DPI を持たない PNG に 72 を補わない）。

    `error` は「開けなかった」ことの記録。**None であること自体には意味が無い**ので、
    「調べていない」と「調べて読めなかった」を取り違えないよう、走査しなかった
    ファイルには ScannedFile.image ごと None を入れる（pii_scanned と同じ考え方）。
    """

    #: 画素数。
    width: int | None = None
    height: int | None = None
    #: 色空間。Pillow の mode をそのまま入れる（RGB / L / P / CMYK / I;16 ...）。
    #: **別の語彙に言い換えない。** "P"（パレット）や "I;16" を MIX の
    #: typeOfColorSpace のような固定語彙に押し込むと、必ずどれかを取りこぼして
    #: 実態と違う値になる。道具が言ったことを、そのまま道具の語で残す。
    color_space: str | None = None
    #: 1 サンプルあたりのビット数（RGB 8bit なら 8）。1 画素あたりではない。
    bits_per_sample: int | None = None
    #: 解像度（dpi）。縦横で違う値を持つ画像があるので分けて持つ。
    x_dpi: float | None = None
    y_dpi: float | None = None
    #: 読み取れなかった理由。読めた場合は None。
    error: str | None = None

    @property
    def readable(self) -> bool:
        return self.error is None


@dataclass(slots=True)
class ScannedFile:
    """入力ツリー内の 1 ファイル。各処理段が情報を埋めていく。"""

    # 入力ルートからの相対パス（POSIX, 区切りは "/"）。
    # sanitize 有効時は安全化後の名前が入る。
    relative_path: str
    # 入力ルートからの絶対パス（コピー・ハッシュ計算用）。
    # sanitize しても元ファイルを指したままにする。
    absolute_path: Path
    size_bytes: int
    modified: datetime

    # sanitize で名前を変更した場合の元の相対パス（未変更なら None）。
    # accession.csv の「原パス（受入時）」に残し、SHA-256 で SIP 内ファイルと突合できる。
    original_relative_path: str | None = None

    # Checksums が埋める
    sha256: str | None = None

    # Siegfried が埋める（フォーマット識別）
    puid: str | None = None  # PRONOM ID（例: fmt/19）
    format_name: str | None = None  # 例: "Acrobat PDF 1.4 - Portable Document Format"
    mime_type: str | None = None  # 例: application/pdf
    format_basis: str | None = None  # 識別根拠（siegfried の basis）
    format_warning: str | None = None  # 例: "extension mismatch" / 未識別

    # PII 走査が埋める（検出があった場合のみ。マスク済み）
    pii: list[PIIFinding] = field(default_factory=list)
    #: 中身を取り出して走査できたか。ウイルス検査と同じ理由で持つ。
    #: pii が空なだけでは「候補なし」と「そもそも走査できていない」を
    #: 区別できず、後者を「安全」と読み違えられては困る。
    pii_scanned: bool = False
    #: 走査すべき文書なのに中身を取り出せなかった（壊れた/暗号化された PDF 等）。
    #: 画像のように元から対象外のものは False のまま。
    pii_unreadable: bool = False

    #: 画像の技術的特性（対象フォーマットのときだけ埋まる）。
    #: None は「調べていない」。画像でないファイルと、画像だが読めなかったファイルを
    #: 同じ None で表すと、後者が「問題なし」に見えてしまう（読めなかった場合は
    #: ImageCharacteristics.error に理由が入る）。
    image: ImageCharacteristics | None = None

    # ウイルス検査が埋める（感染時のみ。ClamAV シグネチャ名）
    virus: str | None = None
    #: 検査を実行したか。virus=None だけでは「検出なし」と「未実施」を
    #: 区別できない。前者を安全と読み違えられては困る。
    scanned_for_virus: bool = False


@dataclass(slots=True)
class SIPResult:
    """SIP 生成の最終結果。UI とレポート表示に使う。"""

    sip_path: Path  # 生成された SIP（または bag）ディレクトリ
    file_count: int
    total_bytes: int
    bagged: bool
    spreadsheet_path: Path | None = None  # 記述スプレッドシート
    report_path: Path | None = None  # 人間可読サマリ
    arrangement_map_path: Path | None = None  # 配列前後の対応表（prior 指定時のみ）
    pii_report_path: Path | None = None  # PII レポート（検出があった時のみ）
    zip_path: Path | None = None  # 無圧縮 zip（serialize_zip 指定時のみ）
    #: 未識別・拡張子不一致など目視確認したい点。
    #: **種類ごとに上限があり、超えた分は「（他 N 件）」の 1 行にまとめてある**
    #: （sip_pipeline._bounded_warnings）。件数を数える用途にはそのまま使えない。
    warnings: list[str] = field(default_factory=list)


class PipelineErrorKind(Enum):
    TOOL_NOT_FOUND = "tool_not_found"
    TOOL_FAILED = "tool_failed"
    NO_INPUT_FILES = "no_input_files"
    OUTPUT_INSIDE_INPUT = "output_inside_input"
    IO = "io"


def is_same_or_inside(path: Path, folder: Path) -> bool:
    """path が folder そのものか、その中にあるか。

    **出力先を入力の中に置かせないための判定。** 置けてしまうと、原本の
    フォルダに SIP が書き込まれる（原本を変更しない、の約束が破れる）。
    次に同じフォルダを受け入れると、前回の SIP まで資料として取り込まれる。
    シンボリックリンクや「..」を含む指定でもすり抜けないよう、解決してから比べる。
    """
    try:
        path = path.resolve()
        folder = folder.resolve()
    except OSError:
        return False
    return path == folder or folder in path.parents


class SIPPipelineError(Exception):
    """パイプラインの失敗。UI にそのまま出せる日本語メッセージを持つ。"""

    def __init__(self, kind: PipelineErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message

    @classmethod
    def tool_not_found(cls, tool: str) -> SIPPipelineError:
        return cls(PipelineErrorKind.TOOL_NOT_FOUND, f"必要なツールが見つかりません: {tool}")

    @classmethod
    def tool_failed(cls, tool: str, code: int, stderr: str) -> SIPPipelineError:
        return cls(PipelineErrorKind.TOOL_FAILED, f"{tool} が失敗しました (code {code}): {stderr}")

    @classmethod
    def no_input_files(cls) -> SIPPipelineError:
        return cls(PipelineErrorKind.NO_INPUT_FILES, "入力フォルダに対象ファイルがありません。")

    @classmethod
    def output_inside_input(cls) -> SIPPipelineError:
        return cls(
            PipelineErrorKind.OUTPUT_INSIDE_INPUT,
            "出力先が資料のフォルダの中にあります。原本のフォルダに書き込まないよう、"
            "別の場所を選んでください。",
        )

    @classmethod
    def io(cls, message: str) -> SIPPipelineError:
        return cls(PipelineErrorKind.IO, f"ファイル操作に失敗しました: {message}")
