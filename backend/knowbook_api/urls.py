from django.urls import path, re_path
from django.conf import settings
from django.http import HttpResponse

from . import views


def index_html(request):
    path = settings.FRONTEND_DIR / "index.html"
    with open(path, "r", encoding="utf-8") as f:
        return HttpResponse(f.read(), content_type="text/html; charset=utf-8")


def serve_frontend(request, filepath):
    import os
    full = os.path.normpath(os.path.join(str(settings.FRONTEND_DIR), "src", filepath))
    if not full.startswith(str(settings.FRONTEND_DIR)):
        return HttpResponse("Forbidden", status=403)
    if not os.path.isfile(full):
        return HttpResponse("Not Found", status=404)
    ext = os.path.splitext(full)[1]
    mime = {
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".html": "text/html; charset=utf-8",
    }.get(ext, "application/octet-stream")
    with open(full, "r", encoding="utf-8") as f:
        return HttpResponse(f.read(), content_type=mime)


def serve_styles(request, filepath):
    import os
    full = os.path.normpath(os.path.join(str(settings.FRONTEND_DIR), "styles", filepath))
    if not full.startswith(str(settings.FRONTEND_DIR)):
        return HttpResponse("Forbidden", status=403)
    if not os.path.isfile(full):
        return HttpResponse("Not Found", status=404)
    ext = os.path.splitext(full)[1]
    mime = {
        ".css": "text/css; charset=utf-8",
    }.get(ext, "application/octet-stream")
    with open(full, "r", encoding="utf-8") as f:
        return HttpResponse(f.read(), content_type=mime)


urlpatterns = [
    path("", index_html),
    path("api/health", views.health),
    path("api/ingest", views.ingest),
    path("api/graph", views.graph),
    path("api/summary", views.summary),
    path("api/keywords", views.keywords),
    path("api/qa", views.qa),
    path("api/graph/explain", views.graph_explain),
    path("api/ask", views.ask),
    path("api/practice/generate", views.generate_practice),
    path("api/practice/grade", views.grade_practice),
    re_path(r"^src/(?P<filepath>.*)$", serve_frontend),
    re_path(r"^styles/(?P<filepath>.*)$", serve_styles),
]
