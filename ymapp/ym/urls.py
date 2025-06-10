from django.urls import path
from . import views
from account.views import login_request, register_request, logout_request



urlpatterns = [
    path("", views.index, name="Ana Sayfa"),
    path("index", views.index),

    
    path("blogs", views.blogs, name="Bloglar"),
    path("category/<slug:slug>", views.blogs_by_category, name="blogs_by_category"),
    path("blogs/<slug:slug>/", views.blog_details, name="Blog Detayları"),

    
    path("delete-file/<str:file_type>/<int:file_id>/", views.delete_file, name="delete_file"),


    
    path("tools/pdf-to-word/", views.pdf_to_word, name="pdf_to_word"),
    path("tools/pdf-summary/<int:blog_id>/", views.pdf_summary_tool, name="pdf_summary_tool"),
    path("tools/pdf-summary/", views.pdf_summary_tool, name="pdf_summary_tool"),

    path("tools/kelime-analiz/", views.kelime_analizi_tool, name="kelime_analizi_tool"), 


    path('analysis/<slug:slug>/', views.analysis_detail, name='analysis_detail'),

    path("analysis/delete/<int:analysis_id>/", views.delete_analysis, name="delete_analysis"),
    path("tools/delete-pdf/<int:pdf_id>/", views.delete_uploaded_pdf, name="delete_uploaded_pdf"),



    path("gecmis/", views.gecmis, name="gecmis"),
     path('login/', login_request, name='login'),
    path('register/', register_request, name='register'),
    path('logout/', logout_request, name='logout')
    
]
