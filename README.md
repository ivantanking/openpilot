# my-carrot (ivantanking/openpilot) ｜繁體中文個人客製分支

- **最近自動同步時間：** 2026-12-08 15:30:00 (台灣時間)
- **目前同步上游版本：** `3bd2201c1`

（詳細的 eGPU 功耗、背景恢復、視覺丟幀、駕駛監控及遠端工具客製化對照表格請見 [README.md 原始檔案](/data/openpilot/README.md)）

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
