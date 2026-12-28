# 本家 HiganRTool v1.3.1 と対戦するための LAN 用パック

Windows 10 / 11 側は Mako-th 氏の本家 v1.3.1 をそのまま使います。XP 側も同じ本家の起動プログラムと対戦 DLL を使います。このフォークが用意するのは、専用のゲームフォルダで使う互換部品と起動前チェックです。本家の通信処理や対戦相手の設定には手を加えません。

## 必要な環境

- XP 側は Windows XP SP3 x86、SSE2 対応 CPU、[One-Core-API 4.0.10 x86](https://github.com/shorthorn-project/One-Core-API-Binaries/releases/tag/4.0.10) 相当の Windows API が必要です。標準の XP だけでは本家の EXE と DLL が読み込めません。
- One-Core-API は OS 全体を変更する第三者製ソフトです。このパックには含まれず、自動インストールもしません。導入を検討する際は、[提供元の注意事項](https://github.com/shorthorn-project/One-Core-API-Binaries/blob/4.0.10/README.md) を読み、復旧可能な環境を使ってください。普段使っている PC へ上書きする必要はありません。
- 2 台とも東方花映塚 ver.1.50a が必要です。XP はセキュリティ更新が終了しているため、インターネットから隔離したプライベート LAN を推奨します。

## XP 側の準備

1. HiganRToolForWinXP-Official-LAN-v1.3.1.zip を短いパスの新しいフォルダに展開します。例は C:\Games\PoFV-LAN です。通常のフォーク版と混ぜないでください。
2. 自分の花映塚のゲームフォルダの中身を、展開先の Game にコピーします。Game\th09.exe になるようにしてください。Game 内のマニフェストや互換部品を上書きしないでください。ほかの MOD と併用しないでください。
3. Start-LAN.cmd を実行します。API の不足が表示された場合はここで止まります。起動確認だけなら、コマンドプロンプトで Start-LAN.cmd --check を実行できます。ゲームのデータやスコアは専用コピー側に保存されます。

## 2 台で対戦する

1. Windows 10 / 11 側は本家 v1.3.1 を起動します。両方で Match Mode →「妖怪 対 妖怪」→「LAN」に進みます。
2. Windows 10 / 11 側を「ホスト」にして、画面のプライベート IPv4 アドレスとポートを確認します。
3. XP 側は「クライアント」を選び、ホストの画面に出た値（例 192.168.0.2:17723）を入力します。接続したら両方で「妖怪 対 妖怪」に進みます。

## 仕組みと制限

- 本家が直接参照する API のうち、XP にない機能を OS 側の互換環境で補います。WinHTTP の WebSocket 機能は LAN でも起動時に必要なため、Game のマニフェストで LAN 専用のプライベートアセンブリを指定します。HTTP 要求には「非対応」を返します。専用ゲーム以外に使ったり、System32 にコピーしたりしないでください。
- LAN 対戦専用です。ルーム、ランダムマッチ、部屋一覧、自動更新は利用しません。XP 側の初期設定で STUN、UPnP、IPv6、更新確認をオフにしています。ファイアウォールの許可はローカルのプライベート LAN に限定してください。
- 起動前チェックは API の名前解決、専用アセンブリの動作、本家ランチャーの起動を調べます。互換環境によっては、動的な DLL の読み込み、タイマー、アダプター情報の扱いに差があります。
- 既存のゲーム環境に戻るときは、元のゲームフォルダを使ってください。スコアやリプレイは専用コピーの削除前に保存してください。OS 側の互換環境は別管理です。

## ビルドとライセンス

Windows で Visual Studio 2022 の x86 Native Tools コマンドプロンプトと Python 3.10 以降を使い、フォークのルートから実行します。

    python -m pip install pefile==2024.8.26
    python scripts\official_lan\build.py

本家 v1.3.1 の ZIP を配布元から取得し、SHA-256 を照合します。ダウンロード済みの本家 ZIP のパスを引数で渡すこともできます。出力先は build です。

- このフォークの追加部分は GPL-3.0-or-later です。LICENSE.txt と source フォルダを参照してください。
- 本家 HiganRTool の著作権は HiganRTool contributors にあります。本家の EXE と DLL は配布時のままです。設定ファイルだけを LAN 向けに調整しています。Official 内のライセンスと説明書も参照してください。
- 本家の配布元 https://github.com/Mako-th/HiganRTool/releases/tag/v1.3.1
- 本家の対応ソース https://github.com/Mako-th/HiganRTool/archive/refs/tags/v1.3.1.zip
- フォークのソース https://github.com/cheattoolymt/HiganRToolForWinXP
