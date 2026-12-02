# Supabase 課程評價設定

## 1. 建立資料表

1. 在 Supabase 建立專案。
2. 打開專案的 SQL Editor。
3. 貼上並執行 [`course_reviews_supabase.sql`](./course_reviews_supabase.sql) 的全部內容。

此資料表只允許 app server 以 `SUPABASE_KEY` 存取；SQL 未開放 `anon` 或 `authenticated` 角色直接讀寫。投稿預設為 `pending`，只有管理者核准的內容會公開或提供給 AI。

## 2. 設定本機 secrets

在 `.streamlit/secrets.toml` 設定以下項目：

```toml
SUPABASE_URL = "https://YOUR_PROJECT.supabase.co"
SUPABASE_KEY = "YOUR_SERVER_SIDE_SERVICE_ROLE_KEY"
ADMIN_PASSWORD = "請設定一組長且不重複使用的管理密碼"
```

`SUPABASE_KEY` 必須是伺服器端使用的 service-role key。絕不可放進前端、貼到聊天、提交 Git 或分享給投稿者。`ADMIN_PASSWORD` 也只放在 secrets。部署時請使用 HTTPS 並限制 app server 的存取。

## 3. 匯入目前的 Excel 評價摘要

先執行 dry run；只讀取 Excel 和課程 JSON，不會連線或寫入：

```bash
python3 import_course_reviews_to_supabase.py --dry-run
```

確認筆數後再執行匯入：

```bash
python3 import_course_reviews_to_supabase.py
```

也可以指定檔案：

```bash
python3 import_course_reviews_to_supabase.py \
  --excel course_reviews.xlsx \
  --courses courses.json \
  --secrets .streamlit/secrets.toml
```

匯入會將 Excel 的 AI 整理摘要標為 `legacy_opt_summary`，保留原日期、學期、教師與標籤；不會捏造星等或修課者身分。若課名與教師能唯一配對到課號，會一併寫入課號。`legacy_key` 用於略過重複匯入。執行前建議先下載 Supabase 資料表備份。

## 4. 投稿與審核流程

1. 同學在「課程評價」頁選擇課程，填寫星等、心得與標籤，並聲明曾修過該課。
2. 投稿會以 `pending` 狀態儲存，不會立即公開，也不會送給 AI。
3. 管理者在頁面展開「管理者審核」，輸入 `ADMIN_PASSWORD`，再核准或退回投稿。
4. 只有 `approved` 評價會顯示為已審核投稿，並提供 AI 排課作主觀參考。投稿者不需提供姓名或學號。

目前的聲明加人工審核不是校方修課紀錄驗證；若未來需要正式驗證，需再串接校園登入或其他可信的資格確認方式。

## 5. AI 排課與資料缺失時的行為

AI 只會取得已核准的心得、星等、標籤、學期和授課教師，不會取得投稿者身分。評價是主觀參考，不取代官方課程資訊。若未設定 Supabase 或讀取失敗，頁面會明確提示，AI 仍可使用本機既有整理摘要繼續規劃。
