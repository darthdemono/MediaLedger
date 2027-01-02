"""URL routes for Media Studio."""

from django.urls import path

from studio import views

urlpatterns = [
    path("render", views.render_card, name="studio_render"),
]
