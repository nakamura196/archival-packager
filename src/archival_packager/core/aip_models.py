"""AIP 生成パイプラインの共有モデル。

退役した Swift 実装の `Sources/AIP/AIPPipeline.swift` に由来する。

入力 = SIP Creator が出した SIP ディレクトリ または BagIt bag。
出力 = Archivematica 風 AIP（BagIt bag、data/METS.xml に PREMIS を埋める）。
"""

from __future__ import annotations

import uuid as _uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from .models import LocalField

# --------------------------------------------------------------------------
# 入力 / オプション
# --------------------------------------------------------------------------


@dataclass(slots=True)
class AIPInput:
    """AIP 化の入力。SIP Creator の出力ディレクトリを指す。"""

    sip_root: Path  # 非 bag なら objects/ を含む dir、bag なら data/ を含む bag ルート
    is_bag: bool  # BagIt bag か。オーケストレータが判定して埋める。


@dataclass(slots=True)
class AIPOptions:
    normalize: bool = True  # フォーマット変換を行うか。False なら原本をそのまま objects/ へ
    compress: bool = False  # AIP を圧縮するか（当面は非圧縮 bag）
    serialize_zip: bool = False  # 無圧縮 zip に固めて単一ファイル化するか
    archivist_name: str = ""  # 担当者名（PREMIS agent に human として記録。空なら付けない）
    descriptive: DescriptiveMetadata | None = None  # GUI で入力・追記した記述メタデータ


# --------------------------------------------------------------------------
# 記述メタデータ（dmdSec 用）
# --------------------------------------------------------------------------


@dataclass(slots=True)
class DescriptiveMetadata:
    """AIP の dmdSec に Dublin Core として出す記述メタデータ。

    SIP の description.csv（AtoM/ISAD(G) シート）から継承する。
    値が無いフィールドは METS に出さない。
    """

    identifier: str | None = None  # -> dc:identifier
    title: str | None = None  # -> dc:title
    creator: str | None = None  # -> dc:creator（Archive Creator）
    date: str | None = None  # -> dc:date（Date expression / start–end）
    description: str | None = None  # -> dc:description（Scope and content）
    extent: str | None = None  # -> dcterms:extent（Extent and medium）
    language: str | None = None  # -> dc:language
    access_rights: str | None = None  # -> dcterms:accessRights
    local_fields: tuple[LocalField, ...] = ()  # -> dmdSec (MDTYPE="OTHER")

    @property
    def has_dc(self) -> bool:
        """Dublin Core の値が 1 つでもあるか。"""
        return any(
            v
            for v in (
                self.identifier, self.title, self.creator, self.date,
                self.description, self.extent, self.language, self.access_rights,
            )
        )

    @property
    def has_local(self) -> bool:
        """値のある独自メタデータ項目が 1 つでもあるか。"""
        return any(f.key.strip() and f.value.strip() for f in self.local_fields)

    @property
    def has_any(self) -> bool:
        """出すべき値が 1 つでもあるか（無ければ dmdSec を作らない）。"""
        return self.has_dc or self.has_local

    @staticmethod
    def merge(
        user: DescriptiveMetadata | None, inherited: DescriptiveMetadata | None
    ) -> DescriptiveMetadata | None:
        """GUI 入力を優先し、空欄は description.csv / local-metadata.csv 継承値で埋める。"""
        if user is None and inherited is None:
            return None

        def pick(u: str | None, i: str | None) -> str | None:
            return u if u else i

        u = user or DescriptiveMetadata()
        i = inherited or DescriptiveMetadata()

        # 独自項目はキー単位でマージ（user 側を優先し、inherited にしかないキーを補う）。
        merged_local: list[LocalField] = []
        seen_keys: set[str] = set()
        for f in (*u.local_fields, *i.local_fields):
            k = f.key.strip()
            v = f.value.strip()
            if not k or not v or k in seen_keys:
                continue
            seen_keys.add(k)
            merged_local.append(LocalField(key=k, value=v, label=f.label.strip()))

        merged = DescriptiveMetadata(
            identifier=pick(u.identifier, i.identifier),
            title=pick(u.title, i.title),
            creator=pick(u.creator, i.creator),
            date=pick(u.date, i.date),
            description=pick(u.description, i.description),
            extent=pick(u.extent, i.extent),
            language=pick(u.language, i.language),
            access_rights=pick(u.access_rights, i.access_rights),
            local_fields=tuple(merged_local),
        )
        return merged if merged.has_any else None


# --------------------------------------------------------------------------
# 完全性確認
# --------------------------------------------------------------------------


