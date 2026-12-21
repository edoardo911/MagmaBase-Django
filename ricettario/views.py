from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, F, Min
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import RecipeForm
from .models import Book, Recipe, RecipePublication, Region


ENTITIES = {"libro": "Libri", "ricetta": "Ricette", "regione": "Regioni", "ingrediente": "Ingredienti"}
RECIPE_TYPES = dict(Recipe.Type.choices)
ROWS_PER_PAGE = 10
DETAIL_ROWS_PER_PAGE = 10
RECIPE_DETAIL_ROWS_PER_PAGE = 15
SORT_COLUMNS = {
    "libro": {
        "isbn": "isbn",
        "title": "title",
        "year": "year",
        "page_count": "page_count",
        "recipe_count": "recipe_count",
    },
    "ricetta": {
        "title": "title",
        "type": "type",
        "regions": "first_region",
        "publication_count": "publication_count",
        "verified": "verified",
    },
    "regione": {
        "name": "name",
        "recipe_count": "recipe_count"
    },
    "ingrediente": {
        "name": "ingredient_name",
        "recipe_count": "recipe_count"
    },
}


def _detail_table_context(
    request, queryset, prefix, sort_fields, page_size=DETAIL_ROWS_PER_PAGE
):
    sort_param = f"{prefix}_sort"
    order_param = f"{prefix}_order"
    page_param = f"{prefix}_page"
    sort_field = request.GET.get(sort_param, "")
    sort_order = request.GET.get(order_param, "")
    if sort_field not in sort_fields or sort_order not in {"asc", "desc"}:
        sort_field = ""
        sort_order = ""

    if sort_field:
        direction = "-" if sort_order == "desc" else ""
        ordering = sort_fields[sort_field]
        queryset = queryset.order_by(f"{direction}{ordering}", f"{direction}pk")

    page_obj = Paginator(queryset, page_size).get_page(request.GET.get(page_param))

    sort_urls = {}
    for column in sort_fields:
        params = request.GET.copy()
        params.pop(page_param, None)
        params.pop(sort_param, None)
        params.pop(order_param, None)

        if column == sort_field and sort_order == "asc":
            params[sort_param] = column
            params[order_param] = "desc"
        elif column != sort_field or sort_order != "desc":
            params[sort_param] = column
            params[order_param] = "asc"

        sort_urls[column] = params.urlencode()

    def page_url(page_number):
        params = request.GET.copy()
        params[page_param] = str(page_number)
        return f"?{params.urlencode()}#{prefix}"

    return {
        "page_obj": page_obj,
        "sort_urls": sort_urls,
        "sort_field": sort_field,
        "sort_order": sort_order,
        "previous_url": (
            page_url(page_obj.previous_page_number())
            if page_obj.has_previous()
            else ""
        ),
        "next_url": (
            page_url(page_obj.next_page_number()) if page_obj.has_next() else ""
        ),
    }


