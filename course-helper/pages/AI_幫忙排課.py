import hashlib
import json
import re
from pathlib import Path

import requests
import streamlit as st

from curriculum_sources import (
    courses_for_ai_schedule,
    course_ids_from_curriculum_text,
    curriculum_departments,
    curriculum_groups_for_department,
    fetch_curriculum_pdf_bytes,
    fetch_curriculum_pdf_text,
    load_curriculum_sources,
    selected_curriculum_sources,
)
from app import (
    UNDERGRADUATE_YEAR_OPTIONS,
    DAY_NAMES,
    add_schedule_plan_to_week,
    apply_schedule_plan,
    applicable_course_groups,
    build_credit_shortfall_options,
    candidate_course_credit_summary,
    chat_schedule,
    completed_course_ids_from_profile,
    courses_for_curriculum_recommendation,
    courses_for_recommendation,
    courses_for_schedule_constraints,
    courses_for_semester,
    course_id_matches,
    course_category_labels,
    departments_for_selection,
    generate_schedule_draft,
    find_curriculum,
    format_course_restrictions,
    format_course_time,
    format_preferred_time_slots,
    format_semester,
    general_education_category_label,
    get_course_categories,
    hourly_time_slots,
    load_curriculum,
    load_menu,
    load_schedule,
    next_guided_planning_question,
    recommend_schedules,
    record_guided_planning_answer,
    required_course_preference_conflicts,
    required_course_ids_from_profile,
    schedule_plan_conflicts,
    schedule_plan_week_grid,
    save_schedule,
    show_course_details,
    show_week_calendar,
    verified_teacher_gmail,
)
from course_workspace import (
    load_course_workspace,
    load_user_profile,
    save_course_workspace,
    save_user_profile,
)
from course_review_store import (
    CourseReviewStoreError,
    attach_approved_reviews_to_courses,
    merge_course_reviews,
    supabase_credentials,
)
from course_review_ui import cached_course_reviews
from course_reviews import load_course_reviews
from graduation_progress import (
    calculate_graduation_progress,
    is_interest_physical_education,
    load_ncu_rules,
    minimum_semester_credits,
)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_curriculum_pdf_text(url):
    return fetch_curriculum_pdf_text(url)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_curriculum_pdf_bytes(url):
    return fetch_curriculum_pdf_bytes(url)





def department_selection_label(department):
    if not department:
        return "請選擇系所或不指定"
    aliases = {
        "資訊工程學系": "資工系",
        "電機工程學系": "電機系",
    }
    alias = aliases.get(department)
    return department + "（" + alias + "）" if alias else department


def show_required_preference_conflicts(
    courses,
    required_course_ids,
    preferred_time_slots,
):
    conflicts = required_course_preference_conflicts(
        courses,
        required_course_ids,
        preferred_time_slots,
    )
    if not conflicts:
        return

    st.warning(
        "以下必修課班別與你偏好的時段重疊。偏好時段是排序參考，"
        "不會自動排除必修；若該時段不能上課，請改填「不能上課的時間」。",
        title="必修課與偏好時段衝突",
    )
    for conflict in conflicts:
        course = conflict["course"]
        st.markdown(
            "**"
            + str(course.get("course_id", "未提供"))
            + "｜"
            + str(course.get("course_name", "未提供"))
            + "｜班別 "
            + str(course.get("section", "未提供"))
            + "**"
        )
        st.write(
            "教師："
            + str(course.get("teacher", "未提供"))
            + "；學分："
            + str(course.get("credits", "未提供"))
        )
        st.write("上課時間：" + format_course_time(course))
        st.write(
            "重疊的偏好時段："
            + "、".join(conflict["preferred_time_slots"])
        )
        st.write("選課限制：" + format_course_restrictions(course))


st.title("AI 幫忙排課")
if st.session_state.get("planner_confirmation_notice"):
    st.success(st.session_state.pop("planner_confirmation_notice"))
st.caption(
    "AI 會一次確認一個條件；資料齊全後自動產生可調整的表格式課表，"
    "確認後加入週課表與行事曆。"
)

courses, error = load_menu("courses.json")
if error:
    st.error(error)
    st.stop()
curriculum_data, curriculum_error = load_curriculum("curriculum.json")
curriculum_source_data, curriculum_source_error = load_curriculum_sources(
    "curriculum_sources.json"
)
ncu_rules, ncu_rules_error = load_ncu_rules("ncu_rules.json")
if curriculum_source_error:
    st.error(curriculum_source_error)
    st.stop()
if ncu_rules_error:
    st.error(ncu_rules_error)
    st.stop()
if not courses:
    st.warning("目前 courses.json 沒有課程資料，請先執行 python scrape_demo.py。")
    st.stop()

local_reviews, local_reviews_error = load_course_reviews(
    Path(__file__).resolve().parents[1] / "course_reviews.xlsx"
)
if local_reviews_error:
    st.warning("本機整理評價無法載入：" + local_reviews_error)
    local_reviews = []
for review in local_reviews:
    review["source"] = "legacy_opt_summary"
    review["status"] = "approved"
review_context = list(local_reviews)
review_context_notice = ""
try:
    review_credentials = supabase_credentials(st.secrets)
except CourseReviewStoreError as error:
    review_credentials = None
    review_context_notice = str(error)
if review_credentials:
    try:
        approved_reviews = cached_course_reviews(
            *review_credentials,
            "approved",
        )
    except CourseReviewStoreError as error:
        review_context_notice = (
            "Supabase 評價暫時無法載入；AI 將只參考本機既有整理評價。"
            + str(error)
        )
    else:
        review_context = merge_course_reviews(approved_reviews, local_reviews)
else:
    review_context_notice = (
        "尚未設定 Supabase；AI 目前只參考本機既有整理評價，"
        "尚無其他同學的投稿評價。"
    )
if review_context_notice:
    st.info(review_context_notice)

semester_options = sorted(
    set(str(course.get("semester", "未提供")) for course in courses)
)
selected_semester = st.selectbox(
    "選擇課程學期",
    semester_options,
    index=len(semester_options) - 1,
    format_func=format_semester,
    key="planner_semester",
)
term_courses = courses_for_semester(courses, selected_semester)
departments = departments_for_selection(term_courses)
for source_department in curriculum_departments(curriculum_source_data):
    if source_department not in departments:
        departments.append(source_department)
category_map = get_course_categories(curriculum_data)
general_education_course_ids = {
    course_id
    for category in curriculum_data.get("general_education_categories", [])
    for course_id in category.get("course_ids", [])
}
workspace_path = Path("course_workspace.json")
workspace, workspace_error = load_course_workspace(workspace_path)
if workspace_error:
    st.sidebar.error(workspace_error)
    st.stop()
if "schedule_events" not in st.session_state:
    load_schedule()
profile_data, profile_error = load_user_profile("course_profile.json")
if profile_error:
    st.error(profile_error)
    st.stop()
saved_department = profile_data.get("department", "")
if saved_department and saved_department not in departments:
    departments.append(saved_department)

