import importlib

from routes.check_registration_email import check_registration_email_bp
from routes.chat import chat_bp
from routes.chatbot import chatbot_bp
from routes.student_learning import materials_bp
from routes import learning_notebooks, specialized_keywords  # noqa: F401  (gắn route học tập AI vào materials_bp)
from routes.notifications import notifications_bp
from routes.search import search_bp
from routes.activity import activity_bp
from routes.account_profile import lecturer_profile_bp
from routes.account_settings import account_settings_bp
from routes.student_profile import student_profile_bp
from routes.admin.admin_accounts import admin_accounts_bp
from routes.admin.admin_dashboard import admin_dashboard_bp
from routes.admin.ghilog import admin_logs_bp
from routes.admin.lop import admin_classes_bp
from routes.admin.tuongtac import admin_engagement_bp
from routes.giangvien.classroom.classroom import lecturer_classroom_bp
from routes.giangvien.classroom.chitiet import lecturer_session_detail_bp
from routes.giangvien.classroom.participants import lecturer_session_participants_bp
from routes.giangvien.classroom.cauhoi import lecturer_quick_questions_bp, student_room_questions_bp
from routes.giangvien.confusion_summary import confusion_summary_bp
from routes.giangvien.dashboard import giangvien_dashboard_bp
from routes.giangvien.lichhoc import lecturer_schedule_bp, student_schedule_bp
from routes.giangvien.classes.timetable import lecturer_timetable_bp
from routes.giangvien.classes.roster import lecturer_class_roster_bp
lecturer_classes_bp = importlib.import_module(
    "routes.giangvien.classes.class"
).lecturer_classes_bp

from routes.internal_sync import internal_sync_bp
from routes.login import login_bp
from routes.password_reset import password_reset_bp
from routes.register_account_student import register_account_bp
from routes.student_classes import student_classes_bp, student_sessions_bp
from routes.send_verification import send_verification_bp
from routes.session_access import session_access_bp
from routes.verify_verification import verify_verification_bp

route_blueprints = (
    account_settings_bp,
    lecturer_profile_bp,
    student_profile_bp,
    activity_bp,
    check_registration_email_bp,
    chat_bp,
    chatbot_bp,
    materials_bp,
    notifications_bp,
    search_bp,
    admin_accounts_bp,
    admin_dashboard_bp,
    admin_classes_bp,
    admin_engagement_bp,
    admin_logs_bp,
    lecturer_classroom_bp,
    lecturer_session_detail_bp,
    lecturer_session_participants_bp,
    lecturer_quick_questions_bp,
    confusion_summary_bp,
    giangvien_dashboard_bp,
    lecturer_schedule_bp,
    student_schedule_bp,
    lecturer_timetable_bp,
    lecturer_classes_bp,
    lecturer_class_roster_bp,
    internal_sync_bp,
    login_bp,
    password_reset_bp,
    send_verification_bp,
    session_access_bp,
    verify_verification_bp,
    register_account_bp,
    student_classes_bp,
    student_sessions_bp,
    student_room_questions_bp,
)