def index(request):
    entity = request.GET.get("entity", "libro")
    if entity not in ENTITIES:
        entity = "libro"

    filters = {
        "isbn": request.GET.get("isbn", "").strip(),
        "titolo": request.GET.get("titolo", "").strip(),
        "anno": request.GET.get("anno", "").strip(),
        "anno_da": request.GET.get("anno_da", "").strip(),
        "anno_a": request.GET.get("anno_a", "").strip(),
        "pagine_min": request.GET.get("pagine_min", "").strip(),
        "pagine_max": request.GET.get("pagine_max", "").strip(),
        "ricette_min": request.GET.get("ricette_min", "").strip(),
        "ricette_max": request.GET.get("ricette_max", "").strip(),
        "ricetta": request.GET.get("ricetta", "").strip(),
        "numero": request.GET.get("numero", "").strip(),
        "nome": request.GET.get("nome", "").strip(),
        "tipo": request.GET.get("tipo", "").strip(),
        "regione": request.GET.get("regione", "").strip(),
        "ingredienti": request.GET.get("ingredienti", "").strip(),
        "stato": request.GET.get("stato", "").strip(),
        "pubblicazioni_min": request.GET.get("pubblicazioni_min", "").strip(),
        "pubblicazioni_max": request.GET.get("pubblicazioni_max", "").strip(),
        "codice": request.GET.get("codice", "").strip(),
    }
    results = []
    filter_error = False
    sort_key = request.GET.get("sort", "")
    sort_order = request.GET.get("order", "")
    if sort_key not in SORT_COLUMNS[entity] or sort_order not in {"asc", "desc"}:
        sort_key = ""
        sort_order = ""

    if entity == "libro":
        results = Book.objects.annotate(
            page_count=Count("pages", distinct=True),
            recipe_count=Count("publications", distinct=True),
        ).order_by("title")
        if filters["isbn"]:
            results = results.filter(isbn__icontains=filters["isbn"])
        if filters["titolo"]:
            results = results.filter(title__icontains=filters["titolo"])
        if filters["ricetta"]:
            results = results.filter(
                publications__recipe__title__icontains=filters["ricetta"]
            ).distinct()

        number_filters = (
            "anno",
            "anno_da",
            "anno_a",
            "pagine_min",
            "pagine_max",
            "ricette_min",
            "ricette_max",
        )
        parsed_numbers = {}
        for field in number_filters:
            value = filters[field]
            if value and not value.isdigit():
                filter_error = True
            elif value:
                parsed_numbers[field] = int(value)

        for lower, upper in (
            ("anno_da", "anno_a"),
            ("pagine_min", "pagine_max"),
            ("ricette_min", "ricette_max"),
        ):
            if (
                lower in parsed_numbers
                and upper in parsed_numbers
                and parsed_numbers[lower] > parsed_numbers[upper]
            ):
                filter_error = True

        if filter_error:
            results = results.none()
        else:
            if "anno" in parsed_numbers:
                results = results.filter(year=parsed_numbers["anno"])
            if "anno_da" in parsed_numbers:
                results = results.filter(year__gte=parsed_numbers["anno_da"])
            if "anno_a" in parsed_numbers:
                results = results.filter(year__lte=parsed_numbers["anno_a"])
            if "pagine_min" in parsed_numbers:
                results = results.filter(page_count__gte=parsed_numbers["pagine_min"])
            if "pagine_max" in parsed_numbers:
                results = results.filter(page_count__lte=parsed_numbers["pagine_max"])
            if "ricette_min" in parsed_numbers:
                results = results.filter(
                    recipe_count__gte=parsed_numbers["ricette_min"]
                )
            if "ricette_max" in parsed_numbers:
                results = results.filter(
                    recipe_count__lte=parsed_numbers["ricette_max"]
                )
    elif entity == "ricetta":
        results = Recipe.objects.annotate(
            publication_count=Count("publications", distinct=True),
            first_region=Min("regions__name"),
        ).prefetch_related("regions").order_by("number")
        if filters["nome"]:
            results = results.filter(title__icontains=filters["nome"])
        if filters["tipo"]:
            results = results.filter(type__icontains=filters["tipo"])
        if filters["regione"]:
            results = results.filter(
                regions__name__icontains=filters["regione"]
            ).distinct()
        if filters["ingredienti"]:
            ingredienti = [
                nome.strip()
                for nome in filters["ingredienti"].split(",")
                if nome.strip()
            ]
            for ingrediente in ingredienti:
                results = results.filter(ingredients__name__icontains=ingrediente)
            results = results.distinct()
        if filters["stato"] == "verificata":
            results = results.filter(verified=True)
        elif filters["stato"] == "non_verificata":
            results = results.filter(verified=False)

        parsed_numbers = {}
        for field in ("pubblicazioni_min", "pubblicazioni_max"):
            value = filters[field]
            if value and not value.isdigit():
                filter_error = True
            elif value:
                parsed_numbers[field] = int(value)

        if (
            "pubblicazioni_min" in parsed_numbers
            and "pubblicazioni_max" in parsed_numbers
            and parsed_numbers["pubblicazioni_min"] > parsed_numbers["pubblicazioni_max"]
        ):
            filter_error = True

        if filter_error:
            results = results.none()
        else:
            if "pubblicazioni_min" in parsed_numbers:
                results = results.filter(
                    publication_count__gte=parsed_numbers["pubblicazioni_min"]
                )
            if "pubblicazioni_max" in parsed_numbers:
                results = results.filter(
                    publication_count__lte=parsed_numbers["pubblicazioni_max"]
                )

    elif entity == "ingrediente":
        results = (
            Recipe.objects.values(ingredient_name=F("ingredients__name"))
            .exclude(ingredient_name__isnull=True)
            .annotate(recipe_count=Count("pk", distinct=True))
            .order_by("ingredient_name")
        )
        if filters["nome"]:
            results = results.filter(ingredient_name__icontains=filters["nome"])

        parsed_numbers = {}
        for field in ("ricette_min", "ricette_max"):
            value = filters[field]
            if value and not value.isdigit():
                filter_error = True
            elif value:
                parsed_numbers[field] = int(value)

        if (
            "ricette_min" in parsed_numbers
            and "ricette_max" in parsed_numbers
            and parsed_numbers["ricette_min"] > parsed_numbers["ricette_max"]
        ):
            filter_error = True

        if filter_error:
            results = results.none()
        else:
            if "ricette_min" in parsed_numbers:
                results = results.filter(recipe_count__gte=parsed_numbers["ricette_min"])
            if "ricette_max" in parsed_numbers:
                results = results.filter(recipe_count__lte=parsed_numbers["ricette_max"])

    else:
        results = Region.objects.annotate(
            recipe_count=Count("recipes", distinct=True),
        ).order_by("code")
        if filters["nome"]:
            results = results.filter(name__icontains=filters["nome"])
        if filters["ricetta"]:
            results = results.filter(
                recipes__title__icontains=filters["ricetta"]
            ).distinct()

        parsed_numbers = {}
        for field in ("ricette_min", "ricette_max"):
            value = filters[field]
            if value and not value.isdigit():
                filter_error = True
            elif value:
                parsed_numbers[field] = int(value)

        if (
            "ricette_min" in parsed_numbers
            and "ricette_max" in parsed_numbers
            and parsed_numbers["ricette_min"] > parsed_numbers["ricette_max"]
        ):
            filter_error = True

        if filter_error:
            results = results.none()
        else:
            if "ricette_min" in parsed_numbers:
                results = results.filter(recipe_count__gte=parsed_numbers["ricette_min"])
            if "ricette_max" in parsed_numbers:
                results = results.filter(recipe_count__lte=parsed_numbers["ricette_max"])

    if sort_key:
        sort_field = SORT_COLUMNS[entity][sort_key]
        prefix = "-" if sort_order == "desc" else ""
        tiebreak = "ingredient_name" if entity == "ingrediente" else "pk"
        results = results.order_by(f"{prefix}{sort_field}", f"{prefix}{tiebreak}")

    sort_urls = {}
    for column in SORT_COLUMNS[entity]:
        params = request.GET.copy()
        params.pop("page", None)
        params.pop("sort", None)
        params.pop("order", None)

        if column == sort_key and sort_order == "asc":
            params["sort"] = column
            params["order"] = "desc"
        elif column != sort_key or sort_order != "desc":
            params["sort"] = column
            params["order"] = "asc"

        sort_urls[column] = params.urlencode()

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
            "sort_urls": sort_urls,
            "sort_field": sort_key,
            "sort_order": sort_order,
        },
    )


