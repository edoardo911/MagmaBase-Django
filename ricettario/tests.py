from urllib.parse import parse_qs

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from .models import (
    Book,
    Ingredient,
    Page,
    Recipe,
    RecipePublication,
    RecipeRegion,
    Region,
)


class RicettarioViewsTests(TestCase):
    def setUp(self):
        self.book = Book.objects.create(isbn="9780000000001", title="Cucina regionale", year=2020)
        self.recipe = Recipe.objects.create(title="Pasta al forno", type=Recipe.Type.PRIMO)
        self.verified_recipe = Recipe.objects.create(
            title="Torta verificata", type=Recipe.Type.DESSERT, verified=True
        )
        self.region = Region.objects.create(name="Lombardia")
        Ingredient.objects.create(recipe=self.recipe, name="Pasta", quantity="200 g")
        RecipePublication.objects.create(recipe=self.recipe, book=self.book, page_number=12)
        RecipeRegion.objects.create(recipe=self.recipe, region=self.region)

    def test_search_pages_filter_and_show_related_counts(self):
        response = self.client.get(reverse("index"), {"entity": "libro", "titolo": "regionale"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Libri")
        self.assertContains(response, "Risultati della ricerca: Libri")
        self.assertContains(response, "Cucina regionale")
        self.assertContains(response, "12")

        response = self.client.get(reverse("index"), {"entity": "ricetta", "nome": "forno"})
        self.assertContains(response, "Pasta al forno")
        self.assertContains(response, "Ricette")
        self.assertContains(response, "Risultati della ricerca: Ricette")
        self.assertContains(response, "Lombardia")
        self.assertNotContains(response, "<th>Numero</th>")

        response = self.client.get(reverse("index"), {"entity": "regione", "nome": "Lomb"})
        self.assertContains(response, "Lombardia")
        self.assertContains(response, "Regioni")
        self.assertContains(response, "Risultati della ricerca: Regioni")
        self.assertNotContains(response, "<th>Codice</th>")

    def test_book_search_filters_by_recipe_year_and_count_ranges(self):
        Page.objects.create(book=self.book, number=1)

        older_book = Book.objects.create(
            isbn="isbn-old", title="Ricettario storico", year=2000
        )
        Page.objects.bulk_create(
            [Page(book=older_book, number=number) for number in (1, 2)]
        )
        RecipePublication.objects.create(
            recipe=self.verified_recipe, book=older_book, page_number=3
        )

        future_book = Book.objects.create(
            isbn="isbn-future", title="Ricettario futuro", year=2021
        )
        Page.objects.bulk_create(
            [Page(book=future_book, number=number) for number in (1, 2, 3)]
        )
        Book.objects.create(isbn="isbn-empty", title="Ricettario vuoto", year=1999)

        response = self.client.get(
            reverse("index"),
            {"entity": "libro", "ricetta": "Torta verificata"},
        )
        self.assertEqual(
            [book.title for book in response.context["page_obj"].object_list],
            ["Ricettario storico"],
        )

        response = self.client.get(
            reverse("index"),
            {"entity": "libro", "anno_da": "2000", "anno_a": "2020"},
        )
        self.assertEqual(
            {book.title for book in response.context["page_obj"].object_list},
            {"Cucina regionale", "Ricettario storico"},
        )

        response = self.client.get(
            reverse("index"),
            {"entity": "libro", "pagine_min": "2", "pagine_max": "3"},
        )
        self.assertEqual(
            {book.title for book in response.context["page_obj"].object_list},
            {"Ricettario storico", "Ricettario futuro"},
        )

        response = self.client.get(
            reverse("index"),
            {"entity": "libro", "ricette_min": "1", "ricette_max": "1"},
        )
        self.assertEqual(
            {book.title for book in response.context["page_obj"].object_list},
            {"Cucina regionale", "Ricettario storico"},
        )

        response = self.client.get(
            reverse("index"),
            {
                "entity": "libro",
                "anno_da": "2020",
                "anno_a": "2000",
            },
        )
        self.assertTrue(response.context["filter_error"])
        self.assertFalse(response.context["page_obj"].object_list)

        response = self.client.get(
            reverse("index"),
            {"entity": "libro", "pagine_min": "molte"},
        )
        self.assertTrue(response.context["filter_error"])
        self.assertFalse(response.context["page_obj"].object_list)

    def test_sorting_cycles_ascending_descending_and_default(self):
        Recipe.objects.create(title="Agnolotti", type=Recipe.Type.PRIMO)
        params = {"entity": "ricetta", "nome": "a", "page": 2}

        response = self.client.get(reverse("index"), params)
        sort_link = parse_qs(response.context["sort_urls"]["title"])
        self.assertEqual(sort_link["sort"], ["title"])
        self.assertEqual(sort_link["order"], ["asc"])
        self.assertNotIn("page", sort_link)
        self.assertEqual(sort_link["nome"], ["a"])

        params.pop("page")
        params.update(sort="title", order="asc")
        response = self.client.get(reverse("index"), params)
        self.assertEqual(
            [item.title for item in response.context["page_obj"].object_list],
            ["Agnolotti", "Pasta al forno", "Torta verificata"],
        )
        self.assertEqual(
            parse_qs(response.context["sort_urls"]["title"])["order"], ["desc"]
        )

        params["order"] = "desc"
        response = self.client.get(reverse("index"), params)
        self.assertEqual(
            [item.title for item in response.context["page_obj"].object_list],
            ["Torta verificata", "Pasta al forno", "Agnolotti"],
        )
        reset_link = parse_qs(response.context["sort_urls"]["title"])
        self.assertNotIn("sort", reset_link)
        self.assertNotIn("order", reset_link)

        params.pop("sort")
        params.pop("order")
        response = self.client.get(reverse("index"), params)
        self.assertEqual(
            [item.title for item in response.context["page_obj"].object_list],
            ["Pasta al forno", "Torta verificata", "Agnolotti"],
        )

    def test_sorting_is_available_for_each_table_column(self):
        columns = {
            "libro": ["isbn", "title", "year", "page_count", "recipe_count"],
            "ricetta": ["title", "type", "regions", "publication_count", "verified"],
            "regione": ["name", "recipe_count"],
        }
        for entity, sort_fields in columns.items():
            for sort_field in sort_fields:
                with self.subTest(entity=entity, sort_field=sort_field):
                    response = self.client.get(
                        reverse("index"),
                        {"entity": entity, "sort": sort_field, "order": "asc"},
                    )
                    self.assertEqual(response.status_code, 200)

    def test_recipe_detail_includes_ingredients_and_publications(self):
        response = self.client.get(reverse("detail", args=["ricetta", self.recipe.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pasta")
        self.assertContains(response, "Cucina regionale")
        self.assertContains(response, 'data-bs-target="#deleteRecipeModal"')
        self.assertContains(response, "Conferma eliminazione")
        self.assertContains(response, "Questa operazione non può essere annullata.")
        self.assertContains(
            response,
            f'action="{reverse("recipe_delete", args=[self.recipe.pk])}"',
        )
        self.assertNotContains(response, "onsubmit=")
        self.assertNotContains(response, "confirm(")
        self.assertContains(
            response,
            f'href="{reverse("detail", args=["regione", self.region.pk])}">Lombardia</a>',
        )
        self.assertContains(
            response,
            f'href="{reverse("detail", args=["libro", self.book.pk])}">Cucina regionale</a>',
        )
        self.assertNotContains(response, "Numero</dt>")

    def test_book_and_region_details_show_related_recipes(self):
        response = self.client.get(reverse("detail", args=["libro", self.book.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pasta al forno")
        self.assertContains(response, "<td>12</td>")
        recipe_url = reverse("detail", args=["ricetta", self.recipe.pk])
        self.assertContains(response, f'href="{recipe_url}">Pasta al forno</a>')

        response = self.client.get(reverse("detail", args=["regione", self.region.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pasta al forno")
        self.assertContains(response, f'href="{recipe_url}">Pasta al forno</a>')
        self.assertNotContains(response, "Codice</dt>")

    def test_detail_tables_are_paginated_in_pages_of_ten_or_fifteen(self):
        for index in range(20):
            Ingredient.objects.create(
                recipe=self.recipe,
                name=f"Ingrediente {index:02}",
                quantity=f"{index + 1} g",
            )
            extra_book = Book.objects.create(
                isbn=f"extra-{index:03}",
                title=f"Libro extra {index:02}",
            )
            RecipePublication.objects.create(
                recipe=self.recipe, book=extra_book, page_number=index + 1
            )
            regional_recipe = Recipe.objects.create(
                title=f"Ricetta regionale {index:02}",
                type=Recipe.Type.PRIMO,
            )
            RecipePublication.objects.create(
                recipe=regional_recipe,
                book=self.book,
                page_number=index + 100,
            )
            RecipeRegion.objects.create(recipe=regional_recipe, region=self.region)

        recipe_url = reverse("detail", args=["ricetta", self.recipe.pk])
        response = self.client.get(recipe_url)
        ingredients = response.context["ingredients_table"]["page_obj"]
        publications = response.context["publications_table"]["page_obj"]
        self.assertEqual(ingredients.paginator.count, 21)
        self.assertEqual(len(ingredients.object_list), 15)
        self.assertEqual(publications.paginator.count, 21)
        self.assertEqual(len(publications.object_list), 15)

        response = self.client.get(
            recipe_url,
            {"ingredients_page": 2, "recipe_publications_page": 2},
        )
        self.assertEqual(response.context["ingredients_table"]["page_obj"].number, 2)
        self.assertEqual(response.context["publications_table"]["page_obj"].number, 2)
        self.assertEqual(
            len(response.context["ingredients_table"]["page_obj"].object_list), 6
        )
        self.assertEqual(
            len(response.context["publications_table"]["page_obj"].object_list), 6
        )

        response = self.client.get(
            recipe_url,
            {"ingredients_sort": "name", "ingredients_order": "asc"},
        )
        ingredient_names = [
            ingredient.name
            for ingredient in response.context["ingredients_table"]["page_obj"]
        ]
        self.assertEqual(ingredient_names[0], "Ingrediente 00")
        sort_link = parse_qs(
            response.context["ingredients_table"]["sort_urls"]["name"]
        )
        self.assertEqual(sort_link["ingredients_order"], ["desc"])

        response = self.client.get(
            reverse("detail", args=["libro", self.book.pk])
        )
        book_publications = response.context["publications_table"]["page_obj"]
        self.assertEqual(book_publications.paginator.count, 21)
        self.assertEqual(len(book_publications.object_list), 10)

        response = self.client.get(
            reverse("detail", args=["regione", self.region.pk])
        )
        regional_recipes = response.context["recipes_table"]["page_obj"]
        self.assertEqual(regional_recipes.paginator.count, 21)
        self.assertEqual(len(regional_recipes.object_list), 10)

    def test_recipe_form_shows_region_choices_and_existing_selection(self):
        response = self.client.get(reverse("recipe_create"))
        self.assertContains(response, "Regioni")
        self.assertContains(response, "Lombardia")
        self.assertContains(response, 'class="region-options border rounded p-3 bg-white"')

        response = self.client.get(
            reverse("recipe_edit", args=[self.recipe.pk])
        )
        self.assertContains(
            response,
            f'value="{self.region.pk}" id="id_regions_0" checked',
        )

    def test_unverified_recipes_can_be_created_edited_and_deleted(self):
        piemont_region = Region.objects.create(name="Piemonte")
        response = self.client.post(
            reverse("recipe_create"),
            {
                "title": "Risotto",
                "type": Recipe.Type.PRIMO,
                "regions": [self.region.pk, piemont_region.pk],
            },
        )
        self.assertRedirects(response, f"{reverse('index')}?entity=ricetta")
        risotto = Recipe.objects.get(title="Risotto")
        self.assertFalse(risotto.verified)
        self.assertSetEqual(
            set(risotto.regions.values_list("pk", flat=True)),
            {self.region.pk, piemont_region.pk},
        )
        response = self.client.get(response.url)
        self.assertContains(response, "Risotto")
        self.assertContains(response, "Lombardia")
        self.assertContains(response, "Piemonte")

        response = self.client.post(
            reverse("recipe_edit", args=[self.recipe.pk]),
            {
                "title": "Pasta al forno aggiornata",
                "type": Recipe.Type.PRIMO,
                "regions": [piemont_region.pk],
            },
        )
        self.assertRedirects(response, f"{reverse('index')}?entity=ricetta")
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Pasta al forno aggiornata")
        self.assertQuerySetEqual(
            self.recipe.regions.order_by("pk"),
            [piemont_region],
        )
        response = self.client.get(response.url)
        self.assertContains(response, "Pasta al forno aggiornata")
        self.assertContains(response, "Piemonte")

        response = self.client.post(reverse("recipe_delete", args=[self.recipe.pk]))
        self.assertRedirects(response, f"{reverse('index')}?entity=ricetta")
        self.assertFalse(Recipe.objects.filter(pk=self.recipe.pk).exists())
        self.assertFalse(Ingredient.objects.filter(recipe_id=self.recipe.pk).exists())
        response = self.client.get(response.url)
        self.assertNotContains(response, "Pasta al forno aggiornata")

    def test_verified_recipes_cannot_be_changed_or_deleted(self):
        response = self.client.get(
            reverse("detail", args=["ricetta", self.verified_recipe.pk])
        )
        self.assertNotContains(response, "deleteRecipeModal")

        response = self.client.post(
            reverse("recipe_edit", args=[self.verified_recipe.pk]),
            {"title": "Modifica vietata", "type": Recipe.Type.PRIMO},
        )
        self.assertRedirects(
            response, reverse("detail", args=["ricetta", self.verified_recipe.pk])
        )
        self.verified_recipe.refresh_from_db()
        self.assertEqual(self.verified_recipe.title, "Torta verificata")

        response = self.client.post(reverse("recipe_delete", args=[self.verified_recipe.pk]))
        self.assertRedirects(
            response, reverse("detail", args=["ricetta", self.verified_recipe.pk])
        )
        self.assertTrue(Recipe.objects.filter(pk=self.verified_recipe.pk).exists())


class ODSImportTests(TransactionTestCase):
    def test_imports_all_tables_and_preserves_autoincrement_sequences(self):
        call_command("import_ods", verbosity=0)

        self.assertEqual(Book.objects.count(), 10)
        self.assertEqual(Recipe.objects.count(), 291)
        self.assertEqual(Region.objects.count(), 20)
        self.assertEqual(Page.objects.count(), 225)
        self.assertEqual(Ingredient.objects.count(), 2777)
        self.assertEqual(RecipeRegion.objects.count(), 258)
        self.assertEqual(RecipePublication.objects.count(), 665)
        self.assertEqual(Recipe.objects.order_by("-pk").first().pk, 290)
        self.assertEqual(Region.objects.order_by("-pk").first().pk, 19)

        created = Recipe.objects.create(title="Ricetta successiva", type="primo")
        self.assertEqual(created.pk, 291)
        region = Region.objects.create(name="Regione successiva")
        self.assertEqual(region.pk, 20)

    def test_import_refuses_to_overwrite_existing_data(self):
        Book.objects.create(isbn="123", title="Già presente")

        with self.assertRaisesMessage(CommandError, "Usa un database vuoto"):
            call_command("import_ods", verbosity=0)
