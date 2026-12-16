"""core が作った文字を、**画面に出すときだけ**訳す。

## なぜ要るか

進捗の行、「目視確認が必要な点」、ファイル一覧の値（原本・保存用・未実施）は
core が日本語で作る。core は i18n を通さない（`i18n.py` の説明のとおり、
パッケージの中身は画面の言語に左右されてはならない）。そのため英語の画面でも、
いちばん長く眺める進捗の欄が日本語のまま出ていた。

海外のアーキビストを想定して画面を追ったところ、SIP 作成から AIP 作成まで、
進捗の欄は 1 行も読めなかった。

## 何を変え、何を変えないか

core が作る文字列そのもの（report.txt、CSV、PREMIS に書かれる値）は変えない。
ここは、画面に並べる直前に、決まった形の文を訳文に置き換えるだけ。
**知らない形の文はそのまま返す。** core に文が増えても、画面は日本語で
出るだけで壊れない（`t()` と同じ考え方）。

siegfried が返す英語の警告（"no match; possibilities based on extension are …"）
も、ここで平易な言葉にする。PRONOM の番号が数十個並んだ行は、技術者でない
担当者には何をすればよいのか分からない。原文はツールチップに残す。
"""

from __future__ import annotations

import re
from collections.abc import Callable

from ..i18n import raw, t

_Rule = tuple[re.Pattern[str], Callable[[re.Match[str]], str]]


def _rule(pattern: str, render: Callable[[re.Match[str]], str]) -> _Rule:
    return re.compile(pattern), render


