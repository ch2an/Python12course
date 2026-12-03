import hmac
from collections import Counter
from datetime import date
from pathlib import Path

import streamlit as st

from app import format_semester, load_menu
from course_review_store import (
    CourseReviewStoreError,
    load_course_reviews_from_supabase,
    merge_course_reviews,
    moderate_course_review,
    secret_value,
    submit_course_review,
    supabase_credentials,
)
from course_review_ui import cached_course_reviews
from course_reviews import (
    filter_course_reviews,
    load_course_reviews,
    split_review_tags,
)


OPT_REVIEWS_URL = (
    "https://www.1111opt.com.tw/search-result/"
    "JTdCJTIydHlwZSUyMiUzQTAlMkMlMjJvcmRlciUyMiUzQSUyMi1tb2RpZnlfdGltZSUy"
    "MiUyQyUyMmNvbGxlZ2VfaWQlMjIlM0ExMDkzNTIzNiU3RA"
)


def course_review_label(course):
    return (
        str(course.get("course_name", "未提供"))
        + "｜"
        + str(course.get("teacher", "未提供"))
        + "｜"
        + format_semester(str(course.get("semester", "")))
        + "｜"
        + str(course.get("offering_id", ""))
    )


st.title("課程評價")
if st.session_state.get("course_review_notice"):
    st.success(st.session_state.pop("course_review_notice"))
with st.expander("資料來源與使用說明"):
    st.write(
        "課程資料由專案人工蒐集自 1111 OPT；重點摘要由 AI 整理，"
        "並非 OPT 評價原文。"
    )
    st.caption(
        "目前收錄的是五星課程節選，不代表所有課程或完整評價。"
        "每筆資料沒有原始頁面連結，請將摘要作為參考，不要當成完整評分。"
    )
    st.caption(
        "同學投稿需聲明曾修過該課並經管理者審核；目前不收集身分證明，"
        "因此審核不等同校方修課紀錄驗證。"
    )

credentials = None
store_error = ""
try:
    credentials = supabase_credentials(st.secrets)
except CourseReviewStoreError as error:
    store_error = str(error)

database_reviews = []
if credentials:
    try:
        database_reviews = cached_course_reviews(*credentials, "approved")
    except CourseReviewStoreError as error:
        store_error = str(error)

local_reviews, local_error = load_course_reviews(
    Path(__file__).resolve().parents[1] / "course_reviews.xlsx"
)
if local_error:
    st.error(local_error)
    local_reviews = []
for review in local_reviews:
    review["source"] = "legacy_opt_summary"
    review["status"] = "approved"
reviews = merge_course_reviews(database_reviews, local_reviews)

if not credentials:
    st.info(
        "尚未設定 Supabase 共用資料庫；目前只顯示本機已整理的評價，"
        "新增投稿與跨使用者同步需完成設定後才能使用。"
    )
if store_error:
    st.warning(
        "Supabase 評價暫時無法載入；目前顯示本機已整理的評價。"
        + store_error
    )

filter_columns = st.columns([2, 1])
with filter_columns[0]:
    search_text = st.text_input("搜尋課程、教師或關鍵字")
semesters = sorted(
    {review["semester"] for review in reviews},
    reverse=True,
)
with filter_columns[1]:
    selected_semester = st.selectbox("學期", ["全部"] + semesters)

filtered_reviews = filter_course_reviews(
    reviews,
    search_text,
    selected_semester,
)
popular_tags = Counter(
    tag
    for review in reviews
    for tag in split_review_tags(review["tags"])
).most_common(8)
popular_tag_options = [tag for tag, _ in popular_tags]
if popular_tag_options:
    selected_tags = st.pills(
        "熱門標籤（可複選；符合任一標籤即可）",
        ["#" + tag for tag in popular_tag_options],
        selection_mode="multi",
        key="course_review_popular_tags",
        width="stretch",
        wrap=True,
    )
    selected_tags = {tag.lstrip("#") for tag in selected_tags or []}
    if selected_tags:
        filtered_reviews = [
            review
            for review in filtered_reviews
            if selected_tags.intersection(split_review_tags(review["tags"]))
        ]

st.caption(
    "顯示 "
    + str(len(filtered_reviews))
    + " / "
    + str(len(reviews))
    + " 筆"
)
if filtered_reviews:
    for review in filtered_reviews:
        with st.container(border=True):
            header_columns = st.columns([3, 1])
            with header_columns[0]:
                st.markdown(
                    "**"
                    + review["course_name"]
                    + " — "
                    + review["teacher"]
                    + "**"
                )
            with header_columns[1]:
                st.caption(
                    review["semester"] + " | " + review["date"],
                    text_alignment="right",
                )
            if review.get("rating") is not None:
                st.badge("同學評分 " + str(review["rating"]) + " / 5", color="yellow")
            if review.get("source") == "student":
                st.badge("同學投稿・已審核", color="green")
            elif review.get("source") == "legacy_opt_summary":
                st.badge("AI 重點摘要", color="gray")
            st.write(review["summary"])
            tags = split_review_tags(review["tags"])
            if tags:
                with st.container(horizontal=True, wrap=True, gap="small"):
                    for tag in tags:
                        st.badge("#" + tag, color="gray")
else:
    st.info("找不到符合條件的資料，請試試其他關鍵字或學期。")

with st.expander("分享修課評價"):
    st.caption(
        "僅限曾修過該課的同學投稿；請勿填入姓名、學號或其他個人資料。"
        "投稿需經管理者審核，通過後才會公開並提供 AI 排課參考。"
    )
    if not credentials:
        st.info("Supabase 尚未設定完成，暫時無法接收或保存投稿。")
    else:
        course_data, course_error = load_menu(
            str(Path(__file__).resolve().parents[1] / "courses.json")
        )
        if course_error:
            st.error(course_error)
        else:
            offerings = {
                str(course.get("offering_id", "")): course
                for course in course_data
                if course.get("offering_id")
            }
            offering_ids = sorted(
                offerings,
                key=lambda offering_id: str(
                    offerings[offering_id].get("semester", "")
                ),
                reverse=True,
            )
            if not offering_ids:
                st.warning("目前沒有課程資料可供投稿。")
            else:
                with st.form("course_review_submission"):
                    selected_offering_id = st.selectbox(
                        "選擇修過的課程班別",
                        offering_ids,
                        format_func=lambda offering_id: course_review_label(
                            offerings[offering_id]
                        ),
                    )
                    rating = st.select_slider(
                        "整體星等",
                        options=[1, 2, 3, 4, 5],
                        value=4,
                        format_func=lambda value: str(value) + " 星",
                    )
                    review_text = st.text_area(
                        "修課心得",
                        max_chars=3000,
                        help="最多 3000 字；請勿包含個人資料。",
                    )
                    tags_text = st.text_input(
                        "標籤（可用空格或逗號分隔，最多 10 個）"
                    )
                    attests_taken = st.checkbox(
                        "我確認曾修過所選課程，並同意投稿經管理者審核後公開。"
                    )
                    submitted = st.form_submit_button(
                        "送出供管理者審核",
                        type="primary",
                    )
                if submitted:
                    selected_course = offerings.get(selected_offering_id)
                    if not selected_course:
                        st.error("所選課程資料無效，請重新選擇。")
                    else:
                        try:
                            submit_course_review(
                                *credentials,
                                {
                                    "course_id": selected_course.get("course_id"),
                                    "offering_id": selected_offering_id,
                                    "course_name": selected_course.get("course_name"),
                                    "teacher": selected_course.get("teacher"),
                                    "semester": selected_course.get("semester"),
                                    "review_date": date.today().isoformat(),
                                    "rating": rating,
                                    "review_text": review_text,
                                    "tags": tags_text,
                                    "attests_taken": attests_taken,
                                },
                            )
                        except (CourseReviewStoreError, ValueError) as error:
                            st.error("投稿未送出：" + str(error))
                        else:
                            st.session_state["course_review_notice"] = (
                                "投稿已送出，管理者審核通過後才會公開。"
                            )
                            cached_course_reviews.clear()
                            st.rerun()

with st.expander("管理者審核（待審投稿）"):
    if not credentials:
        st.info("Supabase 尚未設定完成，無法管理投稿。")
    else:
        admin_password = secret_value(st.secrets, "ADMIN_PASSWORD")
        if not admin_password:
            st.error("管理介面尚未設定 ADMIN_PASSWORD。")
        elif not st.session_state.get("course_review_admin_authenticated"):
            with st.form("course_review_admin_login"):
                entered_password = st.text_input(
                    "管理者密碼",
                    type="password",
                )
                login_submitted = st.form_submit_button("登入審核")
            if login_submitted:
                if hmac.compare_digest(entered_password, admin_password):
                    st.session_state["course_review_admin_authenticated"] = True
                    st.rerun()
                else:
                    st.error("管理者密碼不正確。")
        else:
            if st.button("登出管理者", key="course_review_admin_logout"):
                st.session_state["course_review_admin_authenticated"] = False
                st.rerun()
            try:
                pending_reviews = load_course_reviews_from_supabase(
                    *credentials,
                    "pending",
                )
            except CourseReviewStoreError as error:
                st.error("讀取待審投稿失敗：" + str(error))
            else:
                if not pending_reviews:
                    st.info("目前沒有待審投稿。")
                for review in pending_reviews:
                    review_id = review.get("id", "")
                    with st.container(border=True):
                        st.markdown(
                            "**"
                            + review["course_name"]
                            + " — "
                            + review["teacher"]
                            + "**"
                        )
                        st.caption(
                            review["semester"]
                            + " | "
                            + review["date"]
                            + " | "
                            + str(review.get("rating", "未評分"))
                            + " / 5"
                        )
                        st.write(review["summary"])
                        if review.get("tag_list"):
                            st.caption(
                                "標籤："
                                + "、".join(review["tag_list"])
                            )
                        st.caption(
                            "投稿者聲明曾修過此課："
                            + ("是" if review.get("attests_taken") else "否")
                        )
                        moderation_columns = st.columns(2)
                        if moderation_columns[0].button(
                            "通過",
                            key="course_review_approve_" + str(review_id),
                        ):
                            try:
                                moderate_course_review(
                                    *credentials,
                                    review_id,
                                    "approved",
                                )
                            except (CourseReviewStoreError, ValueError) as error:
                                st.error("審核未完成：" + str(error))
                            else:
                                cached_course_reviews.clear()
                                st.rerun()
                        if moderation_columns[1].button(
                            "退回",
                            key="course_review_reject_" + str(review_id),
                        ):
                            try:
                                moderate_course_review(
                                    *credentials,
                                    review_id,
                                    "rejected",
                                )
                            except (CourseReviewStoreError, ValueError) as error:
                                st.error("審核未完成：" + str(error))
                            else:
                                cached_course_reviews.clear()
                                st.rerun()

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
