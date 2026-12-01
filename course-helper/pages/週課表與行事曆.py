import importlib

import streamlit as st

import app

importlib.reload(app)

from app import (
    courses_for_semester,
    format_semester,
    load_curriculum,
    load_menu,
    show_week_calendar,
)


st.title("週課表與行事曆")
st.caption("查看每週課程與繳交期限、調整課程顏色，並下載課表照片。")

courses, course_error = load_menu("courses.json")
if course_error:
    st.error(course_error)
    st.stop()
if not courses:
    st.warning("目前沒有課程資料，請先準備 courses.json。")
    st.stop()

semester_options = sorted(
    set(str(course.get("semester", "未提供")) for course in courses)
)
if st.session_state.get("planner_semester") not in semester_options:
    st.session_state["planner_semester"] = semester_options[-1]
selected_semester = st.selectbox(
    "選擇課程學期",
    semester_options,
    format_func=format_semester,
    key="planner_semester",
)

curriculum_data, curriculum_error = load_curriculum("curriculum.json")
if curriculum_error:
    st.warning(curriculum_error)
show_week_calendar(
    courses_for_semester(courses, selected_semester),
    selected_semester,
    curriculum_data,
)
