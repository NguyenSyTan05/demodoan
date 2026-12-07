"""
deck_store.py (modules/slides)
================================
[CUSTOM] Bộ slide (PDF) mà giảng viên chia sẻ trong MỘT phiên học: file PDF, tên file,
phiên bản (tăng mỗi lần upload lại) và số trang hiện tại. Sinh viên tải file về và theo
số trang qua WebSocket /api/v1/ws/slides.

In-memory như các store khác (mất khi khởi động lại). Mỗi phiên tối đa MAX_PDF_BYTES và
chỉ giữ MAX_DECKS bộ gần nhất (xem lifespan) để không phình bộ nhớ.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_DECKS = 10

# Nét bút của giảng viên (tọa độ chuẩn hóa 0..1000 theo khung trang slide) gửi cho sinh viên xem.
PEN_COLORS = frozenset({"#2563eb", "#facc15", "#ef4444", "#16a34a", "#111827"})
MAX_PEN_STROKES = 300          # số nét tối đa mỗi trang
MAX_PEN_POINTS = 6000          # tổng số điểm tối đa mỗi trang
MAX_PEN_PAGES = 500            # số trang tối đa có nét vẽ trong một bộ slide
PEN_COORD_MIN, PEN_COORD_MAX = -50.0, 1050.0


def sanitize_strokes(raw) -> list[dict] | None:
    """Kiểm tra và chuẩn hóa danh sách nét bút; trả None nếu dữ liệu không hợp lệ.
    Mỗi nét: {"color": <màu cho phép>, "points": "x,y x,y ..."} (chuỗi số, không nhận gì khác)."""
    if not isinstance(raw, list) or len(raw) > MAX_PEN_STROKES:
        return None
    cleaned: list[dict] = []
    total = 0
    for item in raw:
        if not isinstance(item, dict) or item.get("color") not in PEN_COLORS:
            return None
        points = item.get("points")
        if not isinstance(points, str) or not points or len(points) > 200_000:
            return None
        pairs = points.split(" ")
        total += len(pairs)
        if total > MAX_PEN_POINTS:
            return None
        normalized = []
        for pair in pairs:
            xy = pair.split(",")
            if len(xy) != 2:
                return None
            try:
                x, y = float(xy[0]), float(xy[1])
            except ValueError:
                return None
            if not (PEN_COORD_MIN <= x <= PEN_COORD_MAX and PEN_COORD_MIN <= y <= PEN_COORD_MAX):
                return None
            normalized.append(f"{round(x, 1)},{round(y, 1)}")
        cleaned.append({"color": item["color"], "points": " ".join(normalized)})
    return cleaned


@dataclass
class SlideDeck:
    content: bytes = b""
    filename: str = ""
    version: int = 0
    page: int = 1
    pen: dict[int, list] = field(default_factory=dict)  # trang -> nét bút của giảng viên
    screen_pen: list = field(default_factory=list)  # nét bút trên màn hình đang chia sẻ
    screen_pen_share: str = ""  # mã lần chia sẻ (Stage.share_id) mà screen_pen thuộc về

    @property
    def has_file(self) -> bool:
        return bool(self.content)

    def set_file(self, content: bytes, filename: str) -> None:
        self.content = content
        self.filename = filename
        self.version += 1
        self.page = 1
        self.pen = {}

    def set_page(self, page: int) -> None:
        self.page = max(1, page)

    def set_pen(self, page: int, strokes: list[dict]) -> bool:
        """Thay toàn bộ nét của một trang. False nếu vượt giới hạn số trang có nét."""
        if strokes:
            if page not in self.pen and len(self.pen) >= MAX_PEN_PAGES:
                return False
            self.pen[page] = strokes
        else:
            self.pen.pop(page, None)
        return True

    def set_screen_pen(self, share: str, strokes: list[dict]) -> None:
        """Thay toàn bộ nét bút của lần chia sẻ màn hình `share` (rỗng = xóa)."""
        self.screen_pen_share = share
        self.screen_pen = strokes

    def screen_pen_for(self, share: str) -> list[dict]:
        """Nét bút chỉ hợp lệ trong đúng lần chia sẻ đã vẽ; sang lần khác thì rỗng."""
        return self.screen_pen if share and share == self.screen_pen_share else []

    def pen_for(self, page: int) -> list[dict]:
        return self.pen.get(page, [])

    def state(self) -> dict:
        return {
            "type": "state",
            "has_file": self.has_file,
            "filename": self.filename,
            "version": self.version,
            "page": self.page,
            "pen": self.pen_for(self.page),
        }
