from django.urls import path

from . import views


urlpatterns = [
    path("", views.index, name="index"),
    path("detail/<str:entity>/<str:key>/", views.detail, name="detail"),
    path("recipes/new/", views.recipe_create, name="recipe_create"),
    path("recipes/<int:pk>/edit/", views.recipe_edit, name="recipe_edit"),
    path("recipes/<int:pk>/delete/", views.recipe_delete, name="recipe_delete"),
]
