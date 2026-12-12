from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import RecipeForm
from .models import Book, Recipe, RecipePublication, Region


ENTITIES = {"libro": "Libro", "ricetta": "Ricetta", "regione": "Regione"}
RECIPE_TYPES = dict(Recipe.Type.choices)
ROWS_PER_PAGE = 10


def index(request):
    entity = request.GET.get("entity", "libro")
    if entity not in ENTITIES:
        entity = "libro"

    filters = {
        "isbn": request.GET.get("isbn", "").strip(),
        "titolo": request.GET.get("titolo", "").strip(),
        "anno": request.GET.get("anno", "").strip(),
        "numero": request.GET.get("numero", "").strip(),
        "nome": request.GET.get("nome", "").strip(),
        "tipo": request.GET.get("tipo", "").strip(),
        "codice": request.GET.get("codice", "").strip(),
    }
    results = []
    filter_error = False

    if entity == "libro":
        results = Book.objects.annotate(
            page_count=Count("pages", distinct=True),
            recipe_count=Count("publications", distinct=True),
        ).order_by("title")
        if filters["isbn"]:
            results = results.filter(isbn__icontains=filters["isbn"])
        if filters["titolo"]:
            results = results.filter(title__icontains=filters["titolo"])
        if filters["anno"]:
            if filters["anno"].isdigit():
                results = results.filter(year=int(filters["anno"]))
            else:
                results = results.none()
                filter_error = True
    elif entity == "ricetta":
        results = Recipe.objects.annotate(
            publication_count=Count("publications", distinct=True),
        ).prefetch_related("regions").order_by("number")
        if filters["numero"]:
            if filters["numero"].isdigit():
                results = results.filter(number=int(filters["numero"]))
            else:
                results = results.none()
                filter_error = True
        if filters["nome"]:
            results = results.filter(title__icontains=filters["nome"])
        if filters["tipo"]:
            results = results.filter(type__icontains=filters["tipo"])
    else:
        results = Region.objects.annotate(
            recipe_count=Count("recipes", distinct=True),
        ).order_by("code")
        if filters["codice"]:
            if filters["codice"].isdigit():
                results = results.filter(code=int(filters["codice"]))
            else:
                results = results.none()
                filter_error = True
        if filters["nome"]:
            results = results.filter(name__icontains=filters["nome"])

    page_obj = Paginator(results, ROWS_PER_PAGE).get_page(request.GET.get("page"))

    filtri = request.GET.copy()
    filtri.pop("page", None)

    return render(
        request,
        "ricettario/index.html",
        {
            "entity": entity,
            "entity_title": ENTITIES[entity],
            "filters": filters,
            "page_obj": page_obj,
            "filtri": filtri.urlencode(),
            "filter_error": filter_error,
        },
    )


def detail(request, entity, key):
    if entity == "libro":
        item = get_object_or_404(
            Book.objects.prefetch_related(
                Prefetch(
                    "publications",
                    queryset=RecipePublication.objects.select_related("recipe"),
                )
            ),
            pk=key,
        )
        related = item.publications.all()
    elif entity == "ricetta":
        item = get_object_or_404(
            Recipe.objects.prefetch_related(
                "regions",
                "ingredients",
                "publications__book",
            ),
            pk=key,
        )
        related = None
    elif entity == "regione":
        item = get_object_or_404(
            Region.objects.prefetch_related("recipes"), pk=key
        )
        related = item.recipes.all()
    else:
        return redirect("index")

    return render(
        request,
        "ricettario/detail.html",
        {
            "entity": entity,
            "item": item,
            "related": related,
            "recipe_types": RECIPE_TYPES,
        },
    )


def recipe_create(request):
    if request.method == "POST":
        form = RecipeForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "La ricetta è stata creata.")
            return redirect("index")
    else:
        form = RecipeForm()
    return render(
        request,
        "ricettario/recipe_form.html",
        {"form": form, "page_title": "Nuova ricetta"},
    )


def recipe_edit(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    if recipe.verified:
        messages.error(request, "Le ricette verificate non possono essere modificate.")
        return redirect("detail", entity="ricetta", key=recipe.pk)

    if request.method == "POST":
        form = RecipeForm(request.POST, instance=recipe)
        if form.is_valid():
            form.save()
            messages.success(request, "La ricetta è stata modificata.")
            return redirect("detail", entity="ricetta", key=recipe.pk)
    else:
        form = RecipeForm(instance=recipe)
    return render(
        request,
        "ricettario/recipe_form.html",
        {"form": form, "page_title": "Modifica ricetta", "recipe": recipe},
    )


@require_POST
def recipe_delete(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    if recipe.verified:
        messages.error(request, "Le ricette verificate non possono essere eliminate.")
        return redirect("detail", entity="ricetta", key=recipe.pk)

    recipe.delete()
    messages.success(request, "La ricetta è stata eliminata.")
    return redirect("index")
