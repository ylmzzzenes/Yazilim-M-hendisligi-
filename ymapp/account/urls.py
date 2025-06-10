from django.urls import path
from .import views

urlpatterns = [
    path("Giriş",views.login_request,name="Giriş"),
    path("Kayıt",views.register_request,name="Kayıt"),
    path("Çıkış",views.logout_request,name="Çıkış")
]
