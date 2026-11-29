import json
import os
from pathlib import Path
from typing import Dict, Iterable, List

import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
MENU_PATH = BASE_DIR / "menu.json"
ENV_PATH = BASE_DIR / ".env"


def get_openai_api_key():
    """優先讀取 Streamlit secrets；本機開發時再讀取 .env。"""
    try:
        api_key = st.secrets["OPENAI_API_KEY"]
        if api_key:
            return api_key
    except Exception:
        pass

    try:
        from dotenv import load_dotenv
    except ImportError:
        return ""

    load_dotenv(dotenv_path=ENV_PATH)
    return os.getenv("OPENAI_API_KEY", "")


def load_menu(file_path):
    """讀取課程 JSON；讀檔或格式錯誤時回傳清楚的錯誤訊息。"""
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            courses = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("無法讀取課程資料：{0}".format(error))

    if not isinstance(courses, list):
        raise ValueError("課程資料格式錯誤：最外層必須是 JSON 陣列")

    for course in courses:
        if not isinstance(course, dict):
            raise ValueError("課程資料格式錯誤：陣列中的每筆資料都必須是物件")
        if "offering_id" not in course:
            raise ValueError("課程資料格式錯誤：缺少 offering_id")

    return courses


def search_courses(courses, keyword):
    """依課名或教師姓名搜尋課程；關鍵字空白時回傳全部課程。"""
    keyword = keyword.strip()
    if keyword == "":
        return list(courses)

    keyword = keyword.lower()
    result = []
    for course in courses:
        course_name = str(course.get("course_name", "")).lower()
        teacher = str(course.get("teacher", "")).lower()
        if keyword in course_name or keyword in teacher:
            result.append(course)
    return result


def filter_courses(courses, filters):
    """依使用者明確選取的條件篩選課程。"""
    result = list(courses)

    required = filters.get("is_required")
    if required is not None:
        result = [
            course
            for course in result
            if course.get("is_required") is not None
            and course.get("is_required") == required
        ]

    credits = filters.get("credits")
    if credits is not None:
        result = [
            course
            for course in result
            if course.get("credits") is not None
            and course.get("credits") == credits
        ]

    teacher = str(filters.get("teacher", "")).strip()
    if teacher:
        result = [
            course
            for course in result
            if teacher.lower() in str(course.get("teacher", "")).lower()
        ]

    days = filters.get("days", [])
    if days:
        filtered = []
        for course in result:
            meeting_times = course.get("meeting_times", [])
            course_days = [
                meeting.get("day")
                for meeting in meeting_times
                if isinstance(meeting, dict)
            ]
            if any(day in course_days for day in days):
                filtered.append(course)
        result = filtered

    return result


def compare_courses(courses, selected_offering_ids):
    """依 opening_id（實際欄位為 offering_id）取得課程，供介面並排顯示。"""
    selected = set(selected_offering_ids)
    return [
        course
        for course in courses
        if course.get("offering_id") in selected
    ]


def field_with_source(course, field_name):
    """取得欄位值；欄位缺漏時回傳「未提供」。"""
    value = course.get(field_name)
    if value is None or value == "" or value == []:
        return "未提供"
    return value


