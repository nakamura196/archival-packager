#!/usr/bin/env python3
"""AIP を ArchivesSpace へ登録し、取り消すまでの、朗読つき動画を作る。

仕組みは `record_guide.py` と同じ（ブラウザ版のアプリを画面の見えない
ブラウザで操作して録画し、手順ごとに声を置く）。違いは次のとおり。

- **本物の ArchivesSpace に登録する。** 動いている AS（既定は手元の
  http://localhost:8090）と、dip_files プラグインが要る。最後に取り消すので、
  録り終えると AS は登録前の状態に戻る（目録の資料は残る）。
- **AIP は作らず、渡されたものを使う**（`--aip`）。AS の目録に同じ識別子の
  資料が無いと、登録できない。
- 「開く」で開く AS の公開ページは、ブラウザの別のタブとして録画される。
  あとでアプリの動画のその区間を、そのタブの動画に差し替える。
- 設定とパスワードは手元のものを使わない（`publish_app.py` を参照）。

## AtoM（`--target atom`）

AtoM（既定は手元の http://localhost:63001）と apDipFilesPlugin が要る。API 鍵は
環境変数（既定 `AP_ATOM_KEY`）で渡す。AIP の識別子と同じ識別子の記述が AtoM に要る。
録画では、登録のあとに公開ページ（親と子）を、取り消しのあとに親のページを開いて見せる。
出力は `docs/guide/media/<lang>/publish-atom.mp4`。

## 使い方

    uv run --with flet-web==0.86.2 --with playwright==1.63.0 --with fastapi==0.115.12 \\
      --with websocket-client==1.8.0 \\
      python scripts/docs/record_publish.py --aip <AIP のフォルダ> --password-env AP_AS_PASSWORD

パスワードは環境変数で渡す（引数に書くとシェルの履歴に残る）。
出力は `docs/guide/media/<lang>/publish.mp4`（コミットしない）。
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import websocket
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import record_guide as rg  # noqa: E402

NARRATION = rg.GUIDE / "narration-publish.json"
NARRATION_ATOM = rg.GUIDE / "narration-publish-atom.json"
#: 画面は 16:9 の 1920×1080（登録の欄が全部収まる）。動画は 4K。
#: 画面をちょうど 2 倍の細かさで描かせて録る。2.16 倍のような半端な倍率だと、
#: 動画にしたとき AP の画面の文字がにじんだ（2026-10-29）。
SIZE = {"width": 1920, "height": 1080}
VIDEO = {"width": 3840, "height": 2160}
SCALE = 2
WORK = Path.home() / "ap-publish-demo"


def _type(d: rg.Driver, label: str, text: str) -> None:
    """入力欄の名前には必須の「 *」が付くので、前方一致で探す。"""
    loc = d.page.get_by_role("textbox", name=d.tr(label)).first
    loc.wait_for(state="attached", timeout=d.timeout)
    box = loc.bounding_box()
    assert box, f"見つからない: {label}"
    x, y = box["x"] + 60, box["y"] + box["height"] / 2
    d.page.evaluate(f"window.__mv({x},{y})")
    d.page.wait_for_timeout(500)
    d.page.mouse.click(x, y)
    d.page.wait_for_timeout(200)
    d.page.keyboard.type(text, delay=60)


def build_steps(cfg: dict, password: str) -> list[tuple[str, object]]:
    return [
        ("intro", None),
        ("nav", lambda d: d.click("button", "登録先へ送る")),
        ("api_url", lambda d: _type(d, "API の URL", cfg["api_url"])),
        ("repository", lambda d: _type(d, "リポジトリの番号", cfg["repository"])),
        ("resource", lambda d: _type(d, "探す資料群の識別子", cfg["resource"])),
        ("username", lambda d: _type(d, "ユーザー名", cfg["username"])),
        ("password", lambda d: _type(d, "パスワード", password)),
        ("check", lambda d: (d.click("button", "接続を確かめる"),
                             d.page.get_by_text(d.tr("接続を確かめました")).first.wait_for(
                                 state="attached", timeout=120000))),
        ("save", lambda d: d.click("button", "設定を保存")),
        ("aip", lambda d: d.click("button", "AIP のフォルダを選ぶ")),
        ("out", lambda d: d.click("button", "出力先を選ぶ")),
        ("run", lambda d: d.click("button", "登録する", exact=True)),
        ("done", lambda d: d.page.get_by_text(d.tr("開く"), exact=True).first.wait_for(
            state="attached", timeout=300000)),
        ("open", None),  # 別のタブを開くので、record() の中で扱う
        ("unpublish", lambda d: (d.click("button", "登録を取り消す"),
                                 d.page.get_by_text("取り消すと、次のものが消えます",
                                                    exact=False).first.wait_for(
                                     state="attached", timeout=120000))),
        ("confirm", lambda d: (d.click("button", "取り消す（元に戻せません）"),
                               d.page.get_by_text("の登録を取り消しました", exact=False)
                               .first.wait_for(state="attached", timeout=120000))),
    ]


def _click_at(d: rg.Driver, loc) -> None:
    loc.wait_for(state="attached", timeout=d.timeout)
    box = loc.bounding_box()
    assert box, "見つからない"
    x, y = box["x"] + 60, box["y"] + box["height"] / 2
    d.page.evaluate(f"window.__mv({x},{y})")
    d.page.wait_for_timeout(500)
    d.page.mouse.click(x, y)
    d.page.wait_for_timeout(700)


def _choose_target(d: rg.Driver, label: str) -> None:
    """「登録先」の選び（ドロップダウン）を開き、名前の合う項目を選ぶ。

    閉じているときの選びは、読み上げ用の層に名前が出ない。すぐ下の最初の入力欄から
    位置を割り出して押す。開くと、項目はボタンとして出る。
    """
    first = d.page.get_by_role("textbox").first
    first.wait_for(state="attached", timeout=d.timeout)
    box = first.bounding_box()
    assert box, "入力欄が見つからない"
    x, y = box["x"] + 60, box["y"] - 28 - 24
    d.page.evaluate(f"window.__mv({x},{y})")
    d.page.wait_for_timeout(500)
    d.page.mouse.click(x, y)
    d.page.wait_for_timeout(900)
    _click_at(d, d.page.get_by_role("button", name=label, exact=True).first)


def _clear_dip() -> None:
    for child in (WORK / "DIP").iterdir():
        shutil.rmtree(child)


def build_steps_atom(cfg: dict, api_key: str) -> list[tuple[str, object]]:
    done = lambda d, text: d.page.get_by_text(text, exact=False).first.wait_for(  # noqa: E731
        state="attached", timeout=300000)
    return [
        ("intro", None),
        ("nav", lambda d: d.click("button", "登録先へ送る")),
        ("aip", lambda d: d.click("button", "AIP のフォルダを選ぶ")),
        ("out", lambda d: d.click("button", "出力先を選ぶ")),
        ("target", lambda d: _choose_target(d, "AtoM")),
        ("url", lambda d: _type(d, "AtoM の URL", cfg["url"])),
        ("fonds", lambda d: _type(d, "探す資料群の識別子", cfg["fonds"])),
        ("api_key", lambda d: _type(d, "API 鍵", api_key)),
        ("check", lambda d: (d.click("button", "接続を確かめる"), done(d, d.tr("接続を確かめました")))),
        ("save", lambda d: d.click("button", "設定を保存")),
        ("dry", lambda d: (d.click("button", "確認だけ（登録しない）"),
                           done(d, d.tr("登録を試しました")))),
        # 「確認だけ」でも DIP を作るので、同じ出力先で続けて登録すると「同じ名前のフォルダが
        # 既にあります」で止まる（アプリの課題）。録画では、押す前に空にしておく。
        ("run", lambda d: (_clear_dip(), d.click("button", "登録する", exact=True),
                           d.page.get_by_text(d.tr("開く"), exact=True).first.wait_for(
                               state="attached", timeout=300000))),
        ("open", None),  # 別のタブを開くので、record() の中で扱う
        ("unpublish", lambda d: (d.click("button", "登録を取り消す"),
                                 done(d, "取り消すと、次のものが消えます"))),
        ("confirm", lambda d: (d.click("button", "取り消す（元に戻せません）"),
                               done(d, "の登録を取り消しました"))),
        ("after", None),  # 取り消したあとの親のページ
    ]


READ_AFTER = {"check", "done", "dry", "run", "unpublish", "confirm"}


#: 画面を撮るための、ブラウザの外からの入口。Playwright の操作とは別の通り道で撮る。
DEBUG_PORT = 9333
#: 1 秒あたりのコマ数の上限。4K の画面写真は 1 枚 0.08 秒ほどかかる。
FPS = 10


class Screencast:
    """ページの画面を、4K の細かさのまま撮り続けて動画にする。

    Playwright の録画（record_video_dir）も、Chromium の画面配信
    （Page.startScreencast）も、細かく描かせても CSS の大きさ（1778×1000）でしか
    コマを返さなかった（2026-10-29 に実測）。拡大すると文字がにじむ。
    画面写真（Page.captureScreenshot）は、ブラウザを 2 倍で起動すれば 3840×2160 で返す。
    これを別の通り道（デバッグ用の口に websocket でつなぐ）から撮り続ける。
    Playwright の操作と同じ通り道で撮ると、待っている間は撮れないため。
    """

    def __init__(self, url_part: str, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.frames: list[tuple[float, Path]] = []
        targets = json.loads(rg.urllib.request.urlopen(
            f"http://127.0.0.1:{DEBUG_PORT}/json/list", timeout=5).read())
        target = next(t for t in targets if t["type"] == "page" and url_part in t["url"])
        self.ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=30,
                                               suppress_origin=True)
        self._stop = threading.Event()
        self.mono0 = time.monotonic()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _call(self, n: int, method: str, params: dict) -> dict:
        self.ws.send(json.dumps({"id": n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == n:
                return msg

    def _loop(self) -> None:
        n = 0
        while not self._stop.is_set():
            begin = time.monotonic()
            n += 1
            msg = self._call(n, "Page.captureScreenshot", {"format": "jpeg", "quality": 92})
            if "result" in msg:
                path = self.folder / f"{n:06d}.jpg"
                path.write_bytes(base64.b64decode(msg["result"]["data"]))
                self.frames.append((begin - self.mono0, path))
            rest = 1 / FPS - (time.monotonic() - begin)
            if rest > 0:
                time.sleep(rest)

    def stop(self) -> float:
        """止めて、撮り始めからの長さ（秒）を返す。"""
        length = time.monotonic() - self.mono0
        self._stop.set()
        self.thread.join(timeout=10)
        self.ws.close()
        return length

    def write(self, out: Path, length: float) -> Path:
        assert self.frames, "画面のコマが 1 枚も届かなかった"
        frames = sorted(self.frames)
        lines = ["ffconcat version 1.0"]
        times = [0.0] + [t for t, _ in frames[1:]] + [length]
        for (_t, path), begin, end in zip(frames, times, times[1:], strict=False):
            lines += [f"file '{path}'", f"duration {max(end - begin, 0.001):.4f}"]
        lines.append(f"file '{frames[-1][1]}'")
        listing = self.folder / "list.txt"
        listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
        w, h = VIDEO["width"], VIDEO["height"]
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                   f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=white,fps=30,format=yuv420p",
            "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", str(out)], check=True)
        return out


def _open_public(d: rg.Driver, ctx, link: str, tmp: Path, *, press: bool = True,
                 name: str = "tab") -> tuple[object, Screencast]:
    """「開く」を押して公開ページのタブを受け取り、録り始める（press=False なら押さずに開く）。"""
    before = len(ctx.pages)
    if press:
        loc = d.page.get_by_role("button", name=d.tr("開く"), exact=True).first
        box = loc.bounding_box()
        assert box, "「開く」が見つからない"
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        d.page.evaluate(f"window.__mv({x},{y})")
        d.page.wait_for_timeout(500)
        d.page.mouse.click(x, y)
        d.page.wait_for_timeout(3000)
    if press and len(ctx.pages) > before:
        tab = ctx.pages[-1]
    else:
        # ブラウザ版の Flet では、押しても新しいタブが開かないことがある。
        # 実物（デスクトップ版）は既定のブラウザで開くので、同じページをタブで開いて見せる。
        # 結果欄のリンクの文字は読み上げ用の層に出ないので、ページの URL は引数で受け取る。
        tab = ctx.new_page()
        tab.goto(link)
    tab.wait_for_load_state("networkidle", timeout=60000)
    return tab, Screencast(tab.url, tmp / name)


def record(lang: str, steps, entries: list[dict], picks: list[Path], tab_plan: dict[str, list[str]],
           out_name: str = "publish.mp4", port: int = 8581) -> Path:
    """tab_plan: 公開ページのタブを開く手順の id → 順に見せる URL。"""
    clips = rg.synthesize_all([rg.speech(e, lang) for e in entries], lang)
    lengths = [rg.duration(c) for c in clips]

    env = dict(os.environ, GUIDE_LANG=lang, GUIDE_PORT=str(port),
               GUIDE_PICKS="|".join(str(p) for p in picks))
    proc = subprocess.Popen([sys.executable, str(Path(__file__).with_name("publish_app.py"))],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tmp = Path(tempfile.mkdtemp(prefix="publish-video-"))
    starts: list[float] = []
    spans: list[tuple[float, float, Path]] = []  # （アプリの動画での始め, 終わり, タブの動画）
    try:
        for _ in range(60):
            try:
                rg.urllib.request.urlopen(f"http://localhost:{port}", timeout=1)
                break
            except OSError:
                time.sleep(0.5)
        with sync_playwright() as p:
            # 倍率は Playwright の画面の模擬（viewport・device_scale_factor）では付けない。
            # 模擬は Playwright の通り道にしか効かず、撮影の通り道からは等倍に見えて、
            # 引き伸ばした絵（AP の文字がにじむ）になった。撮影の通り道で模擬を入れ直すと、
            # 今度はクリックの位置がずれた。ブラウザ自体を 2 倍で起動すれば、どちらにも効く。
            browser = p.chromium.launch(args=[
                f"--remote-debugging-port={DEBUG_PORT}", f"--force-device-scale-factor={SCALE}",
                f"--window-size={SIZE['width']},{SIZE['height']}"])
            ctx = browser.new_context(no_viewport=True, locale=lang)
            page = ctx.new_page()
            page.goto(f"http://localhost:{port}")
            app_cast = Screencast(f"localhost:{port}", tmp / "app")
            t0 = app_cast.mono0
            d = rg.Driver(page, lang)
            d.wait_ready()
            page.wait_for_timeout(800)
            lead = time.monotonic() - t0

            for (step_id, action), length in zip(steps, lengths, strict=True):
                begin = time.monotonic()
                if step_id in tab_plan:
                    urls = tab_plan[step_id]
                    tab, tab_cast = _open_public(d, ctx, urls[0], tmp, press=step_id == "open",
                                                 name=f"tab-{step_id}")
                    born = tab_cast.mono0
                    begin = time.monotonic()
                    starts.append(begin - t0 - lead)
                    end = begin + length + GAP_OPEN
                    for i, url in enumerate(urls):
                        if i:
                            tab.goto(url)
                            tab.wait_for_load_state("networkidle", timeout=60000)
                        # 画像の見える所まで送る
                        tab.mouse.move(640, 500)
                        # 2 枚目以降（子のページ）は、画像が上にあるので送らない
                        for _ in range(0 if i else 4):
                            tab.mouse.wheel(0, 150)
                            tab.wait_for_timeout(300)
                        until = begin + (end - begin) * (i + 1) / len(urls)
                        rest = until - time.monotonic()
                        if rest > 0:
                            tab.wait_for_timeout(rest * 1000)
                    tab_length = tab_cast.stop()
                    tab.close()
                    page.bring_to_front()
                    spans.append((born - t0 - lead, time.monotonic() - t0 - lead,
                                  tab_cast.write(tmp / f"{step_id}.mp4", tab_length)))
                    page.wait_for_timeout(300)
                    continue
                if action is not None:
                    try:
                        action(d)
                    except Exception:
                        page.screenshot(path=str(rg.OUT / lang / f"failed-{step_id}.png"))
                        raise
                    if step_id in READ_AFTER:
                        begin = time.monotonic()
                starts.append(begin - t0 - lead)
                rest = begin + length + rg.GAP - time.monotonic()
                if rest > 0:
                    page.wait_for_timeout(rest * 1000)
            page.wait_for_timeout(1000)
            app_length = app_cast.stop()
            ctx.close()
            browser.close()
        out = rg.OUT / lang / out_name
        out.parent.mkdir(parents=True, exist_ok=True)
        assert spans
        app_video = app_cast.write(tmp / "app.mp4", app_length)
        mux(app_video, lead, spans, clips, starts, out, tmp)
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)
    return out


GAP_OPEN = 1.5


def mux(app: Path, lead: float, spans: list[tuple[float, float, Path]],
        clips: list[Path], starts: list[float], out: Path, tmp: Path) -> None:
    """アプリの動画の、タブを開いていた区間を、タブの動画に差し替えてから声を重ねる。"""
    inputs = ["-i", str(app)]
    parts: list[str] = []
    cur = lead
    for i, (a, b, video) in enumerate(spans):
        inputs += ["-i", str(video)]
        parts.append(f"[0:v]trim=start={cur:.3f}:end={lead + a:.3f},setpts=PTS-STARTPTS[a{i}]")
        parts.append(f"[{i + 1}:v]trim=start=0:end={b - a:.3f},setpts=PTS-STARTPTS[t{i}]")
        cur = lead + b
    n = len(spans)
    parts.append(f"[0:v]trim=start={cur:.3f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=30[z]")
    order = "".join(f"[a{i}][t{i}]" for i in range(n)) + "[z]"
    graph = ";".join(parts) + f";{order}concat=n={2 * n + 1}:v=1:a=0[v]"
    silent = tmp / "silent.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs,
                    "-filter_complex", graph, "-map", "[v]", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "12", "-preset", "veryfast", str(silent)], check=True)
    # 4K の細かい文字は、ガイド動画と同じ圧縮（crf 24）だとつぶれる
    rg.mux(silent, 0.0, clips, starts, out, crf=18)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--target", choices=["archivesspace", "atom"], default="archivesspace")
    ap.add_argument("--aip", type=Path, required=True)
    ap.add_argument("--lang", choices=["ja", "en"], default="ja")
    ap.add_argument("--api-url", default="http://localhost:8090/staff/api")
    ap.add_argument("--repository", default="2")
    ap.add_argument("--resource", default="PH-001")
    ap.add_argument("--username", default="admin")
    ap.add_argument("--password-env", default="AP_AS_PASSWORD")
    ap.add_argument("--open-url", action="append",
                    help="「開く」で見せる公開ページ（AIP と結びつく資料のページ）。"
                         "AtoM では親・子の順に複数指定できる")
    ap.add_argument("--atom-url", default="http://localhost:63001")
    ap.add_argument("--fonds", default="RCA")
    ap.add_argument("--key-env", default="AP_ATOM_KEY")
    args = ap.parse_args()
    if args.target == "atom":
        return main_atom(args)
    open_urls = args.open_url or ["http://localhost:8090/repositories/2/archival_objects/6"]

    password = os.environ.get(args.password_env)
    if not password:
        raise SystemExit(f"パスワードを環境変数 {args.password_env} に入れてください")
    data = json.loads(NARRATION.read_text(encoding="utf-8"))["publish"]
    cfg = {"api_url": args.api_url, "repository": args.repository,
           "resource": args.resource, "username": args.username}
    steps = build_steps(cfg, password)
    if [s[0] for s in steps] != [e["id"] for e in data]:
        raise SystemExit("台本と原稿の手順が食い違う")

    # 動画に映るパスを短く、意味の分かる名前にする
    if WORK.exists():
        shutil.rmtree(WORK)
    aip = WORK / args.aip.name
    shutil.copytree(args.aip, aip)
    (WORK / "DIP").mkdir()
    try:
        out = record(args.lang, steps, data, [aip, WORK / "DIP"], {"open": open_urls})
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"  {out.relative_to(rg.ROOT)}")
    return 0


def main_atom(args: argparse.Namespace) -> int:
    key = os.environ.get(args.key_env)
    if not key:
        raise SystemExit(f"API 鍵を環境変数 {args.key_env} に入れてください")
    if not args.open_url:
        raise SystemExit("--open-url を、親のページ・子のページの順に指定してください")
    data = json.loads(NARRATION_ATOM.read_text(encoding="utf-8"))["publish"]
    steps = build_steps_atom({"url": args.atom_url, "fonds": args.fonds}, key)
    if [s[0] for s in steps] != [e["id"] for e in data]:
        raise SystemExit("台本と原稿の手順が食い違う")
    if WORK.exists():
        shutil.rmtree(WORK)
    aip = WORK / args.aip.name
    shutil.copytree(args.aip, aip)
    (WORK / "DIP").mkdir()
    try:
        out = record(args.lang, steps, data, [aip, WORK / "DIP"],
                     {"open": args.open_url, "after": args.open_url[:1]}, "publish-atom.mp4")
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"  {out.relative_to(rg.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
