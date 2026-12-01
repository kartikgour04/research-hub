import datetime

from django import forms

from .models import Folder, Paper


class PaperForm(forms.ModelForm):
    tags_text = forms.CharField(
        label='Tags',
        required=False,
        help_text='Comma-separated, e.g. transformers, survey',
    )
    folders = forms.ModelMultipleChoiceField(
        queryset=Folder.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = Paper
        fields = ('title', 'authors', 'year', 'abstract', 'doi', 'url', 'pdf')
        widgets = {
            'abstract': forms.Textarea(attrs={'rows': 6}),
            'authors': forms.TextInput(attrs={'placeholder': 'Ada Lovelace, Alan Turing'}),
            'pdf': forms.ClearableFileInput(attrs={'accept': 'application/pdf,.pdf'}),
        }
        help_texts = {
            'abstract': 'Leave empty when uploading a PDF and the first pages will be used.',
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['folders'].queryset = Folder.objects.filter(owner=user) if user else Folder.objects.none()
        if self.instance.pk:
            self.fields['tags_text'].initial = ', '.join(t.name for t in self.instance.tags.all())
            self.fields['folders'].initial = self.instance.folders.filter(owner=user)
        if not self.fields['folders'].queryset.exists():
            del self.fields['folders']

    def clean_year(self):
        year = self.cleaned_data.get('year')
        if year and not (1800 <= year <= datetime.date.today().year + 1):
            raise forms.ValidationError('Enter a realistic publication year.')
        return year

    def clean_doi(self):
        doi = self.cleaned_data.get('doi', '').strip()
        for prefix in ('https://doi.org/', 'http://doi.org/', 'https://dx.doi.org/', 'doi:'):
            if doi.lower().startswith(prefix):
                doi = doi[len(prefix):]
        return doi

    def tag_names(self):
        return [t for t in (s.strip() for s in self.cleaned_data.get('tags_text', '').split(',')) if t]

    def save_relations(self, paper):
        paper.set_tags(self.tag_names())
        if 'folders' in self.fields:
            chosen = set(self.cleaned_data.get('folders') or [])
            for folder in Folder.objects.filter(owner=self.user):
                if folder in chosen:
                    folder.papers.add(paper)
                else:
                    folder.papers.remove(paper)


class FolderForm(forms.ModelForm):
    class Meta:
        model = Folder
        fields = ('name',)
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'e.g. Thesis chapter 2'})}

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        qs = Folder.objects.filter(owner=self.owner, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('You already have a folder with this name.')
        return name
