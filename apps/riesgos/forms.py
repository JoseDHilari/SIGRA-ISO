from django import forms

from apps.riesgos.models import (
    Control,
    EscenarioRiesgo,
    EvaluacionRiesgo,
    TratamientoRiesgo,
)


class EscenarioForm(forms.ModelForm):
    controles = forms.ModelMultipleChoiceField(
        queryset=Control.objects.all(),
        required=False,
        widget=forms.SelectMultiple(attrs={"class": "form-select", "size": 6}),
        label="Controles Anexo A vinculados",
    )

    class Meta:
        model = EscenarioRiesgo
        fields = (
            "codigo_sim",
            "nombre",
            "descripcion",
            "activo",
            "amenaza",
            "vulnerabilidad",
            "estado",
            "trimestre",
            "controles",
        )
        widgets = {
            "codigo_sim": forms.TextInput(attrs={"class": "form-control", "placeholder": "SIM-ESC-046"}),
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "activo": forms.Select(attrs={"class": "form-select"}),
            "amenaza": forms.Select(attrs={"class": "form-select"}),
            "vulnerabilidad": forms.Select(attrs={"class": "form-select"}),
            "estado": forms.Select(attrs={"class": "form-select"}),
            "trimestre": forms.TextInput(attrs={"class": "form-control"}),
        }


class EvaluacionForm(forms.ModelForm):
    class Meta:
        model = EvaluacionRiesgo
        fields = ("tipo_evaluacion", "probabilidad", "impacto", "justificacion")
        widgets = {
            "tipo_evaluacion": forms.Select(attrs={"class": "form-select"}),
            "probabilidad": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 5}),
            "impacto": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 5}),
            "justificacion": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }


class ControlForm(forms.ModelForm):
    class Meta:
        model = Control
        fields = (
            "codigo_sim",
            "codigo_anexo_a",
            "nombre",
            "dominio",
            "descripcion",
            "estado",
            "responsable",
            "fecha_ultima_revision",
            "periodicidad_dias",
        )
        widgets = {
            "codigo_sim": forms.TextInput(attrs={"class": "form-control", "placeholder": "SIM-CTL-061"}),
            "codigo_anexo_a": forms.TextInput(attrs={"class": "form-control", "placeholder": "A.8.5"}),
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "dominio": forms.Select(attrs={"class": "form-select"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "estado": forms.Select(attrs={"class": "form-select"}),
            "responsable": forms.Select(attrs={"class": "form-select"}),
            "fecha_ultima_revision": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "periodicidad_dias": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
        }


class TratamientoForm(forms.ModelForm):
    class Meta:
        model = TratamientoRiesgo
        fields = ("escenario", "tipo_tratamiento", "descripcion", "responsable", "fecha_objetivo")
        widgets = {
            "escenario": forms.Select(attrs={"class": "form-select"}),
            "tipo_tratamiento": forms.Select(attrs={"class": "form-select"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "responsable": forms.Select(attrs={"class": "form-select"}),
            "fecha_objetivo": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }
