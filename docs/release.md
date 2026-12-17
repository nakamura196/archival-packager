# リリース手順（Archival Packager）

この手順は、Archival Packager の新しい版を **macOS（GitHub Releases の公証済み `.dmg`）** と **Windows（Microsoft Store の MSIX）** へ公開するときの通しチェックリストです。

> **配布経路の方針（2026-12-16 改訂）**:
> Mac は **GitHub Releases（公証済み `.dmg`・フル機能）** と **Mac App Store（ClamAV なし・サンドボックス対応）** の 2 系統、Windows は **Microsoft Store（MSIX）** の計 3 経路で配布します。Mac App Store 版は GPL-2.0 の ClamAV を同梱せず、siegfried と JHOVE（Java）のみ同梱します（外部コマンドを呼ぶ変換規則はサンドボックス制限で対象外）。

---

## 1. 版上げと変更履歴の更新（PR → main マージ）

1. リリース用ブランチを切る（例: `git checkout -b release/v0.2.0`）。
2. 次の 2 か所のバージョンを更新する:
   - `pyproject.toml` の `version`
   - `src/archival_packager/__init__.py` の `__version__`
3. `uv lock` を実行して `uv.lock` のパッケージ版を同期する。
4. 変更履歴の先頭に新しい版の節を追記する（日英をそろえる）:
   - `docs/changelog.md`
   - `docs/changelog-en.md`
5. ローカル検証:
   ```zsh
   uvx ruff check src tests scripts main.py
   uv run --group dev pytest -q
   ```
6. コミット・push して PR を作成し、GitHub Actions の `CI/test` と `CodeQL` が通ったら `main` へマージする。
7. ローカルの `main` を最新化する（`git checkout main && git pull --ff-only origin main`）。

---

## 2. ビルド（Mac と Windows を並行実行）

### Windows（GitHub Actions で MSIX を生成）

```zsh
gh workflow run ci.yml --ref main -f build_windows=true -f build_macos=false
```

完了したら Run ID を確認して MSIX 成果物をダウンロードする:

```zsh
gh run list --workflow ci.yml --limit 5
gh run download <RUN_ID> -n archival-packager-windows-msix-unsigned -D /tmp/ap-msix-<VERSION>
```

### macOS（手元の Mac で `.app` をビルド）

前提: `binaries/macos/` に ClamAV・siegfried・Java・JHOVE が揃っていること（無ければ `./scripts/fetch-binaries.zsh`）。

```zsh
FLET_CLI_SKIP_FLUTTER_DOCTOR=true ./scripts/build.zsh
```

---

## 3. macOS の署名・公証・GitHub Releases 公開

1. Developer ID 署名（同梱バイナリ・Java・ライセンス文書を含む）:
   ```zsh
   ./scripts/sign.zsh
   ```
2. `.app` の公証と staple（1Password Touch ID 承認あり）:
   ```zsh
   op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- ./scripts/notarize.zsh
   ```
3. `.dmg` 作成・署名・公証・タグ付け・GitHub Release 公開:
   ```zsh
   op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- ./scripts/release.zsh --publish
   ```
4. 作成された GitHub Release の本文先頭に、変更履歴ページへのリンク（日英）を追記する:
   - `https://ap.ldas.jp/changelog.html`
   - `https://ap.ldas.jp/changelog-en.html`

---

## 3.5. Mac App Store 版の `.pkg` 作成とアップロード

前提: 手順 2〜3 の `./scripts/build.zsh` と `./scripts/sign.zsh` が終わっていること。

1. プロビジョニングプロファイルを取得する（初回または期限切れ時）:
   ```zsh
   op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- ./scripts/mas-profile.zsh
   ```
2. ClamAV を除いて App Sandbox + Apple Distribution 署名し、`.pkg` を作る:
   ```zsh
   ./scripts/sign-mas.zsh
   ```
3. App Store Connect へ検証・アップロードする（1Password Touch ID 承認あり）:
   ```zsh
   op run --env-file=/Users/nakamura/git/kim/aip/app/.env -- ./scripts/upload-mas.zsh build/mas/ArchivalPackager-<VERSION>-<BUILD_NO>.pkg
   ```

---

## 4. Windows の Microsoft Store 申請

1. ダウンロードした MSIX を Partner Center API 経由で送信・申請確定する（1Password Touch ID 承認あり）:
   ```zsh
   op run --env-file=store/.env -- uv run python scripts/store_submit.py --msix /tmp/ap-msix-<VERSION>/ArchivalPackager.msix
   ```
2. 申請の状態を確認する:
   ```zsh
   op run --env-file=store/.env -- uv run python scripts/store_submit.py --check
   ```
   ※ `CommitStarted` → `PreProcessing` → `Certification` → `Release` → `Published` の順に進みます。

---

## 5. 後処理

- リリース用ブランチが残っていれば削除する。
- 共有メモリ（`MEMORY.md`）にリリース結果（版・コミット・公証 ID・GitHub Release URL・Store 申請状態）を記録する。
