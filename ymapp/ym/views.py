import os
import io
import re
import sys
import unicodedata
from tempfile import NamedTemporaryFile
from io import BytesIO
from django.utils.text import slugify
import fitz 
from docx import Document
from fpdf import FPDF
from PIL import Image
import pytesseract
from pdf2image import convert_from_bytes
from langdetect import detect
import nltk
from sumy.parsers.plaintext import PlaintextParser
from sumy.nlp.tokenizers import Tokenizer
from sumy.summarizers.lsa import LsaSummarizer

from keybert import KeyBERT
from sentence_transformers import SentenceTransformer, util

from django.shortcuts import render, redirect, get_object_or_404
from django.http.response import HttpResponse
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.conf import settings
from django.views.decorators.http import require_POST
from django.http import HttpResponseBadRequest

from .models import UploadedAnalysis, Blog, Category, UploadedPDF, UploadedWord

SUMMARY_SENTENCE_COUNT = 150

try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')


def index(request):
    return render(request, "blog/index.html", {
        "bloglar": Blog.objects.filter(is_home=True, is_active=True),
        "categories": Category.objects.all()
    })


def blogs(request):
    return render(request, "blog/blogs.html", {
        "bloglar": Blog.objects.filter(is_home=True, is_active=True),
        "categories": Category.objects.all()
    })


def blogs_by_category(request, slug):
    category = get_object_or_404(Category, slug=slug)
    return render(request, "blog/blogs.html", {
        "bloglar": category.blog_set.filter(is_active=True),
        "categories": Category.objects.all(),
        "selected_category": slug
    })


@require_POST
@login_required
def delete_file(request, file_type, file_id):
    model = UploadedPDF if file_type == "pdf" else UploadedWord if file_type == "word" else None
    if not model:
        return HttpResponseBadRequest("Ge\u00e7ersiz dosya t\u00fcr\u00fc.")

    file_obj = get_object_or_404(model, id=file_id, user=request.user)
    if file_obj.file:
        file_obj.file.delete(save=False)
    file_obj.delete()
    return redirect("gecmis")

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

@login_required
def delete_uploaded_pdf(request, pdf_id):
    pdf = get_object_or_404(UploadedPDF, id=pdf_id, user=request.user)

    
    blog_id = pdf.blog.id if pdf.blog else None
    pdf.delete()

    if blog_id:
        return redirect("pdf_summary_tool", blog_id=blog_id)
    return redirect("pdf_summary_tool")



def pdf_to_word(request):
    result = None
    if request.method == "POST" and request.FILES.get("pdf_file"):
        pdf_file = request.FILES["pdf_file"]
        pdf = fitz.open(stream=pdf_file.read(), filetype="pdf")
        text = "\n".join([page.get_text() for page in pdf])
        doc = Document()
        doc.add_paragraph(text)
        word_stream = io.BytesIO()
        doc.save(word_stream)
        word_stream.seek(0)

        if request.user.is_authenticated:
            word_instance = UploadedWord(user=request.user, title=pdf_file.name.replace(".pdf", ""))
            word_instance.file.save(f"{word_instance.title}.docx", ContentFile(word_stream.read()))
            word_instance.save()
            result = word_instance.file.url
        else:
            filename = "converted/temp_output.docx"
            path = os.path.join(settings.MEDIA_ROOT, filename)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(word_stream.read())
            result = settings.MEDIA_URL + filename

    return render(request, "tools/pdf_to_word.html", {"result": result})


@login_required
def gecmis(request):
    return render(request, "tools/gecmis.html", {
        "word_docs": UploadedWord.objects.filter(user=request.user),
        "pdf_docs": UploadedPDF.objects.filter(user=request.user)
    })


def blog_details(request, slug):
    blog = get_object_or_404(Blog, slug=slug)
    if blog.external_url:
        return redirect(blog.external_url)

    pdfs = UploadedPDF.objects.filter(blog=blog).order_by("-uploaded_at")

    if request.method == "POST" and request.FILES.get("file"):
        try:
            file = request.FILES["file"]
            title = request.POST.get("title", file.name)

            # PDF nesnesi oluşturuluyor
            uploaded_pdf = UploadedPDF(blog=blog, file=file, title=title)
            if request.user.is_authenticated:
                uploaded_pdf.user = request.user
            uploaded_pdf.save()

            # PDF'ten metin çıkarılıyor
            file.seek(0)
            text = extract_text_from_pdf(file)
            lang = detect(text)
            cleaned_text = clean_text(text)
            summary = summarize_with_lsa(cleaned_text)

            # Özet PDF olarak kaydediliyor
            summary_pdf_path = save_summary_to_pdf(file.name, summary)

            # Veritabanı güncelleniyor
            uploaded_pdf.summary_text = summary
            uploaded_pdf.generated_summary_pdf.name = summary_pdf_path
            uploaded_pdf.save()

        except Exception as e:
            print("Hata:", e, file=sys.stderr)

        return redirect("Blog Detayları", slug=slug)

    return render(request, "blog/blog-details.html", {"blog": blog, "pdfs": pdfs})



SUMMARY_SENTENCE_COUNT = 40


