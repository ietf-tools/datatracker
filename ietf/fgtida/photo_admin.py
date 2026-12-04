"""Administration of the meeting photo library, with bulk upload."""
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.html import format_html

from . import core
from .models import MeetingPhoto

MAX_FILES_PER_UPLOAD = 20


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    widget = MultipleImageInput

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        if not files:
            raise ValidationError('Choose at least one photo.')
        if len(files) > MAX_FILES_PER_UPLOAD:
            raise ValidationError(f'Upload at most {MAX_FILES_PER_UPLOAD} photos at a time.')
        return [super(MultipleImageField, self).clean(item, initial) for item in files]


class PhotoUploadForm(forms.Form):
    meeting = forms.ModelChoiceField(queryset=core.meetings().none())
    photos = MultipleImageField(help_text='JPEG, PNG or WebP, up to 40 MB each. Location and camera data are removed automatically.')
    section = forms.CharField(required=False, max_length=120, help_text='Optional album section, for example “Day 1” or “Networking dinner”. Leave blank to group by the date each photo was taken.')
    credit = forms.CharField(required=False, max_length=200, label='Photo credit')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['meeting'].queryset = core.meetings().order_by('-date', '-pk')
        self.fields['photos'].widget.attrs['accept'] = 'image/jpeg,image/png,image/webp'


class MeetingPhotoAdmin(admin.ModelAdmin):
    list_display = ['preview', 'meeting', 'section', 'caption', 'taken_at', 'order', 'is_cover', 'published']
    list_display_links = ['preview', 'caption']
    list_editable = ['order', 'is_cover', 'published']
    list_filter = ['meeting', 'published', 'section']
    search_fields = ['caption', 'section', 'original_name', 'credit']
    fields = ['large_preview', 'meeting', 'section', 'caption', 'alt_text', 'credit', 'taken_at', 'order', 'is_cover', 'published', 'original_name', 'width', 'height']
    readonly_fields = ['large_preview', 'meeting', 'original_name', 'width', 'height']
    list_per_page = 50
    actions = ['publish', 'unpublish']

    def get_queryset(self, request):
        return super().get_queryset(request).filter(meeting__in=core.meetings()).select_related('meeting')

    def _image_url(self, obj, size):
        return reverse('fgtida:photo-image', args=[obj.meeting.number, obj.pk, obj.image_sha256[:20], size])

    @admin.display(description='Photo')
    def preview(self, obj):
        return format_html('<img src="{}" alt="" style="width:120px;height:80px;object-fit:cover;border-radius:4px">', self._image_url(obj, 'thumb'))

    @admin.display(description='Photo')
    def large_preview(self, obj):
        if not obj or not obj.pk:
            return '-'
        return format_html('<img src="{}" alt="" style="max-width:480px;height:auto;border-radius:6px">', self._image_url(obj, 'thumb'))

    @admin.action(description='Publish selected photos')
    def publish(self, request, queryset):
        self.message_user(request, f'{queryset.update(published=True)} photo(s) published.')

    @admin.action(description='Unpublish selected photos')
    def unpublish(self, request, queryset):
        self.message_user(request, f'{queryset.update(published=False)} photo(s) hidden from the public library.')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.is_cover:
            MeetingPhoto.objects.filter(meeting=obj.meeting, is_cover=True).exclude(pk=obj.pk).update(is_cover=False)

    def add_view(self, request, form_url='', extra_context=None):
        """Bulk upload replaces the single-object form."""
        if not self.has_add_permission(request):
            raise PermissionDenied
        from .photos import prepare, find_duplicate, store
        initial = {'meeting': request.GET.get('meeting')} if request.GET.get('meeting') else {}
        form = PhotoUploadForm(request.POST or None, request.FILES or None, initial=initial)
        if request.method == 'POST' and form.is_valid():
            meeting = form.cleaned_data['meeting']
            added, duplicates, failed = 0, [], []
            for upload in form.cleaned_data['photos']:
                try:
                    prepared = prepare(upload.read(), upload.name)
                except ValidationError as error:
                    failed.append(f'{upload.name}: {error.messages[0]}')
                    continue
                if find_duplicate(meeting, prepared):
                    duplicates.append(upload.name)
                    continue
                store(meeting, prepared, original_name=upload.name, section=form.cleaned_data['section'],
                      credit=form.cleaned_data['credit'])
                added += 1
            self.message_user(request, f'{added} photo(s) added to {meeting.display_title}.', messages.SUCCESS)
            if duplicates:
                self.message_user(request, f'{len(duplicates)} duplicate(s) skipped: ' + ', '.join(duplicates[:10]), messages.WARNING)
            for message in failed[:10]:
                self.message_user(request, message, messages.ERROR)
            return redirect(reverse('admin:fgtida_meetingphoto_changelist') + f'?meeting__id__exact={meeting.pk}')
        context = {**self.admin_site.each_context(request), 'title': 'Upload meeting photos', 'form': form,
                   'opts': self.model._meta, 'has_view_permission': self.has_view_permission(request)}
        return TemplateResponse(request, 'fgtida/admin/upload_meeting_photos.html', context)