profile_defaults = {
    "planner_department": profile_data.get("department", ""),
    "planner_group": profile_data.get("department_group", ""),
    "planner_grade": profile_data.get("grade", ""),
    "planner_required_courses": profile_data.get("department_requirements", ""),
    "planner_completed_courses": profile_data.get("completed_courses", ""),
    "planner_target_credits": profile_data.get("target_credits", 0),
    "planner_maximum_credits": profile_data.get("maximum_credits", 0),
    "planner_double_major_extra_credits": profile_data.get(
        "double_major_extra_credits",
        ncu_rules["graduation_credits"]["default_double_major_extra_credits"],
    ),
    "planner_completed_total_credits": profile_data.get(
        "completed_total_credits",
        0,
    ),
    "planner_completed_major_credits": profile_data.get(
        "completed_major_credits",
        0,
    ),
    "planner_completed_chinese_credits": profile_data.get(
        "completed_chinese_credits",
        0,
    ),
    "planner_completed_foreign_language_credits": profile_data.get(
        "completed_foreign_language_credits",
        0,
    ),
    "planner_completed_general_education_credits": profile_data.get(
        "completed_general_education_credits",
        0,
    ),
    "planner_completed_freshman_pe_semesters": profile_data.get(
        "completed_freshman_pe_semesters",
        0,
    ),
    "planner_completed_interest_pe_names": profile_data.get(
        "completed_interest_pe_names",
        "",
    ),
    "planner_completed_service_learning_course_ids": profile_data.get(
        "completed_service_learning_course_ids",
        "",
    ),
    "planner_unavailable_times": profile_data.get("unavailable_times", ""),
    "planner_workload": profile_data.get("workload", "未指定"),
    "planner_interests": profile_data.get("interests", ""),
    "planner_transfer_student": profile_data.get("transfer_student", False),
    "planner_campus_bachelor": profile_data.get("campus_bachelor", False),
    "preferred_days": profile_data.get("preferred_days", []),
    "preferred_time_slots": profile_data.get("preferred_time_slots", []),
}
profile_signature = json.dumps(profile_data, ensure_ascii=False, sort_keys=True)
profile_changed = (
    st.session_state.get("_planner_profile_signature") != profile_signature
)
for key, value in profile_defaults.items():
    if profile_changed or key not in st.session_state:
        st.session_state[key] = value
st.session_state["_planner_profile_signature"] = profile_signature
for key in [
    "planner_target_credits",
    "planner_maximum_credits",
    "planner_double_major_extra_credits",
    "planner_completed_total_credits",
    "planner_completed_major_credits",
    "planner_completed_chinese_credits",
    "planner_completed_foreign_language_credits",
    "planner_completed_general_education_credits",
    "planner_completed_freshman_pe_semesters",
]:
    if not isinstance(st.session_state[key], int):
        st.session_state[key] = 0
    st.session_state[key] = max(st.session_state[key], 0)
st.session_state["planner_double_major_extra_credits"] = min(
    st.session_state["planner_double_major_extra_credits"],
    128,
)
for key in [
    "planner_completed_total_credits",
    "planner_completed_major_credits",
]:
    st.session_state[key] = min(st.session_state[key], 300)
for key in [
    "planner_completed_chinese_credits",
    "planner_completed_foreign_language_credits",
    "planner_completed_general_education_credits",
]:
    st.session_state[key] = min(st.session_state[key], 128)
st.session_state["planner_completed_freshman_pe_semesters"] = min(
    st.session_state["planner_completed_freshman_pe_semesters"],
    ncu_rules["requirements"]["physical_education"]["freshman_semesters"],
)
st.session_state["planner_target_credits"] = min(
    st.session_state["planner_target_credits"],
    30,
)
st.session_state["planner_maximum_credits"] = min(
    st.session_state["planner_maximum_credits"],
    30,
)
if st.session_state["planner_department"] not in [""] + departments:
    st.session_state["planner_department"] = ""
if not isinstance(st.session_state["planner_group"], str):
    st.session_state["planner_group"] = ""
for key in ["planner_transfer_student", "planner_campus_bachelor"]:
    if not isinstance(st.session_state[key], bool):
        st.session_state[key] = False
if st.session_state["planner_grade"] not in [""] + UNDERGRADUATE_YEAR_OPTIONS:
    st.session_state["planner_grade"] = ""
if st.session_state["planner_workload"] not in ["未指定", "輕量", "中等", "挑戰"]:
    st.session_state["planner_workload"] = "未指定"
valid_days = ["一", "二", "三", "四", "五", "六", "日"]
valid_time_slots = {
    day + "|" + str(start)
    for day in valid_days
    for start in hourly_time_slots()
}
st.session_state["preferred_days"] = [
    day for day in st.session_state["preferred_days"] if day in valid_days
]
st.session_state["preferred_time_slots"] = [
    slot
    for slot in st.session_state["preferred_time_slots"]
    if slot in valid_time_slots
]


def workspace_course_key(course):
    return selected_semester + "::" + str(course.get("offering_id", ""))


course_by_workspace_key = {
    workspace_course_key(course): course for course in term_courses
}
confirmed_course_keys = [
    key for key in workspace["confirmed"] if key in course_by_workspace_key
]

with st.sidebar:
    st.header("工作欄｜已確定課程")
    available_to_confirm = [
        course
        for course in term_courses
        if workspace_course_key(course) not in workspace["confirmed"]
    ]
    course_options = {
        workspace_course_key(course): (
            str(course.get("course_name", "未提供"))
            + "｜"
            + str(course.get("section", "未提供"))
        )
        for course in available_to_confirm
    }
    selected_to_confirm = st.selectbox(
        "加入已確定課程",
        [""] + list(course_options),
        format_func=lambda key: course_options.get(key, "選擇課程班別"),
        key="workspace_course_to_add",
        disabled=not course_options,
    )
    if st.button(
        "加入工作欄",
        key="workspace_add_course",
        disabled=not selected_to_confirm,
    ):
        workspace["confirmed"].append(selected_to_confirm)
        workspace["notes"].setdefault(
            selected_to_confirm,
            {"text": "", "attachments": [], "todos": []},
        )
        save_error = save_course_workspace(workspace, workspace_path)
        if save_error:
            st.error(save_error)
        else:
            st.rerun()

    st.caption("每堂課的筆記與待辦在獨立頁面管理；資料只儲存在本機。")
    if not confirmed_course_keys:
        st.info("加入確定要修的課程後，即可開啟該課程的筆記與待辦。")

    for confirmed_key in confirmed_course_keys:
        course = course_by_workspace_key[confirmed_key]
        course_label = (
            str(course.get("course_name", "未提供"))
            + "｜"
            + str(course.get("section", "未提供"))
        )
        widget_id = hashlib.sha256(confirmed_key.encode("utf-8")).hexdigest()[:12]
        st.markdown("**" + course_label + "**")
        st.caption(
            str(course.get("teacher", "未提供"))
            + "｜"
            + format_course_time(course)
        )
        if st.button(
            "開啟筆記與待辦",
            key="course_workspace_open_" + widget_id,
        ):
            st.session_state["workspace_selected_course"] = confirmed_key
            st.switch_page("pages/課程筆記與待辦.py")
        if st.button(
            "從工作欄移除",
            key="course_note_remove_" + widget_id,
        ):
            workspace["confirmed"].remove(confirmed_key)
            save_error = save_course_workspace(workspace, workspace_path)
            if save_error:
                st.error(save_error)
            else:
                st.rerun()

