from django.contrib import admin
from django import forms
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from collections import Counter
from .models import Activity, Question, Attempt, Answer, PointsEntry, Profile, PlatformSettings

class QuestionForm(forms.ModelForm):
    choice_a = forms.CharField(max_length=500, label='Choice A')
    choice_b = forms.CharField(max_length=500, label='Choice B')
    choice_c = forms.CharField(max_length=500, label='Choice C')
    choice_d = forms.CharField(max_length=500, label='Choice D')
    correct_choice = forms.TypedChoiceField(label='Correct answer', choices=[('', 'No correct answer'), (0, 'A'), (1, 'B'), (2, 'C'), (3, 'D')], coerce=int, empty_value=None, required=False)

    class Meta:
        model = Question
        exclude = ['choices']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for key, value in zip(('choice_a', 'choice_b', 'choice_c', 'choice_d'), self.instance.choices):
                self.fields[key].initial = value

    def clean(self):
        data = super().clean()
        if all(data.get(key) for key in ('choice_a', 'choice_b', 'choice_c', 'choice_d')):
            self.instance.choices = [data[key] for key in ('choice_a', 'choice_b', 'choice_c', 'choice_d')]
        return data

class QuestionInline(admin.StackedInline):
    model = Question
    form = QuestionForm
    fields = ('prompt', 'choice_a', 'choice_b', 'choice_c', 'choice_d', 'correct_choice', 'explanation', 'position')
    extra = 1

    def has_add_permission(self, request, obj=None):
        return not obj or not obj.attempts.exists()

    def has_change_permission(self, request, obj=None):
        return not obj or not obj.attempts.exists()

    def has_delete_permission(self, request, obj=None):
        return not obj or not obj.attempts.exists()

@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'institution', 'suggested_level', 'published', 'hidden', 'opens_at', 'closes_at')
    list_filter = ('kind', 'published', 'hidden', 'suggested_level')
    search_fields = ('title', 'institution')
    inlines = [QuestionInline]

    def has_delete_permission(self, request, obj=None):
        # Preserve activity history; use the hidden flag to remove it from the catalog.
        return False

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.attempts.exists():
            return ('title', 'description', 'kind', 'suggested_level', 'min_age', 'max_age', 'institution', 'opens_at', 'closes_at', 'reveal_at', 'duration_minutes', 'participation_points', 'correct_points')
        return ()

@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ('student', 'activity', 'school_snapshot', 'level_snapshot', 'submitted_at', 'score', 'total')
    list_filter = ('activity', 'school_snapshot', 'level_snapshot', 'submitted_at')
    search_fields = ('student__username', 'student__profile__full_name', 'school_snapshot', 'level_snapshot', 'activity__title', 'activity__institution')
    readonly_fields = ('student','activity','school_snapshot','level_snapshot','started_at','submitted_at','score','total')
    actions = ['export_xlsx']

    @admin.action(description='Export selected attempts as Excel')
    def export_xlsx(self, request, queryset):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Attempts'
        sheet.append(['Username', 'Student', 'Activity', 'School at attempt', 'Level at attempt', 'Submitted (India time)', 'Score', 'Total', 'Phone', 'Email', 'Host institution', 'Status'])
        school_counts = Counter()
        for attempt in queryset.select_related('student__profile', 'activity'):
            values = [attempt.student.username, attempt.student.profile.full_name, attempt.activity.title,
                attempt.school_snapshot, attempt.level_snapshot,
                timezone.localtime(attempt.submitted_at).strftime('%Y-%m-%d %H:%M:%S') if attempt.submitted_at else '',
                attempt.score, attempt.total, attempt.student.profile.phone, attempt.student.email,
                attempt.activity.institution, 'Completed' if attempt.submitted_at else 'In progress']
            sheet.append(values)
            school_counts[attempt.school_snapshot or 'Not provided'] += 1
            # Untrusted names and school fields are strings, never spreadsheet formulas.
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = 's'
        summary = workbook.create_sheet('School summary')
        summary.append(['Participating school', 'Attempts'])
        for school, count in sorted(school_counts.items(), key=lambda item: item[0].casefold()):
            summary.append([school, count])
            summary.cell(summary.max_row, 1).data_type = 's'
        response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="scope-attempts.xlsx"'
        workbook.save(response)
        return response

admin.site.register(Profile)
@admin.register(PlatformSettings)
class PlatformSettingsAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'age_filter_enabled')
    def has_add_permission(self, request):
        return not PlatformSettings.objects.exists()
    def has_delete_permission(self, request, obj=None):
        return False
@admin.register(PointsEntry)
class PointsEntryAdmin(admin.ModelAdmin):
    list_display = ('student', 'attempt', 'kind', 'amount', 'created_at')
    readonly_fields = ('student', 'attempt', 'kind', 'amount', 'created_at')
    def has_add_permission(self, request):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

admin.site.site_header = 'SCOPE · Admin universe'
admin.site.site_title = 'SCOPE admin'
admin.site.index_title = 'Manage your SCOPE activities'
