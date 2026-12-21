from django import forms

from .models import Recipe, Region


class RecipeForm(forms.ModelForm):
    regions = forms.ModelMultipleChoiceField(
        queryset=Region.objects.order_by("name"),
        label="Regioni",
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Recipe
        fields = ["title", "type"]
        labels = {"title": "Titolo", "type": "Tipo"}
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "type": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and not self.is_bound:
            self.initial["regions"] = self.instance.regions.all()
