from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from portal.models import Activity, Answer, Attempt, PointsEntry, Profile, Question


class Command(BaseCommand):
    help = 'Create a local dashboard walkthrough dataset for a student account (SQLite only).'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='zayyydh', help='Existing student username to populate (default: zayyydh).')

    @transaction.atomic
    def handle(self, *args, **options):
        from django.conf import settings

        if not settings.DATABASES['default']['ENGINE'].endswith('sqlite3'):
            raise CommandError('Dashboard walkthrough data is limited to SQLite; refusing to write to a hosted database.')

        User = get_user_model()
        student = User.objects.filter(username=options['username']).first()
        if not student:
            raise CommandError(f"Student '{options['username']}' was not found. Create the student account first.")
        if student.is_staff or student.is_superuser:
            raise CommandError('Choose a student account; this command will not add student history to a staff account.')
        profile = Profile.objects.filter(user=student).first()
        if not profile:
            raise CommandError('The selected account needs a student profile before it can receive dashboard data.')

        now = timezone.now()
        joined = student.date_joined
        span = now - joined
        if span <= timedelta(seconds=20):
            raise CommandError('The student account must be at least a few seconds old to create a dated walkthrough.')

        specs = [
            ('[PORTAL DEMO] Logic & Patterns', Activity.QUIZ, 1, [
                'Which observation best reveals a repeating pattern?',
                'What is the next step in the sequence 3, 6, 9?',
                'Which detail would help test your pattern idea?',
            ]),
            ('[PORTAL DEMO] NEUTON Curiosity Run 1', Activity.CHALLENGE, 3, [
                'Which question is most useful for a first investigation?',
                'What should you record during an observation?',
                'What is a good next step after finding a pattern?',
            ]),
            ('[PORTAL DEMO] Living Systems', Activity.QUIZ, 2, [
                'What do living things need from their environment?',
                'Which observation could show how a plant responds to light?',
                'Why compare the same plant over several days?',
            ]),
            ('[PORTAL DEMO] NEUTON Curiosity Run 2', Activity.CHALLENGE, 2, [
                'How can you make a comparison fair?',
                'Which note is most useful to keep?',
                'What can a surprising result help you do?',
            ]),
            ('[PORTAL DEMO] Creative Design', Activity.QUIZ, 3, [
                'What is a helpful first step when designing a solution?',
                'How can feedback improve an early idea?',
                'What makes a prototype useful?',
            ]),
            ('[PORTAL DEMO] NEUTON Curiosity Run 3', Activity.CHALLENGE, 3, [
                'Which evidence best supports a conclusion?',
                'What should you change when testing one variable?',
                'How can you explain a result to another explorer?',
            ]),
            ('[PORTAL DEMO] Number Sense', Activity.QUIZ, 1, [
                'Which strategy can help check a calculation?',
                'What does an estimate help you decide?',
                'How can a number pattern be represented?',
            ]),
            ('[PORTAL DEMO] NEUTON Curiosity Run 4', Activity.CHALLENGE, 2, [
                'What is a useful way to check a claim?',
                'Which result should be included in your notes?',
                'What could you explore after answering a question?',
            ]),
            ('[PORTAL DEMO] Evidence & Reasoning', Activity.QUIZ, 3, [
                'Which statement is supported by the observations?',
                'Why is it useful to compare more than one example?',
                'How should you describe a conclusion?',
            ]),
        ]
        choices = ['A clear observation supported by evidence', 'A guess with no check', 'A detail unrelated to the question', 'A conclusion made before looking']
        created_attempts = 0
        with transaction.atomic():
            for index, (title, kind, target_score, prompts) in enumerate(specs):
                closes_at = joined + span * ((index + 1) / (len(specs) + 1))
                closes_at = min(closes_at, now - timedelta(seconds=1))
                opens_at = max(joined + timedelta(seconds=1), closes_at - min(timedelta(hours=1), span / 30))
                activity, _ = Activity.objects.get_or_create(
                    title=title,
                    defaults={
                        'description': 'Local-only sample activity for exploring the student results dashboard.',
                        'kind': kind,
                        'suggested_level': profile.level or 'Middle school',
                        'institution': 'SCOPE Test Lab',
                        'opens_at': opens_at,
                        'closes_at': closes_at,
                        'reveal_at': closes_at,
                        'duration_minutes': 30,
                        'participation_points': 10,
                        'correct_points': 6,
                        'published': True,
                    },
                )
                questions = []
                for question_index, prompt in enumerate(prompts):
                    question, _ = Question.objects.get_or_create(
                        activity=activity,
                        position=question_index,
                        defaults={
                            'prompt': prompt,
                            'choices': choices,
                            'correct_choice': question_index % len(choices),
                            'explanation': 'Use the observation, compare it with the question, and explain the evidence.',
                        },
                    )
                    questions.append(question)

                attempt, was_created = Attempt.objects.get_or_create(
                    activity=activity,
                    student=student,
                    defaults={'school_snapshot': profile.school, 'level_snapshot': profile.level},
                )
                created_attempts += int(was_created)
                attempt_started = opens_at + (closes_at - opens_at) / 3
                submitted_at = opens_at + (closes_at - opens_at) * 2 / 3
                Attempt.objects.filter(pk=attempt.pk).update(
                    started_at=attempt_started,
                    submitted_at=submitted_at,
                    score=target_score,
                    total=len(questions),
                )
                for question_index, question in enumerate(questions):
                    correct = question.correct_choice
                    choice = correct if question_index < target_score else (correct + 1) % len(choices)
                    Answer.objects.update_or_create(attempt=attempt, question=question, defaults={'choice': choice})

                participation, _ = PointsEntry.objects.update_or_create(
                    attempt=attempt,
                    kind='participation',
                    defaults={'student': student, 'amount': activity.participation_points},
                )
                PointsEntry.objects.filter(pk=participation.pk).update(created_at=submitted_at)
                correct_entry, _ = PointsEntry.objects.update_or_create(
                    attempt=attempt,
                    kind='correct',
                    defaults={'student': student, 'amount': target_score * activity.correct_points},
                )
                PointsEntry.objects.filter(pk=correct_entry.pk).update(created_at=submitted_at)

        self.stdout.write(self.style.SUCCESS(
            f"Dashboard data ready for {student.username}: {len(specs)} released results, "
            f"{created_attempts} new attempts, varied scores, points history, and 4 NEUTON rounds."
        ))
