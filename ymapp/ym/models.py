from django.db import models
from django.utils.text import slugify
from django.utils.crypto import get_random_string
from ckeditor.fields import RichTextField
from django.contrib.auth.models import User
from django.conf import settings

class Category(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(null=False, blank=True, unique=True, db_index=True, editable=False)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


TOOL_CHOICES = (
    ("text", "Sadece Yazı"),
    ("summary", "PDF Özetleme"),
    ("analyze", "Kelime Analizi"),
    ("convert", "PDF Dönüştürme"),
    ("history", "Geçmiş"),
)

class Blog(models.Model):
    title = models.CharField(max_length=200)
    image = models.ImageField(upload_to="bloglar")
    description = RichTextField()
    is_active = models.BooleanField()
    is_home = models.BooleanField()
    tool_type = models.CharField(max_length=20, choices=TOOL_CHOICES, default="text")
    slug = models.SlugField(null=False, blank=True, unique=True, db_index=True, editable=False)
    categories = models.ManyToManyField(Category, blank=True)

    
    external_url = models.URLField(blank=True, null=True)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)

        
        if not self.external_url:
            if self.tool_type == "kelime":
                self.external_url = "/tools/kelime_analiz/"
            elif self.tool_type == "ozet":
                self.external_url = "/tools/pdf_summary/"
            elif self.tool_type == "word":
                self.external_url = "/tools/pdf_to_word/"
            elif self.tool_type == "analysis":
                self.external_url = "/tools/analysis_detail/"
            else:
                self.external_url = f"/blog/{self.slug}/"

        super().save(*args, **kwargs)


class UploadedPDF(models.Model):
    blog = models.ForeignKey(Blog, on_delete=models.CASCADE, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    file = models.FileField(upload_to="pdfs/")
    title = models.CharField(max_length=255, blank=True)
    slug = models.SlugField(unique=True, blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    summary_text = models.TextField(blank=True, null=True)
    generated_summary_pdf = models.FileField(upload_to="summary_pdfs/", blank=True, null=True)

    keywords = models.TextField(blank=True, null=True)
    detected_category = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return self.title or self.file.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title or "pdf")
            unique_suffix = get_random_string(6)
            self.slug = f"{base_slug}-{unique_suffix}"
        super().save(*args, **kwargs)


class UploadedWord(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    file = models.FileField(upload_to='converted/word/')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    title = models.CharField(max_length=255, blank=True)
    slug = models.SlugField(unique=True, blank=True, null=True)

    def __str__(self):
        return self.title or self.file.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title or "word")
            unique_suffix = get_random_string(6)
            self.slug = f"{base_slug}-{unique_suffix}"
        super().save(*args, **kwargs)


class PDFSummary(models.Model):
    blog = models.ForeignKey(Blog, on_delete=models.CASCADE, related_name="pdf_summaries")
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    uploaded_pdf = models.FileField(upload_to='uploads/pdf/')
    summary_text = models.TextField()
    generated_pdf = models.FileField(upload_to='uploads/summary_pdfs/', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    slug = models.SlugField(unique=True, blank=True, null=True)

    def __str__(self):
        return f"{self.blog.title} - {self.user.username if self.user else 'Anonim'} - {self.created_at.strftime('%Y-%m-%d')}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.blog.title)
            unique_suffix = get_random_string(6)
            self.slug = f"{base_slug}-summary-{unique_suffix}"
        super().save(*args, **kwargs)



class UploadedAnalysis(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    blog = models.ForeignKey('Blog', on_delete=models.CASCADE, null=True, blank=True)  
    file = models.FileField(upload_to="analyzed/")
    title = models.CharField(max_length=255)
    keywords = models.TextField(blank=True, null=True)
    categories = models.TextField(blank=True, null=True)
    generated_category_pdf = models.FileField(upload_to="category_pdfs/", blank=True, null=True)
    slug = models.SlugField(unique=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        blog_title = getattr(self.blog, 'title', 'No Blog')
        user_name = getattr(self.user, 'username', 'Anonim')
        return f"{blog_title} - {user_name} - {self.uploaded_at.strftime('%Y-%m-%d')}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.blog.title) if self.blog else "analiz"
            unique_suffix = get_random_string(6)
            self.slug = f"{base_slug}-analysis-{unique_suffix}"
        super().save(*args, **kwargs)