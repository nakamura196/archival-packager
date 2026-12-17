"""AIP から DIP（提供用情報パッケージ）を作る。

## なぜアプリに入れたか（docs/limits.md の方針を変えた理由）

当初は「DIP は下流のシステムの役割」として作らなかった。しかし登録先
（ArchivesSpace・AtoM など）へ載せるたびに別の道具を入れて設定するのは、
利用者にとって手間が二重になる。そこで **AIP には一切書き込まず、AIP を読んで
別のフォルダに DIP を作る** 部品としてアプリに入れた。AIP は保存用で、後から
書き換えると完全性の記録（manifest・PREMIS）と食い違うため。

## DIP の中身

    <識別子>-DIP/
        objects/<AIP 内と同じ相対パス>.jpg   閲覧用の JPEG
        METS.<aip-uuid>.xml                  AIP の METS の写し（来歴を辿るため）
        dip.json                             何から何を作ったかの一覧

**閲覧用の写しを作るのは画像だけ。** 画像以外（PDF・音声など）は今は作らず、
dip.json の skipped に理由つきで残す（黙って落とさない）。
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from lxml import etree
from PIL import Image, ImageOps

from .. import __version__
from .mets import DC_NS, METS_NS, XLINK_NS

#: 閲覧用 JPEG の長辺の上限。ビューアで拡大して読める程度に残し、
#: 原本（数十 MB の TIFF など）をそのまま配らないための値。
ACCESS_MAX_SIDE = 3000
ACCESS_QUALITY = 85

MANIFEST_NAME = "dip.json"


class DipError(Exception):
    """AIP として読めない・DIP を作れないときの例外（利用者向けの文言を持つ）。"""


@dataclass(slots=True)
class AipSummary:
    """DIP を作るのに要る、AIP の記述と原本の一覧。"""

    root: Path
    uuid: str
    mets_path: Path
    identifier: str | None
    title: str | None
    #: data/ からの相対パス（例: objects/photos/p001.jpg）。METS の並び順。
    originals: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DipFile:
    path: str  # DIP のルートからの相対パス（objects/…）
    source: str  # AIP の data/ からの相対パス
    sha256: str
    size: int
    width: int
    height: int
    label: str  # 画面に出す名前（元のファイル名）


@dataclass(slots=True)
class DipSkipped:
    source: str
    reason: str


@dataclass(slots=True)
class Dip:
    root: Path
    aip_uuid: str
    identifier: str | None
    title: str | None
    created: str
    files: list[DipFile] = field(default_factory=list)
    skipped: list[DipSkipped] = field(default_factory=list)


def read_aip(aip_root: Path) -> AipSummary:
    """AIP（bag のフォルダ）を読む。ZIP には今は対応していない。"""
    if aip_root.is_file():
        raise DipError(
            f"ZIP の AIP にはまだ対応していません。展開したフォルダを指定してください: {aip_root}"
        )
    data = aip_root / "data"
    candidates = sorted(data.glob("METS.*.xml")) if data.is_dir() else []
    if len(candidates) != 1:
        raise DipError(
            f"AIP として読めません（data/METS.<uuid>.xml が {len(candidates)} 件）: {aip_root}"
        )
    mets_path = candidates[0]
    uuid = mets_path.name[len("METS."):-len(".xml")]
    tree = etree.parse(str(mets_path))
    ns = {"mets": METS_NS, "dc": DC_NS, "xlink": XLINK_NS}

    def dc(tag: str) -> str | None:
        # 資料全体の記述（dmdSec_whole）を優先し、無ければ最初の dmdSec。
        for xpath in (
            f"//mets:dmdSec[@ID='dmdSec_whole']//dc:{tag}",
            f"//mets:dmdSec//dc:{tag}",
        ):
            hits = tree.xpath(xpath, namespaces=ns)
            if hits and (hits[0].text or "").strip():
                return hits[0].text.strip()
        return None

    originals = [
        href
        for href in tree.xpath(
            "//mets:fileGrp[@USE='original']/mets:file/mets:FLocat/@xlink:href",
            namespaces=ns,
        )
    ]
    identifier, title = dc("identifier"), dc("title")
    # **識別子が空のとき、SIP の記述シートはタイトルを識別子の欄に入れる**
    # （AtoM の取り込みで Identifier が要るため。core/spreadsheets.py）。それが
    # AIP の dc:identifier まで引き継がれる。登録先の資料をタイトルで探してしまわない
    # よう、識別子とタイトルが同じなら「識別子は入力されていない」とみなす。
    if identifier is not None and identifier == title:
        identifier = None
    return AipSummary(
        root=aip_root, uuid=uuid, mets_path=mets_path,
        identifier=identifier, title=title, originals=originals,
    )


def build_dip(aip: AipSummary, out_dir: Path) -> Dip:
    """`out_dir` の下に DIP を作る。同名のフォルダがあれば止める（上書きしない）。"""
    name = f"{aip.identifier or aip.uuid}-DIP"
    root = out_dir / name
    if root.exists():
        raise DipError(f"出力先に同じ名前のフォルダが既にあります: {root}")
    root.mkdir(parents=True)

    dip = Dip(
        root=root, aip_uuid=aip.uuid, identifier=aip.identifier, title=aip.title,
        created=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    data = aip.root / "data"
    for rel in aip.originals:
        src = data / rel
        if not src.is_file():
            dip.skipped.append(DipSkipped(rel, "AIP の中にファイルがありません"))
            continue
        dest_rel = Path(rel).with_suffix(".jpg").as_posix()
        try:
            width, height = _to_access_jpeg(src, root / dest_rel)
        except (OSError, Image.DecompressionBombError) as exc:
            # Pillow が開けないもの＝画像でないか、壊れている。閲覧用は作らない。
            dip.skipped.append(DipSkipped(rel, f"画像として開けないため閲覧用を作りません（{exc}）"))
            continue
        dest = root / dest_rel
        dip.files.append(DipFile(
            path=dest_rel, source=rel, sha256=_sha256(dest), size=dest.stat().st_size,
            width=width, height=height, label=Path(rel).name,
        ))

    shutil.copy2(aip.mets_path, root / aip.mets_path.name)
    write_manifest(dip)
    return dip


def write_manifest(dip: Dip) -> None:
    payload = {
        "generator": f"Archival Packager {__version__}",
        "created": dip.created,
        "aip_uuid": dip.aip_uuid,
        "identifier": dip.identifier,
        "title": dip.title,
        "files": [asdict(f) for f in dip.files],
        "skipped": [asdict(s) for s in dip.skipped],
    }
    (dip.root / MANIFEST_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def load_dip(root: Path) -> Dip:
    """作り済みの DIP を dip.json から読み直す（登録だけをやり直すとき）。"""
    path = root / MANIFEST_NAME
    if not path.is_file():
        raise DipError(f"DIP として読めません（{MANIFEST_NAME} がありません）: {root}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Dip(
        root=root, aip_uuid=raw["aip_uuid"], identifier=raw.get("identifier"),
        title=raw.get("title"), created=raw["created"],
        files=[DipFile(**f) for f in raw.get("files", [])],
        skipped=[DipSkipped(**s) for s in raw.get("skipped", [])],
    )


def _to_access_jpeg(src: Path, dest: Path) -> tuple[int, int]:
    with Image.open(src) as im:
        # 多ページ（TIFF・GIF）は今は 1 枚目だけ。ページ分けは次の段階。
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.thumbnail((ACCESS_MAX_SIDE, ACCESS_MAX_SIDE))
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, "JPEG", quality=ACCESS_QUALITY, optimize=True)
        return im.size


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
