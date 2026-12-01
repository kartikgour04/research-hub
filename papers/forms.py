import datetime

from django import forms

from .models import Paper


class PaperForm(forms.ModelForm):
    tags_text = forms.CharField(
        label='Tags',
        required=False,
        help_text='Optional. Separate with commas, e.g. transformers, survey',
        widget=forms.TextInput(attrs={'placeholder': 'transformers, survey'}),
    )

    class Meta:
        model = Paper
        fields = ('title', 'authors', 'year', 'abstract', 'url', 'pdf')
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Attention Is All You Need'}),
            'abstract': forms.Textarea(attrs={'rows': 5, 'placeholder': 'A short summary of the paper…'}),
            'authors': forms.TextInput(attrs={'placeholder': 'Ada Lovelace, Alan Turing'}),
            'year': forms.NumberInput(attrs={'placeholder': 'e.g. 2024'}),
            'url': forms.URLInput(attrs={'placeholder': 'https://…'}),
            'pdf': forms.ClearableFileInput(attrs={'accept': 'application/pdf,.pdf'}),
        }
        labels = {'url': 'Link', 'pdf': 'PDF file'}
        help_texts = {
            'abstract': 'Leave empty when uploading a PDF and the first page text will be used.',
            'authors': 'Separate names with commas.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['tags_text'].initial = ', '.join(t.name for t in self.instance.tags.all())

    def clean_year(self):
        year = self.cleaned_data.get('year')
        if year and not (1800 <= year <= datetime.date.today().year + 1):
            raise forms.ValidationError('Enter a realistic publication year.')
        return year

    def tag_names(self):
        return [t for t in (s.strip() for s in self.cleaned_data.get('tags_text', '').split(',')) if t]
