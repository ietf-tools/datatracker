"""One public liaison catalogue backed by existing document/listing records."""
from django import forms
from django.core.paginator import Paginator
from django.db.models import Count, DateField, Q
from django.db.models.functions import Cast, Coalesce
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from . import core
from .page_cache import public_page
from .models import DocumentListing


class LiaisonSearchForm(forms.Form):
    q = forms.CharField(required=False, max_length=200, label='Search',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Title, body, identifiers, etc.'}))
    source = forms.CharField(required=False, max_length=255, label='Source', widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'From group(s) or organization(s)'}))
    destination = forms.CharField(required=False, max_length=255, label='Destination', widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'To group(s) or organization(s)'}))
    start_date = forms.DateField(required=False, label='Start date', widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}))
    end_date = forms.DateField(required=False, label='End date', widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}))
    direction = forms.ChoiceField(required=False, choices=[('', 'Inputs and outputs'), ('input', 'Input'), ('output', 'Output')],
        widget=forms.Select(attrs={'class': 'form-select'}))

    def clean(self):
        values = super().clean()
        if values.get('start_date') and values.get('end_date') and values['start_date'] > values['end_date']:
            self.add_error('end_date', 'End date must be on or after start date.')
        return values


def public_listings():
    return DocumentListing.objects.filter(document__in=core.documents()).select_related('document', 'meeting').annotate(
        statement_date=Coalesce('posted_date', Cast('created', DateField())))


@public_page
def index(request):
    form = LiaisonSearchForm(request.GET)
    records = public_listings()
    if form.is_valid():
        values = form.cleaned_data
        if query := values.get('q'):
            records = records.filter(Q(document__title__icontains=query) | Q(document__name__icontains=query)
                | Q(document__abstract__icontains=query) | Q(body__icontains=query) | Q(purpose__icontains=query))
        if source := values.get('source'):
            records = records.filter(source__icontains=source)
        if destination := values.get('destination'):
            records = records.filter(destination__icontains=destination)
        if values.get('start_date'):
            records = records.filter(statement_date__gte=values['start_date'])
        if values.get('end_date'):
            records = records.filter(statement_date__lte=values['end_date'])
        if values.get('direction'):
            records = records.filter(direction=values['direction'])
    else:
        records = records.none()
    sort = request.GET.get('sort', '-date')
    allowed = {'date': 'statement_date', 'from': 'source', 'to': 'destination', 'deadline': 'deadline', 'title': 'document__title'}
    key = sort.removeprefix('-')
    if key not in allowed:
        sort, key = '-date', 'date'
    records = records.order_by(('-' if sort.startswith('-') else '') + allowed[key], '-pk')
    page = Paginator(records, 25).get_page(request.GET.get('page'))
    today = timezone.localdate()
    page.object_list = list(page.object_list)
    for statement in page.object_list:
        extension = (statement.document.uploaded_filename or '').rsplit('.', 1)[-1].lower() if '.' in (statement.document.uploaded_filename or '') else ''
        statement.file_kind = {'zip': 'ZIP package', 'docx': 'Word', 'pdf': 'PDF'}.get(extension, extension.upper())
        statement.days_left = (statement.deadline - today).days if statement.deadline else None
    totals = public_listings().aggregate(total=Count('pk'), inputs=Count('pk', filter=Q(direction='input')),
        outputs=Count('pk', filter=Q(direction='output')), open_actions=Count('pk', filter=Q(deadline__gte=today)))

    def url(**changes):
        params = request.GET.copy()
        params.pop('page', None)
        for name, value in changes.items():
            if value in ('', None):
                params.pop(name, None)
            else:
                params[name] = value
        encoded = params.urlencode()
        return '?' + encoded if encoded else '?'

    direction = request.GET.get('direction', '')
    return render(request, 'fgtida/liaisons.html', {'form': form, 'page': page, 'today': today, 'totals': totals,
        'sort': sort, 'direction': direction if direction in ('input', 'output') else '',
        'sort_choices': [('-date', 'Newest first'), ('date', 'Oldest first'), ('deadline', 'Response deadline'),
                         ('from', 'Sender (A-Z)'), ('title', 'Title (A-Z)')],
        'direction_tabs': [('', 'All', totals['total'], url(direction='')),
                           ('input', 'Incoming', totals['inputs'], url(direction='input')),
                           ('output', 'Outgoing', totals['outputs'], url(direction='output'))],
        'advanced_open': any(request.GET.get(name) for name in ('source', 'destination', 'start_date', 'end_date')),
        'previous_url': url(page=page.previous_page_number()) if page.has_previous() else '',
        'next_url': url(page=page.next_page_number()) if page.has_next() else ''})


def detail(request, pk):
    listing = get_object_or_404(public_listings().select_related('in_reply_to__document'), pk=pk)
    document = listing.document
    from .versioning import public_version
    from .models import DocumentFormat, DocumentVersion
    version = DocumentVersion.objects.filter(document=document, revision=document.rev).first()
    metadata = version.source_metadata if version else {}
    formats = DocumentFormat.objects.filter(document=document, revision=document.rev, is_public=True).order_by('kind')
    replies = public_listings().filter(in_reply_to=listing).order_by('statement_date', 'pk')
    attribution = getattr(document, 'tida_attribution', None)
    today = timezone.localdate()
    extension = (document.uploaded_filename or '').rsplit('.', 1)[-1].lower() if '.' in (document.uploaded_filename or '') else ''
    return render(request, 'fgtida/liaison_detail.html', {
        'listing': listing, 'document': document, 'formats': formats, 'replies': replies,
        'version': public_version(document) if document.uploaded_filename else '',
        'file_kind': {'zip': 'ZIP package', 'docx': 'Word document', 'pdf': 'PDF'}.get(extension, extension.upper()),
        'package_files': metadata.get('package_files', []),
        'links_removed': bool(metadata.get('external_links_removed')),
        'contacts': [line for line in (attribution.contacts.splitlines() if attribution else []) if line.strip()],
        'days_left': (listing.deadline - today).days if listing.deadline else None,
        'in_reply_to_public': listing.in_reply_to if listing.in_reply_to and core.documents().filter(pk=listing.in_reply_to.document_id).exists() else None,
    })