def detail(request, entity, key):
    detail_tables = {}
    if entity == "libro":
        item = get_object_or_404(Book, pk=key)
        detail_tables["publications_table"] = _detail_table_context(
            request,
            RecipePublication.objects.filter(book=item).select_related("recipe"),
            "book_publications",
            {"recipe": "recipe__title", "page": "page_number"},
        )
    elif entity == "ricetta":
        item = get_object_or_404(
            Recipe.objects.prefetch_related("regions"),
            pk=key,
        )
        detail_tables["ingredients_table"] = _detail_table_context(
            request,
            item.ingredients.all(),
            "ingredients",
            {"name": "name", "quantity": "quantity"},
            page_size=RECIPE_DETAIL_ROWS_PER_PAGE,
        )
        detail_tables["publications_table"] = _detail_table_context(
            request,
            item.publications.select_related("book"),
            "recipe_publications",
            {"book": "book__title", "page": "page_number"},
            page_size=RECIPE_DETAIL_ROWS_PER_PAGE,
        )
    elif entity == "regione":
        item = get_object_or_404(Region, pk=key)
        detail_tables["recipes_table"] = _detail_table_context(
            request,
            item.recipes.all(),
            "regional_recipes",
            {"title": "title", "type": "type"},
        )
    else:
        return redirect("index")

    return render(
        request,
        "ricettario/detail.html",
        {
            "entity": entity,
            "item": item,
            "recipe_types": RECIPE_TYPES,
            **detail_tables,
        },
    )


@transaction.atomic
def recipe_create(request):
    if request.method == "POST":
        form = RecipeForm(request.POST)
        if form.is_valid():
            recipe = form.save()
            recipe.regions.set(form.cleaned_data["regions"])
            messages.success(request, "La ricetta è stata creata.")
            return redirect(f"{reverse('index')}?entity=ricetta")
    else:
        form = RecipeForm()
    return render(
        request,
        "ricettario/recipe_form.html",
        {"form": form, "page_title": "Nuova ricetta"},
    )


@transaction.atomic
def recipe_edit(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    if recipe.verified:
        messages.error(request, "Le ricette verificate non possono essere modificate.")
        return redirect("detail", entity="ricetta", key=recipe.pk)

    if request.method == "POST":
        form = RecipeForm(request.POST, instance=recipe)
        if form.is_valid():
            form.save()
            recipe.regions.set(form.cleaned_data["regions"])
            messages.success(request, "La ricetta è stata modificata.")
            return redirect(f"{reverse('index')}?entity=ricetta")
    else:
        form = RecipeForm(instance=recipe)
    return render(
        request,
        "ricettario/recipe_form.html",
        {"form": form, "page_title": "Modifica ricetta", "recipe": recipe},
    )


@require_POST
@transaction.atomic
def recipe_delete(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    if recipe.verified:
        messages.error(request, "Le ricette verificate non possono essere eliminate.")
        return redirect("detail", entity="ricetta", key=recipe.pk)

    recipe.delete()
    messages.success(request, "La ricetta è stata eliminata.")
    return redirect(f"{reverse('index')}?entity=ricetta")