def extract_text_from_pdf(file):
    try:
        pdf = fitz.open(stream=file.read(), filetype="pdf")
        return "\n".join([page.get_text() for page in pdf])
    except Exception:
        return "Görsel içerikli PDF. OCR desteği eklenmelidir."


def clean_text(text):
    text = text.replace("\n", " ").replace("\t", " ")
    return re.sub(r'\s+', ' ', text).strip()


def summarize_with_lsa(text, max_sentences=SUMMARY_SENTENCE_COUNT):
    parser = PlaintextParser.from_string(text, Tokenizer("english"))
    summarizer = LsaSummarizer()
    summary_sentences = summarizer(parser.document, max_sentences)
    return " ".join(str(sentence) for sentence in summary_sentences)


def remove_special_characters(text):
    return unicodedata.normalize("NFKD", text).encode("latin-1", "ignore").decode("latin-1")


def save_summary_to_pdf(original_name, summary_text):
    folder = os.path.join(settings.MEDIA_ROOT, "pdfozet")
    os.makedirs(folder, exist_ok=True)

    summary_text = remove_special_characters(summary_text)

    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 10, summary_text)

    base_name = os.path.basename(original_name).replace(".pdf", "")
    filename = slugify(base_name) + "_summary.pdf"
    output_path = os.path.join(folder, filename)
    pdf.output(output_path)

    return os.path.join(settings.MEDIA_URL, "pdfozet", filename)


def pdf_summary_tool(request, blog_id=None):
    blog = None
    last_summary = None
    summary_pdf_url = None

    if blog_id:
        blog = get_object_or_404(Blog, id=blog_id)

    if request.method == "POST" and request.FILES.get("pdf_file"):
        file = request.FILES["pdf_file"]
        title = request.POST.get("title", file.name)

        file_data = BytesIO(file.read())
        file.seek(0)

        # PDF'ten metni çıkar, temizle ve özetle
        text = extract_text_from_pdf(file_data)
        cleaned = clean_text(text)
        summary_text = summarize_with_lsa(cleaned)
        last_summary = summary_text

        # Özet PDF oluştur
        summary_pdf_url = save_summary_to_pdf(title, summary_text)

        # Sadece giriş yapan kullanıcı için geçmişe kaydet
        if request.user.is_authenticated:
            uploaded_pdf = UploadedPDF(
                user=request.user,
                file=file,
                title=title,
                summary_text=summary_text,
                blog=blog
            )
            uploaded_pdf.save()

    # Geçmiş sadece giriş yapılmışsa gösterilsin
    if request.user.is_authenticated:
        pdfs = UploadedPDF.objects.filter(user=request.user)
        if blog:
            pdfs = pdfs.filter(blog=blog)
    else:
        pdfs = []  # veya UploadedPDF.objects.none()

    return render(request, "tools/pdf_summary.html", {
        "pdfs": pdfs,
        "blog": blog,
        "last_summary": last_summary,
        "summary_pdf_url": summary_pdf_url,
    })


categories = {
    "Health": "hospital doctor treatment medicine health patient nurse pharmacy disease",
    "Education": "school teacher student lesson education university exam book",
    "Artificial Intelligence": "artificial intelligence machine learning deep learning algorithm model data",
    "Software": "programming software development coding python java csharp application",
    "Hardware": "computer processor cpu ram gpu motherboard hardware device",
    "Internet": "internet web website network connection social media browser",
    "Mobile Technology": "smartphone tablet mobile app ios android",
    "Gaming": "game video games playstation xbox console steam esports",
    "Sports": "football basketball tennis swimming running volleyball sports team",
    "Art": "painting sculpture art gallery museum exhibition artist",
    "Music": "music song album concert instrument band singer",
    "Cinema": "movie film series cinema director actor script festival",
    "Fashion": "fashion clothing style design collection outfit shoes",
    "Food": "food recipe restaurant kitchen ingredient cooking cuisine",
    "Travel": "travel trip vacation hotel flight reservation passport",
    "Transportation": "vehicle car bus train airplane ship transportation traffic",
    "Law": "law lawyer lawsuit court regulation contract legal",
    "Economy": "economy finance stock investment money currency inflation",
    "Business": "business company workplace career entrepreneurship leadership meeting",
    "Marketing": "marketing advertisement sales campaign brand customer strategy",
    "Human Resources": "human resources hiring recruitment interview personnel employee",
    "Psychology": "psychology therapy counseling mind behavior emotion mental health",
    "Culture": "culture tradition custom society ritual heritage community",
    "Literature": "literature book novel poetry story writer author",
    "Philosophy": "philosophy thought ethics logic questioning meaning",
    "Religion": "religion worship church mosque prayer faith belief",
    "Astronomy": "space planet star galaxy telescope universe astronomy",
    "Physics": "physics energy motion force mass atom particle",
    "Chemistry": "chemistry molecule element reaction compound laboratory",
    "Biology": "biology cell genetics evolution organism microscope",
    "Mathematics": "mathematics number equation geometry analysis calculation",
    "Aviation": "airplane pilot airport flight cockpit aviation",
    "Maritime": "ship sea captain port journey maritime sailing",
    "Agriculture": "agriculture farmer crop field tractor irrigation fertilizer",
    "Animal Husbandry": "animal farm milk meat sheep cow chicken",
    "Environment": "environment nature climate change sustainability recycling ecology",
    "Energy": "energy electricity solar wind hydroelectric renewable power",
    "Politics": "politics election parliament congress government law policy",
    "Security": "security cyber security password antivirus protection attack",
    "Insurance": "insurance policy claim premium risk coverage",
    "Real Estate": "house apartment land office real estate rent sale",
    "Retail": "shopping store customer product stock cashier sales",
    "Logistics": "logistics cargo shipping warehouse transport delivery supply chain",
    "Architecture": "architecture building design structure project construction",
    "Construction": "construction engineering concrete steel material project",
    "Gardening": "garden flower plant landscape soil watering",
    "Hobby": "hobby craft model collection fishing photography diy",
    "Home & Living": "home decoration furniture cleaning family living lifestyle",
    "Parenting": "baby child pregnancy birth family parenting mother father",
    "Animals": "animal cat dog veterinary care pet food",
    "Financial Technology": "fintech digital payment blockchain cryptocurrency bitcoin"
}