#: 進捗の行。core/sip_pipeline.py と core/aip_pipeline.py の progress() に対応する。
_PROGRESS: list[_Rule] = [
    _rule(raw(r"^入力フォルダを走査しています…$"),
          lambda m: t("入力フォルダの中を調べています…")),
    _rule(raw(r"^Archivematica transfer 構造を検出しました（objects/ をそのまま尊重）$"),
          lambda m: t("Archivematica の transfer の形だと分かりました（objects/ の中はそのまま使います）")),
    _rule(raw(r"^入力 ZIP を展開しています…$"), lambda m: t("入力 ZIP を展開しています…")),
    _rule(raw(r"^対象ファイル: (\d+) 件$"),
          lambda m: t("対象ファイル: {count} 件", count=m[1])),
    _rule(raw(r"^ファイル名サニタイズ: (\d+) 件を安全な名前に変更（元名は accession.csv に保持）$"),
          lambda m: t("ファイル名の記号を置き換え: {count} 件の名前を変更しました"
                      "（元の名前は accession.csv に残ります）", count=m[1])),
    _rule(raw(r"^siegfried が同梱されていないため、フォーマット識別をスキップします。$"),
          lambda m: t("siegfried が同梱されていないため、ファイル形式の判定をスキップします。")),
    _rule(raw(r"^フォーマットを識別しています（siegfried）…$"),
          lambda m: t("ファイルの形式を調べています（siegfried）…")),
    _rule(raw(r"^フォーマット識別に失敗したためスキップします: (.*)$"),
          lambda m: t("ファイル形式の判定に失敗したためスキップします: {detail}", detail=m[1])),
    _rule(raw(r"^画像の技術的特性を読み取っています…（(\d+) 件）$"),
          lambda m: t("画像の大きさや色の情報を読み取っています…（{count} 件）", count=m[1])),
    _rule(raw(r"^チェックサム\(SHA-256\)を計算しています…$"),
          lambda m: t("チェックサム(SHA-256)を計算しています…")),
    _rule(raw(r"^ClamAV が同梱されていないため、ウイルスチェックをスキップします。$"),
          lambda m: t("ClamAV が同梱されていないため、ウイルスチェックをスキップします。")),
    _rule(raw(r"^ウイルス定義 DB が未取得のため、ウイルスチェックをスキップします。$"),
          lambda m: t("ウイルス定義ファイルを取得していないため、ウイルスチェックをスキップします。")),
    _rule(raw(r"^ウイルスチェック中（ClamAV）…$"), lambda m: t("ウイルスチェック中（ClamAV）…")),
    _rule(raw(r"^ウイルスチェックに失敗しましたが、SIP 作成は続行します: (.*)$"),
          lambda m: t("ウイルスチェックに失敗しましたが、SIP 作成は続行します: {detail}",
                      detail=m[1])),
    _rule(raw(r"^ウイルスは検出されませんでした。$"),
          lambda m: t("ウイルスは検出されませんでした。")),
    _rule(raw(r"^ウイルス検出: (\d+) 件。report.txt を確認してください。$"),
          lambda m: t("ウイルスが見つかりました: {count} 件。report.txt を確認してください。", count=m[1])),
    _rule(raw(r"^個人情報\(PII\)をスキャンしています…$"),
          lambda m: t("個人情報が含まれていないか調べています…")),
    _rule(raw(r"^PII 候補は見つかりませんでした。"
              r"(?: ただし (\d+) ファイルは中身を読めず、走査できていません。)?$"),
          lambda m: t("PII 候補は見つかりませんでした。") + (
              t(" ただし {count} ファイルは中身を読めず、調べられていません。", count=m[1])
              if m[1] else "")),
    _rule(raw(r"^PII 候補: (\d+) 件（(\d+) ファイル）。pii-report.csv を確認してください。"
              r"(?: ただし (\d+) ファイルは中身を読めず、走査できていません。)?$"),
          lambda m: t("PII 候補: {count} 件（{files} ファイル）。pii-report.csv を確認してください。",
                      count=m[1], files=m[2]) + (
              t(" ただし {count} ファイルは中身を読めず、調べられていません。", count=m[3])
              if m[3] else "")),
    _rule(raw(r"^スプレッドシートを生成しています…$"),
          lambda m: t("表（スプレッドシート）を作っています…")),
    _rule(raw(r"^入力の metadata/metadata.csv を継承します$"),
          lambda m: t("入力の metadata/metadata.csv を引き継ぎます")),
    _rule(raw(r"^前回の accession.csv を読めませんでした: (.*)。対応表をスキップします。$"),
          lambda m: t("前回の accession.csv を読めませんでした: {name}。対応表をスキップします。",
                      name=m[1])),
    _rule(raw(r"^配列前後を突合: (\d+)/(\d+) 行が一致（arrangement-map.csv）$"),
          lambda m: t("並べ替えの前後を照らし合わせました: {matched}/{total} 行が一致（arrangement-map.csv）",
                      matched=m[1], total=m[2])),
    _rule(raw(r"^分割抽出の突合: (\d+) 件一致（元受入の残り (\d+) 件は他パッケージ扱い）$"),
          lambda m: t("分割抽出の照合: {matched} 件が一致（元受入の残り {others} 件は他パッケージ扱い）",
                      matched=m[1], others=m[2])),
    _rule(raw(r"^BagIt bag を組み立てています…$"), lambda m: t("BagIt 形式でまとめています…")),
    _rule(raw(r"^SIP を組み立てています…$"), lambda m: t("SIP を組み立てています…")),
    _rule(raw(r"^ZIP（無圧縮）に固めています…$"), lambda m: t("1 つの ZIP（圧縮なし）にまとめています…")),
    _rule(raw(r"^ZIP を作成しました: (.*)$"),
          lambda m: t("ZIP を作成しました: {name}", name=m[1])),
    _rule(raw(r"^完了しました。$"), lambda m: t("完了しました。")),
    # AIP
    _rule(raw(r"^入力を読み取っています（BagIt bag）…$"),
          lambda m: t("入力を読み取っています（BagIt 形式）…")),
    _rule(raw(r"^入力を読み取っています（SIP ディレクトリ）…$"),
          lambda m: t("入力を読み取っています（SIP フォルダ）…")),
    _rule(raw(r"^原本 (\d+) 件（ハッシュ継承 (\d+) 件 / 再計算 (\d+) 件）$"),
          lambda m: t("原本 {count} 件（チェックサムを引き継ぎ {inherited} 件 / 計算し直し {recomputed} 件）",
                      count=m[1], inherited=m[2], recomputed=m[3])),
    _rule(raw(r"^完全性を確認しています（マニフェスト照合）…$"),
          lambda m: t("ファイルが欠けたり変わったりしていないか確かめています（ファイル一覧と照合）…")),
    _rule(raw(r"^完全性確認: (\d+) 件すべて一致$"),
          lambda m: t("欠け・変化の確認: {count} 件すべて一致", count=m[1])),
    _rule(raw(r"^完全性確認: (\d+) 件の不一致。要確認$"),
          lambda m: t("欠け・変化の確認: {count} 件が一致しません。確かめてください", count=m[1])),
    _rule(raw(r"^完全性確認をスキップ: (.*)$"),
          lambda m: t("欠け・変化の確認をスキップ: {reason}", reason=m[1])),
    _rule(raw(r"^フォーマット変換は行いません（オプション OFF）$"),
          lambda m: t("保存用の形式への変換はしません（オプションがオフ）")),
    _rule(raw(r"^正規化の対象はありません（既に保存に適した形式、または未知の形式）$"),
          lambda m: t("変換するファイルはありません"
                      "（もともと保存に向いた形式か、判定できなかった形式です）")),
    _rule(raw(r"^フォーマット変換: (\d+) 件$"),
          lambda m: t("保存用の形式に変換: {count} 件", count=m[1])),
    _rule(raw(r"^形式の適合性検査（JHOVE）: (\d+) 件$"),
          lambda m: t("形式が仕様どおりかの検査（JHOVE）: {count} 件", count=m[1])),
    _rule(raw(r"^原本の形式の適合性検査（JHOVE）: (\d+) 件$"),
          lambda m: t("原本の形式が仕様どおりかの検査（JHOVE）: {count} 件", count=m[1])),
    _rule(raw(r"^METS を生成しています…$"), lambda m: t("METS（パッケージの目録）を作っています…")),
    _rule(raw(r"^AIP（BagIt bag）を組み立てています…$"),
          lambda m: t("AIP を BagIt 形式でまとめています…")),
]

