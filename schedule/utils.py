import pulp
from .models import Teacher, Subject


def generate_schedule():
    # 1. Завантажуємо дані з бази
    db_teachers = Teacher.objects.all()
    db_subjects = Subject.objects.all()

    # Перевірка на наявність даних
    if not db_teachers.exists() or not db_subjects.exists():
        return None

    # Ініціалізація задачі
    prob = pulp.LpProblem("Schedule_Optimization", pulp.LpMinimize)

    # Константи
    DAYS = 5
    SLOTS = 8
    COURSES = [1, 2, 3, 4]

    # 2. Змінні (Binary)
    # x[subject_id, day, slot, teacher_id]
    x = {}
    for s in db_subjects:
        for d in range(DAYS):
            for sl in range(SLOTS):
                for t in db_teachers:
                    x[s.id, d, sl, t.id] = pulp.LpVariable(
                        f"x_subj{s.id}_d{d}_sl{sl}_t{t.id}", cat='Binary'
                    )

    # 3. Обмеження

    # Обмеження 1: Кількість пар на тиждень для кожного предмету
    for s in db_subjects:
        prob += pulp.lpSum(x[s.id, d, sl, t.id]
                           for d in range(DAYS)
                           for sl in range(SLOTS)
                           for t in db_teachers) == s.weekly_pairs

    # Обмеження 2: Не більше однієї пари в слот для одного курсу
    for course_num in COURSES:
        course_subjects = db_subjects.filter(course=course_num)
        for d in range(DAYS):
            for sl in range(SLOTS):
                prob += pulp.lpSum(x[s.id, d, sl, t.id]
                                   for s in course_subjects
                                   for t in db_teachers) <= 1

    # Обмеження 3: Викладач не може бути у двох місцях одночасно
    for t in db_teachers:
        for d in range(DAYS):
            for sl in range(SLOTS):
                prob += pulp.lpSum(x[s.id, d, sl, t.id]
                                   for s in db_subjects) <= 1

    # Обмеження 4: Викладач-сумісник (якщо is_part_time=True, обмежуємо слоти)
    # Наприклад: сумісники можуть працювати тільки на перших 4 слотах
    for t in db_teachers:
        if t.is_part_time:
            for d in range(DAYS):
                for sl in range(4, SLOTS):  # Слоти 5, 6, 7, 8 заборонені
                    prob += pulp.lpSum(x[s.id, d, sl, t.id] for s in db_subjects) == 0

    # Обмеження 5: Максимум пар одного предмету на день
    # Для регулярних - 5, для шкільних - 6 (згідно з вашою логікою)
    for s in db_subjects:
        max_daily = 5 if s.subject_type == 'regular' else 6
        for d in range(DAYS):
            prob += pulp.lpSum(x[s.id, d, sl, t.id]
                               for sl in range(SLOTS)
                               for t in db_teachers) <= max_daily

    # 4. Розв'язання
    prob += 0  # Цільова функція не важлива, шукаємо будь-яке валідне рішення
    status = prob.solve(pulp.PULP_CBC_CMD(msg=0))

    if status != pulp.LpStatusOptimal:
        return None

    # 5. Збір результатів у зручний словник
    # Структура: {курс: {день: {слот: "Предмет (Викладач)"}}}
    schedule = {c: {d: {sl: None for sl in range(SLOTS)} for d in range(DAYS)} for c in COURSES}

    for s in db_subjects:
        for d in range(DAYS):
            for sl in range(SLOTS):
                for t in db_teachers:
                    if pulp.value(x[s.id, d, sl, t.id]) == 1:
                        schedule[s.course][d][sl] = f"{s.name} ({t.name})"

    return schedule