if curriculum_error:
    st.warning(curriculum_error)

st.markdown("## 設定你的選課條件")
profile_columns = st.columns(3)
with profile_columns[0]:
    department = st.selectbox(
        "系所或學位學程",
        [""] + departments,
        format_func=department_selection_label,
        key="planner_department",
    )
    department_groups = curriculum_groups_for_department(
        curriculum_source_data,
        department,
    )
    if st.session_state["planner_group"] not in [""] + department_groups:
        st.session_state["planner_group"] = ""
    if department_groups:
        department_group = st.selectbox(
            "系組或專長領域",
            [""] + department_groups,
            format_func=lambda value: value or "請選擇組別",
            key="planner_group",
        )
    else:
        department_group = ""
        st.session_state["planner_group"] = ""
    grade = st.selectbox(
        "年級",
        [""] + UNDERGRADUATE_YEAR_OPTIONS,
        format_func=lambda value: value or "請選擇年級（可留空）",
        key="planner_grade",
    )
    minimum_credit_floor = minimum_semester_credits(
        grade or UNDERGRADUATE_YEAR_OPTIONS[0],
        ncu_rules,
    )
    if st.session_state["planner_target_credits"] < minimum_credit_floor:
        st.session_state["planner_target_credits"] = minimum_credit_floor
    required_courses = st.text_input(
        "系級或畢業必修（可用逗號分隔）",
        key="planner_required_courses",
    )
with profile_columns[1]:
    completed_courses = st.text_input(
        "已修課程（可用逗號分隔）",
        key="planner_completed_courses",
    )
    target_credits = st.number_input(
        "本學期想修學分",
        min_value=minimum_credit_floor,
        max_value=30,
        step=1,
        key="planner_target_credits",
        help=(
            "校定每學期至少 "
            + str(minimum_credit_floor)
            + " 學分；大四下限為 9 學分，其餘年級為 16 學分。"
        ),
    )
    maximum_credits = st.number_input(
        "可接受學分上限",
        min_value=0,
        max_value=30,
        step=1,
        key="planner_maximum_credits",
    )
with profile_columns[2]:
    unavailable_times = st.text_area(
        "不能上課的時間",
        key="planner_unavailable_times",
    )
    workload = st.selectbox(
        "想要的課業負荷",
        ["未指定", "輕量", "中等", "挑戰"],
        key="planner_workload",
    )
    transfer_student = st.checkbox(
        "我曾轉系、轉組或轉學程",
        key="planner_transfer_student",
    )
    campus_bachelor = st.checkbox(
        "我正在修讀校學士學位",
        key="planner_campus_bachelor",
    )
    preferred_days = st.session_state.get("preferred_days", [])
    preferred_time_slots = st.session_state.get("preferred_time_slots", [])
    st.caption(
        "偏好上課日與時段可在「週課表與行事曆」頁選取。"
    )
    st.write(
        "目前偏好上課日："
        + ("、".join(preferred_days) if preferred_days else "未指定")
    )
    formatted_preferred_time_slots = format_preferred_time_slots(
        preferred_time_slots
    )
    st.write(
        "目前偏好時段："
        + (
            "、".join(formatted_preferred_time_slots)
            if formatted_preferred_time_slots
            else "未指定"
        )
    )

with st.expander("補登已完成的畢業門檻進度", expanded=False):
    st.caption(
    "系統會比對已修課號／課名與目前課程資料；若較早學期的課程未收錄，"
    "請填入截至本學期前的累計學分。自動辨識值與手動補登值取較高者。"
    )
    completed_progress_columns = st.columns(3)
    with completed_progress_columns[0]:
        double_major_extra_credits = st.number_input(
            "雙主修等額外畢業學分",
            min_value=0,
            max_value=128,
            step=1,
            key="planner_double_major_extra_credits",
            help="一般為 0；依個人雙主修規定設定，並可在 ncu_rules.json 設定預設值。",
        )
        completed_total_credits = st.number_input(
            "已完成畢業總學分",
            min_value=0,
            max_value=300,
            step=1,
            key="planner_completed_total_credits",
        )
        completed_major_credits = st.number_input(
            "已完成系必選修學分",
            min_value=0,
            max_value=300,
            step=1,
            key="planner_completed_major_credits",
        )
        with completed_progress_columns[1]:
            completed_chinese_credits = st.number_input(
                "已完成國文學分",
                min_value=0,
                max_value=128,
                step=1,
                key="planner_completed_chinese_credits",
            )
            completed_foreign_language_credits = st.number_input(
                "已完成外文學分",
                min_value=0,
                max_value=128,
                step=1,
                key="planner_completed_foreign_language_credits",
            )
            completed_general_education_credits = st.number_input(
                "已完成通識學分",
                min_value=0,
                max_value=128,
                step=1,
                key="planner_completed_general_education_credits",
            )
    with completed_progress_columns[2]:
        completed_freshman_pe_semesters = st.number_input(
            "已完成大一體育學期",
            min_value=0,
            max_value=ncu_rules["requirements"]["physical_education"][
                "freshman_semesters"
            ],
            step=1,
            key="planner_completed_freshman_pe_semesters",
        )
        completed_interest_pe_names = st.text_input(
            "已修興趣體育課名",
            key="planner_completed_interest_pe_names",
            help="以逗號分隔；同名課不重複計算。",
        )
        completed_service_learning_course_ids = st.text_input(
            "已修服務學習課號",
            key="planner_completed_service_learning_course_ids",
            help="以逗號分隔；同課號不重複計算。",
        )

student_admission_year = profile_data.get("admission_year", "").strip()
if not student_admission_year.isdigit():
    student_admission_year = ""
reference_admission_year = max(
    (
        program.get("admission_year", "")
        for program in curriculum_source_data.get("programs", [])
    ),
    key=lambda year: int(year),
    default="",
)
selected_curriculum_sources_for_profile = selected_curriculum_sources(
    curriculum_source_data,
    department,
    department_group,
    student_admission_year or reference_admission_year,
    transfer_student,
    campus_bachelor,
)
matched_program_sources = [
    source
    for source in selected_curriculum_sources_for_profile
    if source.get("admission_year")
]
if department_groups and not department_group:
    st.warning("請選擇系組或專長領域，避免套用到同系其他組別的規定。")
if department and not matched_program_sources:
    st.warning(
        "目前沒有符合此系所、組別及個人檔案入學年度的官方課程表；"
        "系級規定只收錄 114 學年度及之後新生適用版本，"
        "AI 不會拿其他年度或其他組別的規定代替。"
    )
elif matched_program_sources:
    st.caption(
        "目前系級規定版本適用於 "
        + reference_admission_year
        + " 學年度及之後入學的新生。"
    )
if selected_curriculum_sources_for_profile:
    st.markdown("**AI 對話會參考以下官方規定：**")
    for source in selected_curriculum_sources_for_profile:
        st.markdown("- [" + source["name"] + "](" + source["url"] + ")")