def summarize_comparison(selected_courses):
    """使用選定課程的欄位產生 AI 摘要；失敗時回傳錯誤訊息。"""
    try:
        import openai
    except ImportError:
        return None, "未安裝 openai 套件，AI 摘要目前無法使用。"

    api_key = get_openai_api_key()

    if not api_key:
        return None, "尚未設定 OPENAI_API_KEY，AI 摘要目前無法使用。"

    allowed_fields = [
        "course_name",
        "department",
        "target_year",
        "section",
        "credits",
        "is_required",
        "teacher",
        "meeting_times",
        "grading",
        "teaching_style",
        "tags",
        "difficulty",
        "workload",
        "language",
        "course_goals",
        "reviews",
        "sources",
    ]
    selected_data = []
    for course in selected_courses:
        selected_data.append(
            {field: course.get(field, "未提供") for field in allowed_fields}
        )

    prompt = (
        "請只根據以下 JSON 課程資料，以繁體中文做簡短的並列比較摘要。"
        "可以比較共同欄位與明顯差異，不可新增未出現在資料中的課程、教師、"
        "評價、教學風格或來源。資料不足時請直接說明無法比較。"
        "請條列指出：課名、教師、必選修、學分、時間、評分方式、教學風格、語言、"
        "課程目標、程度與負擔標記的差異。所有示範標記都是虛構資料，不代表真實課程。\n\n"
        + json.dumps(selected_data, ensure_ascii=False)
    )

    try:
        client = openai.OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "你是簡潔、保守的課程比較助理。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        summary = response.choices[0].message.content
        if not summary:
            return None, "AI 服務沒有回傳摘要。"
        return summary, None
    except Exception as error:
        return None, "AI 摘要呼叫失敗：{0}".format(error)


def build_chat_course_data(courses):
    """只保留允許傳給 AI 的課程欄位。"""
    allowed_fields = [
        "offering_id",
        "course_name",
        "department",
        "target_year",
        "section",
        "credits",
        "is_required",
        "teacher",
        "meeting_times",
        "grading",
        "teaching_style",
        "tags",
        "difficulty",
        "workload",
        "language",
        "course_goals",
        "reviews",
        "sources",
    ]
    return [
        {field: course.get(field, "未提供") for field in allowed_fields}
        for course in courses
    ]


def chat_with_courses(courses, chat_messages):
    """根據課程資料回答使用者問題；不允許 AI 使用資料以外的課程資訊。"""
    try:
        import openai
    except ImportError:
        return None, "未安裝 openai 套件，AI 對話目前無法使用。"

    api_key = get_openai_api_key()

    if not api_key:
        return None, "尚未設定 OPENAI_API_KEY，AI 對話目前無法使用。"

    course_data = build_chat_course_data(courses)
    system_prompt = (
        "你是簡潔、保守的課程助理，只能使用以下 JSON 課程資料回答。"
        "不可編造課程、教師、學分、時間、評價、教學風格或來源。"
        "只能根據資料中明確寫出的語言、課程目標、標籤、程度與負擔回答偏好問題；"
        "不得只憑學分或課名推測課程輕鬆或困難。"
        "若資料不足或無法從資料中確認，請直接說明無法判斷。"
        "回答可以介紹或比較資料中已存在的課程；不要把虛構示範資料說成真實課程。"
        "若使用者需求涉及星期、學分或必選修，請明確指出仍需回到課程資料核對。\n\n"
        + json.dumps(course_data, ensure_ascii=False)
    )

    recent_messages = chat_messages[-8:]
    messages = [{"role": "system", "content": system_prompt}] + recent_messages

    try:
        client = openai.OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.2,
        )
        answer = response.choices[0].message.content
        if not answer:
            return None, "AI 服務沒有回傳回答。"
        return answer, None
    except Exception as error:
        return None, "AI 對話呼叫失敗：{0}".format(error)


def format_meeting_times(course):
    """把上課時段轉成容易閱讀的文字。"""
    meeting_times = course.get("meeting_times", [])
    if not meeting_times:
        return "未提供"

    formatted = []
    for meeting in meeting_times:
        if not isinstance(meeting, dict):
            continue
        day = meeting.get("day", "")
        start = meeting.get("start", "")
        end = meeting.get("end", "")
        if day and start and end:
            formatted.append("{0} {1}-{2}".format(day, start, end))
    return "；".join(formatted) if formatted else "未提供"


