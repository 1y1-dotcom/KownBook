from django.urls import path

from . import views


urlpatterns = [
    path("api/health", views.health),
    path("api/ingest", views.ingest),
    path("api/graph", views.graph),
    path("api/graph/stats", views.graph_stats_view),
    path("api/graph/narrative", views.graph_narrative_view),
    path("api/graph/gaps", views.graph_gaps_view),
    path("api/summary", views.summary),
    path("api/keywords", views.keywords),
    path("api/qa", views.qa),
    path("api/graph/explain", views.graph_explain),
    path("api/ask", views.ask),
    path("api/practice/generate", views.generate_practice),
    path("api/practice/grade", views.grade_practice),
]
