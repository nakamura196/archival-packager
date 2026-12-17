"""できあがった情報パッケージを、人が読める形にまとめる。

なぜ要るか
----------
ファイルの中身を見るだけなら Finder やエクスプローラーのほうが便利で、
原本（PDF・Word・画像）はどのみちアプリの中では開けない。
**アプリにしか出せないのは、METS と PREMIS の中身のほう。**
XML を開いても担当者には読めないので、ここで表に直す。

  1. 概要   — 何がいくつ入っているか、いつ作ったか
  2. 処理の記録 — いつ・何を・どのツールで行い、結果はどうだったか（PREMIS event）
  3. ワークフロー — 同じ記録を段階ごとに束ねたもの（workflow()）
  4. ファイル一覧 — フォーマット・PRONOM・サイズ・SHA-256・ウイルス検査

AIP は METS を読む。SIP は METS を持たないので、metadata/formats.csv
（技術インベントリ）と description.csv から同じ形を作る。
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field, replace
from pathlib import Path

from lxml import etree

METS_NS = "http://www.loc.gov/METS/"
PREMIS_NS = "http://www.loc.gov/premis/v3"
XLINK_NS = "http://www.w3.org/1999/xlink"
DC_NS = "http://purl.org/dc/elements/1.1/"
DCTERMS_NS = "http://purl.org/dc/terms/"
LOCAL_NS = "https://ap.ldas.jp/ns/local-metadata/1"

#: PREMIS の eventType は英語で書く決まりなので、表示のときだけ日本語にする。
EVENT_LABELS = {
    "filename change": "ファイル名の変更",
    "ingestion": "取り込み",
    "fixity check": "完全性の確認",
    "format identification": "フォーマットの識別",
    "virus check": "ウイルス検査",
    "normalization": "保存用形式への変換",
    # 派生物の検証（開き直し・JHOVE。aip_pipeline._append_validation_event）。
    # 2026-09-22 まで抜けていて、処理の記録に英語の "validation" がそのまま出ていた。
    "validation": "変換結果の検証",
    "message digest calculation": "チェックサムの算出",
}

#: ワークフロー画面で並べる段階の順（PREMIS の eventType）。
#:
#: キムさんが iPRES 2026 の CloudViPER ワークショップで示した流れ
#: （取り込み→ウイルス検査→識別→検証→変換→チェックサム→完全性確認）に倣う。
#: **ただし検証は変換の後ろに置く。** このアプリの validation は
#: 「作った派生物を開き直せたか・JHOVE で仕様に適合するか」であり、
#: 変換より前には起こりえない。原本の形式適合性はまだ検査していない。
#:
#: これは時刻順ではなく処理の意味の上での順である。2026-10-27 から、識別・
#: チェックサム・ウイルス検査は SIP を作った時刻、取り込み以降は AIP を作った
#: 時刻で記録している（core/sip_premis.py）。ファイル名の変更は SIP を作る
#: 最初の段なので先頭に置く。
WORKFLOW_ORDER = (
    "filename change",
    "ingestion",
    "virus check",
    "format identification",
    "normalization",
    "validation",
    "message digest calculation",
    "fixity check",
)

#: 問題なしとみなす eventOutcome。**これ以外はすべて「見るべきもの」に数える。**
#: skipped（確認しなかった）も含める。「確認していない」を「問題なし」に
#: 混ぜると、個人情報スキャンで一度起きた取り違えをここでも繰り返す。
OK_OUTCOMES = frozenset({"pass", "success"})

#: fileGrp USE の意味。
USE_LABELS = {
    "original": "原本",
    "preservation": "保存用",
    "submissionDocumentation": "提出書類",
}


@dataclass(frozen=True)
class Overview:
    kind: str = ""            # "AIP" / "SIP"
    title: str = ""
    identifier: str = ""
    created: str = ""
    file_count: int = 0
    original_count: int = 0   # そのうち原本
    total_bytes: int = 0
    note: str = ""            # 読めなかったときの説明
    date: str = ""            # 年代（dc:date / Date expression）
    description: str = ""     # 内容・範囲（dc:description / Scope and content）
    creator: str = ""         # 作成者（dc:creator / Archive Creator）
    language: str = ""        # 言語（dc:language / Language of material）
    access_rights: str = ""   # 公開条件（dcterms:accessRights / Conditions governing access）
    local_fields: tuple[tuple[str, str], ...] = ()  # (表示名, 値) の独自メタデータ


@dataclass(frozen=True)
class EventRow:
    date_time: str = ""
    type_label: str = ""
    outcome: str = ""
    detail: str = ""
    agent: str = ""
    target: str = ""          # 対象のファイル。パッケージ全体なら空
    event_type: str = ""      # PREMIS の eventType そのもの（訳す前）
    agents: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileRow:
    path: str = ""
    use: str = ""
    format_name: str = ""
    puid: str = ""
    size: int = 0
    sha256: str = ""
    virus: str = ""
    warning: str = ""
    #: PREMIS の objectIdentifierValue。保存用の写しを原本に結び付けるのに使う。
    uuid: str = ""
    #: 保存用の写しなら、元になった原本の UUID（PREMIS の derivation 関係）。
    derived_from: str = ""


@dataclass(frozen=True)
class Conversion:
    """原本 1 件と、そこから作った保存用の写し（無ければ None）。"""

    original: FileRow
    copy: FileRow | None = None


@dataclass(frozen=True)
class Summary:
    """まとまりで見たときの数。**1 件ずつ並べても全体は掴めない。**

    どの形式がどれだけ入っているか、変換したものが何件あるか、
    確認が要るものが何件あるか。ここが分かると、担当者は次に何を
    見ればよいかを決められる。
    """

    formats: list[tuple[str, int]] = field(default_factory=list)   # 多い順
    events: list[tuple[str, int]] = field(default_factory=list)    # 処理の種類ごと
    normalized: int = 0        # 保存用形式に変換したもの
    unidentified: int = 0      # フォーマットを特定できなかったもの
    extension_warnings: int = 0  # 拡張子と中身が食い違うもの
    virus_scanned: int = 0     # ウイルス検査を行ったもの


@dataclass(frozen=True)
class PIISummary:
    """pii-report.csv の集計。大量検出時に全体像を掴むためのサマリ。"""

    total: int = 0
    file_count: int = 0
    by_kind: tuple[tuple[str, int], ...] = ()
    top_files: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class PackageReport:
    root: Path
    overview: Overview
    events: list[EventRow] = field(default_factory=list)
    files: list[FileRow] = field(default_factory=list)
    summary: Summary = field(default_factory=Summary)
    mets_path: Path | None = None
    pii_summary: PIISummary = field(default_factory=PIISummary)


def find_mets(root: Path) -> Path | None:
    """METS を探す。bag なら data/ の下にある。"""
    for base in (root / "data", root):
        if not base.is_dir():
            continue
        for name in sorted(p.name for p in base.glob("METS*.xml")):
            return base / name
    return None


def read(root: Path) -> PackageReport:
    """パッケージのディレクトリを読んでまとめる。読めない部分は空で返す。"""
    mets_path = find_mets(root)
    if mets_path is not None:
        try:
            return _read_mets(root, mets_path)
        except (OSError, etree.XMLSyntaxError) as exc:
            return PackageReport(
                root=root,
                overview=Overview(kind="AIP", note=f"METS を読めませんでした: {exc}"),
                mets_path=mets_path,
            )
    return _read_sip(root)


# --------------------------------------------------------------------------
# AIP（METS を読む）
# --------------------------------------------------------------------------


def _text(node, path: str) -> str:
    found = node.find(path, namespaces={"premis": PREMIS_NS, "dc": DC_NS})
    return (found.text or "").strip() if found is not None else ""


# 可視化画面は、自分で作ったものとは限らない METS を開く（利用者がパスを指定する）。
#
# lxml 6.1.1 の既定パーサは内部 DTD を読まないので、
#     <!ENTITY x SYSTEM "file:///etc/passwd">
# を仕込まれても「実体が未定義」で解析に失敗し、実際には読み出されない
# （2026-09-12 に実測）。**つまり今は穴ではない。**
#
# それでも明示しておく。既定に頼ると、lxml 側の既定が変わった日に黙って
# 挙動が変わる。読むだけのビューアに実体解決も外部取得も要らないので、
# 要らないものは要らないと書いておく。
_SAFE_PARSER = etree.XMLParser(
    resolve_entities=False,
    load_dtd=False,
    no_network=True,
    huge_tree=False,
)


def _read_mets(root: Path, mets_path: Path) -> PackageReport:
    tree = etree.parse(str(mets_path), _SAFE_PARSER)
    doc = tree.getroot()
    ns = {"mets": METS_NS, "premis": PREMIS_NS, "xlink": XLINK_NS, "dc": DC_NS}

    # metsHdr
    created = ""
    hdr = doc.find("mets:metsHdr", namespaces=ns)
    if hdr is not None:
        created = hdr.get("CREATEDATE", "")

    # dmdSec（パッケージ全体：DC と機関独自の OTHER）
    title = identifier = date = description = creator = language = access_rights = ""
    whole = doc.find("mets:dmdSec[@ID='dmdSec_whole']", namespaces=ns)
    if whole is not None:
        title = _text(whole, f".//{{{DC_NS}}}title")
        identifier = _text(whole, f".//{{{DC_NS}}}identifier")
        date = _text(whole, f".//{{{DC_NS}}}date")
        description = _text(whole, f".//{{{DC_NS}}}description")
        creator = _text(whole, f".//{{{DC_NS}}}creator")
        language = _text(whole, f".//{{{DC_NS}}}language")
        access_rights = _text(whole, f".//{{{DCTERMS_NS}}}accessRights")

    local_fields: list[tuple[str, str]] = []
    local_sec = doc.find("mets:dmdSec[@ID='dmdSec_local']", namespaces=ns)
    if local_sec is not None:
        for field_el in local_sec.iterfind(f".//{{{LOCAL_NS}}}field"):
            val = (field_el.text or "").strip()
            lbl = (field_el.get("label") or field_el.get("key") or "").strip()
            if lbl and val:
                local_fields.append((lbl, val))

    # agent（event から参照される）
    agents: dict[str, str] = {}
    for agent in doc.iterfind(f".//{{{PREMIS_NS}}}agent"):
        aid = _text(agent, f"{{{PREMIS_NS}}}agentIdentifier/{{{PREMIS_NS}}}agentIdentifierValue")
        name = _text(agent, f"{{{PREMIS_NS}}}agentName")
        if aid:
            agents[aid] = name or aid

    # fileSec: ADMID → (href, USE)
    location: dict[str, tuple[str, str]] = {}
    for grp in doc.iterfind(f".//{{{METS_NS}}}fileGrp"):
        use = USE_LABELS.get(grp.get("USE", ""), grp.get("USE", ""))
        for f in grp.iterfind(f"{{{METS_NS}}}file"):
            flocat = f.find(f"{{{METS_NS}}}FLocat")
            href = flocat.get(f"{{{XLINK_NS}}}href", "") if flocat is not None else ""
            adm = f.get("ADMID")
            if adm:
                location[adm] = (href, use)
            elif href:
                location[f"file:{href}"] = (href, use)

    files: list[FileRow] = []
    events: list[EventRow] = []
    total = 0

    for amd in doc.iterfind(f"{{{METS_NS}}}amdSec"):
        amd_id = amd.get("ID", "")
        if amd_id == "amdSec_agents":
            continue
        href, use = location.get(amd_id, ("", ""))

        obj = amd.find(f".//{{{PREMIS_NS}}}object")
        if obj is not None:
            size_text = _text(obj, f".//{{{PREMIS_NS}}}size")
            size = int(size_text) if size_text.isdigit() else 0
            total += size
            files.append(
                FileRow(
                    path=href or _text(obj, f"{{{PREMIS_NS}}}originalName"),
                    use=use,
                    format_name=_text(obj, f".//{{{PREMIS_NS}}}formatName"),
                    puid=_text(obj, f".//{{{PREMIS_NS}}}formatRegistryKey"),
                    size=size,
                    sha256=_text(obj, f".//{{{PREMIS_NS}}}messageDigest"),
                    uuid=_text(obj, f"{{{PREMIS_NS}}}objectIdentifier/"
                                    f"{{{PREMIS_NS}}}objectIdentifierValue"),
                    derived_from=_derived_from(obj),
                )
            )

        for ev in amd.iterfind(f".//{{{PREMIS_NS}}}event"):
            events.append(_event_row(ev, agents, href))

    # 提出書類のように PREMIS を持たないものも一覧には出す。
    # サイズは METS に無いので、実物から測る（無ければ 0 のまま）。
    listed = {f.path for f in files}
    for _key, (href, use) in location.items():
        if href and href not in listed:
            files.append(FileRow(path=href, use=use, size=_size_on_disk(root, href)))

    events.sort(key=lambda e: e.date_time)
    files = _merge_inherited_csv(root, files)
    pii_summary = _read_pii_summary(submission_dir(root) or _find_metadata_dir(root))

    return PackageReport(
        root=root,
        summary=_summarize(files, events),
        overview=Overview(
            kind="AIP",
            title=title,
            identifier=identifier,
            created=created,
            file_count=len(files),
            original_count=sum(1 for f in files if f.use == "原本"),
            total_bytes=total,
            date=date,
            description=description,
            creator=creator,
            language=language,
            access_rights=access_rights,
            local_fields=tuple(local_fields),
        ),
        events=events,
        files=files,
        mets_path=mets_path,
        pii_summary=pii_summary,
    )


def _merge_inherited_csv(root: Path, files: list[FileRow]) -> list[FileRow]:
    """AIP に引き継がれた formats.csv から、METS に無い列を補う。

    ウイルス検査の結果と拡張子警告は METS では表せない
    （PREMIS の event と outcome には出るが、ファイル単位の表にはならない）。
    SIP 段の技術インベントリが提出書類として AIP に入っているので、そこから拾う。
    """
    metadata = _find_metadata_dir(root)
    if metadata is None:
        for base in (root / "data" / "objects" / "submissionDocumentation",
                     root / "objects" / "submissionDocumentation"):
            if (base / "formats.csv").is_file():
                metadata = base
                break
    if metadata is None:
        return files

    inherited: dict[str, dict[str, str]] = {}
    for row in _rows(metadata / "formats.csv"):
        rel = (row.get("相対パス") or "").strip()
        if rel:
            inherited[rel] = row

    merged: list[FileRow] = []
    for f in files:
        # METS の href は objects/ から始まる。CSV は原本からの相対。
        key = f.path.split("objects/", 1)[-1] if "objects/" in f.path else f.path
        row = inherited.get(key)
        if row is None:
            merged.append(f)
            continue
        merged.append(
            replace(
                f,
                virus=(row.get("ウイルス検査") or "").strip(),
                warning=(row.get("拡張子警告") or "").strip(),
            )
        )
    return merged


def _derived_from(obj) -> str:
    """PREMIS object の derivation 関係から、元になった object の UUID を返す。"""
    for rel in obj.iterfind(f"{{{PREMIS_NS}}}relationship"):
        if _text(rel, f"{{{PREMIS_NS}}}relationshipType") == "derivation":
            return _text(rel, f"{{{PREMIS_NS}}}relatedObjectIdentifier/"
                              f"{{{PREMIS_NS}}}relatedObjectIdentifierValue")
    return ""


def conversions(report: PackageReport) -> list[Conversion]:
    """変換の対象（原本）だけを、保存用の写しと組にして返す。

    「資料」タブで見たいのは預かった資料そのものと、それをどう変換したか。
    提出書類（formats.csv や report.html など、このアプリが書いた記録）や
    保存用の写しを原本と同じ並びに置くと、資料が何件あるのかが読み取れない。
    それらは「パッケージの中身」で見る。

    組み合わせは PREMIS の derivation 関係で決める。ファイル名の
    "-preservation" から推すと、原本の名前がたまたまそう終わるときに外れる。
    """
    copies = {f.derived_from: f for f in report.files
              if f.use == "保存用" and f.derived_from}
    return [
        Conversion(original=f, copy=copies.get(f.uuid) if f.uuid else None)
        for f in report.files
        if f.use in ("原本", "")
    ]


def _size_on_disk(root: Path, href: str) -> int:
    for candidate in (root / href, root / "data" / href):
        try:
            if candidate.is_file():
                return candidate.stat().st_size
        except OSError:
            continue
    return 0


def _event_row(ev, agents: dict[str, str], target: str) -> EventRow:
    kind = _text(ev, f"{{{PREMIS_NS}}}eventType")
    linked = [
        (e.text or "").strip()
        for e in ev.iterfind(
            f"{{{PREMIS_NS}}}linkingAgentIdentifier/{{{PREMIS_NS}}}linkingAgentIdentifierValue"
        )
    ]
    names = tuple(agents.get(a, a) for a in linked)
    return EventRow(
        date_time=_text(ev, f"{{{PREMIS_NS}}}eventDateTime"),
        type_label=EVENT_LABELS.get(kind, kind),
        outcome=_text(ev, f".//{{{PREMIS_NS}}}eventOutcome"),
        detail=_text(ev, f".//{{{PREMIS_NS}}}eventOutcomeDetailNote"),
        agent="、".join(names),
        target=target,
        event_type=kind,
        agents=names,
    )


# --------------------------------------------------------------------------
# SIP（METS が無いので CSV から作る）
# --------------------------------------------------------------------------


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text, newline="")))


#: SIP の metadata/ の中で、CSV が置かれる場所。SIP Creator に倣って
#: submissionDocumentation/ の下に入る（BagIt 化すると data/ が 1 段挟まる）。
_SIP_METADATA_DIRS = (
    Path("metadata") / "submissionDocumentation",
    Path("metadata"),
    Path("data") / "metadata" / "submissionDocumentation",
    Path("data") / "metadata",
)


def _find_metadata_dir(root: Path) -> Path | None:
    for rel in _SIP_METADATA_DIRS:
        if (root / rel / "formats.csv").is_file():
            return root / rel
    return None


#: AIP の中で、SIP から引き継いだ提出書類が置かれる場所（aip_pipeline が写す）。
_AIP_SUBMISSION_DIRS = (
    Path("data") / "objects" / "submissionDocumentation",
    Path("objects") / "submissionDocumentation",
)


def submission_dir(root: Path) -> Path | None:
    """AIP に入っている、受け入れ時（SIP）の記録のフォルダ。無ければ None。

    formats.csv が無ければ SIP の画面は組めないので、それを目印にする。
    """
    for rel in _AIP_SUBMISSION_DIRS:
        if (root / rel / "formats.csv").is_file():
            return root / rel
    return None


def read_submission(root: Path) -> PackageReport | None:
    """AIP の提出書類だけから、受け入れ時（SIP）の画面と同じまとめを作る。

    AIP を作ったあとで SIP の記録を見返したい、という要望（2026-10-27 の
    打ち合わせ）への答え。元の SIP フォルダを開き直す形は採らなかった。
    SIP フォルダは動かされたり消されたりするし、開き直すと SIP の画面から
    もう一度 AIP を作れてしまい、どちらを操作しているのか分からなくなる。
    提出書類（formats.csv・premis.xml・report.txt など）は AIP に写して
    あるので、AIP だけで足りる。読むだけで、何も書かない。

    root は AIP のまま返す（ファイルの置き場所は AIP の objects/ の下）。
    """
    metadata = submission_dir(root)
    if metadata is None:
        return None
    return _read_sip(root, metadata)


def _read_sip(root: Path, metadata: Path | None = None) -> PackageReport:
    metadata = metadata or _find_metadata_dir(root) or root / "metadata"
    formats = _rows(metadata / "formats.csv")

    files: list[FileRow] = []
    total = 0
    for row in formats:
        size_text = (row.get("サイズ(バイト)") or "").strip()
        size = int(size_text) if size_text.isdigit() else 0
        total += size
        files.append(
            FileRow(
                path=(row.get("相対パス") or "").strip(),
                use="原本",
                format_name=(row.get("フォーマット名") or "").strip(),
                puid=(row.get("PRONOM") or "").strip(),
                size=size,
                sha256=(row.get("SHA-256") or "").strip(),
                virus=(row.get("ウイルス検査") or "").strip(),
                warning=(row.get("拡張子警告") or "").strip(),
            )
        )

    title = identifier = date = description = creator = language = access_rights = ""
    description_rows = _rows(metadata / "description.csv")
    if description_rows:
        first = description_rows[0]
        title = (first.get("Title") or "").strip()
        identifier = (first.get("Identifier") or "").strip()
        date = (first.get("Date expression") or "").strip()
        description = (first.get("Scope and content") or "").strip()
        creator = (first.get("Archive Creator") or "").strip()
        language = (first.get("Language of material (optional)") or "").strip()
        access_rights = (first.get("Conditions governing access (optional)") or "").strip()

    local_fields: list[tuple[str, str]] = []
    for row in _rows(metadata / "local-metadata.csv"):
        val = (row.get("値") or "").strip()
        lbl = (row.get("ラベル") or row.get("キー") or "").strip()
        if lbl and val:
            local_fields.append((lbl, val))

    note = "" if files else "技術インベントリ（formats.csv）が見つかりませんでした"
    events = _sip_events(metadata / "premis.xml")
    summary = _summarize(files, events)
    created = _sip_created(metadata)
    return PackageReport(
        root=root,
        summary=summary,
        overview=Overview(
            kind="SIP",
            title=title,
            identifier=identifier,
            created=created,
            file_count=len(files),
            original_count=len(files),
            total_bytes=total,
            note=note,
            date=date,
            description=description,
            creator=creator,
            language=language,
            access_rights=access_rights,
            local_fields=tuple(local_fields),
        ),
        files=files,
        events=events,
        pii_summary=_read_pii_summary(metadata),
    )


def _read_pii_summary(metadata: Path | None, *, top_n: int = 20) -> PIISummary:
    """pii-report.csv を集計して種別ごと・ファイルごとの件数サマリを返す。"""
    if metadata is None:
        return PIISummary()
    rows = _rows(metadata / "pii-report.csv")
    if not rows:
        return PIISummary()
    by_kind: dict[str, int] = {}
    by_file: dict[str, int] = {}
    for row in rows:
        kind = (row.get("種別") or "").strip() or "unknown"
        rel = (row.get("相対パス") or "").strip()
        by_kind[kind] = by_kind.get(kind, 0) + 1
        if rel:
            by_file[rel] = by_file.get(rel, 0) + 1
    sorted_kinds = tuple(sorted(by_kind.items(), key=lambda kv: (-kv[1], kv[0])))
    sorted_files = tuple(sorted(by_file.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n])
    return PIISummary(
        total=len(rows),
        file_count=len(by_file),
        by_kind=sorted_kinds,
        top_files=sorted_files,
    )


def is_problem_file(f: FileRow) -> bool:
    """原課への確認・差戻し対象になる問題があるファイルか。"""
    unidentified = not f.puid and f.format_name in ("", "unknown")
    has_warning = bool(f.warning and f.warning not in ("", "-", "なし"))
    has_virus = bool(f.virus and f.virus.startswith("検出:"))
    return unidentified or has_warning or has_virus


def problem_rows_tsv(report: PackageReport) -> str:
    """要確認ファイルだけを集めた TSV（メールや Excel にそのまま貼れる差戻し一覧）。"""
    lines = ["ファイル\t形式\tPRONOM\tウイルス検査\t警告"]
    for pair in conversions(report):
        f = pair.original
        if not is_problem_file(f):
            continue
        path = f.path.split("objects/", 1)[-1] if f.path.startswith("objects/") else f.path
        fmt = f.format_name if f.format_name not in ("", "unknown") else "不明"
        lines.append("\t".join((path, fmt, f.puid or "-", f.virus or "-", f.warning or "-")))
    return "\n".join(lines) + "\n"


def _sip_events(path: Path) -> list[EventRow]:
    """SIP 作成時の処理の記録（core/sip_premis.py が書く premis.xml）。

    2026-10-27 より前に作った SIP には無いので、そのときは空を返す。
    """
    try:
        doc = etree.parse(str(path), _SAFE_PARSER).getroot()
    except (OSError, etree.XMLSyntaxError):
        return []
    agents: dict[str, str] = {}
    for agent in doc.iterfind(f"{{{PREMIS_NS}}}agent"):
        aid = _text(agent, f"{{{PREMIS_NS}}}agentIdentifier/{{{PREMIS_NS}}}agentIdentifierValue")
        if aid:
            agents[aid] = _text(agent, f"{{{PREMIS_NS}}}agentName") or aid
    return [
        _event_row(
            ev, agents,
            _text(ev, f"{{{PREMIS_NS}}}linkingObjectIdentifier/"
                      f"{{{PREMIS_NS}}}linkingObjectIdentifierValue"),
        )
        for ev in doc.iterfind(f"{{{PREMIS_NS}}}event")
    ]


def _sip_created(metadata: Path) -> str:
    """SIP を作った日時。report.txt の「生成日時:」の行から読む。

    SIP には METS が無いので、metsHdr の CREATEDATE に当たるものが無い。
    読まずにいると、作った直後の概要に「作成日時（未記入）」と出て、
    何かが欠けているように見える。
    """
    for report in (metadata / "report.txt", metadata / "submissionDocumentation" / "report.txt"):
        try:
            with report.open(encoding="utf-8") as fh:
                for _i, line in zip(range(20), fh, strict=False):
                    if line.startswith("生成日時:"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            continue
    return ""


def _summarize(files: list[FileRow], events: list[EventRow]) -> Summary:
    originals = [f for f in files if f.use in ("原本", "")]

    formats: dict[str, int] = {}
    for f in originals:
        name = f.format_name or "（未識別）"
        formats[name] = formats.get(name, 0) + 1

    kinds: dict[str, int] = {}
    for e in events:
        kinds[e.type_label] = kinds.get(e.type_label, 0) + 1

    return Summary(
        # 多い順。同数なら名前順にして、開くたびに並びが変わらないようにする。
        formats=sorted(formats.items(), key=lambda kv: (-kv[1], kv[0])),
        events=sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0])),
        normalized=sum(1 for f in files if f.use == "保存用"),
        unidentified=sum(1 for f in originals if not f.puid),
        # **食い違いだけを数える。** siegfried は形式を特定できないときも
        # "no match; …" を警告欄に書く。それも数えると、SIP の概要で
        # 「未識別 4 件」と「拡張子が不一致 4 件」が同じファイルを二重に指していた
        # （作成直後の画面の「目視確認が必要な点」では未識別としか出ないのに）。
        # 判定は core/sip_builder.py の collect_warnings と揃える。
        extension_warnings=sum(
            1 for f in originals if f.warning and "mismatch" in f.warning.lower()
        ),
        virus_scanned=sum(
            1 for f in originals if f.virus and f.virus not in ("", "未実施", "-")
        ),
    )


# --------------------------------------------------------------------------
# ワークフロー（PREMIS の記録を段階ごとに束ねる）
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Stage:
    """ワークフローの 1 段階。**記録が無い段階も返す。**

    記録が無いことを段階ごと消すと、「行わなかった」が画面から見えなくなる
    （ウイルス検査は、行わなかったときは event を書かない決まりになっている）。
    """

    event_type: str
    label: str
    events: int = 0                      # 記録の件数
    files: int = 0                       # 対象になったファイルの数
    outcomes: list[tuple[str, int]] = field(default_factory=list)  # 多い順
    agents: list[str] = field(default_factory=list)  # 出てきた順
    problems: list[EventRow] = field(default_factory=list)  # OK_OUTCOMES 以外
    digests: int = 0                     # チェックサムの段のみ。下記参照

    @property
    def recorded(self) -> bool:
        return self.events > 0


def workflow(report: PackageReport) -> list[Stage]:
    """処理の記録を WORKFLOW_ORDER の段階に分ける。

    決まった段階に当てはまらない eventType があれば、後ろに足す。
    知らない記録を黙って捨てない。
    """
    grouped: dict[str, list[EventRow]] = {}
    for e in report.events:
        grouped.setdefault(e.event_type, []).append(e)

    order = list(WORKFLOW_ORDER)
    order += sorted(k for k in grouped if k not in WORKFLOW_ORDER)

    stages: list[Stage] = []
    for kind in order:
        rows = grouped.get(kind, [])
        outcomes: dict[str, int] = {}
        agents: list[str] = []
        for e in rows:
            outcomes[e.outcome] = outcomes.get(e.outcome, 0) + 1
            for a in e.agents:
                if a not in agents:
                    agents.append(a)
        # premis.xml の無い古い SIP から作ったものには、チェックサムの算出の
        # event が無い。値そのものは PREMIS の object（fixity/messageDigest）に
        # 入っているので、その件数を別に数えて、段が空でも「算出はされている」と分かるようにする。
        digests = (
            sum(1 for f in report.files if f.sha256)
            if kind == "message digest calculation" else 0
        )
        stages.append(
            Stage(
                event_type=kind,
                label=EVENT_LABELS.get(kind, kind),
                events=len(rows),
                files=len({e.target for e in rows}),
                outcomes=sorted(outcomes.items(), key=lambda kv: (-kv[1], kv[0])),
                agents=agents,
                problems=[e for e in rows if e.outcome not in OK_OUTCOMES],
                digests=digests,
            )
        )
    return stages


def human_bytes(size: int) -> str:
    """表示用。1 KB = 1024 で数える。"""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"
