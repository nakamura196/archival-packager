"""English wording for the screen.

The keys are the Japanese source strings — see ``archival_packager.i18n`` for why.
A missing key is not an error: the Japanese text is shown instead.

Terminology follows the vocabulary used in the archives and digital preservation
community (OAIS, ISAD(G), PREMIS, Archivematica), not a literal rendering of the
Japanese. 移管 is a *transfer*, 受入 an *accession*, 来歴 *provenance*,
正規化 *normalization*, 原本 the *original*, 保存用 *preservation*,
目録記述 *description*, 完全性 *fixity*, 情報パッケージ an *information package*.
Spelling is US English, to match the PREMIS and Archivematica documentation an
archivist reading this screen is most likely to have beside them.

Note that 正規化 appears in two unrelated senses in this app. Converting a file to
a preservation format is *normalization*; rewriting an unsafe file name is
*sanitizing*. Using one word for both would suggest the file itself was altered.
"""

from __future__ import annotations

TEXTS: dict[str, str] = {
    # ------------------------------------------------------------------
    # ヘッダー・共通
    # ------------------------------------------------------------------
    "表示言語": "Display language",
    # ------------------------------------------------------------------
    # 変換の規則（ui/rules.py）
    # ------------------------------------------------------------------
    "変換の規則": "Conversion rules",
    "設定": "Settings",
    "AIP を作るとき、どの形式をどう変換するかの規則です。"
    "自分で規則を足すには、規則のファイルに書いて保存し、「読み直す」を押します。":
        "These rules decide which formats are converted, and how, when an AIP is created. "
        "To add your own rule, write it in the rules file, save it, and press Reload.",
    "規則のファイル: {path}": "Rules file: {path}",
    "規則のファイルを開く": "Open the rules file",
    "読み直す": "Reload",
    "規則のファイルを作れませんでした: {error}": "Could not create the rules file: {error}",
    "処理の途中は読み直せません。終わってから押してください。":
        "The rules cannot be reloaded while a package is being created. Press it again when it has finished.",
    "読み直しました。読めなかった規則が {count} 件あります。":
        "Reloaded. {count} rule(s) could not be read.",
    "読み直しました。次に作る AIP から、この規則が使われます。":
        "Reloaded. These rules apply from the next AIP you create.",
    "読めなかった規則があります（その規則は使いません）": "Some rules could not be read (they are not used)",
    "いま効いている規則": "Rules in effect",
    "自分で足した規則": "Added by you",
    "最初から入っている規則": "Built in",
    "アプリに内蔵の変換を使います": "Uses the conversion built into the application",
    "{tool} が見つかりません": "{tool} was not found",
    "対象の形式: {puids}": "Applies to: {puids}",
    "変換後: {target}（.{ext}）": "Converted to: {target} (.{ext})",
    "コマンド: {command}": "Command: {command}",
    "道具: {tool} / 規則の UUID: {uuid}": "Tool: {tool} / Rule UUID: {uuid}",
    (
        "rules.json に、無効にしてある規則が {n} 件あります（\"enabled\": false）。"
        "使うには true にして、読み直してください。"
    ):
        "rules.json has {n} disabled rule(s) (\"enabled\": false). To use one, set it to true and reload.",
    "bash が見つかりません": "bash was not found",
    "rules.json のコマンド（Archivematica の FPR の書式）で変換します":
        "Converts with the command in rules.json (Archivematica FPR format)",
    "{where}。この規則の対象のファイルは、変換せず原本のまま保存されます。":
        "{where}. Files this rule applies to are kept as originals, without conversion.",
    "閉じる": "Close",
    "開く": "Open",
    "場所を開く": "Show in folder",
    "フォルダを開く": "Open the folder",
    "実行": "Run",
    "進捗": "Progress",
    # 区切り文字も訳す。日本語の読点・中黒をそのまま英文に置くと読めない。
    "、": ", ",
    "・": ", ",
    "バイト": "bytes",
    "{count} 件": "{count} files",
    "（他 {count} 件）": "({count} more)",
    "不明": "Unknown",
    "（未記入）": "(not recorded)",

    # ------------------------------------------------------------------
    # 何を作るか（モード）
    # ------------------------------------------------------------------
    "何を作るか": "What to create",
    # ラジオのラベルは列の幅で切られる。実測で、この長さが英語での上限。
    # 何をするかは下の 1 行（mode_note）が説明するので、括弧の中は入力の種類だけにする。
    "SIP 作成（素材フォルダ／ZIP から受入パッケージ）":
        "Create a SIP (from a source folder or ZIP)",
    "AIP 作成（SIP から長期保存パッケージ）":
        "Create an AIP (preservation package from a SIP)",
    "素材から AIP まで続けて作る": "From source material through to an AIP",
    "素材フォルダ（または ZIP）から受入パッケージを作ります。原本は変更しません。":
        "Builds a submission package from a folder (or ZIP) of source material. "
        "The originals are left unchanged.",
    "既にある SIP から長期保存パッケージを作ります。記述は SIP から引き継ぎます。":
        "Builds a preservation package from an existing SIP. The description is "
        "carried over from the SIP.",
    "素材から受入パッケージを作り、続けて長期保存パッケージまで作ります。":
        "Builds a submission package from the source material, then goes on to "
        "build the preservation package.",

    # ------------------------------------------------------------------
    # 入力・出力先
    # ------------------------------------------------------------------
    "入力": "Input",
    "出力先": "Destination",
    "未選択": "Not selected",
    "未選択（任意）": "Not selected (optional)",
    "フォルダを選ぶ": "Choose a folder",
    "ZIP を選ぶ": "Choose a ZIP",
    "SIP のフォルダを選ぶ": "Choose the SIP folder",
    "素材フォルダ / SIP を選ぶ": "Choose the source folder or the SIP",
    "受入 ZIP を選ぶ": "Choose the ZIP to accession",
    "出力先フォルダを選ぶ": "Choose the destination folder",
    "前回の accession.csv を選ぶ": "Choose the previous accession.csv",
    "accession.csv を選ぶ": "Choose accession.csv",
    "前回の受け入れ記録（並べ替えの前後を照らし合わせる）":
        "Previous accession record (to compare before and after rearranging)",
    "素材フォルダ": "Source folder",
    "SIP フォルダ": "SIP folder",
    "タイトル": "Title",
    "あと {items} を指定すると押せます": "Set {items} to enable this button",

    # ------------------------------------------------------------------
    # 記述メタデータ（ISAD(G) の項目名に合わせる）
    # ------------------------------------------------------------------
    "資料の説明": "Description of the materials",
    "ID（整理番号）": "Identifier",
    "例: 2026-移管-総務課": "e.g. 2026-transfer-general-affairs",
    "タイトル（必須）": "Title (required)",
    "タイトルだけ必須です。ほかは空でもかまいません。":
        "Only the title is required. The other fields may be left empty.",
    "空のままでは作成できません": "Enter a title to create the package",
    "例: 総務課 一般文書": "e.g. General Affairs Division, general records",
    "内容・範囲": "Scope and content",
    "年代": "Dates",
    "例: 2024–2025": "e.g. 2024–2025",
    "担当者名": "Archivist",
    "処理の記録（PREMIS）に、作業した人として残ります":
        "Recorded in the processing log (PREMIS) as the person who did the work",

    # ------------------------------------------------------------------
    # オプション
    # ------------------------------------------------------------------
    "オプション": "Options",
    "既定のまま": "Defaults",
    "BagIt 形式でまとめる": "Package in BagIt format",
    "個人情報が含まれていないか調べる": "Check for personal information (PII)",
    "ウイルス検査をする（先にウイルス定義ファイルの取得が必要）":
        "Run a virus scan (download the virus definitions first)",
    "ファイル名の使えない記号を置き換える（元の名前は accession.csv に残ります）":
        "Replace characters that cannot be used in file names (the original names are kept in accession.csv)",
    "できたものを 1 つの ZIP にまとめる（圧縮なし）": "Put the result in a single ZIP (no compression)",
    "作成者": "Creator",
    "言語": "Language",
    "公開条件": "Access conditions",
    "SIP の中身を見る": "Inspect this SIP",
    "保存用の形式へ変換する（フォーマット変換・AIP）": "Convert to preservation formats (AIP)",
    "SIP を BagIt（受け渡しに広く使われる形式）にします。bagit.txt と manifest-sha256.txt が付き、"
    "受け取った側で中身が欠けていないか確かめられます。":
        "Packages the SIP in BagIt, a widely used format for handing over files. "
        "It gets bagit.txt and manifest-sha256.txt, "
        "so the receiver can check that nothing is missing or altered.",
    "メールアドレス・電話番号・マイナンバー・カード番号・郵便番号の候補を探し、"
    "pii-report.csv に出します。値は伏せ字で書きます。ファイルは変えません。":
        "Looks for likely e-mail addresses, phone numbers, My Number IDs, card numbers "
        "and postal codes, and lists them in pii-report.csv. Values are masked. "
        "The files themselves are not changed.",
    "同梱の ClamAV で全ファイルを検査します。"
    "先に下の「ウイルス定義ファイル」で定義を取得してください。":
        "Scans every file with the bundled ClamAV. "
        "Download the definitions first under \"Virus definitions\" below.",
    "Windows などで使えない記号（\\ : * ? \" < > | & ; [ ]）を _ に置き換えます。"
    "末尾のピリオド・空白を取り、CON などの予約名には先頭に _ を付けます。"
    "同じ名前になったら _2 を付けます。Mac で作った名前の濁点の分かれ"
    "（「か」と「゛」の 2 文字）も 1 文字にそろえます。日本語はそのまま残します。"
    "accession.csv に元の名前と SIP 内の名前が並びます。\n\n"
    "ほかの機関や Windows の機械に渡すなら、オンをおすすめします。"
    "オフのままだと、記号を含む名前のファイルが、渡した先で展開・コピーできない"
    "ことがあります。名前そのものを資料として残したいときは、オフにしてください。":
        "Replaces characters that Windows and other systems cannot use "
        "(\\ : * ? \" < > | & ; [ ]) with _. Trailing dots and spaces are removed, "
        "and reserved names such as CON get a leading _. If two names collide, "
        "_2 is added. Accented characters that macOS stores in decomposed form "
        "are composed (Unicode NFC). Japanese text is kept as is. "
        "accession.csv lists the original name next to the name in the SIP.\n\n"
        "Recommended if the package goes to another institution or to a Windows "
        "machine. Left off, files whose names contain these characters may fail "
        "to extract or copy there. Leave it off if the names themselves must be "
        "kept as part of the record.",
    "できたパッケージを 1 つの ZIP にまとめます（受け渡し用）。"
    "圧縮しないので、中のファイルのバイト列は変わりません。":
        "Puts the finished package into a single ZIP for handing over. "
        "It is stored without compression, so the files inside stay byte-for-byte the same.",
    "AIP を作るとき、画像を TIFF に、PostScript / EPS を PDF に変換した"
    "保存用の複製を加えます。元のファイルもそのまま残ります。":
        "When building the AIP, adds preservation copies: images converted to TIFF, "
        "PostScript / EPS converted to PDF. The original files are kept as well.",

    # ------------------------------------------------------------------
    # ウイルス定義ファイル
    # ------------------------------------------------------------------
    "ウイルス定義ファイル": "Virus definitions",
    "定義を取得 / 更新": "Download / update definitions",
    "ウイルス定義: ClamAV が同梱されていないため検査できません":
        "Virus definitions: ClamAV is not bundled, so no scan can be run",
    "ウイルス定義: Mac App Store 版は ClamAV を同梱していません"
    "（ウイルス検査が必要な場合は GitHub 版をご利用ください）":
        "Virus definitions: The Mac App Store edition does not bundle ClamAV "
        "(use the GitHub edition if you need ClamAV scanning)",
    "Mac App Store 版はサンドボックスの制限により、外部コマンドを呼ぶ変換規則は"
    "動きません。組み込みの規則のみ使えます。":
        "In the Mac App Store edition, sandbox restrictions prevent conversion rules "
        "that invoke external commands. Built-in rules remain available.",
    "ウイルス定義を取得しています（数百 MB あります）…":
        "Downloading the virus definitions (several hundred MB)…",
    "ウイルス定義の更新が完了しました。": "The virus definitions have been updated.",

    # ------------------------------------------------------------------
    # 実行結果
    # ------------------------------------------------------------------
    "――― AIP 作成 ―――": "――― Building the AIP ―――",
    "SIP を作成しました（{count} 件 / {size} バイト）":
        "Created the SIP ({count} files / {size} bytes)",
    "AIP を作成しました（原本 {originals} 件 / 保存用の写し {derivatives} 件）":
        "Created the AIP ({originals} originals / {derivatives} preservation copies)",
    "中身を見る": "Look inside",
    "資料の説明の表": "Description spreadsheet",
    "レポート": "Report",
    "PII レポート": "PII report",
    "並べ替え前後の対応表": "Arrangement map",
    "目視確認が必要な点: {count} 件": "Points to check by eye: {count}",
    "・{warning}": "• {warning}",
    "目視確認が必要な点はありません。": "There is nothing that needs checking by eye.",

    # ------------------------------------------------------------------
    # エラー
    # ------------------------------------------------------------------
    "処理を完了できませんでした": "The job could not be completed",
    "想定外のエラーが発生しました。": "An unexpected error occurred.",
    "記録: {path}": "Logged to: {path}",
    "内容をコピー": "Copy the details",
    "エラーの内容をコピーしました。報告に貼り付けてください。":
        "The details have been copied. Paste them into your report.",
    "コピーした内容を nakamura.satoru@mail.u-tokyo.ac.jp までお送りいただけると助かります。":
        "It would help us if you sent what was copied to nakamura.satoru@mail.u-tokyo.ac.jp.",

    # ------------------------------------------------------------------
    # ビューア（生成結果）
    # ------------------------------------------------------------------
    "生成結果: {name}": "Result: {name}",
    "概要": "Overview",
    "処理の記録": "Preservation events",
    "資料": "Items",
    "パッケージの中身": "Package contents",
    "受け入れ時（SIP）の記録を見る": "View the records from ingest (SIP)",
    "AIP に入っている提出書類から、SIP を作ったときの画面を組み立てます":
        "Rebuilds the SIP view from the submission documents kept in this AIP",
    "受け入れ時（SIP）の記録です。AIP の提出書類から組み立てた、読むだけの画面です。":
        "Records from ingest (SIP), rebuilt read-only from this AIP's submission documents.",
    "AIP に戻る": "Back to the AIP",
    "保存用情報パッケージ（AIP）": "Archival Information Package (AIP)",
    "提出用情報パッケージ（SIP）": "Submission Information Package (SIP)",
    "作成日時": "Created",
    "ファイル数": "Files",
    "原本 {count} 件": "{count} originals",
    "（ほかに {count} 件）": " (plus {count} more)",
    "合計サイズ": "Total size",
    "置き場所": "Location",
    "内訳": "Breakdown",
    "原本": "Originals",
    "その他 {count} 種": "{count} other formats",
    "保存用に変換": "Normalized",
    "ウイルス検査済": "Virus-scanned",
    "形式不明": "Unidentified",
    "拡張子と中身が違う": "Extension mismatch",

    # 処理の記録タブ（PREMIS）
    "処理の記録がありません": "No preservation events were recorded",
    "この SIP には処理の記録（premis.xml）がありません。古い版で作った SIP です。"
    "この SIP から AIP を作ると、行った処理がここに並びます。":
        "This SIP has no preservation events (premis.xml); it was made with an "
        "older version. Once you build an AIP from this SIP, what was done appears here.",
    "{count} 件の記録。担当者が別に作業記録を書く必要はありません。":
        "{count} events recorded. There is no need to keep a separate log by hand.",
    "パッケージ全体": "the whole package",
    "日時": "Date and time",
    "処理": "Event",
    "結果": "Outcome",
    "実行したもの": "Agent",
    "対象": "Target",
    "詳細": "Details",

    # ワークフロータブ（PREMIS を段階ごとに束ねた流れ図）
    "ワークフロー": "Workflow",
    "ファイル名の変更": "Filename change",
    "取り込み": "Ingestion",
    "ファイル形式の判定": "Format identification",
    "保存用形式への変換": "Normalization",
    "変換結果の確認": "Validation",
    "チェックサムの計算": "Checksum calculation",
    "欠け・変化の確認": "Fixity check",
    "SIP の原本を AIP に取り込んだ記録です。":
        "Records that the originals in the SIP were taken into the AIP.",
    "ClamAV で検査した記録です。検査しなかったときは記録を書きません。":
        "Records of scanning with ClamAV. Nothing is recorded when no scan was run.",
    "Siegfried で、ファイルの形式を PRONOM（ファイル形式の国際的な登録簿）の"
    "番号で特定した記録です。":
        "Records of identifying each file's format with Siegfried, as a PRONOM "
        "number (PRONOM is the international registry of file formats).",
    "長期保存に向く形式へ変換した記録です。対象の形式だけが変換されます。":
        "Records of converting files to formats suited to long-term preservation. "
        "Only formats with a conversion rule are converted.",
    "変換で作ったファイルを開き直せたか、JHOVE で形式の仕様どおりに"
    "なっているかの確認です。原本は検査していません。":
        "Checks that each converted file could be opened again and conforms to its "
        "format specification (JHOVE). The originals are not validated.",
    "SIP を作るとき、ファイル名を安全な名前に変えた記録です。"
    "元の名前は詳細と accession.csv に残っています。":
        "Records of renaming files to safe names when the SIP was made. The "
        "original names are in the details and in accession.csv.",
    "SIP を作るときに SHA-256（中身から計算する値。1 バイトでも変わると値が変わります）を"
    "計算した記録です。"
    "古い版で作った SIP では記録が無く、値だけが各ファイルに入っています。":
        "Records of calculating SHA-256 (a value computed from the contents that changes "
        "if even one byte changes) when the SIP was made. SIPs made with an "
        "older version have no such record; only the value is stored for each file.",
    "SIP のファイル一覧（BagIt のマニフェスト）にあるチェックサムと照らし合わせ、"
    "ファイルが欠けたり変わったりしていないかを確かめた記録です。":
        "Records of comparing checksums against the SIP's BagIt manifest (its file list), "
        "to confirm that no file is missing or changed.",
    "SHA-256 が記録されたファイル: {count} 件": "Files with a SHA-256 recorded: {count}",
    "この段階の記録はありません。行わなかったか、記録されていません。":
        "There are no records for this stage. It was either not performed or not "
        "recorded.",
    "記録": "Events",
    "対象ファイル": "Files covered",
    "問題のあったファイル（{count} 件）": "Files with problems ({count})",
    "問題のあったファイルはありません。": "No file had a problem.",
    "要確認 {count} 件": "{count} to check",
    "記録なし": "No records",
    "段階を押すと、使ったツール・件数・問題のあったファイルが出ます。":
        "Select a stage to see the tools used, the counts and any files with problems.",

    # ファイルタブ
    "ファイルの一覧を読めませんでした": "The file list could not be read",
    "資料 {count} 件（うち {converted} 件を保存用の形式に変換）。":
        "{count} items ({converted} converted to a preservation format). ",
    "資料 {count} 件。": "{count} items. ",
    "提出書類や METS も含めた全体は「パッケージの中身」で見られます。":
        "Everything in the package, including the submission documents and METS, "
        "is under Package contents.",
    "資料（預かったファイル）": "Item (as received)",
    "形式": "Format",
    "保存用の写し": "Preservation copy",
    "変換なし（原本のまま保存）": "Not converted (kept as received)",
    "SHA-256: {digest}": "SHA-256: {digest}",
    "サイズ": "Size",
    "ウイルス検査": "Virus scan",
    "警告": "Warning",

    # パッケージの中身タブ
    "パッケージに入っているものを、記録用のファイルも含めてすべて並べています。":
        "Everything in the package, including the files that keep its records.",
    "左のファイルを選ぶと内容を表示します": "Select a file on the left to see its contents",
    "読み取れませんでした: {error}": "Could not be read: {error}",
    "テキストとして表示できない形式です": "This format cannot be shown as text",
    "フォルダで表示": "Show in folder",
    "PDF や動画などは「フォルダで表示」から、ほかのアプリでご覧ください。":
        "For PDFs, videos and the like, use \"Show in folder\" and open them in another app.",
    "{rows} 行 × {cols} 列（1 行目を見出しとしています）":
        "{rows} rows × {cols} columns (the first row is treated as the header)",
    "テキストで見る": "View as text",
    "※ 先頭の {rows} 行だけを表にしています。全体はファイルを直接お開きください。":
        "* Only the first {rows} rows are shown. Open the file directly to see all of it.",
    "画像として表示できませんでした: {error}": "Could not display this as an image: {error}",
    "「フォルダで表示」から、ほかのアプリでご覧ください。":
        "Use \"Show in folder\" and open it in another app.",
    "{width} × {height} ピクセル・{mode}": "{width} × {height} pixels, {mode}",
    "・{frames} ページ中の 1 ページ目": ", page 1 of {frames}",
    "※ 縮小して表示しています。": "* Shown reduced in size.",
    "先頭バイト: {head}": "First bytes: {head}",
    "※ 先頭 {size} のみ表示しています。全体はファイルを直接お開きください。":
        "Note: only the first {size} is shown. Open the file itself to read all "
        "of it.",

    # ------------------------------------------------------------------
    # 情報画面
    # ------------------------------------------------------------------
    "情報": "About",
    "使い方": "How to use",
    "このアプリについて": "About this app",
    "ライセンス": "Licenses",
    "1. 何を作るかを選ぶ": "1. Choose what to create",
    "受入パッケージ（SIP）だけを作るか、長期保存パッケージ（AIP）まで作るかを選びます。":
        "Choose whether to create only a submission package (SIP), or to carry on "
        "to a preservation package (AIP).",
    "2. 入力と出力先を選ぶ": "2. Choose the input and the destination",
    "素材のフォルダ（または ZIP）と、成果物を置くフォルダを指定します。原本は読み取るだけで、変更しません。":
        "Give the folder (or ZIP) holding the source material, and the folder the "
        "results should go in. The originals are only read, never modified.",
    "3. 資料の説明を入れる": "3. Describe the materials",
    "タイトルなどを入力します。ここで入れた内容が、受入記録としてパッケージに残ります。":
        "Enter the title and the other fields. What you enter here stays in the "
        "package as the accession record.",
    "4. 実行する": "4. Run it",
    "ファイル形式の判定と、チェックサム（中身が変わっていないかを後で確かめるための値）の"
    "計算をし、必要なら検査もして、情報パッケージを作ります。":
        "File formats are identified, checksums (values used later to confirm the contents "
        "have not changed) are calculated, scans are run if you "
        "asked for them, and the information package is built.",
    "5. 中身を確かめる": "5. Check what was made",
    "できあがったら「中身を見る」で、できたパッケージの構成とファイルの内容を"
    "そのまま読めます。":
        "Once it is finished, \"Look inside\" shows the structure that was built "
        "and lets you read the files themselves.",
    "デジタル資料から、国際標準 OAIS の情報パッケージを作成します。":
        "Builds information packages that follow the OAIS international standard "
        "from digital materials.",
    "開発: 中村 覚（東京大学）・金 甫榮（人間文化研究機構）":
        "Developed by Satoru Nakamura (The University of Tokyo) and "
        "Boyoung Kim (National Institutes for the Humanities)",
    "連絡先": "Contact",
    "不具合に出会われたら、エラー画面の「内容をコピー」から貼り付けてお送りください。":
        "If you hit a problem, please use \"Copy the details\" on the error panel "
        "and send us what it copies.",
    "プライバシーポリシー": "Privacy policy",
    "Microsoft ストア": "Microsoft Store",
    "記録の保存先: {path}": "Log file: {path}",
    "本アプリは MIT ライセンスです。同梱している第三者のコンポーネントには、"
    "それぞれ元のライセンスが適用されます。とくに ClamAV は GPL-2.0 であり、"
    "ソースコードの入手方法を下記に示しています。":
        "This application is under the MIT license. The third-party components "
        "bundled with it stay under their own licenses. ClamAV in particular is "
        "under GPL-2.0, and how to obtain its source code is set out below.",
    "（{name} が見つかりませんでした）": "({name} was not found)",
    "（{name} を読めませんでした: {error}）": "({name} could not be read: {error})",
    # ------------------------------------------------------------------
    # core から来る文（進捗・目視確認・ファイル一覧の値）。ui/messages.py
    # 画面に出すときだけ訳す。パッケージに書かれる文は日本語のまま。
    # ------------------------------------------------------------------
    "入力フォルダの中を調べています…": "Looking through the input folder…",
    "Archivematica の transfer の形だと分かりました（objects/ の中はそのまま使います）":
        "Found an Archivematica transfer layout (objects/ is kept as it is)",
    "入力 ZIP を展開しています…": "Extracting the input ZIP…",
    "対象ファイル: {count} 件": "Files to process: {count}",
    "ファイル名の記号を置き換え: {count} 件の名前を変更しました（元の名前は accession.csv に残ります）":
        "Replaced unusable characters in file names: {count} renamed "
        "(the original names are kept in accession.csv)",
    "siegfried が同梱されていないため、ファイル形式の判定をスキップします。":
        "Siegfried is not bundled, so format identification is skipped.",
    "ファイルの形式を調べています（siegfried）…": "Identifying file formats (Siegfried)…",
    "ファイル形式の判定に失敗したためスキップします: {detail}":
        "Format identification failed and was skipped: {detail}",
    "画像の大きさや色の情報を読み取っています…（{count} 件）":
        "Reading image size and color information… ({count})",
    "チェックサム(SHA-256)を計算しています…": "Calculating checksums (SHA-256)…",
    "ClamAV が同梱されていないため、ウイルスチェックをスキップします。":
        "ClamAV is not bundled, so the virus scan is skipped.",
    "ウイルス定義ファイルを取得していないため、ウイルスチェックをスキップします。":
        "The virus definitions have not been downloaded, so the virus scan is skipped.",
    "ウイルスチェック中（ClamAV）…": "Scanning for viruses (ClamAV)…",
    "ウイルスチェックに失敗しましたが、SIP 作成は続行します: {detail}":
        "The virus scan failed; building the SIP continues: {detail}",
    "ウイルスは検出されませんでした。": "No viruses were found.",
    "ウイルスが見つかりました: {count} 件。report.txt を確認してください。":
        "Viruses found: {count}. Check report.txt.",
    "個人情報が含まれていないか調べています…": "Scanning for personal information (PII)…",
    "PII 候補は見つかりませんでした。": "No possible personal information was found.",
    "PII 候補: {count} 件（{files} ファイル）。pii-report.csv を確認してください。":
        "Possible personal information: {count} ({files} files). Check pii-report.csv.",
    " ただし {count} ファイルは中身を読めず、調べられていません。":
        " However, {count} files could not be read and were not scanned.",
    "表（スプレッドシート）を作っています…": "Writing the spreadsheets…",
    "入力の metadata/metadata.csv を引き継ぎます":
        "Carrying over metadata/metadata.csv from the input",
    "前回の accession.csv を読めませんでした: {name}。対応表をスキップします。":
        "Could not read the previous accession.csv: {name}. The arrangement map is skipped.",
    "並べ替えの前後を照らし合わせました: {matched}/{total} 行が一致（arrangement-map.csv）":
        "Matched against the previous arrangement: {matched}/{total} rows "
        "(arrangement-map.csv)",
    "BagIt 形式でまとめています…": "Packaging in BagIt format…",
    "SIP を組み立てています…": "Assembling the SIP…",
    "1 つの ZIP（圧縮なし）にまとめています…": "Putting everything into one ZIP (no compression)…",
    "ZIP を作成しました: {name}": "Created the ZIP: {name}",
    "完了しました。": "Done.",
    "入力を読み取っています（BagIt 形式）…": "Reading the input (BagIt format)…",
    "入力を読み取っています（SIP フォルダ）…": "Reading the input (SIP folder)…",
    "原本 {count} 件（チェックサムを引き継ぎ {inherited} 件 / 計算し直し {recomputed} 件）":
        "{count} originals ({inherited} checksums carried over / {recomputed} recalculated)",
    "ファイルが欠けたり変わったりしていないか確かめています（ファイル一覧と照合）…":
        "Checking that no file is missing or changed (against the file list)…",
    "欠け・変化の確認: {count} 件すべて一致": "Fixity check: all {count} match",
    "欠け・変化の確認: {count} 件が一致しません。確かめてください":
        "Fixity check: {count} do not match. Please check them",
    "欠け・変化の確認をスキップ: {reason}": "Fixity check skipped: {reason}",
    "保存用の形式への変換はしません（オプションがオフ）":
        "No format conversion (the option is off)",
    "変換するファイルはありません（もともと保存に向いた形式か、判定できなかった形式です）":
        "Nothing to convert (already in a preservation format, or a format that could not be identified)",
    "保存用の形式に変換: {count} 件": "Converted to preservation formats: {count}",
    "形式が仕様どおりかの検査（JHOVE）: {count} 件": "Format validation (JHOVE): {count} files",
    "原本の形式が仕様どおりかの検査（JHOVE）: {count} 件":
        "Format validation of originals (JHOVE): {count} files",
    "METS（パッケージの目録）を作っています…":
        "Writing the METS (the package's table of contents)…",
    "AIP を BagIt 形式でまとめています…": "Packaging the AIP in BagIt format…",

    # 目視確認が必要な点（種類: 対象）
    "ウイルスが見つかった": "Virus found",
    "個人情報の候補": "Possible personal information",
    "形式を特定できない": "Format not identified",
    "拡張子と中身が食い違う": "Extension does not match the content",
    "画像を読めません": "Image cannot be read",
    "パスが長すぎます（Windows で開けない可能性）":
        "Path too long (may not open on Windows)",
    "ファイル名の濁点などが分かれた形のままです（Windows/Linux で別の名前と扱われる可能性）":
        "File name has characters in decomposed form, not NFC "
        "(Windows/Linux may treat it as a different name)",
    "変換ツールが無いため原本のまま保存":
        "Kept as the original because the conversion tool is missing",
    "変換に失敗（原本のまま保存）": "Conversion failed (kept as the original)",
    "変換したファイルを開き直せないため原本のまま保存":
        "Kept as the original because the converted file could not be reopened",
    "欠け・変化の確認をスキップ": "Fixity check skipped",
    "変換結果が形式の仕様に適合しないため原本のまま保存":
        "Kept the original because the converted file does not conform to its format",
    "形式が仕様どおりかの検査（JHOVE）をできませんでした: {reason}。"
    "変換結果 {count} 件は開き直しの確認だけで保存しています":
        "Format validation (JHOVE) could not be run: {reason}. {count} converted "
        "files were kept after the reopen check only",
    "原本の形式が仕様どおりかの検査（JHOVE）をできませんでした: {reason}。"
    "原本 {count} 件は検査せずに保存しています":
        "Format validation of originals (JHOVE) could not be run: {reason}. "
        "{count} originals were kept without being validated",
    "形式の仕様に適合しない原本": "Original does not conform to its format",
    "形式の仕様に適合しない原本: 原本はそのまま保存しています。"
    "ふだんのソフトで開けるかを確かめ、開けなければ提出元に元のファイルを問い合わせてください。":
        "Original does not conform to its format: the original is kept as it is. "
        "Check whether it opens in the usual software; if it does not, ask the "
        "depositor for the original file.",
    "変換規則表": "Conversion rules",
    # 種類ごとの、次にすること
    "ウイルスが見つかった: 該当ファイルを開かず、担当の部署に相談してください。":
        "Virus found: do not open the file; consult the staff responsible.",
    "個人情報の候補: 公開の可否を判断するため、pii-report.csv で箇所を確かめてください。":
        "Possible personal information: check the passages in pii-report.csv before "
        "deciding whether the records can be made public.",
    "形式を特定できない: 壊れていないか、ふだんのソフトで開けるかを確かめてください。"
    "開ければ、そのまま保存して差し支えありません。":
        "Format not identified: check that the file opens in the software you normally "
        "use. If it opens, it is fine to keep it as it is.",
    "拡張子と中身が食い違う: 名前の末尾（.pdf など）と中身の形式が違います。"
    "開けるかどうかを確かめてください。":
        "Extension does not match the content: the end of the name (.pdf and so on) "
        "does not match what the file contains. Check that it opens.",
    # ファイル一覧の警告（siegfried の原文の言い換え）
    "形式を特定できませんでした": "Format could not be identified",
    "拡張子と中身が食い違っています": "The extension does not match the content",
    "拡張子だけで判定しました（中身では確かめていません）":
        "Identified by extension only (the content was not checked)",
    "ファイル名だけで判定しました（中身では確かめていません）":
        "Identified by file name only (the content was not checked)",
    # ファイル一覧の値
    "保存用": "Preservation copy",
    "提出書類": "Submission documentation",
    "未実施": "Not scanned",
    "検出なし": "Clean",

    # ウイルス定義の状態（core/clamav.py の database_status を画面で訳す）
    "ウイルス定義: 未取得（検査はスキップされます）":
        "Virus definitions: not downloaded (the virus check will be skipped)",
    "ウイルス定義: 取得済み（{count} ファイル / 更新 {when}）":
        "Virus definitions: downloaded ({count} files, updated {when})",

    # 処理の記録の「詳細」欄（PREMIS の eventOutcomeDetailNote を画面で訳す）
    "AIP 化のため取り込み": "Ingested to create the AIP",
    "マニフェストと一致（{count} 件中）": "Matches the manifest ({count} files checked)",
    "不一致 {count} 件": "{count} mismatches",
    "マニフェストが見つかりません: {name}": "Manifest not found: {name}",
    "マニフェストを読めません: {detail}": "Could not read the manifest: {detail}",
    "マニフェストに有効な行がありません": "The manifest has no valid lines",
    "PRONOM {puid}（{name}）": "PRONOM {puid} ({name})",
    "識別できませんでした": "Could not be identified",
    "検出: {name}": "Detected: {name}",
    "Pillow で再読込: {mode} {width}x{height}": "Reopened with Pillow: {mode} {width}x{height}",
    " / {count} フレーム": ", {count} frames",
    "pypdf で再読込: {count} ページ": "Reopened with pypdf: {count} pages",
    "読み戻せる道具を持っていない形式のため未確認（{ext}）":
        "Not checked: no tool to reopen this format ({ext})",
    "生成した派生物を開き直せませんでした: {detail}":
        "Could not reopen the converted file: {detail}",
    "形式の適合性は未検査（JHOVE の検査部品が無い形式: {ext}）":
        "Format conformance not checked (JHOVE has no module for {ext})",
    "形式の適合性は未検査（{reason}）": "Format conformance not checked ({reason})",
    "形式の適合性を判定できませんでした（{detail}）":
        "Format conformance could not be determined ({detail})",
    "JHOVE が同梱されていません": "JHOVE is not bundled",
    "JHOVE が結果を返しませんでした": "JHOVE returned no result",
    "同梱の Java を実行できません: {detail}": "Cannot run the bundled Java: {detail}",
    "検査用の作業場所を作れません: {detail}":
        "Cannot create a working folder for validation: {detail}",
    "検査用の写しを作れません: {detail}": "Cannot make a copy for validation: {detail}",
    "JHOVE を起動できません: {detail}": "Cannot start JHOVE: {detail}",
    "JHOVE が異常終了しました {detail}": "JHOVE exited abnormally {detail}",
    "JHOVE の出力を読めません: {detail}": "Cannot read JHOVE's output: {detail}",
    "TIFF (非圧縮)": "TIFF (uncompressed)",
    "{count} フレームを多ページ TIFF として保持": "kept {count} frames as a multi-page TIFF",
    "ICC プロファイルを保持": "kept the ICC profile",
    "; 読み戻せなかったため破棄しました": "; discarded because it could not be reopened",
    "; 形式の仕様に適合しなかったため破棄しました":
        "; discarded because it does not conform to its format",

    # ------------------------------------------------------------------
    # 入力の取り違え・次の手順
    # ------------------------------------------------------------------
    "入力と出力先の赤字の説明を確かめてください":
        "See the note in red under Input or Destination",
    "出力先が資料のフォルダの中にあります。原本のフォルダに書き込まないよう、別の場所を選んでください。":
        "The destination is inside the folder of records. Choose another place so "
        "that nothing is written into the originals.",
    "出力先が SIP のフォルダの中にあります。別の場所を選んでください。":
        "The destination is inside the SIP folder. Choose another place.",
    "出力先が SIP のフォルダの中にあります。SIP に書き込まないよう、別の場所を選んでください。":
        "The destination is inside the SIP folder. Choose another place so that "
        "nothing is written into the SIP.",
    "選んだフォルダは SIP ではありません。この中の「{name}」が SIP です。そちらを選んでください。":
        "The folder you chose is not a SIP. The SIP is \"{name}\" inside it; choose "
        "that one.",
    "選んだフォルダは SIP ではありません。素材のフォルダから作るときは、"
    "「何を作るか」で「SIP 作成」か「素材から AIP まで続けて作る」を選んでください。":
        "The folder you chose is not a SIP. To start from a folder of records, choose "
        "\"Create a SIP\" or \"From source material through to an AIP\" under "
        "\"What to create\".",
    "選んだフォルダは SIP ではありません（objects フォルダがありません）。":
        "The folder you chose is not a SIP (it has no objects folder).",
    "入力フォルダに対象ファイルがありません。": "There are no files in the input folder.",
    "この SIP から AIP を作る": "Build an AIP from this SIP",
    "中身を確かめてから進んでください。日を改めるときは「AIP 作成」でこのフォルダを選びます。":
        "Look inside before going on. To do it another day, choose \"Create an AIP\" "
        "and pick this folder.",
    "次は左側で操作してください": "Next, continue on the left",
    "「AIP 作成」に切り替えました。AIP はまだ作っていません。":
        "Switched to \"Create an AIP\". The AIP has not been built yet.",
    "(1) 左の「入力」に、いま作った SIP が入っています。":
        "(1) \"Input\" on the left now holds the SIP you just made.",
    "(2) 左の「出力先」を確かめてください。":
        "(2) Check \"Destination\" on the left.",
    "(3) 必要なら「オプション」で、保存用の形式へ変換するかを選びます。":
        "(3) If needed, choose under \"Options\" whether to convert files to preservation formats.",
    "(4) 左下の「実行」を押すと、AIP を作り始めます。":
        "(4) Press \"Run\" at the bottom left to start building the AIP.",
    "進み具合は、ここに表示されます。": "Progress will appear here.",
    "出力先を確かめてから「実行」を押すと、AIP を作ります":
        "Check the destination, then press \"Run\" to build the AIP",
    # メタデータ・テンプレートと設定画面
    "例: 総務課": "e.g. General Affairs Division",
    "例: ja": "e.g. en",
    "例: 30年間非公開": "e.g. Restricted for 30 years",
    "テンプレート": "Template",
    "キー": "Key",
    "値": "Value",
    "削除": "Remove",
    "独自項目を追加（METS の OTHER）": "Add local field (METS OTHER)",
    "設定（メタデータ・テンプレート）": "Settings (Metadata templates)",
    "作成者（dc:creator）": "Creator (dc:creator)",
    "言語（dc:language）": "Language (dc:language)",
    "公開条件（dcterms:accessRights）": "Access conditions (dcterms:accessRights)",
    "起動時に使う既定テンプレート": "Default template on startup",
    "編集するテンプレート": "Template to edit",
    "テンプレート ID（英数字・ハイフン・アンダースコア）":
        "Template ID (letters, numbers, hyphen, underscore)",
    "テンプレート名": "Template name",
    "キー（英数字）": "Key (alphanumeric)",
    "表示名": "Label",
    "入力例（任意）": "Hint (optional)",
    "この項目を削除": "Remove this field",
    "このテンプレートを削除": "Delete this template",
    "新しいテンプレート {n}": "New template {n}",
    "元の番号（原課レコード番号など）": "Original ID (e.g. agency record number)",
    "新しいテンプレートを作成しました。編集後に「保存」を押してください。":
        "Created a new template. Click Save after editing.",
    "テンプレートを削除しました。「保存」を押すと確定します。":
        "Template removed. Click Save to apply.",
    "テンプレート ID は英数字・ハイフン・アンダースコアで入力してください。":
        "Template ID must use only letters, numbers, hyphens, or underscores.",
    "テンプレート名を入力してください。": "Enter a template name.",
    "キー「{key}」は英数字・ハイフン・アンダースコアで入力してください。":
        "Key \"{key}\" must use only letters, numbers, hyphens, or underscores.",
    "保存しました: {path}": "Saved: {path}",
    "追加表示する標準項目（Dublin Core / 他システム連携向け）":
        "Additional standard fields (Dublin Core / for interoperability)",
    "機関独自の項目（METS の OTHER に出力）":
        "Institution-specific fields (written to METS OTHER)",
    "独自項目を追加": "Add local field",
    "基本項目は Dublin Core に揃え、機関独自の項目（原課レコード番号など）だけを"
    "追加テンプレートとして管理します。":
        "Standard fields follow Dublin Core; institution-specific fields "
        "(such as agency record IDs) are managed as templates and written to METS OTHER.",
    "新しいテンプレートを作る": "New template",
    "保存": "Save",
    "設定ファイルの場所を開く": "Open settings folder",
    # Phase 3: 分割・再編成、PII サマリ、要確認フィルタ
    "分割・一部切り出しとして突合する（残りを欠落扱いにしない）":
        "Treat as partial split (do not flag remaining files as missing)",
    "個人情報の候補: {total} 件（{files} ファイル）":
        "Possible personal information: {total} hits across {files} files",
    "内訳: {kinds}": "Breakdown: {kinds}",
    "検出の多いファイル（上位 {count} 件）": "Files with most hits (top {count})",
    "要確認のみ表示（{count} 件）": "Show items needing review only ({count})",
    "要確認一覧をコピー": "Copy review list",
    "要確認一覧をコピーしました（Excel やメールに貼り付けられます）":
        "Copied review list (ready to paste into Excel or email)",
    "選択を外す": "Clear selection",
    "分割抽出の照合: {matched} 件が一致（元受入の残り {others} 件は他パッケージ扱い）":
        "Partial split check: {matched} matched ({others} remaining files treated as split)",
    "メールアドレス": "Email address",
    "電話番号": "Phone number",
    "マイナンバー": "My Number",
    "クレジットカード番号": "Credit card number",
    "郵便番号": "Postal code",
    # ------------------------------------------------------------------
    # 登録先へ送る（DIP・ui/publish_panel.py）
    # ------------------------------------------------------------------
    "登録先":
        "Target system",
    "接続を確かめる":
        "Test connection",
    "設定を保存":
        "Save settings",
    "確認だけ（登録しない）":
        "Dry run (do not register)",
    "登録する":
        "Register",
    "登録先の設定":
        "Target settings",
    ("一度入れて保存すれば、次からは入れ直す必要はありません。"
     "パスワードはこの PC のキーチェーンに保存され、設定ファイルには書きません。"):
        "Enter these once and save them; you will not need to retype them. The password is "
        "stored in this computer's keychain and is never written to the settings file.",
    "登録する AIP":
        "AIP to register",
    "AIP のフォルダを選ぶ":
        "Choose the AIP folder",
    "DIP の出力先":
        "DIP destination",
    "閲覧用の写しを作る場所です。AIP の中には書き込みません。":
        "Where the access copies are created. Nothing is written inside the AIP.",
    "設定を保存しました。":
        "Settings saved.",
    "DIP の出力先を選ぶ":
        "Choose the DIP destination",
    "AIP のフォルダ":
        "AIP folder",
    "AIP の外の出力先":
        "A destination outside the AIP",
    "接続を確かめました":
        "Connection checked",
    "AIP を読み、閲覧用の写しを作っています":
        "Reading the AIP and making access copies",
    "{target} への登録を試しました（登録はしていません）":
        "Dry run for {target} finished (nothing was registered)",
    "確認だけのため、出力先に DIP フォルダは作っていません。":
        "Dry run only: no DIP folder was created in the destination.",
    "{target} への登録を行いました":
        "Registered in {target}",
    "閲覧用の画像: {count} 件":
        "Access images: {count}",
    "閲覧用を作らなかったもの: {count} 件":
        "Items without an access copy: {count}",
    "気をつけたい点":
        "Points to note",
    "あと {items} を入れると登録できます":
        "Enter {items} to enable registration",
    "出力先を選ぶ":
        "Choose destination",
    "作る": "Create",
    "登録先へ送る": "Send to catalogue",
    "パッケージの中身を見る": "View a package",
    "作った SIP や AIP のフォルダを選ぶと、中身を確かめられます。フォルダは変更しません。":
        "Choose the folder of a SIP or AIP to look inside it. The folder is not modified.",
    "パッケージのフォルダを選ぶ": "Choose a package folder",
    "中身を見るパッケージのフォルダを選ぶ": "Choose the package folder to view",
    "この AIP を登録先へ送る": "Send this AIP to a catalogue",
    "ArchivesSpace などに登録するときに使います。AIP は変更しません。":
        "Use this to register it in a system such as ArchivesSpace. The AIP is not modified.",
    "API の URL": "API URL",
    "例: http://localhost:8090/staff/api": "e.g. http://localhost:8090/staff/api",
    "リポジトリの番号": "Repository number",
    "URL の /repositories/<番号> の数字": "The number in the URL /repositories/<number>",
    "探す資料群の識別子": "Identifier of the collection to look in",
    "空なら全資料群から探す。同じ番号が別の資料群にあるときは指定する":
        "Leave empty to search all collections. Specify it if the same number "
        "exists in another collection.",
    "ユーザー名": "Username",
    "パスワード": "Password",
    "AtoM の URL": "AtoM URL",
    "例: https://atom.example.org（末尾の / は不要）":
        "e.g. https://atom.example.org (without a trailing slash)",
    "空なら全体から探す。同じ識別子が別の資料群にあるときは指定する":
        "Leave empty to search everywhere. Specify it if the same identifier "
        "exists in another fonds.",
    "API 鍵": "API key",
    "AtoM の利用者の画面（ユーザー → 編集 → REST API 鍵）で作る":
        "Create one in AtoM under User → Edit → REST API key",
    "Access のクライアント ID": "Access client ID",
    "Access のクライアントシークレット": "Access client secret",
    "登録を取り消す": "Withdraw registration",
    "選んだ AIP の閲覧用画像を登録先から外します。目録（資料の記述）は残ります。"
    "まず何が消えるかを示し、もう一度押すと消します。":
        "Removes the access images of the chosen AIP from the catalogue. The description "
        "of the record stays. It first shows what will be removed; press again to remove it.",
    "取り消すと、次のものが消えます（まだ消していません）":
        "Withdrawing will remove the following (nothing has been removed yet)",
    "{target} の登録を取り消しました": "Withdrew the registration from {target}",
    "取り消す（元に戻せません）": "Withdraw (cannot be undone)",
}