if department and matched_program_sources:
    st.markdown("### 本系必選修科目表")
    for program_source in matched_program_sources:
        st.markdown("**" + program_source["name"] + "**")
        st.link_button(
            "在新分頁開啟官方 PDF",
            program_source["url"],
            icon=":material/open_in_new:",
        )
        pdf_toggle_key = (
            "show_curriculum_pdf_"
            + hashlib.sha256(
                program_source["url"].encode("utf-8")
            ).hexdigest()[:12]
        )
        show_pdf = st.toggle(
            "顯示頁內 PDF 預覽",
            key=pdf_toggle_key,
        )
        if show_pdf:
            try:
                pdf_bytes = cached_curriculum_pdf_bytes(program_source["url"])
                st.pdf(
                    pdf_bytes,
                    height=600,
                    key=(
                        "curriculum_pdf_"
                        + hashlib.sha256(
                            program_source["url"].encode("utf-8")
                        ).hexdigest()[:12]
                    ),
                    alt=program_source["name"] + " PDF 預覽",
                )
            except (requests.RequestException, ValueError) as pdf_error:
                st.warning(
                    "頁內 PDF 預覽載入失敗；請使用上方連結開啟官方版本："
                    + str(pdf_error)
                )

curriculum_record = find_curriculum(
    curriculum_data,
    department,
    grade,
    selected_semester,
)
if curriculum_record:
    st.success("已載入符合系所、年級和學期的人工核對課程地圖。")
elif department:
    st.warning(
        "推薦表格尚無人工核對的系級課程地圖，僅依本學期開課資料產生；"
        "已選取的官方 PDF 只會提供給下方 AI 對話參考。"
    )
else:
    st.info("可先選擇系所與年級；未指定系所時會依本學期所有課程推薦。")

recommendation_courses = courses_for_recommendation(
    term_courses,
    department,
    curriculum_record,
)
chat_recommendation_courses = courses_for_curriculum_recommendation(
    recommendation_courses,
    curriculum_record,
    category_map,
)
selected_course_group_names = []
if curriculum_record and curriculum_record.get("course_groups"):
    course_group_options = {}
    unavailable_course_groups = []
    unresolved_course_ids = curriculum_record.get("unresolved_course_ids", [])
    for group in applicable_course_groups(curriculum_record):
        matching_course_ids = set()
        for course in recommendation_courses:
            if any(
                course_id_matches(course.get("course_id"), unresolved_id)
                for unresolved_id in unresolved_course_ids
            ):
                continue
            if any(
                course_id_matches(course.get("course_id"), course_id)
                for course_id in group.get("course_ids", [])
                if not any(
                    course_id_matches(course_id, unresolved_id)
                    for unresolved_id in unresolved_course_ids
                )
            ):
                matching_course_ids.add(course.get("course_id"))
        if matching_course_ids:
            label = group["name"] + "（本學期 " + str(len(matching_course_ids)) + " 門）"
            course_group_options[label] = group["name"]
        else:
            unavailable_course_groups.append(group["name"])

    st.caption("選擇課程群組可優先推薦該群組課程；留空會納入所有有開課的群組。")
    if course_group_options:
        st.session_state["planner_course_groups"] = [
            label
            for label in st.session_state.get("planner_course_groups", [])
            if label in course_group_options
        ]
        selected_group_labels = st.multiselect(
            "優先推薦的系級課程群組",
            list(course_group_options),
            key="planner_course_groups",
        )
        selected_course_group_names = [
            course_group_options[label] for label in selected_group_labels
        ]
    else:
        st.session_state["planner_course_groups"] = []
    if unavailable_course_groups:
        st.info(
            "本學期課程資料中沒有開課紀錄的群組："
            + "、".join(unavailable_course_groups)
        )
    if unresolved_course_ids:
        st.warning(
            "以下課號在官方資料中有衝突，尚未核實，暫不納入推薦："
            + "、".join(unresolved_course_ids)
        )
if not any(
    course.get("target_year")
    and course.get("target_year") != "未提供"
    for course in recommendation_courses
):
    st.info(
        "目前課程資料沒有適用年級標記；年級會提供給 AI 作為背景，"
        "但不會用來篩選課程。"
    )

available_categories = sorted({
    category
    for course in recommendation_courses
    for category in course_category_labels(course, category_map)
})
selected_categories = []
if available_categories:
    selected_categories = st.multiselect(
        "優先推薦的官方通識類別",
        available_categories,
        key="planner_categories",
    )
else:
    st.info("目前資料沒有經核對的官方通識分類；不會依課號推測分類。")

recommendation_columns = st.columns(2)
with recommendation_columns[0]:
    interests_text = st.text_input(
        "興趣或需求（以逗號分隔）",
        key="planner_interests",
    )
with recommendation_columns[1]:
    option_count = st.selectbox(
        "要產生幾套課表方案",
        [2, 3, 4, 5],
        index=1,
        key="planner_option_count",
    )

interests = [
    interest.strip()
    for interest in interests_text.replace("，", ",").replace("、", ",").split(",")
    if interest.strip()
]
schedules, missing_required = recommend_schedules(
    recommendation_courses,
    curriculum_record,
    interests,
    target_credits,
    maximum_credits,
    option_count,
    selected_categories,
    category_map,
    preferred_days,
    preferred_time_slots,
    selected_course_group_names=selected_course_group_names,
)
if missing_required:
    st.warning(
        "課程地圖列出的必修課目前不在所選學期資料中，未納入方案："
        + "、".join(missing_required)
    )
if len(schedules) < option_count:
    st.info("目前可用課程有限，僅產生 " + str(len(schedules)) + " 套不同方案。")

