# 攻略圖文配音影片

此入口接收 Codex 主代理已整理好的攻略場景與圖片，輸出靜止投影片切換、逐頁中文旁白、字幕及 MP4。它不要求人類手工找圖、拆稿或剪時間軸，也不在後端啟動另一個代理。

## 已加入的程式

- `app/models/guide.py`：攻略、場景、卡圖、比較表與造價圖的內容契約。
- `app/services/guide_assets.py`：下載選定的公開 HTTPS 圖片，保留本地素材。
- `app/services/guide_layout.py`：1920×1080 固定圖文頁面，完整顯示卡圖，保留字幕區。
- `app/services/guide_video.py`：逐頁呼叫原有 TTS／字幕，合成頁面，接入既有本地影片專案。
- `guide.py`：源碼版的專用入口，不改原 CLI、WebUI 或 API 預設。

執行仍需專案原有 Python 依賴，以及現有 local video project 要求的 FFmpeg／FFprobe。這次修改沒有安裝依賴或執行任何程式；執行結果尚未確認。

## 已準備的正式內容

`guides/digimon-alysion-2026-12-01/episode.json` 是本篇實際攻略內容，不是測試或示例資料。包含 16 頁講稿及畫面內容，18 張已下載卡圖，原文保存在同目錄 `source.txt`。

卡圖按 AlysionCards 公開卡牌資料對應，來源頁與原始卡號保存在各素材欄位。原文的黑色 Zephagamon `BD03-07` 對應該資料庫的 `BD3-007`；原文未被改寫。卡圖是核心卡示意，不能當成原玩家完整牌組截圖。

## 由主代理執行

獲准製作實際影片後，由主代理在專案根目錄執行正式入口：

```powershell
python guide.py guides/digimon-alysion-2026-12-01/episode.json
```

只製作素材或圖文頁面時，可以分別使用 `--stage assets`、`--stage slides`。這些也是實際操作，本文不替使用者授權執行，更不授權附帶測試、掃描、建置或試跑。

輸出預設在 `storage/guides/<project_id>/`，可由 `--output` 指定當次正式作品的目錄。輸出包括：

- `final.mp4`、`subtitles.srt`、`cover.png`。
- `slides/`：逐頁圖片。
- `pages/`：逐頁配音、字幕與成片。
- `sources.json`：公開來源與卡圖對應，不輸出下載網址。
- `guide-result.json`：工作階段、失敗原因、可重用頁面及最終產物路徑。
- `project/`：沿用現有 local video project 的場景合成與產物重用。

同一頁的內容或相關圖片改變時會重新合成該頁。旁白或聲線改變時，該頁重新配音。既有配音的公開請求資料與本次相同時，沿用已保存的音訊及字幕；更換聲音供應商的模型或設定後，主代理使用 `--refresh-audio` 明確重製。背景音樂只在整片合成時加入，不在每頁重新淡出；本篇未指定 BGM。

SRT 合併使用最終場景影片的影格數與影格率決定每頁偏移，不平均分配全文時長。字幕沒有產生時會保留失敗狀態，不把缺字幕的結果報成完整成片。

現有 local video project 接收最多 100 個場景；更長的攻略由主代理按章節拆成多集，不刪內容或靜默截斷。此限制來自既有合成器，本入口未改其契約。

## 下一篇攻略

主代理讀取已定稿正文，準備一個新的攻略目錄、原文、episode JSON 和素材。沿用實際資料結構，不要求人類填 JSON。每頁的畫面、旁白與來源共用同份事實；卡號、數據口徑和適用條件保留。

專案技能在 `docs/skill/moneyprinter-guide-video/SKILL.md`。尚未安裝到個人全局技能目錄。

## 素材來源

本篇卡圖來源：AlysionCards（https://alysioncards.com）。卡牌圖片與數碼寶貝相關內容的權利屬 BANDAI；專案 MIT 程式授權不改變素材本身的權利歸屬。來源頁已逐張保存，沒有將卡圖標成專案自行創作的圖片。
