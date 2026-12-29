[🇬🇧 English](operations.md) | [🇯🇵 日本語](operations.ja.md)

# Operations

導入したあとに管理する人がする作業をまとめる。最初の導入は [setup.ja.md](setup.ja.md) にある。コマンドは `~/nfc` で実行する。

## 社員を追加する

1. 記録を表示したまま、新しいカードをかざす

   ```bash
   journalctl --user -u attendance-reader -f
   ```

2. 表示された `"emp":"unknown"` の行から `uid` の値を控える
3. `config/attendance/uid_map.json` に、UID と新しい社員 ID を追加する
4. `config/employees/<社員 ID>.env` を作り、氏名・時給・丸め単位を書く
5. `uid_map.json` は起動時にだけ読み込まれるので、サービスを再起動する

   ```bash
   systemctl --user restart attendance-reader
   ```

## 時給を変える

`config/employees/<社員 ID>.env` の `HOURLY_YEN` を書き換える。計算のたびに読み込まれるので、再起動は要らない。

毎日の計算は当月の1日からやり直すので、月の途中で変えると、その月の変更前の日にも新しい時給が使われる。毎月1日と2日は前月分も計算し直す。

## 異常 flag を確かめる

スプレッドシートの `flags` 列に、次の値が入ることがある。

| flag | 意味 |
|---|---|
| `missing_out` | 出勤に対応する退勤が無い。この勤務の時間は集計に入っていない |
| `orphan_out` | 退勤に対応する出勤が無い |
| `double_in` | 退勤が無いまま、もう一度出勤が記録された |
| `cross_day` | 出勤と退勤の日付が違う |
| `negative_duration` | 退勤の時刻が出勤より前になっている。この勤務の時間は集計に入っていない |
| `error:timeout_15h` | 出勤から15時間を超えたので、自動で閉じた |
| `error:day_rollover` | 退勤が無いまま日付が変わったので、自動で閉じた |
| `missing_hourly_yen` | 社員の時給が設定されていない。給与は0円になっている |

## 打刻の記録を直す

スプレッドシートは同期のたびに書き直されるので、元の記録を直す。元の記録は `state/attendance/events/<YYYY-MM>.jsonl` にあり、1行が1回の打刻を表す。

退勤を忘れた日には `act` を `OUT` にした行を加える。`emp` と日付はその日の `IN` の行に合わせる。

```json
{"id":"manual-1","ts":"2026-01-10T18:00:00+09:00","uid":"0123456789ABCD","emp":"emp01","act":"OUT"}
```

次の計算でこの勤務の時間が集計に入る。自動で閉じたことを示す `error:` の flag は残る。すぐに反映するなら、計算を手で動かす。

```bash
systemctl --user start attendance-payroll
```

直せるのは計算の対象になっている月だけである（当月。毎月1日と2日は前月分も含む）。
