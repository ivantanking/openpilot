# my-carrot (ivantanking/openpilot) ｜繁體中文個人客製分支

- **最近自動同步時間：** 2026-12-08 15:30:00 (台灣時間)
- **目前同步上游版本：** `3bd2201c1`

本倉庫（`ivantanking/openpilot` · `my-carrot`）基於 TonyBinheWu/sunnypilot (`carrot-wip`) 持續透過 GitHub Actions 每 2 小時自動同步上游更新，並自動套用針對 **Comma 4 (`mici`) + Chestnut eGPU + 2020 Lexus ES300h** 實車驗證的專屬最佳化補丁：

| 項目 | 修改檔案 | 調整內容與實車用途 |
| :--- | :--- | :--- |
| **eGPU 功耗上限調整** | `launch_env.sh`<br>`openpilot/selfdrive/modeld/egpu_power.py` | 將預設 `AM_POWER_LIMIT` 由 `150` 調整為 **`155`**，提升 Chestnut + AMD RDNA 4 (`gfx1200`) 啟動與高負載穩定度。 |
| **eGPU 背景自動恢復** | `openpilot/selfdrive/modeld/egpu_recovery.py` | 將 `AMD failed with 1` 與新版 `sunnypilot` 推理/熱機逾時納入可重試清單，並針對 Comma 4 將記憶體門檻下調至 **`1050 MB`**，避免單次瞬斷永久退回內建模型。 |
| **視覺丟幀容錯放寬** | `openpilot/selfdrive/modeld/fill_model_msg.py` | 將 `vipc_dropped_frames` 容錯門檻由 `< 1` 放寬至 **`< 3`**，減少瞬間排程抖動造成的誤判退出。 |
| **駕駛監控超時放寬** | `openpilot/selfdrive/monitoring/policy.py` | 調整視覺監控告警超時為 **`580s / 590s / 600s`**，減少長途行駛誤報干擾。 |
| **防無限更新自癒** | `launch_env.sh` | 開機自動清理殘留的舊分支 `remote.origin.fetch` 規則，防止覆蓋安裝後無限跳出 `Update Available`。 |
| **遠端控制與即時監看** | `custom_remote/cam_stream.py`<br>`custom_remote/install_services.sh` | 整合 Tailscale 內網穿透與三鏡頭網頁串流（支援夜視增亮、本地高畫質截圖、12V 電瓶電壓、低壓保護與遠端重啟/關機）。 |

## 安裝與更新方式
* **快速安裝短網址（Comma 3 / 3X / 4）：** `is.gd/ivanc4`
* **完整安裝網址：** `installer.comma.ai/ivantanking/my-carrot`

## 遠端控制與三鏡頭即時監看設定（免月費 / 免公網 IP）
* **步驟 1：** 前往 Tailscale 官網或 App Store 下載並登入帳號。
* **步驟 2：** 在 Comma 4 執行 `/data/openpilot/custom_remote/install_services.sh` 安裝背景服務與綁定 QR Code。
* **步驟 3：** 於 Tailscale 後台關閉金鑰過期（Disable key expiry）並記下固定虛擬 IP。

* **步驟 4：** 透過 `http://<你的C4_Tailscale_IP>:8088` 監看三鏡頭、`http://<你的C4_Tailscale_IP>:7000` 調參，或以 `ssh comma@<你的C4_Tailscale_IP>` 連線。
* **步驟 5：** 刷機或系統重裝後，拉下本分支並執行以下指令即可一鍵恢復所有遠端服務：
```bash
bash /data/openpilot/custom_remote/install_services.sh
```

## 安全與法律聲明
本分支為個人研究與實車測試用途之開源駕駛輔助軟體（基於 openpilot MIT License），使用時請務必遵守當地交通法規並自負安全風險。
