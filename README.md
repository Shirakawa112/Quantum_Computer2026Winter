# Shor 回路の比較

Qiskit Aer と IBM Quantum の実機向けに、次の3種類の回路を用意しています。

| 種類 | コマンド | 入力 | 量子ビット数 |
| --- | --- | --- | --- |
| 15専用 | `shor_demo.compiled15` | `N=15, a=2` 固定 | 制御8 + 作業4 = 12 |
| 21専用 | `shor_demo.compiled21` | `N=21, a=4` 固定 | 制御3 + 作業2 = 5 |
| 汎用 | `shor_demo.simulate` / `shor_demo.hardware` | `N, a` と制御・作業量子ビット数を指定 | 指定値で変化 |

## Dev Container

Dev Containers 対応エディタでこのフォルダを開き、**Reopen in Container** を実行します。既存コンテナで依存関係を追加した場合は、コンテナ内で `python -m pip install -r requirements.txt` を実行するか、コンテナを再ビルドしてください。

実機を選ぶコマンドには IBM Quantum の認証が必要です。コンテナ内の同じターミナルで次を実行し、プロンプトが出た**後に**トークンを入力して Enter を押します。トークンは画面に表示されません。

```bash
read -rsp 'IBM Quantum token: ' QISKIT_IBM_TOKEN
echo
export QISKIT_IBM_TOKEN
python -c 'import os; print("token available:", bool(os.environ.get("QISKIT_IBM_TOKEN")))'
```

`token available: True` を確認してください。保存済み Qiskit アカウントも使えます。必要なら実機コマンドへ `--instance` でインスタンス CRN を渡せます。

## 15専用

`N=15, a=2` の乗算を短い制御 SWAP 網で実装します。以前実機で位相 `0, 1/4, 1/2, 3/4` のピークが得られた構成です。

```bash
python -m shor_demo.compiled15 --simulate
python -m shor_demo.compiled15 --backend ibm_kingston --prepare-only
python -m shor_demo.compiled15 --backend ibm_kingston --shots 1024
```

## 21専用

`N=21, a=4` の既知の3状態軌道 `1 → 4 → 16 → 1` を2作業量子ビットに符号化します。3制御量子ビットの測定位相から奇数の位数 `r=3` を復元し、`4=2²` を使って `gcd(2³ ± 1, 21)` を計算します。

```bash
python -m shor_demo.compiled21 --simulate
python -m shor_demo.compiled21 --backend ibm_kingston --prepare-only
python -m shor_demo.compiled21 --backend ibm_kingston --shots 1024
```

この回路は [Skosana と Tame の実機デモ](https://www.nature.com/articles/s41598-021-95973-w.pdf) の3状態符号化に基づきます。論文の相対位相 Toffoli 最適化は再現せず、正確な制御置換を使います。`a=4` の位数は奇数の `r=3` なので、通常の `gcd(a^(r/2) ± 1, N)` は使えません。`4=2²` を利用して `gcd(2³ ± 1, 21)=(7, 3)` と復元します。専用コンパイルで周期構造を事前に利用する実証用回路であり、汎用因数分解を示しません。

## 汎用

`N` と `a` に加え、`--control-qubits`（位相推定の精度）と `--work-qubits`（乗算レジスタの幅）を指定できます。`a` は `1 < a < N` かつ `gcd(a, N)=1`、作業量子ビット数は `ceil(log2(N))` 以上が必要です。制御量子ビットの初期値はその最小作業幅の2倍です。

```bash
python -m shor_demo.simulate --n 21 --a 2 --control-qubits 6 --work-qubits 5
python -m shor_demo.hardware --n 21 --a 2 --control-qubits 6 --work-qubits 5 --backend ibm_kingston --prepare-only
python -m shor_demo.hardware --n 21 --a 2 --control-qubits 6 --work-qubits 5 --backend ibm_kingston --shots 1024
```

汎用版は全剰余の置換を古典的に列挙し、多重制御 X ゲートから回路を生成します。**15専用の短縮回路は汎用版に混ぜていません。** この合成方法は大きな `N` へ効率よく拡張できません。`N` や量子ビット数が大きくなると合成・トランスパイル・実行の計算量とゲート数が急増します。ゲート数が多くてもコードは送信を止めず、警告と回路規模を表示します。バックエンドの量子ビット数が足りない場合や実行環境の資源が尽きた場合は実行できません。

実機では、散らばった測定結果の偶然の1ビット列を成功と見なさないよう、十分に繰り返し観測された位相から因数を抽出します。これは成功の保証ではありません。`--prepare-only` は実機ジョブを送信せずにトランスパイル結果を表示します。`--backend` を省略すると条件を満たす稼働中の実機から最も空いたものを選びます。

## 回路規模の比較

次のコマンドはアカウント不要で、3種類の回路を同じ fake Kingston スナップショットへトランスパイルして比較します。トランスパイラのシードは42に固定しています。実機の現在の較正状態とは異なる場合があります。

```bash
python -m shor_demo.compare --n 21 --a 2 --control-qubits 6 --work-qubits 5
python -m shor_demo.compare --n 15 --a 2 --control-qubits 8 --work-qubits 4
```

この環境での fake Kingston の測定例（2量子ビットゲート数）:

| 回路 | 合計量子ビット | ゲート数 |
| --- | ---: | ---: |
| 15専用 | 12 | 172 |
| 21専用 | 5 | 64 |
| 汎用 `N=15, a=2`・制御8・作業4 | 12 | 2,783 |
| 汎用 `N=21, a=2`・制御6・作業5 | 11 | 19,307 |

参考: [IBM Quantum の Shor チュートリアル](https://quantum.cloud.ibm.com/docs/en/tutorials/shors-algorithm)、[Qiskit Aer の SamplerV2](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.primitives.SamplerV2.html)、[IBM Quantum の Sampler](https://quantum.cloud.ibm.com/docs/en/api/qiskit-ibm-runtime/executor-sampler-sampler)。

## 実測結果の図

2026年11月28日の各1024ショットの結果から、記事に貼れるPNGと拡大可能なSVGを作成しました。比較図のゲート数は、実機向けISA回路の**2量子ビットゲート数**です。

![2量子ビットゲート数と量子ビット数](figures/circuit_resources.png)

![位相の測定分布](figures/phase_histograms.png)

図のデータは [`figures/results.json`](figures/results.json) に保存しています。元ログで上位だけ表示された15専用実機の79通り・21汎用実機の12通りは、ヒストグラム中で合計ショット数を注記しています。棒のない結果を0回と扱っていません。21専用は `a=4, r=3` の既知軌道を使い、21汎用は `a=2, r=6` を測るため、同じ計算条件での速度比較ではありません。15も専用と汎用で制御量子ビット数が異なります。

図を描き直す場合:

```bash
python -m pip install -r figures/requirements.txt
python figures/plot_results.py
```
