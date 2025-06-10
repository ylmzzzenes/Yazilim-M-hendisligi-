from django.contrib import admin
from .models import Blog,Category, UploadedPDF
from django.utils.safestring import mark_safe

class BlogAdmin(admin.ModelAdmin):
    list_display=("title","is_active","is_home","slug","selected_categories")
    list_editable=("is_active","is_home",)
    search_fields=("title","description")
    # readonly_fields=("description",)
    list_filter=("is_active","is_home","categories",)
    
    def selected_categories(self,obj):
        html="<ul>"
        
        for category in obj.categories.all():
            html+="<li>"+category.name+"</li>"
            
            html+="</ul>"
            return mark_safe(html)



class UploadedPDFAdmin(admin.ModelAdmin):
    list_display = ("title", "file_link", "uploaded_at")
    search_fields = ("title",)

    def file_link(self, obj):
        if obj.file:
            return mark_safe(f'<a href="{obj.file.url}" target="_blank">Dosyayı Aç</a>')
        return "-"
    file_link.short_description = "Dosya Linki"
    
admin.site.register(UploadedPDF, UploadedPDFAdmin)
admin.site.register(Blog,BlogAdmin)
admin.site.register(Category)
