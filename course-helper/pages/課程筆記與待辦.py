import hashlib
import json
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

import streamlit as st

from app import courses_for_semester, format_course_time, format_semester, load_menu
from course_workspace import (
    load_course_workspace,
    save_course_workspace,
    save_media_upload,
)


def render_deadline_notifications(tasks):
    task_json = (
        json.dumps(tasks, ensure_ascii=True)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    component_html = """
<div style="font:14px sans-serif;color:#475569">
  <button id="enable-notifications" type="button">啟用瀏覽器系統通知</button>
  <span id="notification-status" role="status" style="margin-left:8px"></span>
</div>
<script>
const tasks = __TASKS__;
const button = document.getElementById("enable-notifications");
const status = document.getElementById("notification-status");

function checkTasks() {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const now = Date.now();
  for (const task of tasks) {
    if (task.completed || !task.notification_enabled || !task.due_at) continue;
    const deadline = new Date(task.due_at).getTime();
    const remindAt = deadline - task.reminder_hours_before * 60 * 60 * 1000;
    if (!Number.isFinite(deadline) || now < remindAt || now >= deadline) continue;
    const key = "course-helper-reminder:" + task.id + ":" + task.due_at
      + ":" + task.reminder_hours_before;
    try {
      if (localStorage.getItem(key)) continue;
      new Notification("課程期限將至", {
        body: task.course + "｜" + task.title
      });
      localStorage.setItem(key, "sent");
    } catch (error) {
      status.textContent = "瀏覽器無法顯示通知，請檢查通知權限。";
    }
  }
}

function updatePermissionStatus() {
  if (!("Notification" in window)) {
    status.textContent = "此瀏覽器不支援系統通知；期限仍會顯示在程式內。";
    button.disabled = true;
    return;
  }
  if (Notification.permission === "granted") {
    status.textContent = "瀏覽器通知已啟用。";
    button.disabled = true;
    checkTasks();
    return;
  }
  if (Notification.permission === "denied") {
    status.textContent = "通知權限已關閉；請到瀏覽器設定中允許通知。";
    button.disabled = true;
  } else {
    status.textContent = "點擊按鈕並允許通知，即可收到期限提醒。";
  }
}

button.addEventListener("click", () => {
  if (!("Notification" in window)) {
    updatePermissionStatus();
    return;
  }
  Notification.requestPermission()
    .then(() => updatePermissionStatus())
    .catch(() => {
      status.textContent = "無法取得通知權限；期限仍會顯示在程式內。";
    });
});

updatePermissionStatus();
window.setInterval(checkTasks, 60000);
</script>
""".replace("__TASKS__", task_json)
    st.iframe(
        component_html,
        height=58,
        alt="期限提醒的瀏覽器通知設定",
    )


st.title("課程筆記與待辦")
st.caption("選擇一堂已確定的課程，管理專屬筆記、照片、錄音和繳交期限。")

courses, course_error = load_menu("courses.json")
if course_error:
    st.error(course_error)
    st.stop()
if not courses:
    st.warning("目前沒有課程資料，請先準備 courses.json。")
    st.stop()

workspace_path = Path("course_workspace.json")
media_directory = Path("course_workspace_media")
workspace, workspace_error = load_course_workspace(workspace_path)
if workspace_error:
    st.error(workspace_error)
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
term_courses = courses_for_semester(courses, selected_semester)
course_by_workspace_key = {
    selected_semester + "::" + str(course.get("offering_id", "")): course
    for course in term_courses
}
all_course_by_workspace_key = {
    str(course.get("semester", "未提供"))
    + "::"
    + str(course.get("offering_id", "")): course
    for course in courses
}
confirmed_course_keys = [
    key for key in workspace["confirmed"] if key in course_by_workspace_key
]

if not confirmed_course_keys:
    st.info("這個學期還沒有已確定課程，請先到 AI 排課頁加入課程。")
else:
    note_selection_key = "workspace_note_course_" + selected_semester
    selected_course_key = st.session_state.pop("workspace_selected_course", None)
    if selected_course_key not in confirmed_course_keys:
        selected_course_key = st.session_state.get(note_selection_key)
    if selected_course_key not in confirmed_course_keys:
        selected_course_key = confirmed_course_keys[0]
    st.session_state[note_selection_key] = selected_course_key
    selected_course_key = st.selectbox(
        "選擇課程",
        confirmed_course_keys,
        format_func=lambda key: (
            str(course_by_workspace_key[key].get("course_name", "未提供"))
            + "｜"
            + str(course_by_workspace_key[key].get("section", "未提供"))
        ),
        key=note_selection_key,
    )
    selected_course = course_by_workspace_key[selected_course_key]
    note_widget_id = hashlib.sha256(
        selected_course_key.encode("utf-8")
    ).hexdigest()[:12]
    note = workspace["notes"].setdefault(
        selected_course_key,
        {"text": "", "attachments": [], "todos": []},
    )

    st.subheader(
        str(selected_course.get("course_name", "未提供"))
        + "｜"
        + str(selected_course.get("section", "未提供"))
    )
    st.caption(
        str(selected_course.get("teacher", "未提供"))
        + "｜"
        + format_course_time(selected_course)
    )

    note_widget_key = "course_note_text_" + note_widget_id
    if note_widget_key not in st.session_state:
        st.session_state[note_widget_key] = note.get("text", "")
    st.text_area(
        "課程筆記",
        key=note_widget_key,
        height=180,
        placeholder="記錄課程重點、老師提醒或想詢問的問題。",
    )

    def save_current_note():
        note["text"] = st.session_state[note_widget_key]
        workspace["notes"][selected_course_key] = note
        return save_course_workspace(workspace, workspace_path)

    attachment_columns = st.columns(3)
    with attachment_columns[0]:
        camera_photo = st.camera_input(
            "拍攝課堂照片",
            key="course_note_camera_" + note_widget_id,
        )
    with attachment_columns[1]:
        uploaded_photos = st.file_uploader(
            "上傳照片",
            type=["jpg", "jpeg", "png", "webp"],
            accept_multiple_files=True,
            max_upload_size=10,
            key="course_note_photos_" + note_widget_id,
        )
    with attachment_columns[2]:
        recorded_audio = st.audio_input(
            "錄音",
            sample_rate=16000,
            key="course_note_audio_" + note_widget_id,
        )

    if note.get("attachments"):
        with st.expander("已儲存的照片與錄音"):
            for attachment in note["attachments"]:
                filename = attachment.get("file", "")
                if Path(filename).name != filename:
                    st.warning("附件檔名不正確，無法顯示。")
                    continue
                attachment_path = media_directory / filename
                if not attachment_path.is_file():
                    st.warning(
                        "找不到已儲存的附件："
                        + attachment.get("name", "附件")
                    )
                    continue
                content = attachment_path.read_bytes()
                mime_type = attachment.get("mime_type", "")
                if mime_type.startswith("image/"):
                    st.image(content, caption=attachment.get("name", "課程照片"))
                elif mime_type.startswith("audio/"):
                    st.audio(content, format=mime_type)
                st.download_button(
                    "下載 " + attachment.get("name", "附件"),
                    content,
                    file_name=attachment.get("name", "附件"),
                    mime=mime_type or "application/octet-stream",
                    key="course_note_download_" + note_widget_id + "_" + filename,
                )

    if st.button("儲存筆記與附件", key="course_note_save_" + note_widget_id):
        new_uploads = []
        if camera_photo is not None:
            new_uploads.append(camera_photo)
        new_uploads.extend(uploaded_photos or [])
        if recorded_audio is not None:
            new_uploads.append(recorded_audio)
        attachments = list(note.get("attachments", []))
        upload_errors = []
        added_count = 0
        duplicate_count = 0
        for upload in new_uploads:
            saved_attachment, duplicated, upload_error = save_media_upload(
                upload.getvalue(),
                upload.name,
                upload.type,
                media_directory,
                attachments,
            )
            if upload_error:
                upload_errors.append(upload_error)
            elif duplicated:
                duplicate_count += 1
            elif saved_attachment:
                attachments.append(saved_attachment)
                added_count += 1
        note["attachments"] = attachments
        save_error = save_current_note()
        if save_error:
            st.error(save_error)
        else:
            if upload_errors:
                st.warning("部分附件未儲存：" + "；".join(upload_errors))
            st.success(
                "筆記已儲存；新增 "
                + str(added_count)
                + " 個附件，略過重複附件 "
                + str(duplicate_count)
                + " 個。"
            )
            st.rerun()

    st.markdown("### 待辦清單")
    todo_form_version_key = "course_todo_form_version_" + note_widget_id
    todo_form_version = st.session_state.get(todo_form_version_key, 0)
    todo_title = st.text_input(
        "待辦事項",
        key=(
            "course_todo_title_"
            + note_widget_id
            + "_"
            + str(todo_form_version)
        ),
        placeholder="例如：完成第一章作業",
    )
    has_deadline = st.checkbox(
        "設定繳交期限",
        value=True,
        key=(
            "course_todo_has_deadline_"
            + note_widget_id
            + "_"
            + str(todo_form_version)
        ),
    )
    due_at = ""
    notification_enabled = False
    reminder_hours_before = 24
    if has_deadline:
        deadline_columns = st.columns(3)
        with deadline_columns[0]:
            due_date = st.date_input(
                "繳交日期",
                value=date.today() + timedelta(days=1),
                key=(
                    "course_todo_due_date_"
                    + note_widget_id
                    + "_"
                    + str(todo_form_version)
                ),
            )
        with deadline_columns[1]:
            due_time = st.time_input(
                "繳交時間",
                value=time(23, 59),
                key=(
                    "course_todo_due_time_"
                    + note_widget_id
                    + "_"
                    + str(todo_form_version)
                ),
            )
        with deadline_columns[2]:
            notification_enabled = st.checkbox(
                "期限將至時通知",
                value=True,
                key=(
                    "course_todo_notify_"
                    + note_widget_id
                    + "_"
                    + str(todo_form_version)
                ),
            )
            if notification_enabled:
                reminder_hours_before = st.number_input(
                    "提前提醒（小時）",
                    min_value=1,
                    max_value=168,
                    value=24,
                    step=1,
                    key=(
                        "course_todo_reminder_hours_"
                        + note_widget_id
                        + "_"
                        + str(todo_form_version)
                    ),
                )
        due_at = datetime.combine(due_date, due_time).isoformat(
            timespec="minutes"
        )
    else:
        st.caption("未設定繳交期限時，不會發送期限通知。")

    if st.button(
        "新增待辦",
        key=(
            "course_todo_add_"
            + note_widget_id
            + "_"
            + str(todo_form_version)
        ),
    ):
        if not todo_title.strip():
            st.error("請先輸入待辦事項。")
        else:
            new_todo = {
                "id": uuid.uuid4().hex,
                "title": todo_title.strip(),
                "due_at": due_at,
                "completed": False,
                "notification_enabled": notification_enabled,
                "reminder_hours_before": int(reminder_hours_before),
            }
            note.setdefault("todos", []).append(new_todo)
            save_error = save_current_note()
            if save_error:
                note["todos"].remove(new_todo)
                st.error(save_error)
            else:
                st.session_state[todo_form_version_key] = todo_form_version + 1
                st.rerun()

    if not note.get("todos"):
        st.info("這堂課還沒有待辦事項。")
    for todo in list(note.get("todos", [])):
        todo_columns = st.columns([4, 2, 1])
        completed_widget_key = (
            "course_todo_completed_" + note_widget_id + "_" + todo["id"]
        )
        if completed_widget_key not in st.session_state:
            st.session_state[completed_widget_key] = todo["completed"]
        with todo_columns[0]:
            completed = st.checkbox(
                todo["title"],
                key=completed_widget_key,
            )
        with todo_columns[1]:
            if todo["due_at"]:
                todo_deadline = datetime.fromisoformat(todo["due_at"])
                st.caption(
                    "期限：" + todo_deadline.strftime("%Y/%m/%d %H:%M")
                )
                if todo["notification_enabled"]:
                    st.caption(
                        "到期前 "
                        + str(todo["reminder_hours_before"])
                        + " 小時提醒"
                    )
                else:
                    st.caption("未啟用期限提醒")
            else:
                st.caption("未設定期限")
        with todo_columns[2]:
            delete_todo = st.button(
                "刪除",
                key="course_todo_delete_" + note_widget_id + "_" + todo["id"],
            )
        if completed != todo["completed"]:
            old_completed = todo["completed"]
            todo["completed"] = completed
            save_error = save_current_note()
            if save_error:
                todo["completed"] = old_completed
                st.error(save_error)
        if delete_todo:
            old_todos = note["todos"]
            note["todos"] = [
                saved_todo
                for saved_todo in old_todos
                if saved_todo["id"] != todo["id"]
            ]
            save_error = save_current_note()
            if save_error:
                note["todos"] = old_todos
                st.error(save_error)
            else:
                st.rerun()

active_reminders = []
upcoming_reminders = []
overdue_reminders = []
current_time = datetime.now()
for confirmed_key in workspace["confirmed"]:
    course = all_course_by_workspace_key.get(confirmed_key)
    if not course:
        continue
    course_name = (
        str(course.get("course_name", "未提供"))
        + "｜"
        + str(course.get("section", "未提供"))
    )
    course_note = workspace["notes"].get(confirmed_key, {})
    for todo in course_note.get("todos", []):
        if (
            todo["completed"]
            or not todo["notification_enabled"]
            or not todo["due_at"]
        ):
            continue
        due_datetime = datetime.fromisoformat(todo["due_at"])
        active_reminders.append({
            "id": todo["id"],
            "title": todo["title"],
            "course": course_name,
            "due_at": todo["due_at"],
            "completed": todo["completed"],
            "notification_enabled": todo["notification_enabled"],
            "reminder_hours_before": todo["reminder_hours_before"],
        })
        reminder_start = due_datetime - timedelta(
            hours=todo["reminder_hours_before"]
        )
        if due_datetime <= current_time:
            overdue_reminders.append((course_name, todo, due_datetime))
        elif current_time >= reminder_start:
            upcoming_reminders.append((course_name, todo, due_datetime))

st.markdown("### 期限通知")
st.caption(
    "系統通知預設提前 24 小時；可在建立待辦時調整。"
    "瀏覽器通知需允許權限，並保持此頁開啟。"
)
if upcoming_reminders:
    st.warning(
        "即將到期："
        + "；".join(
            course_name
            + "｜"
            + todo["title"]
            + "（"
            + due_datetime.strftime("%Y/%m/%d %H:%M")
            + "）"
            for course_name, todo, due_datetime in upcoming_reminders
        )
    )
if overdue_reminders:
    st.error(
        "已逾期："
        + "；".join(
            course_name + "｜" + todo["title"]
            for course_name, todo, _ in overdue_reminders
        )
    )
if active_reminders:
    render_deadline_notifications(active_reminders)
    if not upcoming_reminders and not overdue_reminders:
        st.info("目前沒有進入提醒時間的待辦。")
else:
    st.info("目前沒有已啟用提醒的未完成待辦。")
