# HiganRToolForWinXP v1.3.1

[元の HiganRTool](https://github.com/Mako-th/HiganRTool/tree/e78fa38c7f5e914bddb6a15f570b82b5e45efa2e) を基にした非公式の互換ビルドです。対戦の通信形式、認証、暗号化は元の 1.3.1 と共通です。接続時には DLL の識別情報を照合するため、両方の PC にこのフォークの同じ配布ファイルを用意してください。

## 2台で遊ぶ

1. 両方の PC に東方花映塚 ver.1.50a を用意します。対象は Windows XP SP3（32 ビット）以降で、SSE2 対応 CPU が必要です。64 ビット版 Windows 10 / 11 でも同じ x86 版を使います。
2. [Releases](https://github.com/cheattoolymt/HiganRToolForWinXP/releases/latest) から `HiganRTool-v1.3.1.zip` をダウンロードし、両方の PC で花映塚のフォルダの外にある書き込み可能な場所に展開します。XP では短いパス（例 `C:\Games\HiganRTool\`）を推奨します。元の配布版とは別のフォルダに置きます。
3. `HiganRTool.exe` を起動し、`th09.exe` があるフォルダを選びます。選択画面が使えなければ `HiganRTool.ini` の `[loader]` の `game` に `th09.exe` のフルパスを指定できます。
4. 同じ LAN に接続し、両方で Match Mode →「妖怪 対 妖怪」に進みます。片方で LAN →「ホスト」を選び、もう片方で LAN →「クライアント」を選んで、ホストに表示された IPv4 アドレスとポート（例 `192.168.0.2:17723`）を入力します。必要ならファイアウォールで花映塚の UDP を同じ LAN 内に限って許可します。
5. 接続後、両方で「妖怪 対 妖怪」に進み、難易度とキャラクターを選んで対戦します。負荷が高い場合は設定で delay 方式を試してください。

XP はセキュリティ更新が終了しています。インターネットから隔離した LAN を推奨します。離れた場所からの接続には「接続コード」もあります。片方が「対戦コード作成」、もう片方が「対戦コード入力」、最初の側が「返答コード入力」の順でコードを交換します。ルーターの設定や NAT の種類によっては接続できません。

## 機能の違い

- XP / Vista / 7 は WinHTTP の WebSocket がないため、ランダムマッチ、ルームマッチ、部屋一覧からの観戦は使えません。メニューには項目が残ります。LAN または接続コードを使ってください。8 以降でもプロキシや TLS の対応状況に依存します。
- XP ではアダプターのプレフィックス長が取得できないため、一部 VPN のグローバルアドレスを LAN として検出できません。通常のプライベート IPv4 の LAN を使えます。
- 自動更新は無効です。更新するときはこのフォークの同じ版を双方に導入してください。
- 詳細な操作は [README](https://github.com/cheattoolymt/HiganRToolForWinXP/blob/main/README.md) を参照してください。

## ビルドと確認

ビルドには新しい Windows、Visual Studio 2022 Build Tools（MSVC x86 と Windows SDK）、Rust 1.98.1、Python 3.10 以降を使います。リポジトリのルートで実行します。

```bat
rustup target add i686-pc-windows-msvc
python -m pip install pefile==2024.8.26
python scripts\build_xp.py
build\xp\HiganRTool.exe --selftest
```

`build\xp\` に 起動用 EXE、DLL、リプレイ修復ツール、初期設定と説明書を作ります。既存の ini は上書きしません。`build.bat` と通常の `cargo build` は元の開発用ビルドです。XP 用には必ず上記のスクリプトを使ってください。

初回は NuGet の YY-Thunks 1.2.3 と同プロジェクトの XP 用 API 一覧およびライセンスをダウンロードし、SHA-256 を照合します。互換コードを EXE と DLL に静的に組み込み、XP の動的ロード時に必要なスレッドローカルストレージの初期化も行います。新しい Windows で使える API は OS の実装に委ねます。

ビルド時に3 ファイルの PE32、サブシステム 5.01、ASLR / DEP / CFG フラグと通常の import を検査します。`--selftest` はゲームなしで起動処理と DLL の読み込みを確認します。

### 配布ファイルの作成

`python scripts\build_xp.py --package` で、配布用のファイルを `build\release\` に出力します。配布用の起動プログラムでは開発用の `--selftest` を無効にしています。ZIP には配布用の初期設定を入れるため、作業中の設定は含まれません。`manifest.txt` には ZIP と各配布ファイルの SHA-256 を記載します。

別の改変版を配布する場合は `scripts/build_xp.py` の `HIGANR_BUILD_NUMBER` を独自の番号に変更してください。