#: 「目視確認が必要な点」の 1 行は「種類: 対象」の形。種類だけを訳し、
#: 対象（ファイル名）はそのまま出す。core/sip_builder.py の collect_warnings ほか。
_WARNING_KINDS: dict[str, Callable[[], str]] = {
    raw("ウイルス検出"): lambda: t("ウイルスが見つかった"),
    raw("PII候補"): lambda: t("個人情報の候補"),
    raw("未識別"): lambda: t("形式を特定できない"),
    raw("未識別フォーマット"): lambda: t("形式を特定できない"),
    raw("拡張子不一致"): lambda: t("拡張子と中身が食い違う"),
    raw("画像を読めません"): lambda: t("画像を読めません"),
    raw("パスが長すぎます（Windows で開けない可能性）"):
        lambda: t("パスが長すぎます（Windows で開けない可能性）"),
    raw("ファイル名が NFC 正規化されていません（Windows/Linux で別名と判定される可能性）"):
        lambda: t("ファイル名の濁点などが分かれた形のままです（Windows/Linux で別の名前と扱われる可能性）"),
    raw("変換ツールが無いため原本のまま保存"): lambda: t("変換ツールが無いため原本のまま保存"),
    raw("変換に失敗（原本のまま保存）"): lambda: t("変換に失敗（原本のまま保存）"),
    raw("変換結果を読み戻せないため原本のまま保存"):
        lambda: t("変換したファイルを開き直せないため原本のまま保存"),
    raw("変換結果が形式の仕様に適合しないため原本のまま保存"):
        lambda: t("変換結果が形式の仕様に適合しないため原本のまま保存"),
    raw("完全性確認をスキップ"): lambda: t("欠け・変化の確認をスキップ"),
    raw("変換規則表"): lambda: t("変換規則表"),
    raw("形式の仕様に適合しない原本"): lambda: t("形式の仕様に適合しない原本"),
}

_MORE = re.compile(raw(r"^（他 (\d+) 件）$"))

#: 警告の種類ごとの、担当者が次にすること。種類の名前だけでは何をすれば
#: よいか分からない（「未識別 54 件」と出ても手が止まる）。
_WARNING_ADVICE: dict[str, Callable[[], str]] = {
    raw("ウイルス検出"): lambda: t(
        "ウイルスが見つかった: 該当ファイルを開かず、担当の部署に相談してください。"),
    raw("PII候補"): lambda: t(
        "個人情報の候補: 公開の可否を判断するため、pii-report.csv で箇所を確かめてください。"),
    raw("未識別"): lambda: _unidentified_advice(),
    raw("未識別フォーマット"): lambda: _unidentified_advice(),
    raw("拡張子不一致"): lambda: t(
        "拡張子と中身が食い違う: 名前の末尾（.pdf など）と中身の形式が違います。"
        "開けるかどうかを確かめてください。"),
    raw("形式の仕様に適合しない原本"): lambda: t(
        "形式の仕様に適合しない原本: 原本はそのまま保存しています。"
        "ふだんのソフトで開けるかを確かめ、開けなければ提出元に元のファイルを問い合わせてください。"),
}


def _unidentified_advice() -> str:
    return t("形式を特定できない: 壊れていないか、ふだんのソフトで開けるかを確かめてください。"
             "開ければ、そのまま保存して差し支えありません。")