if schedules:
    st.markdown("## 推薦課表")
    plan_tabs = st.tabs(
        ["方案 " + str(index + 1) for index in range(len(schedules))]
    )
    for plan_index, plan_tab in enumerate(plan_tabs):
        with plan_tab:
            plan = schedules[plan_index]
            selected_plan_courses = []
            for course_index, recommended_course in enumerate(plan["courses"]):
                course_id = recommended_course.get("course_id")
                is_required = bool(
                    curriculum_record
                    and course_id
                    in curriculum_record.get("required_course_ids", [])
                )
                course_category = category_map.get(course_id, "")
                replacement_options = []
                for candidate in recommendation_courses:
                    if is_required and candidate.get("course_id") != course_id:
                        continue
                    if (
                        not is_required
                        and course_category
                        and category_map.get(candidate.get("course_id"), "")
                        != course_category
                    ):
                        continue
                    replacement_options.append(candidate)
                if not replacement_options:
                    replacement_options = [recommended_course]

                    replacement_ids = [
                        course.get("offering_id") for course in replacement_options
                    ]
                    current_id = recommended_course.get("offering_id")
                    if current_id not in replacement_ids:
                        replacement_options.insert(0, recommended_course)
                        replacement_ids.insert(0, current_id)
                    selected_id = st.selectbox(
                        "課程 " + str(course_index + 1),
                        replacement_ids,
                        index=replacement_ids.index(current_id),
                        format_func=lambda offering_id, choices=replacement_options: next(
                            (
                                str(course.get("course_name", "未提供"))
                                + "｜"
                                + str(course.get("teacher", "未提供"))
                                + "｜"
                                + str(course.get("section", "未提供"))
                                for course in choices
                                if course.get("offering_id") == offering_id
                            ),
                            offering_id,
                        ),
                        key=(
                            "planner_recommendation_"
                            + selected_semester
                            + "_"
                            + str(plan_index)
                            + "_"
                            + str(course_index)
                        ),
                    )
                    selected_course = next(
                        course
                        for course in replacement_options
                        if course.get("offering_id") == selected_id
                    )
                    selected_plan_courses.append(selected_course)

            recommendation_rows = []
            for course in selected_plan_courses:
                offering_type = course.get("offering_type")
                if not offering_type:
                    if course.get("is_required") is True:
                        offering_type = "必修"
                    elif course.get("is_required") is False:
                        offering_type = "選修"
                    else:
                        offering_type = "未提供"
                recommendation_rows.append({
                    "課號": course.get("course_id", "未提供"),
                    "課名": course.get("course_name", "未提供"),
                    "班別": course.get("section", "未提供"),
                    "教師": course.get("teacher", "未提供"),
                    "學分": course.get("credits", "未提供"),
                    "必選修": offering_type,
                    "通識類型": general_education_category_label(
                        course, category_map
                    ),
                    "修課限制": format_course_restrictions(course),
                    "教師 Gmail": verified_teacher_gmail(course) or "未提供",
                    "上課時間": format_course_time(course),
                })
            st.dataframe(
                recommendation_rows,
                width="stretch",
                hide_index=True,
            )

            total_credits = sum(
                course.get("credits", 0)
                for course in selected_plan_courses
                if isinstance(course.get("credits"), (int, float))
            )
            st.caption("目前方案共 " + str(total_credits) + " 學分。")
            if selected_plan_courses and st.button(
                "以此方案取代本學期週課表",
                key="apply_planner_recommendation_" + str(plan_index),
                help="會替換本學期已排入的課程並保留自訂活動；缺少鐘點的方案不會套用。",
            ):
                applied, missing_times, duplicate_course_ids = apply_schedule_plan(
                    selected_plan_courses,
                    selected_semester,
                )
                if applied:
                    for selected_course in selected_plan_courses:
                        confirmed_key = workspace_course_key(selected_course)
                        if confirmed_key not in workspace["confirmed"]:
                            workspace["confirmed"].append(confirmed_key)
                        workspace["notes"].setdefault(
                            confirmed_key,
                            {"text": "", "attachments": [], "todos": []},
                        )
                    workspace_error = save_course_workspace(
                        workspace,
                        workspace_path,
                    )
                    if workspace_error:
                        st.error(
                            "課表已更新，但已確定課程清單未能儲存："
                            + workspace_error
                        )
                    else:
                        st.session_state.schedule_plan_notice = (
                            "已將方案 "
                            + str(plan_index + 1)
                            + " 加入週課表，並放入左側工作欄。"
                        )
                        st.rerun()
                if missing_times:
                    st.warning(
                        "方案中有課程缺少已確認的 HH:MM 時間，未更動週課表："
                        + "、".join(missing_times)
                    )
                elif duplicate_course_ids:
                    st.warning(
                        "方案含重複課號，未更動週課表："
                        + "、".join(duplicate_course_ids)
                    )
                elif not applied:
                    st.error("週課表無法保存；原課表已保留。")
else:
    st.info("目前資料不足以組成課表方案；請調整條件或補充本學期課程資料。")

st.info("每堂課的筆記與待辦已移至「課程筆記與待辦」頁面。")

profile = {
    "department": department or "未提供",
    "department_group": department_group or "未提供",
    "admission_year": student_admission_year or "未確認",
    "grade": grade or "未提供",
    "department_requirements": required_courses or "未提供",
    "completed_courses": completed_courses or "未提供",
    "target_credits": target_credits,
    "maximum_credits": maximum_credits,
    "minimum_semester_credits": minimum_credit_floor,
    "double_major_extra_credits": double_major_extra_credits,
    "completed_total_credits": completed_total_credits,
    "completed_major_credits": completed_major_credits,
    "completed_chinese_credits": completed_chinese_credits,
    "completed_foreign_language_credits": completed_foreign_language_credits,
    "completed_general_education_credits": completed_general_education_credits,
    "completed_freshman_pe_semesters": completed_freshman_pe_semesters,
    "completed_interest_pe_names": completed_interest_pe_names,
    "completed_service_learning_course_ids": completed_service_learning_course_ids,
    "unavailable_times": unavailable_times or "未提供",
    "preferred_days": preferred_days,
    "preferred_time_slots": formatted_preferred_time_slots,
    "interests": interests_text or "未提供",
    "workload": workload,
    "transfer_student": transfer_student,
    "campus_bachelor": campus_bachelor,
}
planning_profile = dict(profile)
planning_profile["verified_required_course_ids"] = (
    curriculum_record.get("required_course_ids", [])
    if curriculum_record
    else []
)
planning_profile["curriculum_course_groups"] = [
    {
        "name": group.get("name", ""),
        "type": group.get("type", ""),
        "course_ids": group.get("course_ids", []),
    }
    for group in applicable_course_groups(curriculum_record)
]
planning_profile["preferred_course_group_names"] = selected_course_group_names

if st.button("儲存這些條件至個人檔案", key="save_planner_profile"):
    profile_to_save = dict(profile)
    profile_to_save["interests"] = interests_text
    save_error = save_user_profile(profile_to_save, "course_profile.json")
    if save_error:
        st.error(save_error)
    else:
        st.success("選課條件已儲存在個人檔案。")

st.markdown("## 與 AI 一步一步規劃課表")
st.caption(
    "AI 每次只會確認一件事。回答完必要條件後，會自動產生課表草案；"
    "你可以新增、替換或移除班別，再確認是否加入週課表。"
)
if st.button("🔄 重新排課", key="reset_ai_planner"):
    st.session_state["chat_history"] = []
    st.session_state["planner_guided_profile"] = dict(planning_profile)
    st.session_state["planner_draft_rows"] = []
    st.session_state["planner_ai_courses"] = []
    st.session_state["planner_ai_required_course_ids"] = []
    st.session_state["planner_draft_created"] = False
    st.rerun()
planning_context_error = ""
if not department:
    planning_context_error = "請先選擇系所或學位學程。"
elif department_groups and not department_group:
    planning_context_error = "請先選擇系組或專長領域。"
elif not grade:
    planning_context_error = "請先選擇目前年級。"
elif not matched_program_sources:
    planning_context_error = (
        "目前沒有符合個人檔案系組和入學年度的官方課程表，請確認是否有適用版本。"
    )
if planning_context_error:
    st.info(planning_context_error)

chat_scope_signature = json.dumps(
    {
        "semester": selected_semester,
        "profile": planning_profile,
        "group": department_group,
        "course_groups": selected_course_group_names,
    },
    ensure_ascii=False,
    sort_keys=True,
)
if st.session_state.get("_planner_chat_scope_signature") != chat_scope_signature:
    st.session_state["chat_history"] = []
    st.session_state["planner_guided_profile"] = dict(planning_profile)
    st.session_state["planner_draft_rows"] = []
    st.session_state["planner_ai_courses"] = []
    st.session_state["planner_ai_required_course_ids"] = []
    st.session_state["planner_draft_created"] = False
    st.session_state["planner_plan_confirmed"] = False
    st.session_state["planner_credit_shortfall_options"] = []
    st.session_state["planner_candidate_pool_diagnostic"] = None
    st.session_state.setdefault("planner_draft_next_row_id", 0)
    st.session_state["_planner_chat_scope_signature"] = chat_scope_signature

