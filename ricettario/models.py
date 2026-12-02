from django.db import models


class Book(models.Model):
    isbn = models.CharField("codice ISBN", max_length=20, primary_key=True)
    title = models.CharField("titolo", max_length=255)
    year = models.PositiveSmallIntegerField("anno", null=True, blank=True)

    class Meta:
        ordering = ["title"]
        verbose_name = "libro"
        verbose_name_plural = "libri"

    def __str__(self):
        return self.title


class Page(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="pages")
    number = models.PositiveIntegerField("numero pagina")

    class Meta:
        ordering = ["book", "number"]
        constraints = [
            models.UniqueConstraint(fields=["book", "number"], name="unique_book_page")
        ]
        verbose_name = "pagina"
        verbose_name_plural = "pagine"

    def __str__(self):
        return f"{self.book} - pagina {self.number}"


class Recipe(models.Model):
    class Type(models.TextChoices):
        ANTIPASTO = "antipasto", "Antipasto"
        PRIMO = "primo", "Primo"
        SECONDO = "secondo", "Secondo"
        CONTORNO = "contorno", "Contorno"
        DESSERT = "dessert", "Dessert"

    number = models.AutoField("numero", primary_key=True)
    title = models.CharField("titolo", max_length=255)
    type = models.CharField("tipo", max_length=20, choices=Type.choices)
    verified = models.BooleanField("verificata", default=False)
    regions = models.ManyToManyField("Region", through="RecipeRegion", related_name="recipes")
    books = models.ManyToManyField(
        Book, through="RecipePublication", related_name="recipes"
    )

    class Meta:
        ordering = ["title"]
        verbose_name = "ricetta"
        verbose_name_plural = "ricette"

    def __str__(self):
        return self.title


class Region(models.Model):
    code = models.AutoField("codice", primary_key=True)
    name = models.CharField("nome", max_length=100)

    class Meta:
        ordering = ["name"]
        verbose_name = "regione"
        verbose_name_plural = "regioni"

    def __str__(self):
        return self.name


class Ingredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="ingredients")
    name = models.CharField("ingrediente", max_length=255)
    quantity = models.CharField("quantità", max_length=100, blank=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "ingrediente"
        verbose_name_plural = "ingredienti"

    def __str__(self):
        return self.name


class RecipePublication(models.Model):
    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name="publications"
    )
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="publications")
    page_number = models.PositiveIntegerField("numero pagina")

    class Meta:
        ordering = ["book", "page_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["recipe", "book", "page_number"],
                name="unique_recipe_publication",
            )
        ]
        verbose_name = "pubblicazione"
        verbose_name_plural = "pubblicazioni"

    def __str__(self):
        return f"{self.recipe} - {self.book}, pagina {self.page_number}"


class RecipeRegion(models.Model):
    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name="regional_links"
    )
    region = models.ForeignKey(
        Region, on_delete=models.CASCADE, related_name="recipe_links"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["recipe", "region"], name="unique_recipe_region"
            )
        ]
        verbose_name = "ricetta regionale"
        verbose_name_plural = "ricette regionali"

    def __str__(self):
        return f"{self.recipe} - {self.region}"
