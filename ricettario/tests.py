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
        self.assertContains(response, "Cucina regionale")
        self.assertContains(response, "12")

        response = self.client.get(reverse("index"), {"entity": "ricetta", "nome": "forno"})
        self.assertContains(response, "Pasta al forno")
        self.assertContains(response, "Lombardia")
        self.assertNotContains(response, "<th>Numero</th>")

        response = self.client.get(reverse("index"), {"entity": "regione", "nome": "Lomb"})
        self.assertContains(response, "Lombardia")
        self.assertNotContains(response, "<th>Codice</th>")

    def test_recipe_detail_includes_ingredients_and_publications(self):
        response = self.client.get(reverse("detail", args=["ricetta", self.recipe.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pasta")
        self.assertContains(response, "Cucina regionale")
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
        self.assertContains(response, "pagina 12")
        recipe_url = reverse("detail", args=["ricetta", self.recipe.pk])
        self.assertContains(response, f'href="{recipe_url}">Pasta al forno</a>')

        response = self.client.get(reverse("detail", args=["regione", self.region.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pasta al forno")
        self.assertContains(response, f'href="{recipe_url}">Pasta al forno</a>')
        self.assertNotContains(response, "Codice</dt>")

    def test_unverified_recipes_can_be_created_edited_and_deleted(self):
        response = self.client.post(
            reverse("recipe_create"),
            {"title": "Risotto", "type": Recipe.Type.PRIMO},
        )
        self.assertRedirects(response, reverse("index"))
        risotto = Recipe.objects.get(title="Risotto")
        self.assertFalse(risotto.verified)

        response = self.client.post(
            reverse("recipe_edit", args=[self.recipe.pk]),
            {"title": "Pasta al forno aggiornata", "type": Recipe.Type.PRIMO},
        )
        self.assertRedirects(response, reverse("detail", args=["ricetta", self.recipe.pk]))
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Pasta al forno aggiornata")

        response = self.client.post(reverse("recipe_delete", args=[self.recipe.pk]))
        self.assertRedirects(response, reverse("index"))
        self.assertFalse(Recipe.objects.filter(pk=self.recipe.pk).exists())
        self.assertFalse(Ingredient.objects.filter(recipe_id=self.recipe.pk).exists())

    def test_verified_recipes_cannot_be_changed_or_deleted(self):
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
