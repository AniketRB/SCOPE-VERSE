from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from portal.models import Activity, Answer, Attempt, PointsEntry, Profile, Question


class Command(BaseCommand):
    help = 'Add an idempotent 40-student SCOPE sample dataset to the local SQLite database.'

    def handle(self, *args, **options):
        from django.conf import settings

        if not settings.DATABASES['default']['ENGINE'].endswith('sqlite3'):
            raise CommandError('Demo data seeding is limited to SQLite; refusing to write to a hosted database.')

        User = get_user_model()
        if Profile.objects.filter(user__username__startswith='demo_student_').count() >= 40:
            self.stdout.write(self.style.WARNING('The 40 demo student profiles already exist; no duplicate data added.'))
            return

        group_names = [
            'LOGOS · Logic Lab',
            'VERDANT · Knowledge Garden',
            'INEGNIA · Creative Studio',
            'QUANTA · Science Circle',
        ]
        activity_specs = [
            ('Pattern Orbit', 'quiz', 'LOGOS'),
            ('Living Systems Field Notes', 'quiz', 'VERDANT'),
            ('Make It Strange', 'quiz', 'INEGNIA'),
            ('Numbers in Motion', 'quiz', 'QUANTA'),
            ('Reasoning Relay', 'quiz', 'LOGOS'),
            ('Curiosity Challenge', 'challenge', 'SCOPE'),
        ]
        now = timezone.now().replace(microsecond=0)
        with transaction.atomic():
            groups = [Group.objects.get_or_create(name=name)[0] for name in group_names]
            activities = []
            for index, (title, kind, institution) in enumerate(activity_specs):
                opens_at = now - timedelta(days=32 - index * 3)
                closes_at = now - timedelta(days=22 - index * 3)
                activity, _ = Activity.objects.get_or_create(
                    title=f'[DEMO] {title}',
                    defaults={
                        'description': f'Sample historical activity for the SCOPE admin dashboard ({institution}).',
                        'kind': kind,
                        'suggested_level': 'Middle school',
                        'institution': institution,
                        'opens_at': opens_at,
                        'closes_at': closes_at,
                        'reveal_at': closes_at,
                        'duration_minutes': 25,
                        'participation_points': 10,
                        'correct_points': 6,
                        'published': True,
                    },
                )
                activities.append(activity)
                if not activity.questions.exists():
                    for question_index, prompt in enumerate((
                        f'Which idea best explains {title.lower()}?',
                        'Which observation supports your answer?',
                        'What would you investigate next?',
                    )):
                        Question.objects.create(
                            activity=activity,
                            prompt=prompt,
                            choices=['A clear pattern', 'A random guess', 'An unrelated fact', 'No evidence'],
                            correct_choice=(question_index + index) % 4,
                            explanation='Compare evidence, look for a pattern, and test the idea.',
                            position=question_index,
                        )

            first_names = ['Aarav', 'Aanya', 'Advik', 'Anaya', 'Arjun', 'Diya', 'Ishaan', 'Kavya', 'Mira', 'Neel']
            last_names = ['Shah', 'Rao', 'Kapoor', 'Patel', 'Iyer', 'Das', 'Mehta', 'Nair']
            schools = ['Orbit Public School', 'Northstar Academy', 'Bluebird Learning Centre', 'Pioneer School']
            students = []
            for index in range(40):
                username = f'demo_student_{index + 1:02d}'
                user, _ = User.objects.get_or_create(
                    username=username,
                    defaults={'email': f'{username}@example.invalid', 'is_active': True},
                )
                if user.is_staff or user.is_superuser:
                    raise CommandError(f'{username} already belongs to a staff account; refusing to alter it.')
                user.set_unusable_password()
                user.save(update_fields=['password'])
                profile, _ = Profile.objects.get_or_create(
                    user=user,
                    defaults={
                        'full_name': f'{first_names[index % len(first_names)]} {last_names[(index * 3) % len(last_names)]}',
                        'phone': f'555{index + 100:07d}',
                        'school': schools[index % len(schools)],
                        'level': f'Grade {6 + index % 5}',
                        'age': 11 + index % 6,
                    },
                )
                group = groups[index % len(groups)]
                user.groups.add(group)
                students.append((user, profile))

            question_map = {activity.pk: list(activity.questions.all()) for activity in activities}
            attempts_created = 0
            for student_index, (student, profile) in enumerate(students):
                activity_indexes = {(student_index + offset) % len(activities) for offset in (0, 1, 3)}
                if student_index % 3 == 0:
                    activity_indexes.add((student_index + 4) % len(activities))
                for activity_index in sorted(activity_indexes):
                    activity = activities[activity_index]
                    started_at = now - timedelta(days=27 - ((student_index * 3 + activity_index * 5) % 27), hours=(student_index * 2) % 12)
                    attempt, created = Attempt.objects.get_or_create(
                        activity=activity,
                        student=student,
                        defaults={
                            'school_snapshot': profile.school,
                            'level_snapshot': profile.level,
                            'submitted_at': started_at + timedelta(minutes=18 + student_index % 12),
                            'score': 0,
                            'total': len(question_map[activity.pk]),
                        },
                    )
                    if not created:
                        continue
                    attempts_created += 1
                    submitted_at = started_at + timedelta(minutes=18 + student_index % 12)
                    Attempt.objects.filter(pk=attempt.pk).update(started_at=started_at)
                    score = (student_index * 7 + activity_index * 3) % (len(question_map[activity.pk]) + 1)
                    Attempt.objects.filter(pk=attempt.pk).update(score=score)
                    questions = question_map[activity.pk]
                    for question_index, question in enumerate(questions):
                        correct = question.correct_choice
                        choice = correct if question_index < score else (correct + 1) % 4
                        Answer.objects.get_or_create(attempt=attempt, question=question, defaults={'choice': choice})
                    participation, _ = PointsEntry.objects.get_or_create(
                        attempt=attempt,
                        kind='participation',
                        defaults={'student': student, 'amount': activity.participation_points},
                    )
                    PointsEntry.objects.filter(pk=participation.pk).update(created_at=submitted_at)
                    if score:
                        correct_points, _ = PointsEntry.objects.get_or_create(
                            attempt=attempt,
                            kind='correct',
                            defaults={'student': student, 'amount': score * activity.correct_points},
                        )
                        PointsEntry.objects.filter(pk=correct_points.pk).update(created_at=submitted_at)

        self.stdout.write(self.style.SUCCESS(
            f'Seeded 40 demo students, 4 groups, 6 past activities, {attempts_created} attempts, and point entries.'
        ))