def display_sources(sources):
    """顯示課程資料的來源資訊。"""
    if not sources:
        st.write("未提供")
        return

    for source in sources:
        if not isinstance(source, dict):
            continue
        name = source.get("name", "未提供")
        url = source.get("url", "")
        fields = source.get("fields", [])
        checked_at = source.get("checked_at", "未提供")
        note = source.get("note", "")

        if url:
            st.markdown("- [{0}]({1})".format(name, url))
        else:
            st.write("- {0}".format(name))
        st.caption(
            "支持欄位：{0}；查核日期：{1}".format(
                "、".join(fields) if fields else "未提供",
                checked_at,
            )
        )
        if note:
            st.caption("備註：{0}".format(note))


def main():
    st.set_page_config(page_title="選課助手 MVP", page_icon="📚", layout="wide")
    st.title("選課助手 MVP")
    st.caption("示範資料工具：不替代學校選課系統，也不自動檢查衝堂")

    try:
        courses = load_menu(MENU_PATH)
    except ValueError as error:
        st.error(str(error))
        st.stop()

    st.subheader("1. 搜尋課程")
    keyword = st.text_input("輸入課名或教師關鍵字", "")
    searched_courses = search_courses(courses, keyword)

    st.subheader("2. 篩選課程")
    filter_column1, filter_column2, filter_column3 = st.columns(3)
    with filter_column1:
        required_choice = st.selectbox(
            "必選修",
            ["不限制", "必修", "選修"],
        )
    with filter_column2:
        credit_values = sorted(
            {
                course["credits"]
                for course in courses
                if isinstance(course.get("credits"), int)
            }
        )
        credits_choice = st.selectbox(
            "學分",
            ["不限制"] + [str(value) for value in credit_values],
        )
    with filter_column3:
        teacher_choice = st.text_input("教師篩選", "")

    days_choice = st.multiselect(
        "上課日（只要符合其中一天即可）",
        ["一", "二", "三", "四", "五", "六", "日"],
    )

    required = None
    if required_choice == "必修":
        required = True
    elif required_choice == "選修":
        required = False

    credits = None
    if credits_choice != "不限制":
        credits = int(credits_choice)

    filtered_courses = filter_courses(
        searched_courses,
        {
            "is_required": required,
            "credits": credits,
            "teacher": teacher_choice,
            "days": days_choice,
        },
    )

    st.write("符合條件：共 {0} 筆開課班別".format(len(filtered_courses)))

    if not filtered_courses:
        st.info("目前沒有符合條件的課程。請清除篩選或換一個關鍵字。")
        st.stop()

    st.subheader("3. 說明與課程詳情")
    course_options = {
        "{0}｜{1}｜教師：{2}".format(
            course.get("course_name", "未提供"),
            course.get("section", "未提供"),
            course.get("teacher", "未提供"),
        ): course["offering_id"]
        for course in filtered_courses
    }
    selected_labels = st.multiselect(
        "選擇要並排比較的課程",
        list(course_options.keys()),
    )

    if selected_labels:
        selected_ids = [course_options[label] for label in selected_labels]
        selected_courses = compare_courses(filtered_courses, selected_ids)
    else:
        selected_courses = []

    detail_courses = filtered_courses[:]
    if selected_courses:
        detail_courses = selected_courses

    for course in detail_courses:
        with st.expander(
            "{0}｜{1}".format(
                field_with_source(course, "course_name"),
                field_with_source(course, "section"),
            ),
            expanded=len(detail_courses) == 1,
        ):
            detail_columns = st.columns(2)
            with detail_columns[0]:
                st.write("課程名稱：", field_with_source(course, "course_name"))
                st.write("開課系所：", field_with_source(course, "department"))
                st.write("適用年級：", field_with_source(course, "target_year"))
                st.write("班別：", field_with_source(course, "section"))
                st.write("學分：", field_with_source(course, "credits"))
                required_value = course.get("is_required")
                if required_value is True:
                    st.write("必選修：必修")
                elif required_value is False:
                    st.write("必選修：選修")
                else:
                    st.write("必選修：未提供")
                st.write("教師：", field_with_source(course, "teacher"))
            with detail_columns[1]:
                st.write("上課時間：", format_meeting_times(course))
                st.write("評分方式：", field_with_source(course, "grading"))
                st.write("教學風格：", field_with_source(course, "teaching_style"))
                st.write("課程目標：", field_with_source(course, "course_goals"))
                st.write("授課語言：", field_with_source(course, "language"))
                st.write("程度：", field_with_source(course, "difficulty"))
                st.write("課程負擔：", field_with_source(course, "workload"))
                tags = course.get("tags", [])
                st.write("課程標籤：", "、".join(tags) if tags else "未提供")

            st.write("修課心得摘要：")
            reviews = course.get("reviews", [])
            if reviews:
                for review in reviews:
                    st.write("- " + str(review))
            else:
                st.write("未提供")

            st.write("資料來源：")
            display_sources(course.get("sources", []))

    st.subheader("4. 並排比較")
    if len(selected_courses) < 1:
        st.info("請在上方選擇至少一門課，畫面將並排顯示選中的課程。")
    else:
        comparison_fields = [
            ("課程名稱", "course_name"),
            ("教師", "teacher"),
            ("必選修", "is_required"),
            ("學分", "credits"),
            ("上課時間", "meeting_times"),
            ("評分方式", "grading"),
            ("教學風格", "teaching_style"),
            ("課程目標", "course_goals"),
            ("授課語言", "language"),
            ("程度", "difficulty"),
            ("課程負擔", "workload"),
            ("課程標籤", "tags"),
            ("修課心得", "reviews"),
        ]

        comparison_columns = st.columns(len(selected_courses))
        for index, course in enumerate(selected_courses):
            with comparison_columns[index]:
                st.markdown("**{0}**".format(field_with_source(course, "course_name")))
                for label, field_name in comparison_fields:
                    if field_name == "is_required":
                        value = course.get(field_name)
                        if value is True:
                            display_value = "必修"
                        elif value is False:
                            display_value = "選修"
                        else:
                            display_value = "未提供"
                    elif field_name == "meeting_times":
                        display_value = format_meeting_times(course)
                    elif field_name == "reviews":
                        reviews = course.get(field_name, [])
                        display_value = (
                            "；".join(str(review) for review in reviews)
                            if reviews
                            else "未提供"
                        )
                    elif field_name == "tags":
                        tags = course.get(field_name, [])
                        display_value = "、".join(tags) if tags else "未提供"
                    else:
                        display_value = field_with_source(course, field_name)

                    st.write("{0}：{1}".format(label, display_value))

                st.write("資料來源：")
                display_sources(course.get("sources", []))

    st.subheader("5. AI 比較摘要")
    if len(selected_courses) < 1:
        st.info("請先在上方選擇至少一門課，再產生比較摘要。")
    elif st.button("整理差異"):
        with st.spinner("正在產生摘要..."):
            summary, error = summarize_comparison(selected_courses)
        if error:
            st.error(error)
        else:
            st.success("以下摘要由 AI 依已選課程資料產生")
            st.write(summary)

    st.subheader("6. 與 AI 聊天")
    st.caption("AI 只能依 menu.json 中的課程資料回答，不能當成正式選課資訊。")

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    for message in st.session_state.chat_messages:
        role = message["role"]
        if role not in ("user", "assistant"):
            continue
        with st.chat_message(role):
            st.write(message["content"])

    user_message = st.chat_input("請輸入課程問題，例如：哪門課適合語言練習？")
    if user_message:
        user_message = user_message.strip()
        if not user_message:
            st.info("請輸入一個課程問題。")
        else:
            st.session_state.chat_messages.append(
                {"role": "user", "content": user_message}
            )
            with st.spinner("正在查詢課程資料..."):
                answer, error = chat_with_courses(
                    courses,
                    st.session_state.chat_messages,
                )
            if error:
                st.error(error)
            else:
                st.session_state.chat_messages.append(
                    {"role": "assistant", "content": answer}
                )
                st.session_state.chat_messages = st.session_state.chat_messages[-8:]
                st.rerun()


if __name__ == "__main__":
    main()
