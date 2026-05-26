from django.urls import path

from . import views


urlpatterns = [
    path("api/health", views.health),
    path("api/ingest", views.ingest),
    path("api/graph", views.graph),
    path("api/ask", views.ask),
    path("api/practice/grade", views.grade_practice),
]
