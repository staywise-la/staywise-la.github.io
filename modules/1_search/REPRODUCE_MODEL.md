# Full model source and team handoff

這裡包含目前 cross-encoder 模型的完整程式鏈：資料準備、初步搜尋、訓練、
對照實驗、評估、匯出與網站服務。房源資料、已完成的 AI 標註與模型權重
保留在團隊 Drive，不把資料硬寫進 Python 後提交到 GitHub。

## 只想先把模型跑起來

下載整個資料夾，放到專案對應位置：

| 團隊 Drive | 本機專案中的位置 |
|---|---|
| [serving_cross_encoder_v6](https://drive.google.com/drive/folders/1Mml7FT-I-EkUNLEFC5Le0Clh9hO0GC00) | `data/processed/search/serving_cross_encoder_v6/` |
| [minilm-local](https://drive.google.com/drive/folders/1vyFbny9OdYIH83neQVNuJjhTQnHvbKog) | `data/models/minilm-local/` |

第一個資料夾有 `manifest.json`、`catalog.json`、`retrieval.npz`、`cross_encoder.pt`。
第二個有十個檔案，包括 `1_Pooling/config.json`；請保留子資料夾。
Drive 把 `.pt`／`.npz` 顯示為 ZIP 是檔案格式辨識，請保留原檔名，不要把它們解壓縮。

依根目錄 CONTRIBUTING 安裝環境後：

```sh
python modules/1_search/serve_learned_search.py --bundle data/processed/search/serving_cross_encoder_v6 --base-model data/models/minilm-local
```

開啟 http://127.0.0.1:8765/app/#search 。完整使用方式與限制見
[LEARNED_SEARCH.md](LEARNED_SEARCH.md)。這是本機服務；GitHub Pages 不會自動執行 Python 模型。

## 程式分工

| 階段 | 程式 | 用途 |
|---|---|---|
| v3 資料與查詢 | `processed_retrieval.py`, `processed_queries.py` | 四季資料依房源／重複描述切分、MiniLM 表示、屬性分類器與基準評估 |
| 診斷 | `synthetic_contrasts.py` | 過去使用過的合成否定案例，不能當新獨立測試 |
| v4 泛化檢查 | `audit_retrieval_generalization.py` | 排除共用歷史房東、觀察到的業者字串及近似描述，重新訓練初步搜尋模型 |
| 標註候選 | `prepare_human_annotation.py` | 匯出打亂順序的候選，不自動冒充人工標註 |
| v5 學習排序 | `ai_evidence_reranker.py` | 105 筆 AI 標註的簡單學習排序器，供對照及產生特徵 |
| v6 候選準備 | `prepare_contrast_v6.py`, `supplement_parking_v6.py` | 分開訓練／驗證／測試的真實房源候選；保留停車候選補充紀錄 |
| v6 標註匯入 | `annotate_contrast_v6.py` | 從外部 `label_decisions.json` 匯入已完成的 AI 判斷，檢查逐字引文與配對 ID |
| v6 原實驗 | `train_contrast_v6.py`, `search_contrast_v6.py` | 建立 341 組訓練配對、訓練與多方法比較、歷史實驗搜尋 |
| 獨立模型入口 | `learned_search/`, `train_learned_search.py` | 模型定義、輸入檢查、獨立訓練、最終學習式排序 |
| 匯出／服務 | `export_learned_search.py`, `run_learned_search.py`, `serve_learned_search.py` | 產生四檔資料包、命令列搜尋與本機網站服務 |

舊版 v1/v2 的其他探索程式不是目前 v6 的執行依賴；網站預設仍是已整合的
cross-encoder，不因加入對照實驗程式而切換成簡單搜尋。

## 重現完整的歷史實驗

請使用新的專案副本或獨立 `DATA_DIR`，不要覆蓋已凍結的結果。
以下會重新訓練多個模型，比單純執行服務耗時。需要團隊 2026-11-24 整理的
整份 `data/processed/`（其中 listings、listing_attributes 使用相同四季版本），
以及上述 `minilm-local`。先安裝根目錄 core／ML requirements 和 `pip install -e .`。

1. 準備 v3 分區、文字表示與屬性模型：

```sh
python modules/1_search/processed_retrieval.py prepare
python modules/1_search/processed_retrieval.py encode
python modules/1_search/processed_retrieval.py train
python modules/1_search/processed_retrieval.py evaluate
python modules/1_search/audit_retrieval_generalization.py
```

2. 下載 [experiment_inputs_v6.zip](https://drive.google.com/file/d/1PfBWeYDk_PWR4DJX-PCr4HbFFBjNnO6l/view?usp=drivesdk)，
   解壓到 `data/processed/search/`（若設定 DATA_DIR，則放到該目錄下的 `processed/search/`）。
   會得到 `ai_evidence_v5/` 和 `contrast_v6/` 的固定輸入；不包含舊的 test_evaluation.json，
   因此不會覆蓋模型或評估輸出。附 `input_hashes.json` 可核對檔案。
   標註由 AI 產生，尚未經真人複核；資料並非新的未見測試。

3. 重建 v5 對照模型，然後重現 v6：

```sh
python modules/1_search/ai_evidence_reranker.py train
python modules/1_search/annotate_contrast_v6.py
python modules/1_search/train_contrast_v6.py
```

v6 在完成驗證選模後才讀取測試分數，並拒絕在已有 test_evaluation.json 的目錄
重跑。這是重現已知的歷史結果，不是重新獲得獨立測試證據。不同套件版本或硬體
可能產生些微數值差異；已測試版本見 LEARNED_SEARCH.md。

4. 匯出供網站使用的資料包（輸出目錄必須不存在）：

```sh
python modules/1_search/export_learned_search.py --source data/processed/search --base-model data/models/minilm-local --output data/processed/search/serving_cross_encoder_v6
```

若只想重新訓練最終分類器，可跳過前段的基準實驗，直接使用上面的固定訓練／驗證
JSON 與 `train_learned_search.py`；這不會重建初步搜尋索引。

## 自己建立下一輪資料

`prepare_human_annotation.py` 將盲評候選輸出至
`data/processed/search/generalization_v4/annotation_input/annotation_data.json`。
它只建立待標註資料；v5 使用的 `annotations.json` 是需另外完成的真實判斷工作。

v6 候選準備程式及停車補充程式只應在新的實驗目錄執行；已有凍結候選時會拒絕覆蓋。
`annotate_contrast_v6.py` 只驗證／匯入外部決策，不會重新判斷房源。若改變候選，
必須重新標註且保留新的獨立測試，不能沿用不相符的配對 ID。
模型訓練只讀取 query 和 provided_text，證據、理由與設施答案不進入 cross-encoder。

## 測試

```sh
pytest tests modules/1_search/test_processed_retrieval.py modules/1_search/test_generalization_audit.py modules/1_search/test_ai_evidence_reranker.py modules/1_search/test_contrast_v6.py -q
node --test tests/search_module.test.mjs
```

沒有歷史資料的乾淨 clone 會跳過需要該資料的三項檢查；其餘邏輯及介面測試不需權重下載。
已安裝完整歷史輸出時，這三項會檢查標註引文、分區、合成資料來源和留出評估完整性。