def generate_category_pdf(category_list):
    summary_dir = os.path.join(settings.MEDIA_ROOT, "category_pdfs")
    os.makedirs(summary_dir, exist_ok=True)
    temp_file = NamedTemporaryFile(delete=False, suffix=".pdf", dir=summary_dir)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 10, "Tahmin Edilen Kategori:\n\n")
    for category in category_list:
        pdf.cell(0, 10, f"- {category}", ln=True)
    pdf.output(temp_file.name)
    return f"category_pdfs/{os.path.basename(temp_file.name)}"




from django.contrib.auth.models import AnonymousUser

def kelime_analizi_tool(request, blog_id=None):
    blog = None
    analyses = []

    # Sadece giriş yapmış kullanıcı için analizleri getir
    if request.user.is_authenticated:
        analyses = UploadedAnalysis.objects.filter(user=request.user).order_by("-uploaded_at")

    if blog_id:
        blog = get_object_or_404(Blog, id=blog_id)
        if request.user.is_authenticated:
            analyses = analyses.filter(blog=blog)

    if request.method == "POST" and request.FILES.get("file"):
        file = request.FILES["file"]
        title = request.POST.get("title", file.name)
        file.seek(0)
        pdf = fitz.open(stream=file.read(), filetype="pdf")
        text = "\n".join([page.get_text() for page in pdf])

        # Anahtar kelime çıkarımı
        kw_model = KeyBERT()
        keywords = kw_model.extract_keywords(text, keyphrase_ngram_range=(1, 2), stop_words='english', top_n=10)
        keywords_list = [kw for kw, _ in keywords]

        # Kategori belirleme
        model = SentenceTransformer('all-MiniLM-L6-v2')
        keyword_embeddings = model.encode(keywords_list, convert_to_tensor=True)

        best_score = -1
        best_category = "Uncategorized"
        for category, cat_keywords in categories.items():
            cat_embedding = model.encode(cat_keywords, convert_to_tensor=True)
            score = util.cos_sim(keyword_embeddings, cat_embedding).mean().item()
            if score > best_score:
                best_score = score
                best_category = category

        # Kategori PDF oluştur
        category_pdf_path = generate_category_pdf([best_category])

        # Giriş yapan kullanıcıysa veritabanına kaydet
        if request.user.is_authenticated:
            uploaded_analysis = UploadedAnalysis(
                user=request.user,
                file=file,
                title=title,
                keywords=", ".join(keywords_list),
                categories=best_category,
                blog=blog if blog else None
            )
            uploaded_analysis.generated_category_pdf.name = category_pdf_path
            uploaded_analysis.save()

            return redirect("kelime_analizi_tool", blog_id=blog.id) if blog else redirect("kelime_analizi_tool")

        # Giriş yapmayan kullanıcıya analiz sonucunu göster
        return render(request, "tools/kelime_analiz.html", {
            "blog": blog,
            "analyses": analyses,
            "keywords_list": keywords_list,
            "best_category": best_category,
            "category_pdf_path": category_pdf_path,
            "title": title
        })

    return render(request, "tools/kelime_analiz.html", {
        "blog": blog,
        "analyses": analyses
    })

def analysis_detail(request, slug):
    analysis = get_object_or_404(UploadedAnalysis, slug=slug, user=request.user)
    blog = analysis.blog  # varsa gelir, yoksa None
    keywords_list = analysis.keywords.split(",") if analysis.keywords else []
    return render(request, "tools/analysis_detail.html", {
        "analysis": analysis,
        "blog": blog,
        "keywords_list": keywords_list,
    })

    
def delete_analysis(request, analysis_id):
    analysis = get_object_or_404(UploadedAnalysis, id=analysis_id, user=request.user)

    if request.method == "POST":
        blog_id = analysis.blog.id if analysis.blog else None
        analysis.delete()
        return redirect("kelime_analizi_tool", blog_id=blog_id) if blog_id else redirect("kelime_analizi_tool")