class FixityOutcome(Enum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(slots=True)
class FixityStatus:
    """SIP の BagIt manifest 照合結果。"""

    outcome: FixityOutcome
    checked: int = 0  # passed のとき照合した件数
    mismatches: list[str] = field(default_factory=list)  # failed のとき不一致の相対パス
    reason: str = ""  # skipped のとき理由（manifest 無し等）

    @classmethod
    def passed(cls, checked: int) -> FixityStatus:
        return cls(FixityOutcome.PASSED, checked=checked)

    @classmethod
    def failed(cls, mismatches: list[str]) -> FixityStatus:
        return cls(FixityOutcome.FAILED, mismatches=mismatches)

    @classmethod
    def skipped(cls, reason: str) -> FixityStatus:
        return cls(FixityOutcome.SKIPPED, reason=reason)


# --------------------------------------------------------------------------
# PREMIS
# --------------------------------------------------------------------------


class AgentKind(Enum):
    SOFTWARE = "software"
    ORGANIZATION = "organization"
    HUMAN = "human"


@dataclass(slots=True)
class PremisAgent:
    """PREMIS agent（本アプリ / 各ツール / 担当者）。"""

    id: str
    name: str
    kind: AgentKind


@dataclass(slots=True)
class PremisEvent:
    """PREMIS event（ingestion / fixity check / normalization 等）。"""

    type: str  # 例: "fixity check", "normalization", "format identification"
    date_time: str  # ISO8601
    detail_note: str  # eventOutcomeDetailNote 相当
    outcome: str  # 例: "pass" / "fail" / "success"
    agent_ids: list[str] = field(default_factory=list)
    # event 自体の識別子。Swift 版は XML 生成のたびに UUID を振っていたため、
    # 同じ入力から 2 回生成すると別の値になり差分検証ができなかった。
    # ここではモデル側に持たせ、生成を決定的にできるようにする。
    identifier: str = field(default_factory=lambda: str(_uuid.uuid4()))


# --------------------------------------------------------------------------
# ファイルと派生物
# --------------------------------------------------------------------------


class DerivativePurpose(Enum):
    PRESERVATION = "preservation"
    ACCESS = "access"


class CheckOutcome(Enum):
    """派生物の検証（開き直し・形式の適合性）の結果。"""

    PASSED = "passed"
    FAILED = "failed"
    #: 確かめられなかった（道具が無い形式だった、JHOVE が動かなかった等）。
    #: **「確認して通った」と混同させない。**
    SKIPPED = "skipped"


@dataclass(slots=True)
class DerivativeCheck:
    """生成した派生物の検証結果。PREMIS の validation event として書き出す。

    派生物ごとに 2 つ付く（Derivative.check と Derivative.conformance）。

    - **開き直し**（check）: 同梱の Pillow / pypdf で開き直せるか。
      「変換したつもりで、実は読めないものができていた」を捕まえる
    - **形式の適合性**（conformance）: JHOVE で、その形式の仕様に適合しているか。
      Archivematica が変換後の派生物に行っている検査に相当する（core/jhove.py）

    2 つを分けて残すのは、見ているものが違うからである。開けることは
    仕様への適合を意味しないし、JHOVE が動かなかったときに開き直しの
    結果まで失うのは惜しい。
    """

    outcome: CheckOutcome
    #: 何を見て、何が分かったか（PREMIS の eventOutcomeDetailNote に入る）。
    note: str
    #: 検証に使った道具と版（例 "Pillow 12.3.0 (libtiff 4.7.0)" / "JHOVE 1.34.0 (TIFF-hul 1.9.5)"）。
    #: **版まで書く。** 読めた／読めなかったは、その版の挙動でしかない。
    #: 道具を持たずに飛ばしたときは空。
    agent: str = ""


@dataclass(slots=True)
class Derivative:
    """正規化で生成された派生物（保存用 or 利用用）。"""

    purpose: DerivativePurpose
    path: Path  # 生成先の絶対パス（objects/ 配下）
    relative_path: str  # 入力 objects/ ルートからの相対パス
    size_bytes: int
    uuid: str
    tool_name: str  # 生成に使ったツールの呼び名（"pillow" / "gs"）
    command_line: str
    sha256: str | None = None
    puid_out: str | None = None
    format_name_out: str | None = None
    #: どの正規化ルールが動いたか（NormalizationRule.rule_id）。
    #: PREMIS の eventDetail に出す。Archivematica の FPRCommandID に相当する。
    rule_id: str = ""
    #: ツールの版（例 "Ghostscript 10.07.1" / "Pillow 12.3.0 (libtiff 4.7.0)"）。
    #: **同じ規則でも、版が違えば出てくるバイト列は違う。** 版が無いと、
    #: 後からこの派生物を再現できるかどうかを判断できない。
    #: 聞けなかった場合は空（「聞いていない」ではなく「答えなかった」を意味する）。
    tool_version: str = ""
    #: その規則が組み込みか、利用者が足したものか（RuleSource の値）。
    #: **rule_id に "(user)" のように混ぜ込まない。** rule_id は過去の AIP に
    #: そのまま書き込まれている文字列で、後年それと突き合わせるためにある。
    #: 装飾を足すと、同じ規則で作った古い AIP と新しい AIP の値が食い違う。
    #: 別の欄に持ち、PREMIS では別の属性として書く。
    rule_source: str = ""
    #: FPR の規則で作ったときの fpcommand の uuid。PREMIS の eventDetail に
    #: `ArchivematicaFPRCommandID="…"` として書く（Archivematica と同じ形）。
    fpr_command_id: str = ""
    #: 派生物を開き直した結果。**None は「まだ確かめていない」を意味する**
    #: （normalizer が必ず付ける。テストが手で組んだ Derivative では付かない）。
    #: 「確かめて通った」は CheckOutcome.PASSED で表す。両者を混ぜないこと。
    check: DerivativeCheck | None = None
    #: JHOVE による形式の適合性検査の結果（aip_pipeline が変換の後でまとめて付ける）。
    conformance: DerivativeCheck | None = None


@dataclass(slots=True)
class AIPFile:
    """AIP に入る 1 原本ファイルと、その正規化派生物・由来情報。"""

    relative_path: str  # 入力 objects/ ルートからの相対パス（POSIX）
    absolute_path: Path
    size_bytes: int
    uuid: str  # PREMIS objectIdentifier

    # SIP の manifest / accession.csv から継承する受入時ハッシュ
    sha256: str | None = None
    # siegfried（SIP 段）から継承するフォーマット識別
    puid: str | None = None
    format_name: str | None = None
    mime_type: str | None = None
    #: SIP の formats.csv にあったウイルス検査の状態。PREMIS に記録するために運ぶ。
    virus_state: str | None = None

    # metadata.csv の該当行から継承する file 単位の記述メタデータ
    descriptive: DescriptiveMetadata | None = None
    #: 分割・再編成時に元受入 SIP のファイルと一致した場合の、元 SIP の UUID。
    #: 新規追加ファイル（未突合）には付けない。
    source_sip_uuid: str | None = None

    derivatives: list[Derivative] = field(default_factory=list)
    events: list[PremisEvent] = field(default_factory=list)


# --------------------------------------------------------------------------
# 変換ルール
# --------------------------------------------------------------------------


class Executor(Enum):
    """規則を誰が実行するか。

    **この 3 つしかない。** コードを差し込む道（プラグイン）は用意しない。
    公証・ストア審査を通した配布物が、実行時に外部のコードを読むことになるため。
    （FPR は「コードを読み込む」のではなく、利用者が書いたシェルスクリプトを
    利用者自身の環境で走らせるだけ。COMMAND と同じく、動くのは利用者の環境にある物。）
    """

    #: アプリ内蔵の処理（現状は Pillow の画像変換）。利用者の表からは指定できない。
    BUILTIN = "builtin"
    #: 利用者の環境にある外部コマンドを呼ぶ。利用者が足せるのはこちらだけ。
    COMMAND = "command"
    #: Archivematica の FPR 書式（rules.json）で書かれた規則。シェルスクリプトを
    #: 走らせる。書式の説明と理由は core/fpr.py。利用者が足せるのはこちらも同じ。
    FPR = "fpr"


class RuleSource(Enum):
    """その規則がどこから来たか。

    保存の観点でこれは記録に値する。**同じ資料から別の組織が別の AIP を作った
    とき、違いの原因が「表を足したから」なのかどうかを、後から見た人が
    判断できる必要がある。**
    """

    BUILTIN = "builtin"
    USER = "user"


@dataclass(frozen=True, slots=True)
class FprCommand:
    """FPR の fpcommand 1 件（実行に要る分だけ）。

    FPR の書式のまま持つ。**AP 独自の言い換えを挟まない**のは、同じ JSON を
    Archivematica にも読ませるため（読み違いの余地を増やさない）。
    """

    uuid: str
    #: "bashScript"（スクリプト全文）または "command"（1 行のコマンド。シェルを通さない）。
    script_type: str
    text: str
    #: 出力先のひな形（"%outputDirectory%%prefix%%fileName%%postfix%.pdf" など）。
    #: 検証・event_detail の command では空。
    output_location: str = ""


@dataclass(slots=True)
class FprSpec:
    """Executor.FPR の規則が持つ、FPR の命令の組。"""

    command: FprCommand
    #: fpcommand の description（画面に出す人向けの 1 行）。
    description: str = ""
    #: 変換のあとに走らせる検証。終了コードが 0 でなければ変換の失敗として扱う。
    verification: FprCommand | None = None
    #: 標準出力が PREMIS の eventDetail に入る（program="…" version="…"）。
    event_detail: FprCommand | None = None


@dataclass(slots=True)
class NormalizationRule:
    """1 つの正規化ルール。PUID をキーに「どのツールでどう変換するか」を定める。"""

    puid_in: str
    purpose: DerivativePurpose
    tool: str  # 変換の担い手。外部バイナリ名（gs）か、アプリ内変換の識別子（pillow）
    args: list[str]  # 引数テンプレート（{in} {out} を実パスに置換）
    out_extension: str  # 出力ファイルの拡張子（例: "pdf"）
    #: 規則の安定した識別子（例 "image-to-tiff"）。Archivematica が PREMIS の
    #: eventDetail に書く FPRCommandID に相当する。**版を上げても変えないこと。**
    #: 変えると、過去に作った AIP に書かれた値と突き合わせられなくなり、
    #: 「どの規則で作られたか」を追えなくなる。
    #: 既定を空にしてあるのは、その場限りの規則（テストや実験）まで識別子を
    #: 強要しないため。表に載る規則が空のまま出ていかないことは
    #: conversion_registry のテストで固定する。
    rule_id: str = ""
    puid_out: str | None = None  # 出力フォーマットの PUID（分かれば）
    #: 出力フォーマットの名前。**PUID だけだと画面に「unknown」と出る。**
    #: 変換したものが未識別に見えるのは、実態と違ううえ紛らわしい。
    format_name_out: str | None = None
    #: 誰が実行するか。**tool の名前で分岐しない。** 利用者が tool = "pillow" と
    #: 書いた外部コマンドの規則を、アプリ内蔵の画像変換と取り違えないため。
    #: 既定を COMMAND にしてあるのは、内蔵処理が既定で呼ばれる状態を作らないため。
    executor: Executor = Executor.COMMAND
    #: 組み込みか、利用者が足したものか。PREMIS に書き出す。
    #: 既定が BUILTIN なのは、コードの中で組み立てた規則は定義上 BUILTIN だから
    #: （利用者の表から来た規則は rule_table が必ず USER を明示して作る）。
    source: RuleSource = RuleSource.BUILTIN
    #: Executor.FPR のときだけ入る。ほかの executor では None。
    fpr: FprSpec | None = None


# --------------------------------------------------------------------------
# 結果 / エラー
# --------------------------------------------------------------------------


@dataclass(slots=True)
class AIPResult:
    aip_path: Path  # 生成された AIP（bag）ディレクトリ
    aip_uuid: str
    mets_path: Path  # data/METS.<uuid>.xml
    original_count: int
    derivative_count: int
    fixity: FixityStatus
    warnings: list[str] = field(default_factory=list)
    zip_path: Path | None = None


class AIPErrorKind(Enum):
    NOT_A_SIP = "not_a_sip"
    TOOL_NOT_FOUND = "tool_not_found"
    TOOL_FAILED = "tool_failed"
    NO_OBJECTS = "no_objects"
    OUTPUT_INSIDE_INPUT = "output_inside_input"
    IO = "io"


class AIPPipelineError(Exception):
    def __init__(self, kind: AIPErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message

    @classmethod
    def not_a_sip(cls, message: str) -> AIPPipelineError:
        return cls(AIPErrorKind.NOT_A_SIP, f"SIP として認識できません: {message}")

    @classmethod
    def tool_not_found(cls, tool: str) -> AIPPipelineError:
        return cls(AIPErrorKind.TOOL_NOT_FOUND, f"変換ツールが見つかりません: {tool}")

    @classmethod
    def tool_failed(cls, tool: str, code: int, stderr: str) -> AIPPipelineError:
        return cls(AIPErrorKind.TOOL_FAILED, f"{tool} が失敗しました (code {code}): {stderr}")

    @classmethod
    def no_objects(cls) -> AIPPipelineError:
        return cls(AIPErrorKind.NO_OBJECTS, "objects/ に対象ファイルがありません。")

    @classmethod
    def output_inside_input(cls) -> AIPPipelineError:
        return cls(
            AIPErrorKind.OUTPUT_INSIDE_INPUT,
            "出力先が SIP のフォルダの中にあります。SIP に書き込まないよう、"
            "別の場所を選んでください。",
        )

    @classmethod
    def io(cls, message: str) -> AIPPipelineError:
        return cls(AIPErrorKind.IO, f"ファイル操作に失敗しました: {message}")
