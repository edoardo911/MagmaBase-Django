import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connections, transaction

from ricettario.models import (
    Book,
    Ingredient,
    Page,
    Recipe,
    RecipePublication,
    RecipeRegion,
    Region,
)


NAMESPACES = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
TABLE_TAG = f"{{{NAMESPACES['table']}}}table-cell"
COVERED_CELL_TAG = f"{{{NAMESPACES['table']}}}covered-table-cell"

SHEETS = {
    "Ricetta": ("numero", "titolo", "tipo", "verifica"),
    "Ingrediente": ("numeroRicetta", "numero", "ingrediente", "quantita"),
    "Regione": ("cod", "nome"),
    "RicettaRegionale": ("Regione", "ricetta"),
    "Pagina": ("libro", "numeroPagina"),
    "Libro": ("codISBN", "titolo", "anno"),
    "RicettaPubblicata": ("numeroRicetta", "libro", "numeroPagina"),
}

DESTINATION_MODELS = (
    Book,
    Page,
    Recipe,
    Region,
    Ingredient,
    RecipePublication,
    RecipeRegion,
)


def _cell_value(cell):
    value = (
        cell.attrib.get(f"{{{NAMESPACES['office']}}}value")
        or cell.attrib.get(f"{{{NAMESPACES['office']}}}date-value")
    )
    if value is not None:
        return value.strip()
    return "".join(
        paragraph.text or ""
        for paragraph in cell.findall(f".//{{{NAMESPACES['text']}}}p")
    ).strip()


def _read_sheet(sheet, expected_headers):
    sheet_name = sheet.attrib.get(f"{{{NAMESPACES['table']}}}name")
    rows = []
    for row in sheet.findall(f"{{{NAMESPACES['table']}}}table-row"):
        values = []
        for cell in row:
            if cell.tag not in (TABLE_TAG, COVERED_CELL_TAG):
                continue
            value = _cell_value(cell)
            repeated = int(
                cell.attrib.get(
                    f"{{{NAMESPACES['table']}}}number-columns-repeated", "1"
                )
            )
            values.extend([value] * min(repeated, len(expected_headers) + 1 - len(values)))
        while values and values[-1] == "":
            values.pop()
        if values:
            rows.append(values)

    if not rows or tuple(rows[0]) != expected_headers:
        actual = rows[0] if rows else []
        raise CommandError(
            f"Intestazioni non valide nel foglio {sheet_name}: "
            f"attese {list(expected_headers)}, trovate {actual}."
        )

    records = []
    for row_number, values in enumerate(rows[1:], start=2):
        if len(values) != len(expected_headers):
            raise CommandError(f"Riga {row_number} non valida nel foglio {sheet_name}.")
        records.append(dict(zip(expected_headers, values)))
    return records


def _read_ods(path):
    try:
        with zipfile.ZipFile(path) as archive:
            root = ET.fromstring(archive.read("content.xml"))
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise CommandError(f"Impossibile leggere il file ODS: {exc}") from exc

    sheets = {
        sheet.attrib.get(f"{{{NAMESPACES['table']}}}name"): sheet
        for sheet in root.findall(f".//{{{NAMESPACES['table']}}}table")
    }
    missing = set(SHEETS) - sheets.keys()
    if missing:
        raise CommandError(f"Fogli mancanti nel file ODS: {', '.join(sorted(missing))}.")
    return {
        name: _read_sheet(sheets[name], headers)
        for name, headers in SHEETS.items()
    }


class Command(BaseCommand):
    help = "Importa nel database i dati dal file ODS del ricettario."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            type=Path,
            default=Path(__file__).resolve().parents[2]
            / "migrations"
            / "db_clean.ods",
            help="Percorso del file ODS da importare.",
        )
        parser.add_argument(
            "--database",
            default="default",
            help="Alias del database Django in cui importare i dati.",
        )

    def handle(self, *args, **options):
        path = options["file"]
        database = options["database"]
        if not path.is_file():
            raise CommandError(f"File ODS non trovato: {path}")

        data = _read_ods(path)
        db = connections[database]
        populated = [
            model._meta.verbose_name_plural
            for model in DESTINATION_MODELS
            if model.objects.using(database).exists()
        ]
        if populated:
            raise CommandError(
                "Importazione annullata: le tabelle contengono già dati "
                f"({', '.join(populated)}). Usa un database vuoto."
            )

        try:
            with transaction.atomic(using=database):
                Book.objects.using(database).bulk_create(
                    [
                        Book(
                            isbn=row["codISBN"],
                            title=row["titolo"],
                            year=int(row["anno"]) if row["anno"] else None,
                        )
                        for row in data["Libro"]
                    ]
                )
                Region.objects.using(database).bulk_create(
                    [
                        Region(code=int(row["cod"]), name=row["nome"])
                        for row in data["Regione"]
                    ]
                )
                Recipe.objects.using(database).bulk_create(
                    [
                        Recipe(
                            number=int(row["numero"]),
                            title=row["titolo"],
                            type=row["tipo"],
                            verified=bool(int(row["verifica"])),
                        )
                        for row in data["Ricetta"]
                    ]
                )
                Page.objects.using(database).bulk_create(
                    [
                        Page(book_id=row["libro"], number=int(row["numeroPagina"]))
                        for row in data["Pagina"]
                    ]
                )
                Ingredient.objects.using(database).bulk_create(
                    [
                        Ingredient(
                            recipe_id=int(row["numeroRicetta"]),
                            name=row["ingrediente"],
                            quantity=row["quantita"],
                        )
                        for row in sorted(
                            data["Ingrediente"],
                            key=lambda item: (
                                int(item["numeroRicetta"]),
                                int(item["numero"]),
                            ),
                        )
                    ]
                )
                RecipeRegion.objects.using(database).bulk_create(
                    [
                        RecipeRegion(
                            region_id=int(row["Regione"]),
                            recipe_id=int(row["ricetta"]),
                        )
                        for row in data["RicettaRegionale"]
                    ]
                )
                RecipePublication.objects.using(database).bulk_create(
                    [
                        RecipePublication(
                            recipe_id=int(row["numeroRicetta"]),
                            book_id=row["libro"],
                            page_number=int(row["numeroPagina"]),
                        )
                        for row in data["RicettaPubblicata"]
                    ]
                )
                sequence_sql = db.ops.sequence_reset_sql(
                    no_style(), [Recipe, Region]
                )
                with db.cursor() as cursor:
                    for statement in sequence_sql:
                        cursor.execute(statement)
        except (ValueError, TypeError) as exc:
            raise CommandError(f"Dati non validi nel file ODS: {exc}") from exc

        total = sum(len(records) for records in data.values())
        self.stdout.write(
            self.style.SUCCESS(
                f"Importate {total} righe da {path.name} in {database}."
            )
        )
