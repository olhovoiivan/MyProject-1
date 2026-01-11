import io
import os

from django.shortcuts import render, redirect
from django.http import HttpResponse

from docx import Document

from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .models import Teacher, Subject
from .utils import generate_schedule


# -------------------- LOGIN --------------------
def login_view(request):
    if request.method == "POST":
        user = request.POST.get("username")
        password = request.POST.get("password")

        if user == "admin" and password == "admin":
            return redirect("admin_page")
        elif user == "teacher" and password == "teacher":
            return redirect("teacher_page")
        else:
            return render(
                request,
                "schedule/index.html",
                {"error": "Невірний логін або пароль!"}
            )

    return render(request, "schedule/index.html")


# -------------------- ADMIN --------------------
def admin_view(request):
    schedule_result = request.session.get("current_schedule")
    error_message = ""
    success_message = ""

    if request.method == "POST":
        action = request.POST.get("action")

        # --- Створити порожню сітку ---
        if action == "create_manual":
            schedule_result = {
                str(course): {
                    str(day): [None for _ in range(8)]
                    for day in range(5)
                }
                for course in range(1, 5)
            }
            request.session["current_schedule"] = schedule_result
            request.session.modified = True
            success_message = "Порожню сітку створено."

        # --- Згенерувати AI ---
        elif action == "generate":
            generated = generate_schedule()
            if generated:
                schedule_result = generated
                request.session["current_schedule"] = schedule_result
                request.session.modified = True
                success_message = "Розклад успішно згенеровано."
            else:
                error_message = "Алгоритм не зміг знайти рішення."

        # --- ПЕРЕВІРКА КОНФЛІКТІВ (ВИПРАВЛЕНО) ---
        elif action == "check":
            if not schedule_result:
                error_message = "Немає даних для перевірки."
            else:
                conflicts = []
                day_names = ["Пн", "Вт", "Ср", "Чт", "Пт"]

                for d in range(5):
                    day_key = str(d)

                    for s in range(8):
                        at_work = {}

                        for course in schedule_result:
                            course_schedule = schedule_result.get(str(course), {})
                            day_data = course_schedule.get(day_key)

                            lesson = None
                            if isinstance(day_data, list):
                                if s < len(day_data):
                                    lesson = day_data[s]
                            elif isinstance(day_data, dict):
                                lesson = day_data.get(str(s))

                            if lesson:
                                at_work.setdefault(lesson, []).append(course)

                        for lesson, courses in at_work.items():
                            if len(courses) > 1:
                                conflicts.append(
                                    f"{day_names[d]} (пара {s + 1}): "
                                    f"{lesson} у курсах {', '.join(courses)}"
                                )

                if conflicts:
                    error_message = "Конфлікти: " + " | ".join(conflicts)
                else:
                    success_message = "Перевірка пройдена — накладок немає."

        # --- Ручне редагування ---
        elif action == "manual_edit":
            course = request.POST.get("course")
            day = request.POST.get("day")
            slot = int(request.POST.get("slot"))
            new_value = request.POST.get("new_value")

            if schedule_result:
                schedule_result[course][day][slot] = (
                    new_value if new_value.strip() else None
                )
                request.session["current_schedule"] = schedule_result
                request.session.modified = True

    context = {
        "schedule": schedule_result,
        "error": error_message,
        "success_message": success_message,
        "days": range(5),
        "slots": range(8),
        "day_names": ["Пн", "Вт", "Ср", "Чт", "Пт"],
    }

    return render(request, "schedule/admin.html", context)


