from django import forms

from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo


class AuditoriaForm(forms.ModelForm):
    class Meta:
        model = Auditoria
        fields = ("codigo_sim", "titulo", "alcance", "periodo", "criterios", "estado", "fecha_inicio", "fecha_fin")
        widgets = {
            "codigo_sim": forms.TextInput(attrs={"class": "form-control", "placeholder": "SIM-AUD-005"}),
            "titulo": forms.TextInput(attrs={"class": "form-control"}),
            "alcance": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "periodo": forms.TextInput(attrs={"class": "form-control", "placeholder": "2026-Q4"}),
            "criterios": forms.TextInput(attrs={"class": "form-control"}),
            "estado": forms.Select(attrs={"class": "form-select"}),
            "fecha_inicio": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "fecha_fin": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }


class HallazgoForm(forms.ModelForm):
    class Meta:
        model = Hallazgo
        fields = ("codigo_sim", "titulo", "descripcion", "severidad", "auditoria", "control", "escenario", "fecha_deteccion")
        widgets = {
            "codigo_sim": forms.TextInput(attrs={"class": "form-control", "placeholder": "SIM-HAL-026"}),
            "titulo": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "severidad": forms.Select(attrs={"class": "form-select"}),
            "auditoria": forms.Select(attrs={"class": "form-select"}),
            "control": forms.Select(attrs={"class": "form-select"}),
            "escenario": forms.Select(attrs={"class": "form-select"}),
            "fecha_deteccion": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }


class AccionCorrectivaForm(forms.ModelForm):
    class Meta:
        model = AccionCorrectiva
        fields = ("codigo_sim", "descripcion", "id_hallazgo", "id_responsable", "fecha_compromiso")
        widgets = {
            "codigo_sim": forms.TextInput(attrs={"class": "form-control", "placeholder": "SIM-ACC-041"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "id_hallazgo": forms.Select(attrs={"class": "form-select"}),
            "id_responsable": forms.Select(attrs={"class": "form-select"}),
            "fecha_compromiso": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }


class EvidenciaForm(forms.Form):
    evidencia = forms.FileField(
        label="Archivo de evidencia documental",
        widget=forms.ClearableFileInput(attrs={"class": "form-control"}),
    )
