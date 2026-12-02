from django.contrib import admin

from .models import (
    Book,
    Ingredient,
    Page,
    Recipe,
    RecipePublication,
    RecipeRegion,
    Region,
)


class IngredientInline(admin.TabularInline):
    model = Ingredient
    extra = 1


class RecipePublicationInline(admin.TabularInline):
    model = RecipePublication
    extra = 1


class RecipeRegionInline(admin.TabularInline):
    model = RecipeRegion
    extra = 1


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ("number", "title", "type", "verified")
    list_filter = ("type", "verified")
    search_fields = ("title",)
    inlines = [IngredientInline, RecipePublicationInline, RecipeRegionInline]


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("isbn", "title", "year")
    search_fields = ("isbn", "title")


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("name",)


admin.site.register(Page)