def progress_line(line: str) -> str:
    """進捗の 1 行を今の言語に。知らない形ならそのまま。"""
    for pattern, render in _PROGRESS:
        m = pattern.match(line)
        if m:
            return render(m)
    # 区切り線（「――― AIP 作成 ―――」）と SHA-256: n/m は画面側で作る／訳さなくても読める
    return line


def _split_warning(line: str) -> tuple[str, str]:
    kind, sep, rest = line.partition(": ")
    if sep and kind in _WARNING_KINDS:
        return kind, rest
    return "", line


#: JHOVE を動かせなかったときの 1 行（core/aip_pipeline.py の _check_conformance）。
#: 「種類: 対象」の形ではないので、まるごと読む。
_JHOVE_UNAVAILABLE = re.compile(raw(
    r"^形式の適合性検査（JHOVE）を実施できませんでした: (.*)。"
    r"変換結果 (\d+) 件は開き直しの確認だけで保存しています$"))
#: 同じく、原本の検査で JHOVE を動かせなかったとき（_check_originals）。
_JHOVE_UNAVAILABLE_ORIGINALS = re.compile(raw(
    r"^原本の形式の適合性検査（JHOVE）を実施できませんでした: (.*)。"
    r"原本 (\d+) 件は検査せずに保存しています$"))


def warning_line(line: str) -> str:
    """「目視確認が必要な点」の 1 行を今の言語に。"""
    m = _JHOVE_UNAVAILABLE.match(line)
    if m:
        return t("形式が仕様どおりかの検査（JHOVE）をできませんでした: {reason}。"
                 "変換結果 {count} 件は開き直しの確認だけで保存しています",
                 reason=jhove_reason(m[1]), count=m[2])
    m = _JHOVE_UNAVAILABLE_ORIGINALS.match(line)
    if m:
        return t("原本の形式が仕様どおりかの検査（JHOVE）をできませんでした: {reason}。"
                 "原本 {count} 件は検査せずに保存しています",
                 reason=jhove_reason(m[1]), count=m[2])
    kind, rest = _split_warning(line)
    more = _MORE.match(rest)
    if more:
        rest = t("（他 {count} 件）", count=more[1])
    if kind:
        return f"{_WARNING_KINDS[kind]()}: {rest}"
    more = _MORE.match(line)
    return t("（他 {count} 件）", count=more[1]) if more else line


def warning_advice(lines: list[str]) -> list[str]:
    """警告に出てきた種類について、次にすることを 1 行ずつ。出てきた順。"""
    seen: list[str] = []
    for line in lines:
        kind, _rest = _split_warning(line)
        if kind in _WARNING_ADVICE and _WARNING_ADVICE[kind] not in seen:
            seen.append(_WARNING_ADVICE[kind])
    return [make() for make in seen]


def format_warning(value: str) -> str:
    """siegfried の警告（英語の生の文）を、担当者が読める言葉に。

    番号の並んだ原文は、呼び出し側でツールチップに残す。
    """
    low = value.lower()
    if low.startswith("no match"):
        return t("形式を特定できませんでした")
    if "extension mismatch" in low:
        return t("拡張子と中身が食い違っています")
    if "match on extension only" in low:
        return t("拡張子だけで判定しました（中身では確かめていません）")
    if "match on filename only" in low:
        return t("ファイル名だけで判定しました（中身では確かめていません）")
    return value


def is_extension_mismatch(value: str) -> bool:
    """siegfried の警告が「拡張子と中身の食い違い」か。

    "no match"（形式を特定できない）や "match on extension only" を
    食い違いとして数えない。core/sip_builder.py の collect_warnings と同じ判定。
    """
    return "mismatch" in value.lower()


#: ファイル一覧の値。core が CSV に書く日本語。
_VALUES: dict[str, Callable[[], str]] = {
    raw("原本"): lambda: t("原本"),
    raw("保存用"): lambda: t("保存用"),
    raw("提出書類"): lambda: t("提出書類"),
    raw("未実施"): lambda: t("未実施"),
    raw("検出なし"): lambda: t("検出なし"),
}


def value(text: str) -> str:
    """ファイル一覧の区分・ウイルス検査の値を今の言語に。"""
    make = _VALUES.get(text)
    return make() if make else text