# -------------------- TEACHER --------------------
def teacher_view(request):
    # Отримуємо загальний розклад із сесії
    full_schedule = request.session.get('current_schedule')

    # Прізвище вчителя (в реальній системі воно буде братися з профілю користувача)
    # Для тесту можна поки що задати вручну або брати з GET-параметра
    teacher_name = request.GET.get('name', 'Петров П.П.')

    if not full_schedule:
        return render(request, 'schedule/teacher.html', {'error': 'Розклад ще не сформовано.'})

    # Створюємо порожню сітку для ОДНОГО вчителя (5 днів по 8 слотів)
    personal_schedule = {str(d): [None for _ in range(8)] for d in range(5)}

    # Фільтруємо дані
    for course, days in full_schedule.items():
        for day, slots in days.items():
            for slot_idx, lesson in enumerate(slots):
                if lesson and teacher_name in lesson:
                    # Зберігаємо інформацію: що за предмет і у якого курсу
                    personal_schedule[day][slot_idx] = f"{lesson} (Курс {course})"

    context = {
        'schedule': personal_schedule,
        'teacher_name': teacher_name,
        'days': range(5),
        'slots': range(8),
        'day_names': ["Пн", "Вт", "Ср", "Чт", "Пт"]
    }
    return render(request, 'schedule/teacher.html', context)

# -------------------- EXPORT DOCX --------------------
def export_docx(request):
    schedule = request.session.get("current_schedule")
    if not schedule:
        # Спробуємо згенерувати, якщо сесія порожня
        schedule = generate_schedule()

    if not schedule:
        return HttpResponse("Немає даних для експорту", status=404)

    document = Document()
    document.add_heading("Розклад занять", 0)

    for course, days_data in schedule.items():
        document.add_heading(f"Курс №{course}", level=1)
        table = document.add_table(rows=9, cols=6)
        table.style = "Table Grid"

        header = table.rows[0].cells
        header[0].text = "Пара"
        for i, day_name in enumerate(["Пн", "Вт", "Ср", "Чт", "Пт"]):
            header[i + 1].text = day_name

        for slot in range(8):
            row = table.rows[slot + 1].cells
            row[0].text = str(slot + 1)
            for day_idx in range(5):
                # БЕЗПЕЧНЕ ОТРИМАННЯ ДАНИХ
                day_key = str(day_idx)
                day_content = days_data.get(day_key, [])

                lesson = None
                if isinstance(day_content, list) and slot < len(day_content):
                    lesson = day_content[slot]
                elif isinstance(day_content, dict):
                    lesson = day_content.get(str(slot))

                row[day_idx + 1].text = str(lesson) if lesson else "—"

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    response["Content-Disposition"] = 'attachment; filename="schedule.docx"'
    document.save(response)
    return response

# -------------------- EXPORT PDF --------------------
def export_pdf(request):
    schedule = request.session.get("current_schedule")
    if not schedule:
        schedule = generate_schedule()

    if not schedule:
        return HttpResponse("Немає даних для PDF", status=404)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30,
    )

    elements = []
    font_name = "Helvetica"
    font_paths = [
        "C:\\Windows\\Fonts\\arial.ttf",  # Windows
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Linux
    ]

    for path in font_paths:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("CustomFont", path))
            font_name = "CustomFont"
            break

    styles = getSampleStyleSheet()
    # Створюємо стиль з підтримкою шрифту для кирилиці
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontName=font_name,
        alignment=1,
    )
    normal_style = ParagraphStyle(
        "NormalCustom",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8,
    )

    for course, days_data in schedule.items():
        elements.append(Paragraph(f"Курс {course}", title_style))
        elements.append(Spacer(1, 10))

        data = [["Пара", "Пн", "Вт", "Ср", "Чт", "Пт"]]

        for slot in range(8):
            row = [str(slot + 1)]
            for day_idx in range(5):
                day_key = str(day_idx)
                day_content = days_data.get(day_key, [])

                lesson = None
                if isinstance(day_content, list) and slot < len(day_content):
                    lesson = day_content[slot]
                elif isinstance(day_content, dict):
                    lesson = day_content.get(str(slot))

                # Додаємо як Paragraph, щоб текст переносився, якщо він довгий
                row.append(Paragraph(str(lesson) if lesson else "—", normal_style))
            data.append(row)

        table = Table(data, colWidths=[35, 95, 95, 95, 95, 95])
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("FONTNAME", (0, 0), (-1, -1), font_name),
        ]))

        elements.append(table)
        elements.append(Spacer(1, 30))

    doc.build(elements)
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="schedule.pdf"'
    response.write(buffer.getvalue())
    buffer.close()
    return response