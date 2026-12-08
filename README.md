# my-carrot (ivantanking/openpilot) ｜繁體中文個人客製分支

- **最近自動同步時間：** 2026-12-08 07:42:19 (台灣時間)
- **目前同步上游版本：** `3f801c316`

本倉庫（`ivantanking/openpilot` · `my-carrot`）基於 TonyBinheWu/sunnypilot (`carrot-wip`) 持續透過 GitHub Actions 每 2 小時自動同步上游更新，並自動套用針對 **Comma 4 (`mici`) + Chestnut eGPU + 2020 Lexus ES300h** 實車驗證的專屬最佳化補丁。

---

## 本分支專屬客製化項目（`sync.yml` 自動套用）

| 項目 | 修改檔案 | 調整內容與實車用途 |
| :--- | :--- | :--- |
| **eGPU 功耗上限調整** | `launch_env.sh`<br>`openpilot/selfdrive/modeld/egpu_power.py` | 將 Toyota / Lexus 車系預設 `AM_POWER_LIMIT` 由 `150` 調整為 **`175`**，提升 Chestnut + AMD RDNA 4 (`gfx1200`) 啟動與高負載穩定度。 |
| **eGPU 背景自動恢復** | `openpilot/selfdrive/modeld/egpu_recovery.py` | 將 `RuntimeError: AMD failed with 1` 納入 `retryable()` 可重試清單，並針對 Comma 4（總記憶體 3.52 GB）將背景恢復記憶體門檻由 `2.07 GB` 下調至 **`1050 MB`**（`model_size + 300 MB`），避免單次 USB 傳輸瞬斷直接永久退回內建模型。 |
| **eGPU 單幀瞬斷自癒與超時放寬** | `openpilot/selfdrive/modeld/sunny_worker.py`<br>`openpilot/selfdrive/modeld/sunny_runner.py`<br>`openpilot/selfdrive/modeld/egpu_output_recovery.py` | 捕捉單次 `AMD failed with 1` 並歸零 `error_state` 沿用上一幀（100ms 內無感自癒），並將 `INFERENCE_TIMEOUT` 由 `0.15s` 放寬至 **`1.0s`**，消除停等紅燈喚醒與系統記憶體回收時的誤報。 |

| **Comma 4 本機預先裁剪** | `openpilot/selfdrive/modeld/local_gpu_warp.py` | 將 Comma 4 (`mici`) 納入 `use_local_warp()`，由本機高通晶片先完成影像變形裁剪，大幅降低 USB4 傳輸頻寬壓力。 |
| **姿態與視覺丟幀容錯** | `openpilot/selfdrive/modeld/fill_model_msg.py` | 將 `vipc_dropped_frames` 容錯門檻由 `< 1` 放寬至 **`< 3`**，減少瞬間排程抖動造成的誤判退出。 |
| **駕駛監控（DM）超時放寬** | `openpilot/selfdrive/monitoring/policy.py` | 調整視覺監控告警超時為 **`580s / 590s / 600s`**，減少長途行駛誤報干擾。 |
| **遠端控制與即時監看** | `custom_remote/cam_stream.py`<br>`custom_remote/install_services.sh` | 整合 Tailscale 內網穿透與三鏡頭網頁串流（支援夜視增亮、高畫質截圖、電瓶電壓、自動休眠與遠端重啟/關機）。 |

---

## 安裝與更新方式

* **快速安裝短網址（Comma 3 / 3X / 4）：**
  `is.gd/ivanc4`
* **完整安裝網址：**
  `installer.comma.ai/ivantanking/my-carrot`
* **上游版本與完整中文說明：**
  本專案每 2 小時自動同步 `TonyBinheWu/sunnypilot` (`carrot-wip`) 的繁體中文介面、CarrotAssist、FormosaLink、台灣離線地圖與道路辨識功能。

---

## 遠端控制與一鍵恢復指南

### 1. 日常遠端操作（需開啟手機/電腦 Tailscale App）

* **即時三鏡頭監看、夜視增亮、截圖與電瓶電壓：**
```text
http://100.71.246.5:8088
```
* **CarrotPilot 網頁調參設定：**
```text
http://100.71.246.5:7000
```
* **歷史行車影片回放與下載（Fleet Manager）：**
```text
http://100.71.246.5:8082
```
* **SSH 遠端終端機連線：**
```bash
ssh comma@100.71.246.5
```

### 2. 未來刷機或重裝系統後的「一鍵恢復指令」
只要重新安裝並拉下 `my-carrot` 分支後，在終端機執行這一行即可全自動下載、部署並啟動所有背景服務：
```bash
bash /data/openpilot/custom_remote/install_services.sh
```

---

## 安全與法律聲明

本分支為個人研究與實車測試用途之開源駕駛輔助軟體（基於 openpilot MIT License），並非經認證的自動駕駛產品。使用時請務必遵守當地交通法規，雙手隨時準備接管車輛控制，並自行承擔使用風險。