def pipeline_error(message: str) -> str:
    """処理を止めた理由（core の例外の文）を今の言語に。知らない形ならそのまま。"""
    if message.startswith(raw("出力先が資料のフォルダの中にあります。")):
        return t("出力先が資料のフォルダの中にあります。原本のフォルダに書き込まないよう、"
                 "別の場所を選んでください。")
    if message.startswith(raw("出力先が SIP のフォルダの中にあります。")):
        return t("出力先が SIP のフォルダの中にあります。SIP に書き込まないよう、"
                 "別の場所を選んでください。")
    if message == raw("入力フォルダに対象ファイルがありません。"):
        return t("入力フォルダに対象ファイルがありません。")
    if message.startswith(raw("SIP として認識できません: ")):
        return t("選んだフォルダは SIP ではありません（objects フォルダがありません）。")
    return message


def virus_db_status(line: str) -> str:
    """ウイルス定義の状態文（core/clamav.py の database_status）を今の言語に。

    日付と件数はそのまま差し込む。知らない形ならそのまま。
    """
    if line == raw("ウイルス定義: 未取得（検査はスキップされます）"):
        return t("ウイルス定義: 未取得（検査はスキップされます）")
    m = re.match(raw(r"^ウイルス定義: 取得済み（(\d+) ファイル / 更新 (.+)）$"), line)
    if m:
        return t("ウイルス定義: 取得済み（{count} ファイル / 更新 {when}）",
                 count=m[1], when=m[2])
    return line


#: 処理の記録（PREMIS の eventOutcomeDetailNote）の決まった形の文。
#: core/aip_pipeline.py・core/fixity.py・core/normalizer.py・core/sip_pipeline.py が書く。
#: **PREMIS に書かれた値そのものは変えない。** 画面に並べるときだけ訳す。
_DETAILS: list[_Rule] = [
    _rule(raw(r"^AIP 化のため取り込み$"), lambda m: t("AIP 化のため取り込み")),
    _rule(raw(r"^マニフェストと一致（(\d+) 件中）$"),
          lambda m: t("マニフェストと一致（{count} 件中）", count=m[1])),
    _rule(raw(r"^不一致 (\d+) 件$"), lambda m: t("不一致 {count} 件", count=m[1])),
    _rule(raw(r"^マニフェストが見つかりません: (.*)$"),
          lambda m: t("マニフェストが見つかりません: {name}", name=m[1])),
    _rule(raw(r"^マニフェストを読めません: (.*)$"),
          lambda m: t("マニフェストを読めません: {detail}", detail=m[1])),
    _rule(raw(r"^マニフェストに有効な行がありません$"),
          lambda m: t("マニフェストに有効な行がありません")),
    # 形式名は PRONOM の英語名なので訳さない。英語では括弧だけ半角にする。
    _rule(raw(r"^PRONOM (\S+)（(.*)）$"),
          lambda m: t("PRONOM {puid}（{name}）", puid=m[1], name=m[2])),
    _rule(raw(r"^識別できませんでした$"), lambda m: t("識別できませんでした")),
    # ウイルス検査。SIP の CSV の値（検出なし／検出: 名前）がそのまま入る。
    _rule(raw(r"^検出なし$"), lambda m: t("検出なし")),
    _rule(raw(r"^検出: (.*)$"), lambda m: t("検出: {name}", name=m[1])),
    # 派生物の読み戻し（validation）
    _rule(raw(r"^Pillow で再読込: (\S+) (\d+)x(\d+)(?: / (\d+) フレーム)?$"),
          lambda m: t("Pillow で再読込: {mode} {width}x{height}",
                      mode=m[1], width=m[2], height=m[3]) + (
              t(" / {count} フレーム", count=m[4]) if m[4] else "")),
    _rule(raw(r"^pypdf で再読込: (\d+) ページ$"),
          lambda m: t("pypdf で再読込: {count} ページ", count=m[1])),
    _rule(raw(r"^読み戻せる道具を持っていない形式のため未確認（(.*)）$"),
          lambda m: t("読み戻せる道具を持っていない形式のため未確認（{ext}）", ext=m[1])),
    _rule(raw(r"^生成した派生物を開き直せませんでした: (.*)$"),
          lambda m: t("生成した派生物を開き直せませんでした: {detail}", detail=m[1])),
    # 派生物の形式の適合性（validation）。"JHOVE: TIFF 6.0 Well-Formed and valid" は英語のまま。
    _rule(raw(r"^形式の適合性は未検査（JHOVE の検査部品が無い形式: (.*)）$"),
          lambda m: t("形式の適合性は未検査（JHOVE の検査部品が無い形式: {ext}）", ext=m[1])),
    _rule(raw(r"^形式の適合性は未検査（(.*)）$"),
          lambda m: t("形式の適合性は未検査（{reason}）", reason=jhove_reason(m[1]))),
    _rule(raw(r"^形式の適合性を判定できませんでした（(.*)）$"),
          lambda m: t("形式の適合性を判定できませんでした（{detail}）", detail=m[1])),
]

