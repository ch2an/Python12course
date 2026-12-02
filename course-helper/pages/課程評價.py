from pathlib import Path

import streamlit as st

from course_reviews import filter_course_reviews, load_course_reviews


OPT_REVIEWS_URL = (
    "https://www.1111opt.com.tw/search-result/"
    "JTdCJTIydHlwZSUyMiUzQTAlMkMlMjJvcmRlciUyMiUzQSUyMi1tb2RpZnlfdGltZSUy"
    "MiUyQyUyMmNvbGxlZ2VfaWQlMjIlM0ExMDkzNTIzNiU3RA"
)


st.title("課程評價")
st.caption(
    "課程資料由專案人工蒐集自 1111 OPT；重點摘要由 AI 整理，並非 OPT 評價原文。"
)
st.info(
    "目前收錄的是五星課程節選，不代表所有課程或完整評價。"
    "每筆資料沒有原始頁面連結，請將摘要作為參考，不要當成完整評分。"
)

reviews, error = load_course_reviews(
    Path(__file__).resolve().parents[1] / "course_reviews.xlsx"
)
if error:
    st.error(error)
else:
    st.caption("資料筆數：" + str(len(reviews)))

    search_text = st.text_input("搜尋課程、教師或關鍵字")
    semesters = sorted(
        {review["semester"] for review in reviews},
        reverse=True,
    )
    selected_semester = st.selectbox("學期", ["全部"] + semesters)

    filtered_reviews = filter_course_reviews(
        reviews,
        search_text,
        selected_semester,
    )

    st.caption("符合條件的資料：" + str(len(filtered_reviews)) + " 筆")
    if filtered_reviews:
        selected_index = st.selectbox(
            "選擇一筆課程評價",
            range(len(filtered_reviews)),
            format_func=lambda index: (
                filtered_reviews[index]["course_name"]
                + "｜"
                + filtered_reviews[index]["teacher"]
                + "｜"
                + filtered_reviews[index]["semester"]
            ),
        )
        review = filtered_reviews[selected_index]
        st.subheader(review["course_name"])
        st.caption(
            "授課教師：" + review["teacher"]
            + "｜學期：" + review["semester"]
            + "｜資料日期：" + review["date"]
        )
        st.markdown("#### 重點摘要")
        st.write(review["summary"])
        st.markdown("#### 標籤")
        st.write(review["tags"])
        st.caption("資料來源：OPT（人工蒐集）；重點摘要由 AI 整理；原始連結未提供。")
    else:
        st.info("找不到符合條件的資料，請試試其他關鍵字或學期。")

with st.expander("前往 OPT 網站查看其他課程評價"):
    st.link_button("前往 1111 OPT 搜尋課程評價", OPT_REVIEWS_URL)
    st.iframe(
        OPT_REVIEWS_URL,
        height=800,
    )
    st.caption(
        "開啟外部網站時，該網站可能會依自己的規則處理瀏覽資料；"
        "請以網站提供的內容和使用規範為準。"
    )
