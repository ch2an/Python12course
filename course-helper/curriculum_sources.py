"""載入並擷取中央大學官方課程規定 PDF。"""

import json
import re
from io import BytesIO
from urllib.parse import urlparse

import requests
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from graduation_progress import (
    course_code,
    general_education_credit_eligible,
    is_general_education_course,
    is_freshman_physical_education,
    is_interest_physical_education,
    is_service_learning,
    normalized_course_name,
)


TRUSTED_PDF_HOST = "pdc.adm.ncu.edu.tw"
MAX_PDF_BYTES = 10 * 1024 * 1024


def valid_pdf_source(source):
    """確認來源為中央大學教務處的 HTTPS PDF 連結。"""
    if not isinstance(source, dict):
        return False
    if not source.get("name") or not source.get("url"):
        return False
    parsed_url = urlparse(source["url"])
    return (
        parsed_url.scheme == "https"
        and parsed_url.hostname == TRUSTED_PDF_HOST
        and parsed_url.path.lower().endswith(".pdf")
    )


def load_curriculum_sources(file_path):
    """讀取官方系所課程表與校級規定來源清單。"""
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return {}, "找不到 " + file_path + "。"
    except json.JSONDecodeError as error:
        return {}, file_path + " 的 JSON 格式錯誤：" + str(error)
    except OSError as error:
        return {}, "讀取 " + file_path + " 失敗：" + str(error)

    if not isinstance(data, dict):
        return {}, file_path + " 格式錯誤：最外層應為 JSON 物件。"
    programs = data.get("programs")
    policies = data.get("policies")
    if not isinstance(programs, list) or not isinstance(policies, dict):
        return {}, file_path + " 需要 programs 陣列和 policies 物件。"

    for index, program in enumerate(programs):
        if (
            not isinstance(program, dict)
            or not isinstance(program.get("department"), str)
            or not program.get("department")
            or not isinstance(program.get("group", ""), str)
            or not isinstance(program.get("admission_year"), str)
            or not program.get("admission_year")
            or not valid_pdf_source(program)
        ):
            return {}, file_path + " 的第 " + str(index + 1) + " 筆系所來源格式不正確。"

    for policy_name in ["campus_bachelor", "transfer"]:
        policy = policies.get(policy_name)
        if policy is not None and not valid_pdf_source(policy):
            return {}, file_path + " 的 " + policy_name + " 來源格式不正確。"

    return data, ""


def curriculum_groups_for_department(catalog, department):
    """取得指定系所或學程有官方課程表的組別。"""
    groups = []
    for program in catalog.get("programs", []):
        group = program.get("group", "")
        if (
            program.get("department") == department
            and group
            and group not in groups
        ):
            groups.append(group)
    return sorted(groups)


def curriculum_departments(catalog):
    """取得官方課程表涵蓋的系所與學位學程。"""
    departments = []
    for program in catalog.get("programs", []):
        department = program.get("department")
        if department and department not in departments:
            departments.append(department)
    return departments


def selected_curriculum_sources(
    catalog,
    department,
    group,
    admission_year,
    transfer_student=False,
    campus_bachelor=False,
):
    """選取系組相符且適用於該入學年度的新生規定。"""
    selected = []
    try:
        selected_admission_year = int(admission_year)
    except (TypeError, ValueError):
        selected_admission_year = None
    matching_programs = []
    for program in catalog.get("programs", []):
        try:
            program_admission_year = int(program.get("admission_year", ""))
        except (TypeError, ValueError):
            program_admission_year = None
        if (
            program.get("department") == department
            and program.get("group", "") == group
            and selected_admission_year is not None
            and program_admission_year is not None
            and selected_admission_year >= program_admission_year
        ):
            matching_programs.append((program_admission_year, program))
    if matching_programs:
        latest_matching_year = max(year for year, _ in matching_programs)
        selected.extend(
            program
            for year, program in matching_programs
            if year == latest_matching_year
        )

    policies = catalog.get("policies", {})
    if campus_bachelor and policies.get("campus_bachelor"):
        selected.append(policies["campus_bachelor"])
    if transfer_student and policies.get("transfer"):
        selected.append(policies["transfer"])

    unique_sources = []
    seen_urls = []
    for source in selected:
        if source["url"] not in seen_urls:
            unique_sources.append(source)
            seen_urls.append(source["url"])
    return unique_sources


def fetch_curriculum_pdf_text(url):
    """下載官方 PDF 並保留表格版面的文字順序。"""
    pdf_content = fetch_curriculum_pdf_bytes(url)

    try:
        reader = PdfReader(BytesIO(pdf_content), strict=False)
        if reader.is_encrypted:
            raise ValueError("官方課程規定 PDF 有密碼保護，無法讀取。")
        pages = reader.pages
        text = "\n\n".join(
            page.extract_text(extraction_mode="layout") or ""
            for page in pages
        )
    except PdfReadError as error:
        raise ValueError("官方課程規定 PDF 無法解析：" + str(error)) from error

    if not text.strip():
        raise ValueError("官方課程規定 PDF 沒有可讀取的文字。")
    return text


def fetch_curriculum_pdf_bytes(url):
    """下載並驗證官方課程規定 PDF 的原始位元資料。"""
    source = {"name": "課程規定", "url": url}
    if not valid_pdf_source(source):
        raise ValueError("課程規定來源不是中央大學教務處的 PDF 網址。")

    response = requests.get(url, timeout=30)
    response.raise_for_status()
    pdf_content = response.content
    if len(pdf_content) > MAX_PDF_BYTES:
        raise ValueError("官方課程規定 PDF 超過 10 MB，未載入。")
    if not pdf_content.startswith(b"%PDF-"):
        raise ValueError("官方課程規定網址未回傳 PDF 檔案。")
    return pdf_content


def course_ids_from_curriculum_text(text):
    """找出 PDF 中明確列出的課號，以便挑選對應開課班別。"""
    return set(re.findall(r"\b[A-Z]{2,3}\d{4}\b", text or ""))


def courses_for_ai_schedule(
    courses,
    department,
    curriculum_text="",
    profile=None,
    rules=None,
    general_education_course_ids=(),
):
    """篩選系所及通識課程，排除已修特定課並標記通識抵免資格。"""
    profile = profile or {}
    curriculum_course_ids = course_ids_from_curriculum_text(curriculum_text)
    completed_course_ids = {
        course_id.split("-", 1)[0]
        for field in [
            "completed_courses",
            "completed_service_learning_course_ids",
        ]
        for course_id in re.findall(
            r"\b[A-Z]{2,3}\d{3,4}(?:-[A-Z0-9*]+)?\b",
            str(profile.get(field, "")).upper(),
        )
    }
    completed_course_names = {
        normalized_course_name(name)
        for field in ["completed_courses", "completed_interest_pe_names"]
        for name in re.split(
            r"[,，、;；\n]",
            str(profile.get(field, "")),
        )
        if name.strip() and name.strip() not in {"沒有", "無", "未提供", "不確定"}
    }
    selected = []
    for course in courses:
        course_id = str(course.get("course_id", "")).split("-", 1)[0]
        is_special_requirement_course = bool(
            rules
            and (
                is_service_learning(course, rules)
                or is_interest_physical_education(course, rules)
                or is_freshman_physical_education(course, rules)
            )
        )
        if department and course.get("department") != department and (
            course.get("department") not in ["核心通識課程", "通識教育中心"]
            and course_id not in curriculum_course_ids
            and not is_special_requirement_course
        ):
            continue
        if (
            rules
            and is_service_learning(course, rules)
            and course_code(course) in completed_course_ids
        ):
            continue
        if (
            rules
            and is_interest_physical_education(course, rules)
            and normalized_course_name(course.get("course_name", ""))
            in completed_course_names
        ):
            continue
        if not department and course.get("department") in [
            "核心通識課程",
            "通識教育中心",
        ]:
            is_general_education = True
        else:
            is_general_education = is_general_education_course(
                course,
                general_education_course_ids,
            )
        selected_course = dict(course)
        selected_course["is_general_education_course"] = is_general_education
        selected_course["general_education_credit_eligible"] = (
            general_education_credit_eligible(
                course,
                department,
                general_education_course_ids,
            )
            if is_general_education
            else None
        )
        selected.append(selected_course)
    return selected