if not st.session_state["chat_history"] and not planning_context_error:
    next_question = next_guided_planning_question(
        st.session_state["planner_guided_profile"]
    )
    opening_message = (
        next_question[1]
        if next_question
        else "目前資料已足夠；傳送「開始規劃」後，我會立即整理課表。"
    )
    st.session_state["chat_history"].append({
        "role": "assistant",
        "content": opening_message,
    })

for chat in st.session_state["chat_history"]:
    with st.chat_message(chat["role"]):
        st.markdown(chat["content"])

draft_is_ready = (
    st.session_state.get("planner_draft_created", False)
    or st.session_state.get("planner_plan_confirmed", False)
    or bool(st.session_state.get("planner_credit_shortfall_options"))
)
if draft_is_ready and st.button(
    "重新規劃課表",
    key="planner_restart",
    help="重新回答規劃問題；已加入週課表的課程不會被移除。",
):
    st.session_state["chat_history"] = []
    st.session_state["planner_guided_profile"] = dict(planning_profile)
    st.session_state["planner_draft_rows"] = []
    st.session_state["planner_ai_courses"] = []
    st.session_state["planner_ai_required_course_ids"] = []
    st.session_state["planner_draft_created"] = False
    st.session_state["planner_plan_confirmed"] = False
    st.session_state["planner_credit_shortfall_options"] = []
    st.session_state["planner_candidate_pool_diagnostic"] = None
    st.rerun()

