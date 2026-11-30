"""Lập lịch các buổi học của một lớp từ thời khóa biểu theo tuần học (kiểu bảng đăng ký học phần).

Đầu vào là JSON do frontend gửi:
    {
      "courseCode": "CMU-IS 482 CIS", "name": "Business Value ...", "courseType": "LEC",
      "semesterStart": "2026-08-31",           # ngày bắt đầu tuần 1 (tự đưa về thứ Hai của tuần đó)
      "weekFrom": 1, "weekTo": 18,
      "slots": [{"weekday": "TU", "startTime": "09:15", "endTime": "11:15", "room": "1001A",
                 "location": "254 Nguyễn Văn Linh", "mode": "OFFLINE", "cancelledWeeks": [9, 10]}],
      "extraSessions": [{"date": "2026-10-04", "startTime": "07:00", "endTime": "10:15",
                         "room": "P.216", "location": "...", "mode": "OFFLINE"}]
    }
Không đụng tới DB; route gọi `parse_timetable` để kiểm tra rồi `expand_sessions` để sinh các buổi.
"""

from datetime import date, datetime, time, timedelta, timezone


VIETNAM_TZ = timezone(timedelta(hours=7))
WEEKDAY_OFFSETS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
WEEKDAY_NAMES = {
    "MO": "Thứ 2",
    "TU": "Thứ 3",
    "WE": "Thứ 4",
    "TH": "Thứ 5",
    "FR": "Thứ 6",
    "SA": "Thứ 7",
    "SU": "Chủ nhật",
}
COURSE_TYPES = ("LEC", "PRJ", "LAB", "SEM", "TUT", "OTHER")
MODES = ("ONLINE", "OFFLINE")
MAX_WEEK = 60
MAX_SLOTS = 21
MAX_EXTRA = 100
MAX_SESSIONS = 600


class TimetableError(ValueError):
    """Lỗi dữ liệu do người dùng nhập; thông điệp tiếng Việt hiển thị trực tiếp."""


