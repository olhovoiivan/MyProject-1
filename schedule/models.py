from django.db import models

class Teacher(models.Model):
    name = models.CharField("ПІБ викладача", max_length=100)
    email = models.EmailField("Email", unique=True)
    is_part_time = models.BooleanField("Сумісник", default=False)

    def __str__(self):
        return self.name


class Subject(models.Model):
    TYPES = [('regular', 'Звичайний'), ('school', 'Шкільний')]

    name = models.CharField("Назва предмета", max_length=100)
    course = models.IntegerField("Курс (1-4)")
    subject_type = models.CharField("Тип", max_length=10, choices=TYPES, default='regular')
    weekly_pairs = models.IntegerField("Пар на тиждень")

    def __str__(self):
        return f"{self.name} ({self.course} курс)"
