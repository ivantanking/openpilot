# my-carrot (ivantanking/openpilot) ｜繁體中文個人客製分支

- **最近自動同步時間：** 2026-12-09 08:15:12 (台灣時間)
- **目前同步上游版本：** `297b185e0`

本倉庫基於 TonyBinheWu/sunnypilot (`carrot-wip`) 持續透過 GitHub Actions 每 2 小時自動同步上游更新，並自動套用針對 **Comma 4 (`mici`) + Chestnut eGPU + 2020 Lexus ES300h** 的專屬最佳化補丁。

詳細的補丁項目（包含 eGPU 功耗上限調整、背景自動恢復、視覺丟幀容錯、駕駛監控超時放寬及遠端控制整合）請參考網頁中的完整程式碼區塊進行操作。

---

## 安裝與更新方式

* **快速安裝短網址（Comma 3 / 3X / 4）：** `is.gd/ivanc4`
* **完整安裝網址：** `installer.comma.ai/ivantanking/my-carrot`
* **上游版本與完整中文說明：** 每 2 小時自動同步 `TonyBinheWu/sunnypilot` (`carrot-wip`) 的繁體中文介面與各項在地化功能。

---
## 遠端控制與三鏡頭即時監看設定指南（免月費 / 免公網 IP）

本分支內建 `custom_remote/` 遠端管理工具，透過 **Tailscale 虛擬內網穿透**，無論車機連接任何 Wi-Fi 或行動熱點，皆可從手機或電腦直連 Comma 4。完整 5 步驟設定與安全聲明詳細內容請參閱對應的程式碼區塊。
