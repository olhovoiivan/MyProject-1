from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view, name='login'),
    path('admin-panel/', views.admin_view, name='admin_page'),
    path('teacher-panel/', views.teacher_view, name='teacher_page'),

    # Залишаємо тільки по одному унікальному шляху для кожного експорту:
    path('export-docx/', views.export_docx, name='export_docx'),
    path('export-pdf/', views.export_pdf, name='export_pdf'),
]