#: JHOVE を動かせなかった理由（core/jhove.py の JhoveUnavailable）。後ろに付く
#: OS や Java のメッセージはそのまま出す。
_JHOVE_REASONS: list[_Rule] = [
    _rule(raw(r"^JHOVE が同梱されていません$"), lambda m: t("JHOVE が同梱されていません")),
    _rule(raw(r"^JHOVE が結果を返しませんでした$"),
          lambda m: t("JHOVE が結果を返しませんでした")),
    _rule(raw(r"^同梱の Java を実行できません: (.*)$"),
          lambda m: t("同梱の Java を実行できません: {detail}", detail=m[1])),
    _rule(raw(r"^検査用の作業場所を作れません: (.*)$"),
          lambda m: t("検査用の作業場所を作れません: {detail}", detail=m[1])),
    _rule(raw(r"^検査用の写しを作れません: (.*)$"),
          lambda m: t("検査用の写しを作れません: {detail}", detail=m[1])),
    _rule(raw(r"^JHOVE を起動できません: (.*)$"),
          lambda m: t("JHOVE を起動できません: {detail}", detail=m[1])),
    _rule(raw(r"^JHOVE が異常終了しました (.*)$"),
          lambda m: t("JHOVE が異常終了しました {detail}", detail=m[1])),
    _rule(raw(r"^JHOVE の出力を読めません: (.*)$"),
          lambda m: t("JHOVE の出力を読めません: {detail}", detail=m[1])),
]


def jhove_reason(text: str) -> str:
    """JHOVE を動かせなかった理由を今の言語に。知らない形ならそのまま。"""
    for pattern, render in _JHOVE_REASONS:
        m = pattern.match(text)
        if m:
            return render(m)
    return text

#: 変換（normalization）の記録に混ざる日本語の句。rule="..." の並びは機械向けの
#: 値なので訳さず、句だけを置き換える。core/image_normalize.py の to_tiff と
#: core/aip_pipeline.py（読み戻せなかったとき）が書く。
_NORMALIZATION_PHRASES: list[_Rule] = [
    _rule(raw(r"TIFF \(非圧縮\)"), lambda m: t("TIFF (非圧縮)")),
    _rule(raw(r"(\d+) フレームを多ページ TIFF として保持"),
          lambda m: t("{count} フレームを多ページ TIFF として保持", count=m[1])),
    _rule(raw(r"ICC プロファイルを保持"), lambda m: t("ICC プロファイルを保持")),
    _rule(raw(r"; 読み戻せなかったため破棄しました$"),
          lambda m: t("; 読み戻せなかったため破棄しました")),
    _rule(raw(r"; 形式の仕様に適合しなかったため破棄しました$"),
          lambda m: t("; 形式の仕様に適合しなかったため破棄しました")),
]


def _detail_body(text: str) -> str:
    for pattern, render in _DETAILS:
        m = pattern.match(text)
        if m:
            return render(m)
    return text


def event_detail(text: str) -> str:
    """処理の記録の「詳細」欄を今の言語に。知らない形ならそのまま。

    validation の記録は「派生物のパス: 結果」の形なので、パスは残して結果だけ訳す。
    rule="..." の並ぶ変換の記録は機械向けの値なので訳さない（混ざった日本語の句だけ訳す）。
    """
    if text.startswith('rule="'):
        for pattern, render in _NORMALIZATION_PHRASES:
            text = pattern.sub(render, text)
        return text
    translated = _detail_body(text)
    if translated != text:
        return translated
    path, sep, rest = text.partition(": ")
    if sep and not path.startswith(raw("検出")):
        body = _detail_body(rest)
        if body != rest:
            return f"{path}: {body}"
    return text


def pii_kind(kind: str) -> str:
    """pii-report.csv の種別名（日本語）を画面の言語に合わせる。"""
    return {
        raw("メールアドレス"): t("メールアドレス"),
        raw("電話番号"): t("電話番号"),
        raw("マイナンバー"): t("マイナンバー"),
        raw("クレジットカード番号"): t("クレジットカード番号"),
        raw("郵便番号"): t("郵便番号"),
    }.get(kind, kind)
