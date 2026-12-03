import json
import tempfile
import unittest
from pathlib import Path

import app
import scrape_demo


class ScrapeDemoTests(unittest.TestCase):
    def test_load_curriculum_accepts_separate_minor_course_maps(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "college_curricula": [{
                "college": "工學院",
                "program": "工學院學士班",
                "admission_year": 114,
                "minimum_graduation_credits": 128,
                "credit_categories": [{
                    "name": "共同必修",
                    "minimum_credits": 25,
                    "maximum_credits": 25,
                }],
                "common_requirements": [{
                    "name": "通識",
                    "credits": 14,
                    "course_ids": ["CC0424"],
                }],
                "course_requirements": [{
                    "term": "一年級上學期",
                    "name": "微積分",
                    "credits": 3,
                    "course_ids": ["MA1003"],
                }],
                "specialization_areas": [{
                    "name": "能源材料",
                    "credits": 53,
                    "appendix_url": "https://example.edu/area",
                }],
                "other_electives": {
                    "minimum_credits": 8,
                    "maximum_credits": 14,
                },
                "design_thinking": {
                    "minimum_credits": 2,
                    "course_ids": ["GS3064"],
                },
                "notes": ["114學年度入學適用"],
                "sources": [{
                    "name": "院級科目表",
                    "url": "https://example.edu/college-curriculum",
                }],
            }],
            "minor_curricula": [{
                "program": "數學科學組輔系",
                "required_courses": [{
                    "course_id": "MA2007",
                    "name": "線性代數 I",
                    "credits": 3,
                }],
                "elective_courses": [],
                "listed_courses": [{
                    "course_ids": ["PH1029", "PH1030"],
                    "name": "實驗物理與方法 I",
                    "credits": 12,
                }],
                "additional_requirement_groups": [{
                    "name": "指定設計課程",
                    "minimum_courses": 1,
                    "courses": [{
                        "course_id": "CI3012",
                        "name": "鋼筋混凝土設計",
                        "credits": 3,
                    }],
                }],
                "alternative_group_requirements": [{
                    "name": "通訊組別擇一",
                    "minimum_groups_to_satisfy": 1,
                    "groups": [{
                        "name": "資訊通訊組",
                        "minimum_credits": 6,
                        "courses": [
                            {"course_id": "CO2012", "name": "資料結構", "credits": 3},
                            {"course_id": "CO2014", "name": "演算法", "credits": 3},
                        ],
                    }, {
                        "name": "電通訊組",
                        "minimum_credits": 6,
                        "courses": [
                            {"course_id": "CO2003", "name": "電磁學 I", "credits": 3},
                            {"course_id": "CO2004", "name": "電磁學 II", "credits": 3},
                        ],
                    }],
                }],
                "external_credit_group_requirements": [{
                    "name": "科學能力課群",
                    "minimum_credits": 4,
                    "reference": "地科院學士班應修科目表附表一",
                }],
                "sources": [{
                    "name": "官方輔系科目表",
                    "url": "https://example.edu/minor",
                }],
            }],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(error, "")
        self.assertEqual(
            loaded["minor_curricula"][0]["required_courses"][0]["course_id"],
            "MA2007",
        )
        self.assertEqual(
            loaded["minor_curricula"][0]["listed_courses"][0]["course_ids"],
            ["PH1029", "PH1030"],
        )
        self.assertEqual(
            loaded["minor_curricula"][0]["additional_requirement_groups"][0][
                "minimum_courses"
            ],
            1,
        )
        self.assertEqual(
            loaded["minor_curricula"][0]["alternative_group_requirements"][0][
                "minimum_groups_to_satisfy"
            ],
            1,
        )
        self.assertEqual(
            loaded["college_curricula"][0]["admission_year"],
            114,
        )
        self.assertEqual(
            loaded["minor_curricula"][0]["external_credit_group_requirements"][0][
                "minimum_credits"
            ],
            4,
        )

    def test_load_curriculum_accepts_user_provided_college_rules(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "college_curricula": [{
                "college": "理學院",
                "program": "理學院學士班",
                "admission_year": 114,
                "minimum_graduation_credits": 128,
                "credit_categories": [{
                    "name": "班訂跨院選修",
                    "minimum_credits": 6,
                    "maximum_credits": None,
                }],
                "common_requirements": [],
                "course_requirements": [],
                "selection_requirements": [{
                    "name": "自然科學基礎課程擇二",
                    "choose_count": 2,
                    "options": [
                        {"name": "普通物理 A", "course_ids": ["PH1031", "PH1032"], "credits": 12},
                        {"name": "普通化學 I／II", "course_ids": ["CM1009", "CM1010"], "credits": 12},
                        {"name": "普通生物學", "course_ids": ["LS1013", "LS1014"], "credits": 12},
                    ],
                }, {
                    "name": "院訂必選課程",
                    "minimum_choices": 2,
                    "minimum_credits": 6,
                    "options": [
                        {"name": "電路學 I", "course_ids": ["EE2002"], "credits": 3},
                        {"name": "工程數學", "course_ids": ["EE1010"], "credits": 3},
                        {"name": "離散數學", "course_ids": ["CE2003"], "credits": 3},
                        {
                            "name": "計算機概論 II 及實習 II",
                            "course_ids": ["CE1002", "CE1004"],
                            "course_count": 2,
                            "credits": 4,
                        },
                    ],
                }],
                "cross_college_electives": {
                    "minimum_credits": 6,
                    "colleges": [{
                        "name": "管理學院",
                        "courses": [{
                            "name": "企業概論",
                            "course_ids": ["KM1021"],
                            "credits": 3,
                        }],
                    }],
                },
                "specialization_requirements": {
                    "first_domain_minimum_credits": 31,
                    "second_domain_minimum_credits": 20,
                },
                "double_major_requirements": {
                    "required_course_ids": ["MA1001", "MA1002"],
                    "notes": ["最多修習兩個科學基礎進階領域。"],
                },
                "specialization_areas": [],
                "notes": ["官方網址未附；依使用者提供文字登錄。"],
                "sources": [{
                    "name": "使用者提供之理學院學士班規章文字",
                    "source_type": "user_provided",
                }],
            }],
            "minor_curricula": [],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(error, "")
        self.assertEqual(loaded["college_curricula"][0]["admission_year"], 114)
        self.assertEqual(
            loaded["college_curricula"][0]["selection_requirements"][0]["choose_count"],
            2,
        )
        self.assertEqual(
            loaded["college_curricula"][0]["selection_requirements"][1][
                "minimum_choices"
            ],
            2,
        )

    def test_load_curriculum_accepts_graduate_curriculum_without_course_ids(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "graduate_curricula": [{
                "department": "會計研究所",
                "program": "ERP碩士在職專班",
                "admission_year": 109,
                "required_credits": 18,
                "elective_credits": 21,
                "minimum_course_credits": 39,
                "required_courses": [{
                    "name": "財務會計",
                    "credits": 3,
                }],
                "elective_requirements": [{
                    "category": "會計相關課程",
                    "minimum_credits": 9,
                    "courses": [{
                        "name": "未標示學分的選修課",
                        "credits": None,
                    }],
                    "course_choice_groups": [{
                        "name": "第二學期擇一",
                        "minimum_courses": 1,
                        "credits_per_course": 2,
                        "course_names": ["管理經濟學", "金融衍生物"],
                    }],
                }],
                "notes": ["課程視實際開課情形調整。"],
                "sources": [{
                    "name": "會計所ERP專班修業辦法(109學年入學適用_1141217更新).pdf",
                    "source_type": "user_provided",
                }],
            }],
            "minor_curricula": [],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(error, "")
        self.assertEqual(loaded["graduate_curricula"][0]["admission_year"], 109)
        self.assertEqual(
            loaded["graduate_curricula"][0]["elective_requirements"][0][
                "course_choice_groups"
            ][0]["minimum_courses"],
            1,
        )
        self.assertIsNone(
            loaded["graduate_curricula"][0]["elective_requirements"][0][
                "courses"
            ][0]["credits"]
        )

    def test_load_curriculum_rejects_invalid_minor_course_lists(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "minor_curricula": [{
                "program": "數學科學組輔系",
                "required_courses": [],
                "elective_courses": [],
                "listed_courses": "PH1027",
                "sources": [{
                    "name": "官方輔系科目表",
                    "url": "https://example.edu/minor",
                }],
            }],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(loaded, {})
        self.assertIn("listed_courses", error)

    def test_load_curriculum_rejects_invalid_college_credit_range(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "college_curricula": [{
                "college": "工學院",
                "program": "工學院學士班",
                "admission_year": 114,
                "minimum_graduation_credits": 128,
                "credit_categories": [{
                    "name": "院必修",
                    "minimum_credits": 30,
                    "maximum_credits": 25,
                }],
                "sources": [{
                    "name": "院級科目表",
                    "url": "https://example.edu/college-curriculum",
                }],
            }],
            "minor_curricula": [],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(loaded, {})
        self.assertIn("最低、最高學分", error)

    def test_load_curriculum_rejects_unsatisfied_minor_group_minimum(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "minor_curricula": [{
                "program": "土木工程學系輔系",
                "required_courses": [],
                "elective_courses": [],
                "listed_courses": [],
                "additional_requirement_groups": [{
                    "name": "指定設計課程",
                    "minimum_courses": 2,
                    "courses": [{
                        "course_id": "CI3012",
                        "name": "鋼筋混凝土設計",
                        "credits": 3,
                    }],
                }],
                "sources": [{
                    "name": "官方輔系科目表",
                    "url": "https://example.edu/minor",
                }],
            }],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(loaded, {})
        self.assertIn("最低門數", error)

    def test_load_curriculum_rejects_unreachable_alternative_group_credits(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "minor_curricula": [{
                "program": "通訊工程學系輔系",
                "required_courses": [],
                "elective_courses": [],
                "alternative_group_requirements": [{
                    "name": "通訊組別擇一",
                    "minimum_groups_to_satisfy": 1,
                    "groups": [{
                        "name": "資訊通訊組",
                        "minimum_credits": 7,
                        "courses": [
                            {"course_id": "CO2012", "name": "資料結構", "credits": 3},
                            {"course_id": "CO2014", "name": "演算法", "credits": 3},
                        ],
                    }],
                }],
                "sources": [{
                    "name": "官方輔系科目表",
                    "url": "https://example.edu/minor",
                }],
            }],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(loaded, {})
        self.assertIn("最低學分", error)

    def test_load_curriculum_rejects_invalid_external_credit_group(self):
        curriculum = {
            "department_curricula": [],
            "general_education_categories": [],
            "minor_curricula": [{
                "program": "院學士班輔系",
                "required_courses": [],
                "elective_courses": [],
                "external_credit_group_requirements": [{
                    "name": "科學能力課群",
                    "minimum_credits": 0,
                    "reference": "地科院學士班應修科目表附表一",
                }],
                "sources": [{
                    "name": "官方輔系科目表",
                    "url": "https://example.edu/minor",
                }],
            }],
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "curriculum.json"
            path.write_text(json.dumps(curriculum), encoding="utf-8")

            loaded, error = app.load_curriculum(str(path))

        self.assertEqual(loaded, {})
        self.assertIn("最低學分", error)

    def test_extracts_course_fields_and_original_periods(self):
        page = """
        <table>
          <tr class="odd">
            <td>07001<br />CC0109-*</td>
            <td>Art of Asia
              <span class="engclass">亞洲藝術</span>
              <span class="descript">[Code Card:Optional][Not for preliminary]</span>
            </td>
            <td>I-JAN,LEE</td>
            <td>2</td>
            <td><span class="classtime">Wed34/TR-A203<br /></span></td>
            <td>Elective</td>
          </tr>
        </table>
        """

        courses = scrape_demo.parse_courses(
            page,
            "1151",
            "核心通識課程",
            "https://cis.ncu.edu.tw/Course/main/query/byKeywords?semester=1151",
        )

        self.assertEqual(len(courses), 1)
        self.assertEqual(courses[0]["course_id"], "CC0109-*")
        self.assertEqual(courses[0]["course_name"], "亞洲藝術")
        self.assertEqual(courses[0]["teacher"], "I-JAN,LEE")
        self.assertEqual(courses[0]["credits"], 2)
        self.assertFalse(courses[0]["is_required"])
        self.assertEqual(courses[0]["offering_type"], "選修")
        self.assertEqual(courses[0]["code_card_requirement"], "可選")
        self.assertTrue(courses[0]["not_for_preliminary"])
        self.assertEqual(courses[0]["teacher_gmail"], "未提供")
        self.assertEqual(courses[0]["time"], "Wed34/TR-A203")
        self.assertEqual(
            courses[0]["meeting_times"],
            [{
                "day": "三",
                "periods": "34",
                "start": "10:00",
                "end": "11:50",
            }],
        )

    def test_converts_periods_using_ncu_clock_times(self):
        self.assertEqual(
            scrape_demo.parse_meeting_days("Mon1 Tue5 WedA"),
            [
                {"day": "一", "periods": "1", "start": "08:00", "end": "08:50"},
                {"day": "二", "periods": "5", "start": "13:00", "end": "13:50"},
                {"day": "三", "periods": "A", "start": "18:00", "end": "18:50"},
            ],
        )
        self.assertEqual(
            scrape_demo.parse_meeting_days("Mon45"),
            [
                {"day": "一", "periods": "4", "start": "11:00", "end": "11:50"},
                {"day": "一", "periods": "5", "start": "13:00", "end": "13:50"},
            ],
        )
        self.assertEqual(
            scrape_demo.parse_meeting_days("Mon4Z"),
            [{"day": "一", "periods": "4Z"}],
        )

    def test_extracts_required_status(self):
        page = """
        <table>
          <tr>
            <td>07002<br />CS1001-A</td>
            <td>Programming</td>
            <td>Teacher</td>
            <td>3</td>
            <td><span class="classtime">Tue12</span></td>
            <td>Required</td>
          </tr>
        </table>
        """

        courses = scrape_demo.parse_courses(
            page,
            "1151",
            "Computer Science",
            "https://cis.ncu.edu.tw/Course/main/query",
        )

        self.assertEqual(courses[0]["is_required"], True)
        self.assertEqual(courses[0]["offering_type"], "必修")

    def test_formats_password_card_and_preliminary_restrictions(self):
        self.assertEqual(
            scrape_demo.parse_course_restrictions(
                "[Code Card:Required][Not for preliminary]"
            ),
            ("需要", True),
        )
        self.assertEqual(
            scrape_demo.parse_course_restrictions("[Code Card:Optional]"),
            ("可選", None),
        )
        self.assertEqual(
            app.format_course_restrictions({
                "code_card_requirement": "需要",
                "not_for_preliminary": True,
            }),
            "需要密碼卡；不列入初選分發",
        )
        self.assertEqual(
            app.valid_teacher_gmail("teacher.name@gmail.com"),
            "teacher.name@gmail.com",
        )
        self.assertEqual(app.valid_teacher_gmail("teacher@dept.ncu.edu.tw"), "")

    def test_extracts_selected_term(self):
        page = "<select><option selected value='1151'>2026 Fall</option></select>"
        self.assertEqual(scrape_demo.get_term(page), "1151")

    def test_finds_the_general_education_department(self):
        departments = [
            {"deptName": ["核心通識課程", "Core and Generals Education Courses"], "key": "1151:0-0099-0"},
        ]
        department = scrape_demo.find_department(departments, "通識")
        self.assertEqual(department["key"], "1151:0-0099-0")

    def test_keeps_different_semesters_separate(self):
        courses = [
            {"semester": "1151", "course_id": "GE1001"},
            {"semester": "1152", "course_id": "EE5001"},
        ]
        result = app.courses_for_semester(courses, "1151")
        self.assertEqual([course["course_id"] for course in result], ["GE1001"])

    def test_department_list_includes_english_and_excludes_core_general_education(self):
        courses = [
            {"department": "中國文學系"},
            {"department": "英美語文學系"},
            {"department": "核心通識課程"},
            {"department": "通識教育中心"},
            {"department": "數學系"},
        ]

        departments = app.departments_for_selection(courses)

        self.assertEqual(departments, ["中國文學系", "英美語文學系", "數學系"])

    def test_general_education_has_separate_type_and_category_filters(self):
        courses = [
            {"course_id": "CORE1", "department": "核心通識課程"},
            {"course_id": "GS1", "department": "通識教育中心"},
            {"course_id": "CS1", "department": "資訊工程學系"},
        ]

        general_courses = app.filter_course_scope(
            courses,
            "通識課程",
            "",
            {"GS1": "藝術"},
        )
        art_courses = app.filter_course_scope(
            courses,
            "通識課程",
            "藝術",
            {"GS1": "藝術"},
        )

        self.assertEqual(
            [course["course_id"] for course in general_courses],
            ["CORE1", "GS1"],
        )
        self.assertEqual([course["course_id"] for course in art_courses], ["GS1"])
        self.assertEqual(app.course_type_label(courses[0]), "核心通識")
        self.assertEqual(app.course_type_label(courses[1]), "一般通識")

    def test_schedule_course_filter_allows_blank_class_and_unlimited_courses(self):
        courses = [
            {
                "course_id": "CS201-A",
                "department": "資工系",
                "target_year": "大二",
                "section": "甲",
            },
            {
                "course_id": "CS201-B",
                "department": "資工系",
                "target_year": "大二",
                "section": "乙",
            },
            {
                "course_id": "GE101-*",
                "department": "資工系",
                "target_year": "不限",
                "section": "*",
            },
            {
                "course_id": "GE102-*",
                "department": "資工系",
                "target_year": "未提供",
                "section": "*",
            },
            {
                "course_id": "EE201-A",
                "department": "電機系",
                "target_year": "大二",
                "section": "甲",
            },
        ]

        all_classes = app.filter_schedule_courses(courses, "資工系", "大二", "")
        one_class = app.filter_schedule_courses(courses, "資工系", "大二", "甲")

        self.assertEqual(
            [course["course_id"] for course in all_classes],
            ["CS201-A", "CS201-B", "GE101-*", "GE102-*"],
        )
        self.assertEqual(
            [course["course_id"] for course in one_class],
            ["CS201-A", "GE101-*", "GE102-*"],
        )

    def test_compare_shows_official_category_or_uncategorized_label(self):
        courses = [
            {
                "offering_id": "A",
                "course_id": "GE1",
                "department": "通識教育中心",
                "teacher_gmail": "teacher@gmail.com",
                "sources": [{
                    "url": "https://example.edu/profile",
                    "fields": ["teacher_gmail"],
                }],
            },
            {
                "offering_id": "B",
                "course_id": "GE2",
                "department": "核心通識課程",
            },
        ]

        compared = app.compare_courses(
            courses,
            ["A", "B"],
            {"GE1": "人文藝術"},
        )

        self.assertEqual(compared[0]["general_education_category"], "人文藝術")
        self.assertEqual(compared[1]["general_education_category"], "未分類")
        self.assertEqual(compared[0]["teacher_gmail"], "teacher@gmail.com")
        self.assertEqual(compared[1]["teacher_gmail"], "")

    def test_default_scrape_does_not_include_1152(self):
        self.assertEqual(len(scrape_demo.DEFAULT_DEMO_QUERIES), 11)
        self.assertEqual(
            {semester for semester, department in scrape_demo.DEFAULT_DEMO_QUERIES},
            {"1151"},
        )
        self.assertEqual(
            {department for semester, department in scrape_demo.DEFAULT_DEMO_QUERIES},
            set(scrape_demo.DEFAULT_DEPARTMENTS + scrape_demo.GENERAL_EDUCATION_UNITS),
        )

    def test_week_calendar_uses_one_hour_rows(self):
        slots = app.hourly_time_slots()

        self.assertEqual(app.format_table_time(slots[0]), "08:00")
        self.assertEqual(app.format_table_time(slots[-1]), "22:00")
        self.assertTrue(all(
            later - earlier == 60
            for earlier, later in zip(slots, slots[1:])
        ))

    def test_recommendations_create_distinct_interest_based_options(self):
        courses = [
            {
                "offering_id": "1151-1",
                "course_id": "GE1",
                "course_name": "亞洲藝術",
                "credits": 2,
            },
            {
                "offering_id": "1151-2",
                "course_id": "GE2",
                "course_name": "自然科學導論",
                "credits": 2,
            },
        ]

        schedules, missing = app.recommend_schedules(
            courses,
            None,
            ["藝術"],
            2,
            2,
            2,
            [],
            {},
        )

        self.assertEqual(missing, [])
        self.assertEqual(len(schedules), 2)
        self.assertEqual(schedules[0]["courses"][0]["course_id"], "GE1")
        self.assertEqual(schedules[1]["courses"][0]["course_id"], "GE2")

    def test_recommendations_prioritize_courses_on_preferred_days(self):
        courses = [
            {
                "offering_id": "1151-1",
                "course_id": "GE1",
                "course_name": "課程一",
                "credits": 2,
                "meeting_times": [{"day": "一"}],
            },
            {
                "offering_id": "1151-2",
                "course_id": "GE2",
                "course_name": "課程二",
                "credits": 2,
                "meeting_times": [{"day": "三"}],
            },
        ]

        schedules, missing = app.recommend_schedules(
            courses,
            None,
            [],
            2,
            2,
            1,
            [],
            {},
            ["三"],
        )

        self.assertEqual(missing, [])
        self.assertEqual(schedules[0]["courses"][0]["course_id"], "GE2")

    def test_recommendations_prioritize_courses_overlapping_preferred_time_slots(self):
        courses = [
            {
                "offering_id": "1151-1",
                "course_id": "GE1",
                "course_name": "課程一",
                "credits": 2,
                "meeting_times": [{
                    "day": "三",
                    "start": "10:00",
                    "end": "10:50",
                }],
            },
            {
                "offering_id": "1151-2",
                "course_id": "GE2",
                "course_name": "課程二",
                "credits": 2,
                "meeting_times": [{
                    "day": "三",
                    "start": "09:00",
                    "end": "09:50",
                }],
            },
        ]

        schedules, missing = app.recommend_schedules(
            courses,
            None,
            [],
            2,
            2,
            1,
            [],
            {},
            [],
            ["三|540"],
        )

        self.assertEqual(missing, [])
        self.assertEqual(schedules[0]["courses"][0]["course_id"], "GE2")

    def test_recommendations_without_curriculum_stay_within_selected_department(self):
        courses = [
            {"course_id": "CH1", "department": "中國文學系"},
            {"course_id": "CORE1", "department": "核心通識課程"},
            {"course_id": "GS1", "department": "通識教育中心"},
            {"course_id": "MA1", "department": "數學系"},
        ]

        selected_department_courses = app.courses_for_recommendation(
            courses,
            "中國文學系",
            None,
        )
        all_courses = app.courses_for_recommendation(courses, "", None)

        self.assertEqual(
            [course["course_id"] for course in selected_department_courses],
            ["CH1", "CORE1", "GS1"],
        )
        self.assertEqual(len(all_courses), 4)

    def test_recommendations_include_verified_requirements_and_report_missing_ids(self):
        courses = [
            {
                "offering_id": "1151-1",
                "course_id": "CS1001",
                "course_name": "程式設計",
                "credits": 3,
            },
            {
                "offering_id": "1151-2",
                "course_id": "GE1",
                "course_name": "通識課程",
                "credits": 2,
            },
        ]
        curriculum = {
            "required_course_ids": ["CS1001", "CS9999"],
            "elective_course_ids": [],
        }

        schedules, missing = app.recommend_schedules(
            courses,
            curriculum,
            [],
            6,
            6,
            2,
            [],
            {},
        )

        self.assertEqual(missing, ["CS9999"])
        self.assertIn("CS1001", [
            course["course_id"] for course in schedules[0]["courses"]
        ])


if __name__ == "__main__":
    unittest.main()
