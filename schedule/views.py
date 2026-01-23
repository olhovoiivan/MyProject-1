import io
import os
import asyncio
from asgiref.sync import sync_to_async

from django.shortcuts import render, redirect
from django.http import HttpResponse

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .utils import generate_schedule


# -------------------- LOGIN --------------------
async def login_view(request):
    if request.method == "POST":
        user = request.POST.get("username")
        password = request.POST.get("password")

        if user == "admin" and password == "admin":
            return redirect("admin_page")
        elif user == "teacher" and password == "teacher":
            return redirect("teacher_page")
        else:
            return render(request, "schedule/index.html", {"error": "Невірний логін або пароль!"})
    return render(request, "schedule/index.html")


# -------------------- ADMIN --------------------
async def admin_view(request):
    # Django сесії працюють синхронно, тому використовуємо sync_to_async для безпеки
    schedule_result = await sync_to_async(request.session.get)("current_schedule")
    error_message = ""
    success_message = ""

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create_manual":
            schedule_result = {
                str(course): {str(day): [None for _ in range(8)] for day in range(5)}
                for course in range(1, 5)
            }
            request.session["current_schedule"] = schedule_result
            request.session.modified = True
            success_message = "Порожню сітку створено."

        elif action == "generate":
            generated = await sync_to_async(generate_schedule)()
            if generated:
                schedule_result = generated
                request.session["current_schedule"] = schedule_result
                request.session.modified = True
                success_message = "Розклад успішно згенеровано."
            else:
                error_message = "Алгоритм не зміг знайти рішення."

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
                            day_data = schedule_result.get(str(course), {}).get(day_key, [None] * 8)
                            lesson = day_data[s] if isinstance(day_data, list) else day_data.get(str(s))
                            if lesson:
                                at_work.setdefault(lesson, []).append(course)
                        for lesson, courses in at_work.items():
                            if len(courses) > 1:
                                conflicts.append(f"{day_names[d]} (пара {s + 1}): {lesson}")
                if conflicts:
                    error_message = "Конфлікти: " + ", ".join(conflicts)
                else:
                    success_message = "Накладок не виявлено!"

        elif action == "manual_edit":
            course = request.POST.get("course")
            day = request.POST.get("day")
            slot = int(request.POST.get("slot"))
            new_value = request.POST.get("new_value")

            if schedule_result:
                # Оновлюємо дані в словнику
                try:
                    schedule_result[str(course)][str(day)][slot] = new_value if new_value.strip() else None
                    request.session["current_schedule"] = schedule_result
                    request.session.modified = True
                    success_message = "Зміни збережено."
                except (KeyError, IndexError):
                    error_message = "Помилка при збереженні."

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
async def teacher_view(request):
    full_schedule = await sync_to_async(request.session.get)('current_schedule')
    teacher_name = request.GET.get('name', 'Петров П.П.')

    if not full_schedule:
        return render(request, 'schedule/teacher.html', {'error': 'Розклад ще не сформовано.'})

    personal_schedule = {str(d): [None for _ in range(8)] for d in range(5)}

    for course, days in full_schedule.items():
        for day, slots in days.items():
            for slot_idx, lesson in enumerate(slots):
                if lesson and teacher_name in lesson:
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
async def export_docx(request):
    schedule = await sync_to_async(request.session.get)("current_schedule")
    if not schedule:
        schedule = await sync_to_async(generate_schedule)()

    if not schedule:
        return HttpResponse("Немає даних для експорту", status=404)

    def build_doc():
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
                    day_data = days_data.get(str(day_idx), [None] * 8)
                    lesson = day_data[slot]
                    row[day_idx + 1].text = str(lesson) if lesson else "—"

        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()

    doc_content = await sync_to_async(build_doc)()
    response = HttpResponse(doc_content,
                            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    response["Content-Disposition"] = 'attachment; filename="schedule.docx"'
    return response


# -------------------- EXPORT PDF --------------------
async def export_pdf(request):
    schedule = await sync_to_async(request.session.get)("current_schedule")
    if not schedule:
        schedule = await sync_to_async(generate_schedule)()

    if not schedule:
        return HttpResponse("Немає даних для PDF", status=404)

    def build_pdf():
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
        elements = []

        font_name = "Helvetica"
        font_paths = ["C:\\Windows\\Fonts\\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        for path in font_paths:
            if os.path.exists(path):
                pdfmetrics.registerFont(TTFont("CustomFont", path))
                font_name = "CustomFont"
                break

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontName=font_name, alignment=1)
        normal_style = ParagraphStyle("NormalCustom", parent=styles["Normal"], fontName=font_name, fontSize=8)

        for course, days_data in schedule.items():
            elements.append(Paragraph(f"Курс {course}", title_style))
            elements.append(Spacer(1, 10))
            data = [["Пара", "Пн", "Вт", "Ср", "Чт", "Пт"]]
            for slot in range(8):
                row = [str(slot + 1)]
                for day_idx in range(5):
                    day_content = days_data.get(str(day_idx), [None] * 8)
                    lesson = day_content[slot] if isinstance(day_content, list) else day_content.get(str(slot))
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
        pdf_data = buffer.getvalue()
        buffer.close()
        return pdf_data

    pdf_content = await sync_to_async(build_pdf)()
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="schedule.pdf"'
    return response