from django import forms

from apps.activos.models import Activo


class ActivoForm(forms.ModelForm):
    class Meta:
        model = Activo
        fields = (
            "codigo_sim",
            "nombre",
            "descripcion",
            "categoria",
            "area",
            "custodio",
            "val_c",
            "val_i",
            "val_a",
        )
        widgets = {
            "codigo_sim": forms.TextInput(attrs={"class": "form-control", "placeholder": "SIM-ACT-031"}),
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "categoria": forms.Select(attrs={"class": "form-select"}),
            "area": forms.TextInput(attrs={"class": "form-control"}),
            "custodio": forms.Select(attrs={"class": "form-select"}),
            "val_c": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 5}),
            "val_i": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 5}),
            "val_a": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 5}),
        }
