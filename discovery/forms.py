import re

from django import forms


class ArxivImportForm(forms.Form):
    """Hidden fields posted by the Import button next to each arXiv result."""

    arxiv_id = forms.CharField(max_length=40)
    title = forms.CharField(max_length=300)
    authors = forms.CharField(max_length=500, required=False)
    abstract = forms.CharField(required=False)
    year = forms.IntegerField(required=False, min_value=1800, max_value=2100)
    url = forms.URLField(required=False, max_length=300)
    doi = forms.CharField(max_length=120, required=False)
    categories = forms.CharField(max_length=200, required=False)

    def clean_arxiv_id(self):
        # New-style ids look like 2401.01234, old-style like hep-th/9901001.
        value = self.cleaned_data['arxiv_id'].strip()
        if not re.fullmatch(r'(\d{4}\.\d{4,5}|[a-z\-]+(\.[A-Z]{2})?/\d{7})', value):
            raise forms.ValidationError('Invalid arXiv identifier.')
        return value
