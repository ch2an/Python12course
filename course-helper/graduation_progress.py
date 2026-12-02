"""中央大學學分門檻設定與畢業進度計算。"""

import json
import re


def load_ncu_rules(file_path):
    """讀取並檢查中央大學門檻設定。"""
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            rules = json.load(file)
    except FileNotFoundError:
        return {}, "找不到 " + file_path + "。"
    except json.JSONDecodeError as error:
        return {}, file_path + " 的 JSON 格式錯誤：" + str(error)
    except OSError as error:
        return {}, "讀取 " + file_path + " 失敗：" + str(error)

    if not isinstance(rules, dict):
        return {}, file_path + " 格式錯誤：最外層應為 JSON 物件。"
    graduation = rules.get("graduation_credits")
    semester_minimums = rules.get("semester_minimum_credits")
    requirements = rules.get("requirements")
    classifications = rules.get("course_classifications")
    if not isinstance(graduation, dict) or not isinstance(semester_minimums, dict):
        return {}, file_path + " 缺少畢業學分或學期最低學分設定。"
    if not isinstance(requirements, dict) or not isinstance(classifications, dict):
        return {}, file_path + " 缺少共同必修或課程分類設定。"
    for field in ["minimum", "default_double_major_extra_credits"]:
        value = graduation.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return {}, file_path + " 的 graduation_credits." + field + " 應為非負整數。"
    for grade, value in semester_minimums.items():
        if (
            not isinstance(grade, str)
            or not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            return {}, file_path + " 的 semester_minimum_credits 格式錯誤。"
    for key in [
        "chinese",
        "foreign_language",
        "general_education",
        "physical_education",
        "service_learning",
    ]:
        rule = requirements.get(key)
        if not isinstance(rule, dict):
            return {}, file_path + " 缺少 requirements." + key + " 設定。"
        for field in ["credits", "semesters"]:
            if field not in rule:
                continue
            value = rule[field]
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return {}, file_path + " 的 requirements." + key + "." + field + " 應為非負整數。"
    for key, fields in [
        ("physical_education", ["freshman_semesters", "interest_semesters"]),
        ("service_learning", ["semesters"]),
    ]:
        for field in fields:
            value = requirements[key].get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return {}, file_path + " 的 requirements." + key + "." + field + " 應為非負整數。"
    major_requirements = graduation.get("major_credit_requirements", {})
    if not isinstance(major_requirements, dict) or any(
        not isinstance(department, str)
        or not isinstance(credits, int)
        or isinstance(credits, bool)
        or credits < 0
        for department, credits in major_requirements.items()
    ):
        return {}, file_path + " 的 major_credit_requirements 格式錯誤。"
    classification_fields = [
        "chinese_general_course_ids",
        "chinese_general_course_names",
        "chinese_writing_course_ids",
        "chinese_writing_course_names",
        "foreign_language_course_ids_by_department",
        "freshman_physical_education_course_ids",
        "freshman_physical_education_course_names",
        "interest_physical_education_course_ids",
        "interest_physical_education_course_names",
        "service_learning_course_ids",
        "service_learning_course_name_keywords",
    ]
    if any(field not in classifications for field in classification_fields):
        return {}, file_path + " 的 course_classifications 缺少必要分類欄位。"
    for field, values in classifications.items():
        if field.endswith("_by_department"):
            if not isinstance(values, dict) or any(
                not isinstance(department, str)
                or not isinstance(course_ids, list)
                or not all(isinstance(course_id, str) for course_id in course_ids)
                for department, course_ids in values.items()
            ):
                return {}, file_path + " 的課程分類 " + field + " 格式錯誤。"
        elif not isinstance(values, list) or not all(
            isinstance(value, str) for value in values
        ):
            return {}, file_path + " 的課程分類 " + field + " 應為文字陣列。"
    return rules, ""


def minimum_semester_credits(grade, rules):
    """取得所選年級的校定最低學分；未選年級時回傳 0。"""
    minimums = rules["semester_minimum_credits"]
    return minimums.get(grade, 0)


def course_code(course):
    return str(course.get("course_id", "")).strip().upper().split("-", 1)[0]


def normalized_course_name(value):
    return re.sub(r"\s+", "", str(value)).casefold()


def _configured_course_ids(course_ids, course):
    configured = {str(value).strip().upper().split("-", 1)[0] for value in course_ids}
    return bool(course_code(course) and course_code(course) in configured)


def is_general_education_course(course, general_education_course_ids=()):
    course_id = str(course.get("course_id", "")).strip().upper()
    department = course.get("department")
    return (
        course_id.startswith(("CC", "GS"))
        or department in {"核心通識課程", "通識教育中心"}
        or course.get("course_type") in {"CC", "GS", "核心必修", "通識選修"}
        or _configured_course_ids(general_education_course_ids, course)
    )


def general_education_credit_eligible(
    course,
    department,
    general_education_course_ids=(),
):
    if not is_general_education_course(course, general_education_course_ids):
        return None
    return course.get("department") != department


def is_interest_physical_education(course, rules):
    classification = rules["course_classifications"]
    if _configured_course_ids(
        classification["interest_physical_education_course_ids"],
        course,
    ):
        return True
    name = normalized_course_name(course.get("course_name", ""))
    return any(
        normalized_course_name(marker) in name
        for marker in classification["interest_physical_education_course_names"]
        if marker
    )


def is_freshman_physical_education(course, rules):
    classification = rules["course_classifications"]
    if _configured_course_ids(
        classification["freshman_physical_education_course_ids"],
        course,
    ):
        return True
    name = normalized_course_name(course.get("course_name", ""))
    return any(
        normalized_course_name(marker) in name
        for marker in classification["freshman_physical_education_course_names"]
        if marker
    )


def is_service_learning(course, rules):
    classification = rules["course_classifications"]
    if _configured_course_ids(
        classification["service_learning_course_ids"],
        course,
    ):
        return True
    name = normalized_course_name(course.get("course_name", ""))
    return any(
        normalized_course_name(marker) in name
        for marker in classification["service_learning_course_name_keywords"]
        if marker
    )


def _course_category(course, department, category_ids, rules):
    classification = rules["course_classifications"]
    name = normalized_course_name(course.get("course_name", ""))
    if (
        _configured_course_ids(classification["chinese_general_course_ids"], course)
        or any(
            normalized_course_name(marker) in name
            for marker in classification["chinese_general_course_names"]
        )
    ):
        return "chinese"
    if (
        _configured_course_ids(classification["chinese_writing_course_ids"], course)
        or any(
            normalized_course_name(marker) in name
            for marker in classification["chinese_writing_course_names"]
        )
    ):
        return "chinese"
    foreign_ids = classification["foreign_language_course_ids_by_department"].get(
        department,
        [],
    )
    if _configured_course_ids(foreign_ids, course):
        return "foreign_language"
    if is_service_learning(course, rules):
        return "service_learning"
    if is_freshman_physical_education(course, rules):
        return "freshman_physical_education"
    if is_interest_physical_education(course, rules):
        return "interest_physical_education"
    if general_education_credit_eligible(course, department, category_ids):
        return "general_education"
    if course.get("department") == department and not is_general_education_course(
        course,
        category_ids,
    ):
        return "major"
    return ""


def _credit_by_course_id(courses):
    credits = {}
    for course in courses:
        code = course_code(course)
        value = course.get("credits")
        if (
            code
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
            and value >= 0
        ):
            credits[code] = max(credits.get(code, 0), value)
    return credits


def _credits_for_ids(courses, course_ids):
    credit_map = _credit_by_course_id(courses)
    return sum(credit_map.get(course_id, 0) for course_id in set(course_ids))


def _manual_credits(profile, field):
    value = profile.get(field, 0)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


def _comma_separated_values(value):
    return {
        part.strip()
        for part in re.split(r"[,，、;；\n]", str(value))
        if part.strip() and part.strip() not in {"沒有", "無", "未提供", "不確定"}
    }


def calculate_graduation_progress(
    profile,
    completed_course_ids,
    course_catalog,
    draft_courses,
    general_education_course_ids,
    rules,
    department,
):
    """計算可由課程資料核對的門檻進度，保留無法判定項目的說明。"""
    completed_ids = {
        str(value).strip().upper().split("-", 1)[0]
        for value in completed_course_ids
        if value
    }
    classifications = rules["course_classifications"]
    completed_service_ids = {
        str(value).strip().upper().split("-", 1)[0]
        for value in re.findall(
            r"\b[A-Z]{2,3}\d{3,4}(?:-[A-Z0-9*]+)?\b",
            str(profile.get("completed_service_learning_course_ids", "")).upper(),
        )
    }
    completed_ids.update(completed_service_ids)
    completed_by_id = {}
    for course in course_catalog:
        code = course_code(course)
        if code in completed_ids:
            previous = completed_by_id.get(code)
            if previous is None or (
                isinstance(course.get("credits"), (int, float))
                and course.get("credits", 0) > previous.get("credits", 0)
            ):
                completed_by_id[code] = course

    planned_by_id = {}
    for course in draft_courses:
        code = course_code(course)
        if code and code not in completed_ids:
            previous = planned_by_id.get(code)
            if previous is None or (
                isinstance(course.get("credits"), (int, float))
                and course.get("credits", 0) > previous.get("credits", 0)
            ):
                planned_by_id[code] = course

    combined_catalog = list(course_catalog) + list(draft_courses)
    known_completed_courses = list(completed_by_id.values())
    planned_courses = list(planned_by_id.values())
    category_ids = set(general_education_course_ids)

    def categorized_credits(courses, category):
        course_ids = {
            course_code(course)
            for course in courses
            if _course_category(course, department, category_ids, rules) == category
        }
        return _credits_for_ids(combined_catalog, course_ids)

    manual_fields = {
        "total": "completed_total_credits",
        "major": "completed_major_credits",
        "chinese": "completed_chinese_credits",
        "foreign_language": "completed_foreign_language_credits",
        "general_education": "completed_general_education_credits",
    }
    completed_credits = {
        "total": max(
            _credits_for_ids(combined_catalog, completed_ids),
            _manual_credits(profile, manual_fields["total"]),
        ),
        "major": max(
            categorized_credits(known_completed_courses, "major"),
            _manual_credits(profile, manual_fields["major"]),
        ),
        "chinese": max(
            categorized_credits(known_completed_courses, "chinese"),
            _manual_credits(profile, manual_fields["chinese"]),
        ),
        "foreign_language": max(
            categorized_credits(known_completed_courses, "foreign_language"),
            _manual_credits(profile, manual_fields["foreign_language"]),
        ),
        "general_education": max(
            categorized_credits(known_completed_courses, "general_education"),
            _manual_credits(profile, manual_fields["general_education"]),
        ),
    }
    planned_credits = {
        "total": _credits_for_ids(combined_catalog, planned_by_id),
        "major": categorized_credits(planned_courses, "major"),
        "chinese": categorized_credits(planned_courses, "chinese"),
        "foreign_language": categorized_credits(planned_courses, "foreign_language"),
        "general_education": categorized_credits(planned_courses, "general_education"),
    }

    graduation_rules = rules["graduation_credits"]
    extra_credits = _manual_credits(profile, "double_major_extra_credits")
    total_required = graduation_rules["minimum"] + max(
        extra_credits,
        graduation_rules["default_double_major_extra_credits"],
    )
    rows = []

    def add_credit_row(label, requirement, category, detail=""):
        done = completed_credits[category]
        planned = planned_credits[category]
        rows.append({
            "門檻項目": label,
            "要求": str(requirement) + " 學分",
            "已修": done,
            "本學期草案": planned,
            "尚缺": max(0, requirement - done - planned),
            "說明": detail,
        })

    add_credit_row(
        "最低畢業總學分",
        total_required,
        "total",
        "基本門檻 "
        + str(graduation_rules["minimum"])
        + " 學分；雙主修等額外學分 "
        + str(max(extra_credits, graduation_rules["default_double_major_extra_credits"]))
        + " 學分。",
    )
    major_requirement = graduation_rules["major_credit_requirements"].get(department)
    if major_requirement is None:
        rows.append({
            "門檻項目": "系必選修",
            "要求": "依系所規定",
            "已修": completed_credits["major"],
            "本學期草案": planned_credits["major"],
            "尚缺": "無法核對",
            "說明": "請在 ncu_rules.json 設定此系必選修畢業學分總額。",
        })
    else:
        add_credit_row("系必選修", major_requirement, "major")
    for key, label in [
        ("chinese", "國文"),
        ("foreign_language", "外文"),
        ("general_education", "通識"),
    ]:
        required = rules["requirements"][key]["credits"]
        add_credit_row(label, required, key)

    pe_rule = rules["requirements"]["physical_education"]
    freshman_limit = pe_rule["freshman_semesters"]
    interest_limit = pe_rule["interest_semesters"]
    completed_freshman = max(
        min(
            _manual_credits(profile, "completed_freshman_pe_semesters"),
            freshman_limit,
        ),
        min(
            sum(
                1
                for course in known_completed_courses
                if is_freshman_physical_education(course, rules)
            ),
            freshman_limit,
        ),
    )
    completed_interest_names = {
        normalized_course_name(value)
        for value in _comma_separated_values(
            profile.get("completed_interest_pe_names", "")
        )
    }
    completed_interest_names.update(
        normalized_course_name(course.get("course_name", ""))
        for course in known_completed_courses
        if is_interest_physical_education(course, rules)
    )
    planned_freshman = min(
        sum(
            1
            for course in planned_courses
            if is_freshman_physical_education(course, rules)
        ),
        max(0, freshman_limit - completed_freshman),
    )
    planned_interest_names = {
        normalized_course_name(course.get("course_name", ""))
        for course in planned_courses
        if is_interest_physical_education(course, rules)
    } - completed_interest_names
    completed_interest_count = min(len(completed_interest_names), interest_limit)
    planned_interest_count = min(
        len(planned_interest_names),
        max(0, interest_limit - completed_interest_count),
    )
    pe_completed = completed_freshman + completed_interest_count
    pe_planned = planned_freshman + planned_interest_count
    rows.append({
        "門檻項目": "體育修課學期",
        "要求": str(pe_rule["semesters"]) + " 學期",
        "已修": pe_completed,
        "本學期草案": pe_planned,
        "尚缺": max(0, pe_rule["semesters"] - pe_completed - pe_planned),
        "說明": (
            "大一體育 "
            + str(completed_freshman + planned_freshman)
            + "/"
            + str(freshman_limit)
            + " 學期；興趣體育 "
            + str(completed_interest_count + planned_interest_count)
            + "/"
            + str(interest_limit)
            + " 門且課名不重複。"
        ),
    })

    completed_service_ids.update(
        course_code(course)
        for course in known_completed_courses
        if is_service_learning(course, rules)
    )
    planned_service_ids = {
        course_code(course)
        for course in planned_courses
        if course_code(course) and is_service_learning(course, rules)
    } - completed_service_ids
    service_required = rules["requirements"]["service_learning"]["semesters"]
    rows.append({
        "門檻項目": "服務學習",
        "要求": str(service_required) + " 學期",
        "已修": len(completed_service_ids),
        "本學期草案": len(planned_service_ids),
        "尚缺": max(0, service_required - len(completed_service_ids) - len(planned_service_ids)),
        "說明": "以不重複課號計算。",
    })

    exam_rules = rules["english_exam"]
    if department in exam_rules["exempt_departments"]:
        english_reminder = "英美語文學系免英文能力鑑定。"
    else:
        english_reminder = "英文能力鑑定門檻："
        english_reminder += "、".join(
            college + " " + str(score)
            for college, score in exam_rules["minimum_scores_by_college"].items()
        )
        english_reminder += "；請依所屬學院及最新校規確認。"

    return {
        "rows": rows,
        "reminders": [
            "學生學習護照至少 "
            + str(rules["non_schedule_requirements"]["learning_passport_hours"])
            + " 小時。",
            english_reminder,
        ],
        "completed_course_ids": completed_ids,
        "planned_course_ids": set(planned_by_id),
    }
