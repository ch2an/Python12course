import argparse
import json
import tomllib
from pathlib import Path

from course_review_store import (
    CourseReviewStoreError,
    build_legacy_review_records,
    import_legacy_course_reviews,
    supabase_credentials,
)
from course_reviews import load_course_reviews


PROJECT_ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(
        description="將既有課程評價 Excel 匯入 Supabase。"
    )
    parser.add_argument(
        "--excel",
        type=Path,
        default=PROJECT_ROOT / "course_reviews.xlsx",
        help="課程評價 Excel 路徑",
    )
    parser.add_argument(
        "--courses",
        type=Path,
        default=PROJECT_ROOT / "courses.json",
        help="課程 JSON 路徑，用於配對課號",
    )
    parser.add_argument(
        "--secrets",
        type=Path,
        default=PROJECT_ROOT / ".streamlit" / "secrets.toml",
        help="包含 Supabase 設定的 TOML 檔案",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只檢查及統計，不連線或寫入 Supabase",
    )
    args = parser.parse_args()

    reviews, error = load_course_reviews(args.excel)
    if error:
        parser.error(error)
    try:
        courses = json.loads(args.courses.read_text(encoding="utf-8"))
    except OSError as error:
        parser.error("讀取課程 JSON 失敗：" + str(error))
    except json.JSONDecodeError as error:
        parser.error("課程 JSON 格式錯誤：" + str(error))
    if not isinstance(courses, list):
        parser.error("課程 JSON 最外層必須是陣列。")

    records = build_legacy_review_records(reviews, courses)
    matched_count = sum(bool(record["course_id"]) for record in records)
    print(
        "檢查完成："
        + str(len(records))
        + " 筆既有摘要，"
        + str(matched_count)
        + " 筆可配對到課號。"
    )
    if args.dry_run:
        print("Dry run：未連線、未寫入資料庫。")
        return 0

    try:
        with args.secrets.open("rb") as secrets_file:
            secrets = tomllib.load(secrets_file)
    except OSError as error:
        parser.error("讀取 secrets 檔案失敗：" + str(error))
    except tomllib.TOMLDecodeError as error:
        parser.error("secrets TOML 格式錯誤：" + str(error))
    try:
        credentials = supabase_credentials(secrets)
    except CourseReviewStoreError as error:
        parser.error(str(error))
    if not credentials:
        parser.error(
            "請在 secrets 檔案設定 SUPABASE_URL 和 SUPABASE_KEY。"
        )
    url, key = credentials
    try:
        processed = import_legacy_course_reviews(url, key, records)
    except CourseReviewStoreError as error:
        parser.error(str(error))
    print(
        "已送出 "
        + str(processed)
        + " 筆；重複資料會依 legacy_key 略過，不會重複新增。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
