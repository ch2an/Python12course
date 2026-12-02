import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import UUID

import requests
from streamlit.errors import StreamlitSecretNotFoundError

from course_reviews import split_review_tags


class CourseReviewStoreError(Exception):
    pass


def _clean_text(value):
    return "" if value is None else str(value).strip()


def secret_value(secrets, name):
    try:
        value = secrets[name]
    except (KeyError, StreamlitSecretNotFoundError):
        return None
    value = str(value).strip()
    return value or None


def supabase_credentials(secrets):
    url = secret_value(secrets, "SUPABASE_URL")
    key = secret_value(secrets, "SUPABASE_KEY")
    if not url or not key:
        return None
    url = url.rstrip("/")
    parsed_url = urlsplit(url)
    local_http = (
        parsed_url.scheme == "http"
        and parsed_url.hostname in {"localhost", "127.0.0.1", "::1"}
    )
    if not parsed_url.netloc or (
        parsed_url.scheme != "https" and not local_http
    ):
        raise CourseReviewStoreError(
            "SUPABASE_URL 必須使用 HTTPS（本機測試可使用 localhost）。"
        )
    return url, key


def _request(url, key, method, params=None, payload=None, prefer=None):
    headers = {
        "apikey": key,
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    try:
        response = requests.request(
            method,
            url + "/rest/v1/course_reviews",
            headers=headers,
            params=params,
            json=payload,
            timeout=(3, 15),
        )
    except requests.RequestException as error:
        raise CourseReviewStoreError(
            "無法連線到 Supabase：" + str(error)
        ) from error
    if not response.ok:
        detail = response.text[:500].strip()
        raise CourseReviewStoreError(
            "Supabase 回應錯誤（"
            + str(response.status_code)
            + "）："
            + (detail or "未提供錯誤說明")
        )
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as error:
        raise CourseReviewStoreError(
            "Supabase 回傳的內容不是有效 JSON。"
        ) from error


def normalize_review_record(record):
    tags = record.get("tags", [])
    if isinstance(tags, list):
        tag_list = split_review_tags(" ".join(str(tag) for tag in tags))
    else:
        tag_list = split_review_tags(tags)
    review_text = str(
        record.get("review_text", record.get("summary", ""))
    ).strip()
    date_value = (
        record.get("review_date")
        or record.get("date")
        or str(record.get("created_at", ""))[:10]
    )
    normalized = dict(record)
    normalized.update({
        "date": str(date_value),
        "summary": review_text,
        "tags": " ".join("#" + tag for tag in tag_list),
        "tag_list": tag_list,
    })
    return normalized


def load_course_reviews_from_supabase(url, key, status="approved"):
    if status not in {"approved", "pending", "rejected"}:
        raise ValueError("課程評價狀態無效。")
    result = _request(
        url,
        key,
        "GET",
        params={
            "select": (
                "id,course_id,offering_id,course_name,teacher,semester,"
                "review_date,rating,review_text,tags,source,status,"
                "attests_taken,created_at,legacy_key"
            ),
            "status": "eq." + status,
            "order": "created_at.desc",
            "limit": "1000",
        },
    )
    if not isinstance(result, list):
        raise CourseReviewStoreError("Supabase 評價資料格式不正確。")
    return [normalize_review_record(review) for review in result]


def submit_course_review(url, key, review):
    rating = review.get("rating")
    if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
        raise ValueError("星等必須是 1 到 5 的整數。")
    review_text = _clean_text(review.get("review_text"))
    if not review_text:
        raise ValueError("請輸入修課心得。")
    if len(review_text) > 3000:
        raise ValueError("修課心得不可超過 3000 個字元。")
    if not review.get("attests_taken"):
        raise ValueError("投稿前請確認你確實修過這門課。")
    tags = split_review_tags(review.get("tags", []))
    if len(tags) > 10 or any(len(tag) > 30 for tag in tags):
        raise ValueError("標籤最多 10 個，每個標籤不可超過 30 個字元。")
    course_id = _clean_text(review.get("course_id"))
    offering_id = _clean_text(review.get("offering_id"))
    payload = {
        "course_id": course_id or None,
        "offering_id": offering_id or None,
        "course_name": _clean_text(review.get("course_name")),
        "teacher": _clean_text(review.get("teacher")),
        "semester": _clean_text(review.get("semester")),
        "review_date": review.get("review_date"),
        "rating": rating,
        "review_text": review_text,
        "tags": tags,
        "source": "student",
        "status": "pending",
        "attests_taken": True,
    }
    required_fields = [
        "course_name",
        "teacher",
        "semester",
    ]
    if any(not payload[field] for field in required_fields):
        raise ValueError("課程、授課教師與學期資料不完整。")
    result = _request(
        url,
        key,
        "POST",
        payload=payload,
        prefer="return=representation",
    )
    if not isinstance(result, list) or not result:
        raise CourseReviewStoreError("Supabase 未回傳已接收的投稿資料。")
    return normalize_review_record(result[0])


def moderate_course_review(url, key, review_id, status):
    if status not in {"approved", "rejected"}:
        raise ValueError("審核狀態只能是通過或退回。")
    try:
        normalized_id = str(UUID(str(review_id)))
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("課程評價識別碼無效。") from error
    result = _request(
        url,
        key,
        "PATCH",
        params={
            "id": "eq." + normalized_id,
            "status": "eq.pending",
        },
        payload={
            "status": status,
            "moderated_at": datetime.now(timezone.utc).isoformat(),
        },
        prefer="return=representation",
    )
    if not isinstance(result, list) or not result:
        raise CourseReviewStoreError("找不到要審核的投稿，資料未更新。")
    return normalize_review_record(result[0])


def merge_course_reviews(*review_groups):
    merged = []
    seen = set()
    for group in review_groups:
        for review in group:
            normalized = normalize_review_record(review)
            identity = (
                normalized.get("course_name", "").strip().casefold(),
                normalized.get("teacher", "").strip().casefold(),
                normalized.get("semester", "").strip().casefold(),
                normalized.get("date", ""),
                normalized.get("summary", "").strip().casefold(),
                normalized.get("tags", "").strip().casefold(),
                normalized.get("rating"),
            )
            if identity not in seen:
                seen.add(identity)
                merged.append(normalized)
    return merged


def attach_approved_reviews_to_courses(courses, reviews):
    approved_reviews = [
        review
        for review in reviews
        if review.get("status") == "approved"
    ]
    result = []
    for course in courses:
        course_id = str(course.get("course_id", "")).strip().casefold()
        course_name = re.sub(
            r"\s+",
            " ",
            str(course.get("course_name", "")).strip(),
        ).casefold()
        course_teacher = str(course.get("teacher", "")).strip().casefold()
        matched_reviews = []
        for review in approved_reviews:
            review_course_id = str(review.get("course_id", "")).strip().casefold()
            review_name = re.sub(
                r"\s+",
                " ",
                str(review.get("course_name", "")).strip(),
            ).casefold()
            review_teacher = str(review.get("teacher", "")).strip().casefold()
            if review_course_id and course_id:
                matches = review_course_id == course_id
            else:
                matches = (
                    review_name == course_name
                    and bool(course_name)
                    and review_teacher == course_teacher
                )
            if matches:
                normalized = normalize_review_record(review)
                matched_reviews.append({
                    "semester": normalized.get("semester", ""),
                    "teacher": normalized.get("teacher", ""),
                    "rating": normalized.get("rating"),
                    "text": normalized["summary"],
                    "tags": normalized["tag_list"],
                    "source": normalized.get("source", "curated_summary"),
                })
        result.append({
            **course,
            "community_reviews": matched_reviews,
        })
    return result


def build_legacy_review_records(reviews, courses):
    course_matches = {}
    for review in reviews:
        review_name = re.sub(
            r"\s+",
            " ",
            str(review.get("course_name", "")).strip(),
        ).casefold()
        review_teacher = str(review.get("teacher", "")).strip().casefold()
        exact_matches = {
            str(course.get("course_id", "")).strip()
            for course in courses
            if str(course.get("course_id", "")).strip()
            and re.sub(
                r"\s+",
                " ",
                str(course.get("course_name", "")).strip(),
            ).casefold() == review_name
            and str(course.get("teacher", "")).strip().casefold() == review_teacher
        }
        name_matches = {
            str(course.get("course_id", "")).strip()
            for course in courses
            if str(course.get("course_id", "")).strip()
            and re.sub(
                r"\s+",
                " ",
                str(course.get("course_name", "")).strip(),
            ).casefold() == review_name
        }
        matching_ids = exact_matches or name_matches
        canonical = json.dumps(
            [
                review.get("date", ""),
                review.get("semester", ""),
                review.get("teacher", ""),
                review.get("course_name", ""),
                review.get("summary", ""),
                review.get("tags", ""),
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        course_id = next(iter(matching_ids)) if len(matching_ids) == 1 else None
        course_matches[hashlib.sha256(canonical.encode("utf-8")).hexdigest()] = {
            "legacy_key": hashlib.sha256(
                canonical.encode("utf-8")
            ).hexdigest(),
            "course_id": course_id,
            "offering_id": None,
            "course_name": str(review.get("course_name", "")).strip(),
            "teacher": str(review.get("teacher", "")).strip(),
            "semester": str(review.get("semester", "")).strip(),
            "review_date": str(review.get("date", "")).strip() or None,
            "rating": None,
            "review_text": str(review.get("summary", "")).strip(),
            "tags": split_review_tags(review.get("tags", "")),
            "source": "legacy_opt_summary",
            "status": "approved",
            "attests_taken": False,
        }
    return list(course_matches.values())


def import_legacy_course_reviews(url, key, records, batch_size=100):
    if not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("每批匯入筆數必須是正整數。")
    if not records:
        return 0
    for start in range(0, len(records), batch_size):
        _request(
            url,
            key,
            "POST",
            params={"on_conflict": "legacy_key"},
            payload=records[start:start + batch_size],
            prefer="resolution=ignore-duplicates,return=minimal",
        )
    return len(records)