question = st.chat_input(
    "回答上方目前的一個問題",
    key="planner_guided_chat_input",
    disabled=bool(planning_context_error or draft_is_ready),
)
if question:
    st.session_state["planner_candidate_pool_diagnostic"] = None
    st.session_state["chat_history"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    answer_text = ""
    guided_profile = st.session_state["planner_guided_profile"]
    pending_question = next_guided_planning_question(guided_profile)
    answer_error = ""
    if pending_question:
        answer_error = record_guided_planning_answer(
            guided_profile,
            pending_question[0],
            question,
        )
    if answer_error:
        answer_text = answer_error + " " + pending_question[1]
    else:
        following_question = next_guided_planning_question(guided_profile)
        if following_question:
            answer_text = following_question[1]
        else:
            with st.spinner("正在讀取官方規定並整理可選的課程班別..."):
                curriculum_documents = []
                try:
                    for source in selected_curriculum_sources_for_profile:
                        curriculum_documents.append({
                            "name": source["name"],
                            "url": source["url"],
                            "text": cached_curriculum_pdf_text(source["url"]),
                        })
                except (requests.RequestException, ValueError) as error:
                    answer_text = (
                        "官方課程規定 PDF 載入失敗，尚未建立課表："
                        + str(error)
                    )
                else:
                    curriculum_text = "\n".join(
                        document["text"] for document in curriculum_documents
                    )
                    ai_courses = courses_for_ai_schedule(
                        term_courses,
                        department,
                        curriculum_text,
                        profile=guided_profile,
                        rules=ncu_rules,
                        general_education_course_ids=general_education_course_ids,
                    )
                    ai_courses = courses_for_schedule_constraints(
                        guided_profile,
                        ai_courses,
                    )
                    ai_courses = attach_approved_reviews_to_courses(
                        ai_courses,
                        review_context,
                    )
                    candidate_credits, courses_without_credits = (
                        candidate_course_credit_summary(ai_courses)
                    )
                    target_credits = guided_profile.get("target_credits", 0)
                    minimum_required_credits = max(
                        target_credits or 0,
                        guided_profile.get("minimum_semester_credits", 0),
                    )
                    if candidate_credits < minimum_required_credits:
                        if courses_without_credits:
                            plan_error = (
                                "目前資料庫中"
                                + selected_semester
                                + "學期／"
                                + department
                                + "的可用開課資料不足（已知候選課程僅 "
                                + str(candidate_credits)
                                + " 學分，另有 "
                                + str(len(courses_without_credits))
                                + " 門缺少學分資料），請確認資料是否已完整匯入；"
                            )
                        else:
                            plan_error = (
                                "目前資料庫中"
                                + selected_semester
                                + "學期／"
                                + department
                                + "的可用開課資料不足（僅 "
                                + str(candidate_credits)
                                + " 學分），請確認開課資料是否已匯入；"
                            )
                        plan_error += (
                            "低於本學期至少 "
                            + str(minimum_required_credits)
                            + " 學分的規劃下限"
                            + (
                                "（你的目標為 "
                                + str(target_credits)
                                + " 學分）"
                                if target_credits
                                else ""
                            )
                            + "。"
                        )
                        offering_ids = []
                        required_course_ids = required_course_ids_from_profile(
                            guided_profile
                        )
                        st.session_state[
                            "planner_candidate_pool_diagnostic"
                        ] = {
                            "message": plan_error,
                            "courses": [
                                {
                                    "課號": course.get("course_id", "未提供"),
                                    "班別識別碼": course.get(
                                        "offering_id", "未提供"
                                    ),
                                    "課程名稱": course.get(
                                        "course_name", "未提供"
                                    ),
                                    "開課單位": course.get(
                                        "department", "未提供"
                                    ),
                                    "學分": course.get("credits", "未提供"),
                                    "授課教師": course.get(
                                        "teacher", "未提供"
                                    ),
                                    "上課時間": format_course_time(course),
                                }
                                for course in ai_courses
                            ],
                            "courses_without_credits": courses_without_credits,
                        }
                    else:
                        (
                            offering_ids,
                            plan_error,
                            required_course_ids,
                        ) = generate_schedule_draft(
                            guided_profile,
                            ai_courses,
                            curriculum_documents,
                            ncu_rules,
                            general_education_course_ids,
                        )
                    if plan_error:
                        answer_text = plan_error
                        st.session_state["planner_credit_shortfall_options"] = []
                        if offering_ids and "低於你設定的目標" in plan_error:
                            st.session_state["planner_ai_courses"] = ai_courses
                            st.session_state[
                                "planner_ai_required_course_ids"
                            ] = required_course_ids
                            shortfall_options = build_credit_shortfall_options(
                                ai_courses,
                                guided_profile,
                                offering_ids,
                                required_course_ids,
                                interests,
                                preferred_days,
                                preferred_time_slots,
                                option_count,
                            )
                            st.session_state[
                                "planner_credit_shortfall_options"
                            ] = shortfall_options
                            if len(shortfall_options) > 1:
                                answer_text += (
                                    "\n\n我整理了多套保留必修的替代方案，"
                                    "請從下方選擇一套繼續調整。"
                                )
                            elif shortfall_options:
                                answer_text += (
                                    "\n\n目前只找到一套保留必修的替代方案，"
                                    "請從下方選擇後繼續調整。"
                                )
                            else:
                                answer_text += (
                                    "\n\n目前開課資料無法組成其他符合必修條件的方案。"
                                    "你可以確認目標學分、偏好時段及課程資料是否需要調整。"
                                )
                    else:
                        st.session_state["planner_credit_shortfall_options"] = []
                        st.session_state["planner_ai_courses"] = ai_courses
                        st.session_state["planner_ai_required_course_ids"] = (
                            required_course_ids
                        )
                        next_row_id = st.session_state[
                            "planner_draft_next_row_id"
                        ]
                        st.session_state["planner_draft_rows"] = []
                        for offering_id in offering_ids:
                            st.session_state["planner_draft_rows"].append({
                                "row_id": next_row_id,
                                "offering_id": offering_id,
                            })
                            next_row_id += 1
                        st.session_state[
                            "planner_draft_next_row_id"
                        ] = next_row_id
                        st.session_state["planner_draft_created"] = True
                        answer_text = (
                            "我已依照你的條件整理出課表草案，"
                            "請檢查下方表格並調整。"
                        )
                        selected_courses = [
                            course
                            for course in ai_courses
                            if course.get("offering_id") in offering_ids
                        ]
                        if required_course_preference_conflicts(
                            selected_courses,
                            required_course_ids,
                            preferred_time_slots,
                        ):
                            answer_text += (
                                "\n\n注意：部分必修課的上課時間與你的偏好時段重疊；"
                                "下方會列出課程資料。"
                            )

    st.session_state["chat_history"].append({
        "role": "assistant",
        "content": answer_text,
    })
    with st.chat_message("assistant"):
        st.markdown(answer_text)

candidate_diagnostic = st.session_state.get(
    "planner_candidate_pool_diagnostic"
)
if candidate_diagnostic:
    st.error(candidate_diagnostic["message"])
    with st.expander("目前篩選到的候選課程（除錯）", expanded=True):
        st.caption("學分以課號計算；同一課號的不同平行班不重複累加。")
        if candidate_diagnostic["courses"]:
            st.dataframe(
                candidate_diagnostic["courses"],
                width="stretch",
                hide_index=True,
                alt="目前篩選後的候選課程及學分",
                key="planner_candidate_pool_debug",
            )
        else:
            st.info("目前沒有符合學期、系所和個人條件的候選課程。")
        if candidate_diagnostic["courses_without_credits"]:
            st.warning(
                "部分候選班別缺少學分資料，無法計入已知候選學分。"
            )

if st.session_state.get("planner_credit_shortfall_options"):
    st.markdown("### 可選的替代課表方案")
    st.caption(
        "每套方案都保留已確認的必修課；學分未達目標時會標明差額。"
        "選用後仍可調整課程，未達目標的方案不能直接確認加入週課表。"
    )
    shortfall_required_ids = st.session_state.get(
        "planner_ai_required_course_ids",
        [],
    )
    for option_index, option in enumerate(
        st.session_state["planner_credit_shortfall_options"]
    ):
        option_courses = option["courses"]
        option_credits = option["credits"]
        target = st.session_state["planner_guided_profile"].get(
            "target_credits",
            0,
        )
        if target and option_credits < target:
            credit_status = "尚差 " + str(target - option_credits) + " 學分"
        else:
            credit_status = "已達學分目標"
        with st.container(border=True):
            st.markdown(
                "#### 方案 "
                + str(option_index + 1)
                + "｜"
                + str(option_credits)
                + " 學分｜"
                + credit_status
            )
            show_required_preference_conflicts(
                option_courses,
                shortfall_required_ids,
                preferred_time_slots,
            )
            option_rows, _, _, unscheduled_courses = schedule_plan_week_grid(
                option_courses
            )
            st.dataframe(
                option_rows,
                width="stretch",
                hide_index=True,
                alt="替代課表方案 " + str(option_index + 1),
                key="planner_shortfall_grid_" + str(option_index),
                height=360,
            )
            if unscheduled_courses:
                st.warning(
                    "有課程時間資料不完整，無法完整顯示："
                    + "、".join(
                        str(course.get("course_name", "未提供"))
                        for course in unscheduled_courses
                    )
                )
            if st.button(
                "採用方案 " + str(option_index + 1) + " 並繼續調整",
                key="planner_shortfall_choose_" + str(option_index),
                type="primary" if option_index == 0 else "secondary",
            ):
                next_row_id = st.session_state["planner_draft_next_row_id"]
                st.session_state["planner_draft_rows"] = []
                for course in option_courses:
                    st.session_state["planner_draft_rows"].append({
                        "row_id": next_row_id,
                        "offering_id": course["offering_id"],
                    })
                    next_row_id += 1
                st.session_state["planner_draft_next_row_id"] = next_row_id
                st.session_state["planner_draft_created"] = True
                st.session_state["planner_credit_shortfall_options"] = []
                st.rerun()

if st.session_state.get("planner_draft_created"):
    st.markdown("### 課表草案（可調整）")
    draft_course_map = {
        course.get("offering_id"): course
        for course in st.session_state["planner_ai_courses"]
    }
    draft_options = list(draft_course_map)
    remove_row_id = None
    for draft_row in list(st.session_state["planner_draft_rows"]):
        row_id = draft_row["row_id"]
        widget_key = "planner_draft_course_" + str(row_id)
        if widget_key not in st.session_state:
            st.session_state[widget_key] = draft_row["offering_id"]
        row_columns = st.columns([8, 1])
        selected_offering_id = row_columns[0].selectbox(
            "課程班別",
            draft_options,
            format_func=lambda offering_id: (
                str(draft_course_map[offering_id].get("course_name", "未提供"))
                + "｜"
                + str(draft_course_map[offering_id].get("section", "未提供"))
                + "｜"
                + format_course_time(draft_course_map[offering_id])
            ),
            key=widget_key,
        )
        draft_row["offering_id"] = selected_offering_id
        if row_columns[1].button(
            "移除",
            key="planner_draft_remove_" + str(row_id),
        ):
            remove_row_id = row_id
    if remove_row_id is not None:
        st.session_state["planner_draft_rows"] = [
            row
            for row in st.session_state["planner_draft_rows"]
            if row["row_id"] != remove_row_id
        ]
        st.rerun()

    selected_draft_courses = [
        draft_course_map[row["offering_id"]]
        for row in st.session_state["planner_draft_rows"]
        if row["offering_id"] in draft_course_map
    ]
    guided_profile = st.session_state["planner_guided_profile"]
    required_course_ids = required_course_ids_from_profile(guided_profile)
    required_course_ids.extend(
        course_id
        for course_id in st.session_state.get(
            "planner_ai_required_course_ids",
            [],
        )
        if course_id not in required_course_ids
    )
    show_required_preference_conflicts(
        selected_draft_courses,
        required_course_ids,
        preferred_time_slots,
    )
    completed_course_ids = completed_course_ids_from_profile(
        guided_profile,
        st.session_state["planner_ai_courses"],
    )
    missing_required_course_ids = [
        course_id
        for course_id in required_course_ids
        if course_id.upper().split("-", 1)[0] not in completed_course_ids
        and not any(
            course_id_matches(course.get("course_id"), course_id)
            for course in selected_draft_courses
        )
    ]
    draft_credits = sum(
        course.get("credits", 0)
        for course in selected_draft_courses
        if isinstance(course.get("credits"), (int, float))
    )
    target_credits = guided_profile.get("target_credits", 0)
    minimum_draft_credits = max(
        target_credits if isinstance(target_credits, int) else 0,
        guided_profile.get("minimum_semester_credits", 0),
    )
    unknown_credit_courses = any(
        not isinstance(course.get("credits"), (int, float))
        for course in selected_draft_courses
    )
    maximum_credits = guided_profile.get("maximum_credits", 0)
    draft_credit_error = (
        unknown_credit_courses
        or draft_credits < minimum_draft_credits
        or bool(maximum_credits and draft_credits > maximum_credits)
    )
    selected_interest_pe_names = [
        re.sub(r"\s+", "", str(course.get("course_name", ""))).casefold()
        for course in selected_draft_courses
        if is_interest_physical_education(course, ncu_rules)
    ]
    duplicate_interest_pe_names = {
        name
        for name in selected_interest_pe_names
        if selected_interest_pe_names.count(name) > 1
    }
    if selected_draft_courses:
        progress = calculate_graduation_progress(
            guided_profile,
            completed_course_ids_from_profile(guided_profile, courses),
            courses,
            selected_draft_courses,
            general_education_course_ids,
            ncu_rules,
            department,
        )
        st.markdown("### 中大畢業門檻進度檢核表")
        st.caption(
            "自動進度依已修課程與本學期草案計算；歷年未收錄的課程可在上方補登。"
            "系必選修總學分需依系所資料設定，未設定時會標示無法核對。"
        )
        st.dataframe(
            progress["rows"],
            width="stretch",
            hide_index=True,
            alt="中央大學畢業門檻、已修進度與尚缺學分",
            key="planner_graduation_progress",
        )
        st.caption("非排課類門檻提醒：" + " ".join(progress["reminders"]))
        ineligible_general_education_courses = [
            str(course.get("course_name", "未提供"))
            for course in selected_draft_courses
            if course.get("general_education_credit_eligible") is False
        ]
        if ineligible_general_education_courses:
            st.warning(
                "以下主系所開設的通識課不可抵通識學分："
                + "、".join(ineligible_general_education_courses)
            )
        if duplicate_interest_pe_names:
            st.warning(
                "興趣體育課名不可重複，請移除重複課名："
                + "、".join(sorted(duplicate_interest_pe_names))
            )
        st.caption(
            "草案以星期和時段排列。點選有課程的格子即可查看評價與詳細資訊；"
            "同一格有多門課時可以選擇要查看的班別。"
        )
        (
            timetable_rows,
            timetable_slots,
            timetable_courses,
            unscheduled_courses,
        ) = schedule_plan_week_grid(selected_draft_courses)
        st.dataframe(
            timetable_rows,
            width="stretch",
            hide_index=True,
            alt="AI 課表草案，依星期和時段排列，可選取課程查看詳細資訊",
            on_select="rerun",
            selection_mode="single-cell",
            key="planner_draft_week_grid",
            height=620,
        )
        selection_state = st.session_state.get(
            "planner_draft_week_grid",
            {},
        )
        selected_cells = selection_state.get("selection", {}).get("cells", [])
        selected_detail_courses = []
        if selected_cells:
            row_index, column_name = selected_cells[0]
            if (
                column_name in {"星期" + day for day in DAY_NAMES}
                and 0 <= row_index < len(timetable_slots)
            ):
                selected_detail_courses = timetable_courses.get(
                    (
                        timetable_slots[row_index],
                        column_name.removeprefix("星期"),
                    ),
                    [],
                )
        if len(selected_detail_courses) == 1:
            with st.container(border=True):
                show_course_details(selected_detail_courses[0], category_map)
        elif len(selected_detail_courses) > 1:
            selected_detail_course = st.selectbox(
                "選擇要查看的課程",
                selected_detail_courses,
                format_func=lambda course: (
                    str(course.get("course_name", "未提供"))
                    + "｜"
                    + str(course.get("section", "未提供"))
                    + "｜"
                    + str(course.get("teacher", "未提供"))
                ),
                key="planner_draft_detail_course",
            )
            with st.container(border=True):
                show_course_details(selected_detail_course, category_map)
        elif selected_cells:
            st.caption("點選有課程的格子，即可查看該課程的詳細資訊。")

        if unscheduled_courses:
            st.warning(
                "部分課程缺少可辨識的上課時段，未顯示在週課表中："
                + "、".join(
                    str(course.get("course_name", "未提供"))
                    for course in unscheduled_courses
                )
            )
        st.caption("目前草案共 " + str(draft_credits) + " 學分。")
        if missing_required_course_ids:
            st.warning(
                "目前草案缺少必修課："
                + "、".join(missing_required_course_ids)
                + "。請先補回必修課再確認。"
            )
        if draft_credit_error:
            st.warning(
                "目前草案未達本學期最低學分 "
                + str(minimum_draft_credits)
                + " 學分、超過上限或有學分資料缺漏，請調整後再確認。"
            )
    else:
        st.info("目前草案沒有課程；你可以從下方新增班別。")

    duplicate_course_ids = []
    selected_course_ids = []
    for course in selected_draft_courses:
        course_id = course.get("course_id", "未提供")
        if course_id in selected_course_ids:
            duplicate_course_ids.append(course_id)
        selected_course_ids.append(course_id)
    draft_conflicts = schedule_plan_conflicts(
        selected_draft_courses,
        st.session_state.schedule_events,
        selected_semester,
    )
    if duplicate_course_ids:
        st.warning("草案包含重複課程；請移除重複班別：" + "、".join(duplicate_course_ids))
    if draft_conflicts:
        st.warning(
            "草案中有時間重疊的課程；若最後同時中選衝堂課程，"
            "請自行到選課系統退選其中課程。"
        )

    if st.button(
        "確認課表並加入週課表與行事曆",
        key="planner_confirm_schedule",
        type="primary",
        disabled=(
            not selected_draft_courses
            or bool(duplicate_course_ids)
            or bool(duplicate_interest_pe_names)
            or bool(missing_required_course_ids)
            or draft_credit_error
        ),
    ):
        applied, missing_times, duplicate_ids = add_schedule_plan_to_week(
            selected_draft_courses,
            selected_semester,
        )
        if applied:
            for course in selected_draft_courses:
                confirmed_key = (
                    selected_semester + "::" + str(course.get("offering_id", ""))
                )
                if confirmed_key not in workspace["confirmed"]:
                    workspace["confirmed"].append(confirmed_key)
                workspace["notes"].setdefault(
                    confirmed_key,
                    {"text": "", "attachments": [], "todos": []},
                )
            workspace_error = save_course_workspace(workspace, workspace_path)
            if workspace_error:
                st.error("課表未能完整儲存：" + workspace_error)
            else:
                st.session_state["planner_draft_created"] = False
                st.session_state["planner_plan_confirmed"] = True
                st.session_state["schedule_plan_notice"] = (
                    "課表已加入週課表與行事曆，也已加入已確定課程清單。"
                )
                st.success(st.session_state["schedule_plan_notice"])
        elif missing_times:
            st.error("部分課程缺少有效上課時間，未加入：" + "、".join(missing_times))
        elif duplicate_ids:
            st.error("草案包含重複課程，未加入：" + "、".join(duplicate_ids))
        else:
            st.error("週課表無法保存；原有行程已保留。")

with st.expander("我的週課表與偏好時段", expanded=False):
    show_week_calendar(term_courses, selected_semester, curriculum_data)