def _text(value, label, limit, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise TimetableError(f"{label} không hợp lệ.")
    value = value.strip()
    if required and not value:
        raise TimetableError(f"{label} là bắt buộc.")
    if len(value) > limit:
        raise TimetableError(f"{label} tối đa {limit} ký tự.")
    return value


def _time(value, label):
    try:
        result = time.fromisoformat(str(value))
    except ValueError:
        raise TimetableError(f"{label} không hợp lệ.") from None
    if result.tzinfo is not None:
        raise TimetableError(f"{label} không hợp lệ.")
    return result


def _time_range(item, prefix):
    start = _time(item.get("startTime"), f"{prefix}: giờ bắt đầu")
    end = _time(item.get("endTime"), f"{prefix}: giờ kết thúc")
    if end <= start:
        raise TimetableError(f"{prefix}: giờ kết thúc phải sau giờ bắt đầu.")
    return start, end


def _mode(value):
    mode = str(value or "").upper()
    return mode if mode in MODES else None


def _weeks(value, label):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise TimetableError(f"{label} không hợp lệ.") from None
    if not 1 <= number <= MAX_WEEK:
        raise TimetableError(f"{label} phải từ 1 đến {MAX_WEEK}.")
    return number


def _months_before(day, months):
    month_index = day.year * 12 + day.month - 1 - months
    year, month = divmod(month_index, 12)
    month += 1
    next_month = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    last_day = (next_month - timedelta(days=1)).day
    return date(year, month, min(day.day, last_day))


def parse_timetable(body):
    """Kiểm tra và chuẩn hóa dữ liệu; trả về dict sạch hoặc ném TimetableError."""
    if not isinstance(body, dict):
        raise TimetableError("Dữ liệu lớp học không hợp lệ.")

    course_code = _text(body.get("courseCode"), "Tên lớp", 30, required=True)
    name = _text(body.get("name"), "Tên môn học", 150, required=True)
    course_type = str(body.get("courseType") or "LEC").upper()
    if course_type not in COURSE_TYPES:
        course_type = "OTHER"
    custom_type = _text(
        body.get("customCourseType"),
        "Mã loại hình khác",
        30,
        required=course_type == "OTHER",
    )
    if course_type != "OTHER":
        custom_type = ""

    try:
        semester_start = date.fromisoformat(str(body.get("semesterStart")))
    except ValueError:
        raise TimetableError("Vui lòng nhập ngày bắt đầu tuần 1 của học kỳ.") from None
    today = datetime.now(VIETNAM_TZ).date()
    if semester_start < _months_before(today, 3):
        raise TimetableError("Ngày bắt đầu tuần 1 không được trước ngày hiện tại quá 3 tháng.")
    semester_start -= timedelta(days=semester_start.weekday())

    week_from = _weeks(body.get("weekFrom"), "Tuần bắt đầu")
    week_to = _weeks(body.get("weekTo"), "Tuần kết thúc")
    if week_to < week_from:
        raise TimetableError("Tuần kết thúc phải bằng hoặc sau tuần bắt đầu.")

    raw_slots = body.get("slots") or []
    raw_extras = body.get("extraSessions") or []
    if not isinstance(raw_slots, list) or not isinstance(raw_extras, list):
        raise TimetableError("Lịch học không hợp lệ.")
    if not raw_slots and not raw_extras:
        raise TimetableError("Vui lòng thêm ít nhất một buổi học hoặc một lịch bổ sung.")
    if len(raw_slots) > MAX_SLOTS or len(raw_extras) > MAX_EXTRA:
        raise TimetableError("Quá nhiều buổi học trong một lớp.")

    slots = []
    for index, slot in enumerate(raw_slots, start=1):
        if not isinstance(slot, dict):
            raise TimetableError(f"Buổi {index} không hợp lệ.")
        weekday = str(slot.get("weekday", "")).upper()
        if weekday not in WEEKDAY_OFFSETS:
            raise TimetableError(f"Buổi {index}: vui lòng chọn thứ.")
        start, end = _time_range(slot, f"Buổi {index}")
        cancelled = slot.get("cancelledWeeks") or []
        if not isinstance(cancelled, list):
            raise TimetableError(f"Buổi {index}: tuần hủy không hợp lệ.")
        slots.append(
            {
                "weekday": weekday,
                "start": start,
                "end": end,
                "room": _text(slot.get("room"), f"Buổi {index}: phòng", 100),
                "location": _text(slot.get("location"), f"Buổi {index}: địa điểm", 200),
                "mode": _mode(slot.get("mode")),
                "cancelled": {_weeks(week, f"Buổi {index}: tuần hủy") for week in cancelled},
            }
        )
    for index, slot in enumerate(slots):
        for other_index, other in enumerate(slots[:index]):
            if (
                slot["weekday"] != other["weekday"]
                or slot["start"] >= other["end"]
                or other["start"] >= slot["end"]
            ):
                continue
            shared_week = next(
                (
                    week
                    for week in range(week_from, week_to + 1)
                    if week not in slot["cancelled"]
                    and week not in other["cancelled"]
                ),
                None,
            )
            if shared_week is not None:
                day = WEEKDAY_NAMES[slot["weekday"]]
                raise TimetableError(
                    f"Lịch trùng với buổi {other_index + 1} "
                    f"({day} {other['start']:%H:%M}-{other['end']:%H:%M}, tuần {shared_week})."
                )

    extras = []
    for index, extra in enumerate(raw_extras, start=1):
        if not isinstance(extra, dict):
            raise TimetableError(f"Lịch bổ sung {index} không hợp lệ.")
        try:
            day = date.fromisoformat(str(extra.get("date")))
        except ValueError:
            raise TimetableError(f"Lịch bổ sung {index}: ngày không hợp lệ.") from None
        start, end = _time_range(extra, f"Lịch bổ sung {index}")
        extras.append(
            {
                "date": day,
                "start": start,
                "end": end,
                "room": _text(extra.get("room"), f"Lịch bổ sung {index}: phòng", 100),
                "location": _text(extra.get("location"), f"Lịch bổ sung {index}: địa điểm", 200),
                "mode": _mode(extra.get("mode")),
            }
        )

    return {
        "course_code": course_code,
        "name": name,
        "description": _text(body.get("description"), "Mô tả", 2000),
        "course_type": course_type,
        "custom_course_type": custom_type,
        "semester_start": semester_start,
        "week_from": week_from,
        "week_to": week_to,
        "slots": slots,
        "extras": extras,
    }


def expand_sessions(timetable):
    """Sinh danh sách buổi học (đã bỏ các tuần hủy), sắp theo thời gian.

    Mỗi buổi: slotIndex (None nếu là lịch bổ sung), week, start/end (datetime múi giờ VN), room, location, mode.
    """
    sessions = []
    for slot_index, slot in enumerate(timetable["slots"]):
        for week in range(timetable["week_from"], timetable["week_to"] + 1):
            if week in slot["cancelled"]:
                continue
            day = timetable["semester_start"] + timedelta(
                weeks=week - 1, days=WEEKDAY_OFFSETS[slot["weekday"]]
            )
            sessions.append(
                {
                    "slotIndex": slot_index,
                    "week": week,
                    "start": datetime.combine(day, slot["start"], tzinfo=VIETNAM_TZ),
                    "end": datetime.combine(day, slot["end"], tzinfo=VIETNAM_TZ),
                    "room": slot["room"],
                    "location": slot["location"],
                    "mode": slot["mode"],
                }
            )
    for extra_index, extra in enumerate(timetable["extras"]):
        sessions.append(
            {
                "slotIndex": None,
                "extraIndex": extra_index,
                "week": None,
                "start": datetime.combine(extra["date"], extra["start"], tzinfo=VIETNAM_TZ),
                "end": datetime.combine(extra["date"], extra["end"], tzinfo=VIETNAM_TZ),
                "room": extra["room"],
                "location": extra["location"],
                "mode": extra["mode"],
            }
        )
    if len(sessions) > MAX_SESSIONS:
        raise TimetableError(f"Lớp có quá nhiều buổi học (tối đa {MAX_SESSIONS}).")
    if not sessions:
        raise TimetableError("Không có buổi học nào sau khi loại các tuần hủy.")
    sessions.sort(key=lambda s: s["start"])
    for previous, current in zip(sessions, sessions[1:]):
        if current["start"] < previous["end"]:
            raise TimetableError(
                f"Lịch trùng với {_session_description(previous)}."
            )
    return sessions


def _session_description(session):
    start, end = session["start"], session["end"]
    weekday = WEEKDAY_NAMES[next(code for code, offset in WEEKDAY_OFFSETS.items() if offset == start.weekday())]
    source = (
        f"Lịch bổ sung {session['extraIndex'] + 1}"
        if session["slotIndex"] is None
        else f"Buổi {session['slotIndex'] + 1}, tuần {session['week']}"
    )
    return f"{source} ({weekday} {start:%Y-%m-%d} {start:%H:%M}-{end:%H:%M})"
