from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError

def default_unlocks():
    return {'tree': 10, 'observatory': 30, 'satellite': 60, 'habitat': 100}

class ExplorerWorld(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='world')
    name = models.CharField(max_length=40, default='My little universe')
    palette = models.CharField(max_length=16, default='mint')
    avatar = models.CharField(max_length=16, default='astronaut')
    placements = models.JSONField(default=list)
    unlocked = models.JSONField(default=list)
    customization = models.JSONField(default=dict, blank=True)

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=24)
    level = models.CharField(max_length=80, blank=True)
    school = models.CharField(max_length=200, blank=True)
    age = models.PositiveSmallIntegerField(null=True, blank=True)

class PlatformSettings(models.Model):
    age_filter_enabled = models.BooleanField(default=False, help_text='Restrict age-labelled activities to matching profiles.')
    planet_unlocks = models.JSONField(default=default_unlocks)
    signal_hunt_enabled = models.BooleanField(default=True)
    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
    def __str__(self):
        return 'SCOPE visibility settings'

class RateLimitWindow(models.Model):
    key = models.CharField(max_length=64, unique=True)
    started_at = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)

class Activity(models.Model):
    QUIZ = 'quiz'
    CHALLENGE = 'challenge'
    KIND_CHOICES = [(QUIZ, 'Quiz'), (CHALLENGE, 'NEUTON challenge')]
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    suggested_level = models.CharField(max_length=80, blank=True)
    min_age = models.PositiveSmallIntegerField(null=True, blank=True)
    max_age = models.PositiveSmallIntegerField(null=True, blank=True)
    institution = models.CharField(max_length=200, blank=True)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    reveal_at = models.DateTimeField(null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(default=30)
    participation_points = models.PositiveIntegerField(default=0)
    correct_points = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=False)
    hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    def clean(self):
        if self.kind == self.CHALLENGE and (not self.opens_at or not self.closes_at):
            raise ValidationError('NEUTON challenges need an opening and closing time.')
        if self.kind == self.CHALLENGE and self.closes_at and not self.reveal_at:
            self.reveal_at = self.closes_at
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValidationError('Closing time must be after opening time.')
        if self.closes_at and self.reveal_at and self.reveal_at < self.closes_at:
            raise ValidationError('Result release must not be before the closing time.')
        if not 1 <= self.duration_minutes <= 600:
            raise ValidationError('Duration must be between 1 and 600 minutes.')
        if self.min_age is not None and not 1 <= self.min_age <= 120 or self.max_age is not None and not 1 <= self.max_age <= 120:
            raise ValidationError('Suggested ages must be between 1 and 120.')
        if self.min_age is not None and self.max_age is not None and self.min_age > self.max_age:
            raise ValidationError('Minimum age cannot exceed maximum age.')

class Question(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.PROTECT, related_name='questions')
    prompt = models.TextField()
    choices = models.JSONField()
    correct_choice = models.PositiveSmallIntegerField(null=True, blank=True)
    explanation = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)
    class Meta:
        ordering = ['position', 'id']

    def clean(self):
        if not isinstance(self.choices, list) or len(self.choices) != 4 or any(not isinstance(c, str) or not c.strip() for c in self.choices):
            raise ValidationError({'choices': 'Enter exactly four non-empty choices as a JSON list.'})
        if self.correct_choice is not None and self.correct_choice not in range(4):
            raise ValidationError({'correct_choice': 'Correct choice must be between 0 and 3.'})

class Attempt(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.PROTECT, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='attempts')
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    school_snapshot = models.CharField(max_length=200, blank=True)
    level_snapshot = models.CharField(max_length=80, blank=True)
    score = models.PositiveIntegerField(null=True, blank=True)
    total = models.PositiveIntegerField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['activity', 'student'], name='one_attempt_per_activity')]

class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.PROTECT)
    choice = models.PositiveSmallIntegerField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt', 'question'], name='one_answer_per_question')]

class DraftAnswer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name='draft_answers')
    question = models.ForeignKey(Question, on_delete=models.PROTECT)
    choice = models.PositiveSmallIntegerField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt', 'question'], name='one_draft_per_question')]

class PointsEntry(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT, related_name='point_entries')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='point_entries')
    kind = models.CharField(max_length=20, choices=[('participation','Participation'), ('correct','Correct')])
    amount = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt','kind'], name='one_award_per_kind')]

class AppleAward(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='apple_awards')
    award_date = models.DateField()
    earned_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['student','award_date'], name='one_apple_per_day')]

class SignalHuntRun(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='signal_hunts')
    signal_date = models.DateField()
    best_score = models.PositiveSmallIntegerField(default=0)
    plays = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['student', 'signal_date'], name='one_signal_record_per_day')]
