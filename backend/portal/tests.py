from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.conf import settings
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from .models import Activity, Answer, AppleAward, DraftAnswer, PlatformSettings, Question, Profile, Attempt, PointsEntry
from .views import challenge_momentum, details, finalize_expired_attempts, momentum_profile
from .views import _effort_factor, _momentum_index, _momentum_state
from io import BytesIO
from openpyxl import load_workbook
from django.core import mail
from unittest.mock import patch

class PortalFlowTests(TestCase):
    def test_expired_reset_does_not_change_password_and_fresh_link_works(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        user = get_user_model().objects.create_user(username='expired-link', password='original-strong-pass-920')
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        old_time = default_token_generator._now() - timedelta(minutes=31)
        with patch.object(default_token_generator, '_now', return_value=old_time):
            expired = default_token_generator.make_token(user)
        payload = {'uid': uid, 'token': expired, 'password': 'replacement-strong-pass-981'}
        response = self.post('/api/recovery/complete/', payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_reset_link')
        user.refresh_from_db()
        self.assertTrue(user.check_password('original-strong-pass-920'))
        payload['token'] = default_token_generator.make_token(user)
        self.assertEqual(self.post('/api/recovery/complete/', payload).status_code, 200)
        self.assertEqual(self.post('/api/recovery/complete/', payload).json()['code'], 'invalid_reset_link')

    @override_settings(SCOPE_PUBLIC_ORIGIN='https://scope.example', SCOPE_MAIL_ENABLED=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    @patch('portal.views.send_recovery_sms', return_value=False)
    def test_recovery_email_fallback_is_generic_and_link_single_use(self, sms):
        user = get_user_model().objects.create_user(username='recovery', email='learner@example.test', password='secure-student-pass-920')
        Profile.objects.create(user=user, full_name='Learner', phone='9876543210')
        response = self.post('/api/recovery/request/', {'username': 'recovery'})
        missing = self.post('/api/recovery/request/', {'username': 'missing'})
        self.assertEqual(response.json(), missing.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].from_email, 'SCOPE <noreply@localhost>')
        self.assertIn('SCOPE account: recovery', mail.outbox[0].body)
        self.assertIn('30 minutes', mail.outbox[0].body)
        self.assertTrue(mail.outbox[0].alternatives)
        link = next(word for word in mail.outbox[0].body.split() if word.startswith('https://'))
        uid, token = link.rstrip('/').split('/')[-2:]
        payload = {'uid': uid, 'token': token, 'password': 'new-secure-password-942'}
        self.assertEqual(self.post('/api/recovery/complete/', payload).status_code, 200)
        self.assertEqual(self.post('/api/recovery/complete/', payload).status_code, 400)
        user.refresh_from_db()
        self.assertTrue(user.check_password(payload['password']))
        sms.assert_called_once()

    @override_settings(SCOPE_PUBLIC_ORIGIN='https://scope.example', SCOPE_MAIL_ENABLED=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    @patch('portal.views.send_recovery_sms', return_value=True)
    def test_recovery_prefers_sms_when_provider_accepts_request(self, sms):
        user = get_user_model().objects.create_user(username='smsuser', email='learner@example.test', password='secure-student-pass-920')
        Profile.objects.create(user=user, full_name='Learner', phone='9876543210')
        response = self.post('/api/recovery/request/', {'username': 'smsuser'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(sms.call_args.args[0], '9876543210')
    def test_age_filter_is_enforced_on_catalog_and_start(self):
        user = get_user_model().objects.create_user(username='young', password='secure-student-pass-920')
        Profile.objects.create(user=user, full_name='Learner', phone='9876543210', age=10)
        activity = Activity.objects.create(title='Older learners', kind='quiz', published=True, min_age=13)
        Question.objects.create(activity=activity, prompt='Q', choices=['a','b','c','d'], correct_choice=0)
        self.client.force_login(user)
        token = self.client.get('/api/session/').json()['csrfToken']
        self.csrf = token
        self.assertEqual(len(self.client.get('/api/activities/').json()), 1)
        PlatformSettings.objects.create(age_filter_enabled=True)
        self.assertEqual(len(self.client.get('/api/activities/').json()), 0)
        self.assertEqual(self.post(f'/api/activities/{activity.id}/start/', {}).status_code, 404)
        self.assertEqual(self.post('/api/profile/', {'age': '14', 'school': '', 'level': ''}).status_code, 200)
        self.assertEqual(self.post(f'/api/activities/{activity.id}/start/', {}).status_code, 200)
    def test_admin_login_uses_scope_layout_and_keeps_login_fields(self):
        response = self.client.get('/django-admin/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'scope-login-card')
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
    def test_admin_login_limits_repeated_attempts(self):
        client = Client()
        for _ in range(8):
            self.assertEqual(client.post('/django-admin/login/', {'username': 'admin', 'password': 'wrong'}).status_code, 200)
        self.assertEqual(client.post('/django-admin/login/', {'username': 'admin', 'password': 'wrong'}).status_code, 429)
    def test_expired_quiz_is_finalized_once_from_saved_answers(self):
        user = get_user_model().objects.create_user(username='timeout', password='secure-student-pass-920')
        Profile.objects.create(user=user, full_name='Timeout', phone='9876543210')
        activity = Activity.objects.create(title='Timed', kind='quiz', duration_minutes=1, participation_points=5, correct_points=2)
        question = Question.objects.create(activity=activity, prompt='Question', choices=['a','b','c','d'], correct_choice=1)
        attempt = Attempt.objects.create(student=user, activity=activity)
        Attempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now()-timedelta(minutes=2))
        DraftAnswer.objects.create(attempt=attempt, question=question, choice=1)
        finalize_expired_attempts(user)
        finalize_expired_attempts(user)
        attempt.refresh_from_db()
        self.assertIsNotNone(attempt.submitted_at)
        self.assertEqual(attempt.score, 1)
        self.assertEqual(attempt.answers.count(), 1)
        self.assertEqual(sum(attempt.point_entries.values_list('amount', flat=True)), 7)

    def test_expired_challenge_with_saved_answer_can_award_an_apple_once(self):
        user = get_user_model().objects.create_user(username='appletimeout', password='secure-student-pass-920')
        get_user_model().objects.filter(pk=user.pk).update(date_joined=timezone.now()-timedelta(days=1))
        user.refresh_from_db()
        Profile.objects.create(user=user, full_name='Learner', phone='9876543210')
        now = timezone.now()
        activity = Activity.objects.create(title='Challenge', kind='challenge', published=True,
            opens_at=now-timedelta(minutes=5), closes_at=now-timedelta(minutes=1), duration_minutes=1)
        question = Question.objects.create(activity=activity, prompt='Question', choices=['a','b','c','d'], correct_choice=1)
        attempt = Attempt.objects.create(student=user, activity=activity)
        Attempt.objects.filter(pk=attempt.pk).update(started_at=now-timedelta(minutes=2))
        DraftAnswer.objects.create(attempt=attempt, question=question, choice=0)
        finalize_expired_attempts(user)
        finalize_expired_attempts(user)
        self.assertEqual(AppleAward.objects.filter(student=user).count(), 1)
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        response = self.client.get('/api/session/')
        self.csrf = response.json()['csrfToken']
    def post(self, path, data):
        return self.client.post(path, data, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
    def test_registration_requires_csrf_and_does_not_sign_in(self):
        payload={'username':'learner','password':'secure-student-pass-920','full_name':'Learner','phone':'9876543210'}
        self.assertEqual(self.client.post('/api/register/', payload, content_type='application/json').status_code, 403)
        self.assertEqual(self.post('/api/register/',payload).status_code, 201)
        self.assertIsNone(self.client.get('/api/session/').json()['user'])
        response=self.post('/api/login/',{'username':'learner','password':'secure-student-pass-920'})
        self.assertEqual(response.status_code,200)
        self.csrf=response.json()['csrfToken']
        self.assertEqual(response.json()['user']['phone'],'9876543210')
    @override_settings(DEBUG=True)
    def test_vite_origin_can_register_through_django_api_proxy(self):
        client=Client(enforce_csrf_checks=True)
        token=client.get('/api/session/',HTTP_HOST='127.0.0.1:8000').json()['csrfToken']
        response=client.post('/api/register/', {'username':'vitelearner','password':'secure-student-pass-920','full_name':'Vite Learner','phone':'9876543210'},
            content_type='application/json', HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN='http://localhost:5174', HTTP_HOST='127.0.0.1:8000')
        self.assertEqual(response.status_code,201,response.content)
    def test_api_csrf_failure_is_json_instead_of_django_html(self):
        client=Client(enforce_csrf_checks=True)
        token=client.get('/api/session/').json()['csrfToken']
        response=client.post('/api/register/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN='http://untrusted.example')
        self.assertEqual(response.status_code,403)
        self.assertEqual(response.json()['error'],'Your security token expired or could not be verified. Refresh the page and try again.')
    def test_submission_is_owned_one_time_and_hides_answers_until_release(self):
        user=get_user_model().objects.create_user(username='student',password='secure-student-pass-920')
        Profile.objects.create(user=user,full_name='Student',phone='9876543210')
        activity=Activity.objects.create(title='Challenge',kind='challenge',published=True,participation_points=3,correct_points=7,reveal_at=timezone.now()+timedelta(days=1))
        question=Question.objects.create(activity=activity,prompt='2 + 2?',choices=['3','4','5','6'],correct_choice=1,explanation='Two pairs.')
        response=self.post('/api/login/',{'username':'student','password':'secure-student-pass-920'})
        self.csrf=response.json()['csrfToken']
        start=self.post(f'/api/activities/{activity.id}/start/',{})
        self.assertNotIn('correct_choice', start.json()['questions'][0])
        attempt=start.json()['attempt_id']
        self.assertEqual(self.post(f'/api/attempts/{attempt}/save/', {'question_id':question.id, 'choice':1}).status_code,200)
        resumed=self.post(f'/api/activities/{activity.id}/start/',{}).json()
        self.assertEqual(resumed['saved_answers'][str(question.id)],1)
        self.assertEqual(self.post(f'/api/attempts/{attempt}/submit/',{'answers':{str(question.id):1}}).status_code,200)
        self.assertEqual(self.post(f'/api/attempts/{attempt}/submit/',{'answers':{str(question.id):1}}).status_code,409)
        self.assertEqual(PointsEntry.objects.filter(attempt_id=attempt).count(),2)
        self.assertEqual(self.client.get('/api/session/').json()['user']['points'],3)
        self.assertIsNone(self.client.get('/api/history/').json()[0]['score'])
        self.assertEqual(self.client.get(f'/api/attempts/{attempt}/result/').status_code,403)
        activity.reveal_at=timezone.now()-timedelta(seconds=1);activity.save()
        self.assertEqual(self.client.get('/api/session/').json()['user']['points'],10)
        self.assertEqual(self.client.get('/api/history/').json()[0]['score'],1)
        self.assertEqual(self.client.get(f'/api/attempts/{attempt}/result/').json()['questions'][0]['explanation'],'Two pairs.')
        other=get_user_model().objects.create_user(username='other',password='secure-student-pass-920')
        Profile.objects.create(user=other,full_name='Other',phone='9876543210')
        self.client.logout();self.csrf=self.client.get('/api/session/').json()['csrfToken']
        response=self.post('/api/login/',{'username':'other','password':'secure-student-pass-920'});self.csrf=response.json()['csrfToken']
        self.assertEqual(self.post(f'/api/attempts/{attempt}/submit/',{'answers':{str(question.id):0}}).status_code,404)
        self.assertEqual(self.post(f'/api/attempts/{attempt}/save/',{'question_id':question.id,'choice':0}).status_code,404)
        self.assertEqual(self.client.get(f'/api/attempts/{attempt}/result/').status_code,404)

    def test_momentum_counts_attempted_rounds_and_resets_after_missed_round(self):
        now = timezone.now()
        user = get_user_model().objects.create_user(username='curious', password='secure-student-pass-920', date_joined=now-timedelta(days=10))
        Profile.objects.create(user=user, full_name='Curious', phone='9876543210')
        first = Activity.objects.create(title='First', kind='challenge', published=True, opens_at=now-timedelta(days=5), closes_at=now-timedelta(days=4))
        second = Activity.objects.create(title='Second', kind='challenge', published=True, opens_at=now-timedelta(days=3), closes_at=now-timedelta(days=2))
        for activity in (first, second):
            question = Question.objects.create(activity=activity, prompt='Question', choices=['a','b','c','d'], correct_choice=1)
            attempt = Attempt.objects.create(student=user, activity=activity, submitted_at=activity.closes_at-timedelta(hours=1), score=0, total=1)
            Answer.objects.create(attempt=attempt, question=question, choice=0)
        self.assertEqual(challenge_momentum(user), 2)
        Activity.objects.create(title='Missed', kind='challenge', published=True, opens_at=now-timedelta(days=1), closes_at=now-timedelta(hours=1))
        self.assertEqual(challenge_momentum(user), 0)
        Activity.objects.create(title='Upcoming', kind='challenge', published=True, opens_at=now+timedelta(days=1), closes_at=now+timedelta(days=2))
        self.assertEqual(challenge_momentum(user), 0)

    def test_admin_can_export_filtered_attempts_as_excel_safely(self):
        staff = get_user_model().objects.create_superuser(username='admin', password='secure-admin-pass-920')
        student = get_user_model().objects.create_user(username='student', password='secure-student-pass-920')
        Profile.objects.create(user=student, full_name='=NotAFormula', phone='9876543210')
        activity = Activity.objects.create(title='Science', kind='quiz')
        attempt = Attempt.objects.create(student=student, activity=activity, school_snapshot='School A', level_snapshot='5th')
        self.client.force_login(staff)
        token = self.client.get('/django-admin/').cookies['csrftoken'].value
        response = self.client.post('/django-admin/portal/attempt/', {'action': 'export_xlsx', '_selected_action': [attempt.pk]}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertEqual(sheet['B2'].value, '=NotAFormula')
        self.assertEqual(sheet['B2'].data_type, 's')
        summary = load_workbook(BytesIO(response.content))['School summary']
        self.assertEqual(summary['A2'].value, 'School A')
        self.assertEqual(summary['B2'].value, 1)

    def test_admin_report_filters_and_restricts_access(self):
        staff = get_user_model().objects.create_superuser(username='admin', password='secure-admin-pass-920')
        student = get_user_model().objects.create_user(username='student', password='secure-student-pass-920')
        Profile.objects.create(user=student, full_name='Student', phone='9876543210')
        quiz = Activity.objects.create(title='Quiz', kind='quiz', institution='Host A')
        Attempt.objects.create(student=student, activity=quiz, school_snapshot='School A', level_snapshot='5th')
        self.client.force_login(student)
        self.assertEqual(self.client.get('/api/admin/report/').status_code, 403)
        self.client.force_login(staff)
        report = self.client.get('/api/admin/report/?school=school+a&level=5th').json()
        self.assertEqual(report['count'], 1)
        self.assertEqual(report['in_progress'], 1)
        self.assertEqual(self.client.get('/api/admin/report/?school=other').json()['count'], 0)

    def test_daily_apple_awarded_only_after_all_challenges_are_attempted(self):
        user = get_user_model().objects.create_user(username='applefan',password='secure-student-pass-920')
        Profile.objects.create(user=user,full_name='Apple Fan',phone='9876543210')
        now = timezone.now()
        activities = [Activity.objects.create(title=str(i), kind='challenge', published=True,
            opens_at=now-timedelta(minutes=1), closes_at=now+timedelta(minutes=20)) for i in range(2)]
        questions = [Question.objects.create(activity=a,prompt='Choose',choices=['A','B','C','D'],correct_choice=0) for a in activities]
        response=self.post('/api/login/',{'username':'applefan','password':'secure-student-pass-920'})
        self.csrf=response.json()['csrfToken']
        for index, activity in enumerate(activities):
            start=self.post(f'/api/activities/{activity.id}/start/',{}).json()
            result=self.post(f"/api/attempts/{start['attempt_id']}/submit/",{'answers':{str(questions[index].id):1}})
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()['apple_earned'], index == 1)
        self.assertEqual(AppleAward.objects.filter(student=user).count(),1)
        self.assertEqual(self.client.get('/api/session/').json()['user']['apples'],1)


class MomentumProfileTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.user = self.make_student('momentum-student')

    def make_student(self, username):
        user = get_user_model().objects.create_user(
            username=username,
            password='secure-student-pass-920',
            date_joined=self.now - timedelta(days=30),
        )
        Profile.objects.create(user=user, full_name=username, phone='9876543210')
        return user

    def create_opportunity(self, outcome, close_delta, *, user=None, opens_delta=None, published=True, hidden=False):
        user = user or self.user
        closes_at = self.now + close_delta
        opens_at = self.now + opens_delta if opens_delta is not None else closes_at - timedelta(hours=1)
        activity = Activity.objects.create(
            title=f'Challenge {Activity.objects.count() + 1}',
            kind=Activity.CHALLENGE,
            published=published,
            hidden=hidden,
            opens_at=opens_at,
            closes_at=closes_at,
            reveal_at=closes_at,
            duration_minutes=30,
        )
        question = None
        attempt = None
        if outcome in ('completed', 'incomplete', 'draft'):
            question = Question.objects.create(
                activity=activity,
                prompt='Choose an observation.',
                choices=['A', 'B', 'C', 'D'],
                correct_choice=0,
            )
            submitted_at = closes_at - timedelta(minutes=5) if closes_at <= self.now else self.now - timedelta(minutes=1)
            attempt = Attempt.objects.create(
                activity=activity,
                student=user,
                submitted_at=submitted_at if outcome == 'completed' else None,
                score=1 if outcome == 'completed' else None,
                total=1 if outcome == 'completed' else None,
            )
            started_at = submitted_at - timedelta(minutes=10) if outcome == 'completed' else self.now - timedelta(minutes=5)
            Attempt.objects.filter(pk=attempt.pk).update(started_at=started_at)
            if outcome == 'completed':
                Answer.objects.create(attempt=attempt, question=question, choice=0)
            elif outcome == 'draft':
                DraftAnswer.objects.create(attempt=attempt, question=question, choice=0)
        return activity, attempt, question

    def profile(self, user=None):
        with patch('portal.views.timezone.now', return_value=self.now):
            return momentum_profile(user or self.user)

    def test_zero_completed_opportunities_returns_zero_profile(self):
        profile = self.profile()
        self.assertEqual(profile['momentum_index'], 0)
        self.assertEqual(profile['effort_count'], 0)
        self.assertEqual(profile['total_completed'], 0)
        self.assertEqual(profile['state'], 'ZERO')
        self.assertEqual(profile['trend'], 'STABLE')
        self.assertIsNone(profile['trend_updated_at'])

    def test_one_success_uses_half_saturation_and_rises_from_zero(self):
        activity, attempt, _ = self.create_opportunity('completed', timedelta(days=-1))
        profile = self.profile()
        self.assertEqual(profile['effort_count'], 1)
        self.assertEqual(profile['momentum_index'], 17)
        self.assertAlmostEqual(profile['effort_factor'], 1 / 6)
        self.assertEqual(profile['participation_velocity'], 1.0)
        self.assertEqual(profile['state'], 'LOW')
        self.assertEqual(profile['trend'], 'RISING')
        self.assertEqual(profile['trend_updated_at'], attempt.submitted_at)
        self.assertEqual(profile['current_streak'], 1)
        self.assertEqual(profile['longest_streak'], 1)
        self.assertEqual(profile['total_completed'], 1)

    def test_multiple_successes_reach_steady_and_duplicate_answers_count_once(self):
        for days_ago in range(5, 0, -1):
            activity, attempt, question = self.create_opportunity('completed', timedelta(days=-days_ago))
            extra = Question.objects.create(activity=activity, prompt='Second observation?', choices=['A','B','C','D'], correct_choice=0)
            Answer.objects.create(attempt=attempt, question=extra, choice=0)
        profile = self.profile()
        self.assertEqual(profile['effort_count'], 5)
        self.assertEqual(profile['recent_completed'], 5)
        self.assertEqual(profile['recent_resolved'], 5)
        self.assertEqual(profile['momentum_index'], 50)
        self.assertEqual(profile['state'], 'STEADY')
        self.assertEqual(profile['current_streak'], 5)
        self.assertEqual(profile['longest_streak'], 5)

    def test_effort_formula_handles_1000_and_100000_without_a_hard_cap(self):
        half_saturation = Decimal('5')
        factor_1000 = _effort_factor(1000, half_saturation)
        factor_100000 = _effort_factor(100000, half_saturation)
        self.assertGreater(factor_100000, factor_1000)
        self.assertLess(factor_1000, Decimal(1))
        self.assertLess(factor_100000, Decimal(1))
        self.assertEqual(_momentum_index(1000, 10, 10, half_saturation), 100)
        self.assertEqual(_momentum_index(100000, 10, 10, half_saturation), 100)
        self.assertEqual(_momentum_index(100000, 0, 0, half_saturation), 0)

    def test_recent_velocity_uses_only_configured_latest_resolved_window(self):
        for days_ago, outcome in ((5,'completed'), (4,'missed'), (3,'completed'), (2,'missed'), (1,'completed')):
            self.create_opportunity(outcome, timedelta(days=-days_ago))
        config = dict(settings.SCOPE_MOMENTUM_CONFIG)
        config['velocity_window_size'] = 3
        with override_settings(SCOPE_MOMENTUM_CONFIG=config):
            profile = self.profile()
        self.assertEqual(profile['effort_count'], 3)
        self.assertEqual(profile['recent_completed'], 2)
        self.assertEqual(profile['recent_resolved'], 3)
        self.assertAlmostEqual(profile['participation_velocity'], 2 / 3)
        self.assertEqual(profile['velocity_window_size'], 3)

    def test_miss_lowers_velocity_without_erasing_effort(self):
        for days_ago in (4, 3, 2):
            self.create_opportunity('completed', timedelta(days=-days_ago))
        before = self.profile()
        _, _, _ = self.create_opportunity('missed', timedelta(days=-1))
        after = self.profile()
        self.assertEqual(after['effort_count'], before['effort_count'])
        self.assertEqual(after['total_completed'], before['total_completed'])
        self.assertLess(after['participation_velocity'], before['participation_velocity'])
        self.assertLess(after['momentum_index'], before['momentum_index'])
        self.assertEqual(after['trend'], 'DECLINING')

    def test_current_streak_resets_and_longest_streak_is_preserved_after_miss(self):
        for days_ago in (5, 4, 3):
            self.create_opportunity('completed', timedelta(days=-days_ago))
        before = self.profile()
        self.create_opportunity('missed', timedelta(days=-1))
        after = self.profile()
        self.assertEqual(before['current_streak'], 3)
        self.assertEqual(before['longest_streak'], 3)
        self.assertEqual(after['current_streak'], 0)
        self.assertEqual(after['longest_streak'], 3)
        self.assertEqual(after['effort_count'], 3)

    def test_open_incomplete_challenge_is_pending_and_does_not_reduce_index(self):
        self.create_opportunity('completed', timedelta(days=-1))
        self.create_opportunity('incomplete', timedelta(hours=12), opens_delta=timedelta(hours=-1))
        profile = self.profile()
        self.assertEqual(profile['effort_count'], 1)
        self.assertEqual(profile['recent_completed'], 1)
        self.assertEqual(profile['recent_resolved'], 1)
        self.assertEqual(profile['momentum_index'], 17)
        self.assertTrue(profile['at_risk'])
        self.assertIsNotNone(profile['next_deadline'])

    def test_future_challenge_does_not_enter_velocity_or_at_risk_window(self):
        self.create_opportunity('future', timedelta(days=2), opens_delta=timedelta(days=1))
        profile = self.profile()
        self.assertEqual(profile['recent_resolved'], 0)
        self.assertEqual(profile['momentum_index'], 0)
        self.assertFalse(profile['at_risk'])
        self.assertIsNone(profile['next_deadline'])

    def test_hidden_and_unpublished_challenges_are_excluded(self):
        self.create_opportunity('completed', timedelta(days=-2), hidden=True)
        self.create_opportunity('completed', timedelta(days=-1), published=False)
        profile = self.profile()
        self.assertEqual(profile['total_completed'], 0)
        self.assertEqual(profile['recent_resolved'], 0)
        self.assertEqual(profile['current_streak'], 0)

    def test_new_completion_restores_momentum_after_a_missed_round(self):
        for days_ago in (6, 5, 4, 3):
            self.create_opportunity('completed', timedelta(days=-days_ago))
        self.create_opportunity('missed', timedelta(days=-2))
        declined = self.profile()
        self.create_opportunity('completed', timedelta(days=-1))
        restored = self.profile()
        self.assertEqual(declined['current_streak'], 0)
        self.assertEqual(restored['current_streak'], 1)
        self.assertEqual(restored['longest_streak'], 4)
        self.assertGreater(restored['momentum_index'], declined['momentum_index'])
        self.assertGreater(restored['momentum_index'], 0)
        self.assertEqual(restored['trend'], 'RISING')

    def test_at_risk_deadline_is_inclusive_at_configured_24_hour_boundary(self):
        self.create_opportunity('incomplete', timedelta(hours=24), opens_delta=timedelta(hours=-1))
        profile = self.profile()
        self.assertTrue(profile['at_risk'])
        self.assertEqual(profile['next_deadline'], self.now + timedelta(hours=24))

    def test_deadline_beyond_warning_window_is_not_at_risk(self):
        user = self.make_student('not-at-risk')
        self.create_opportunity('incomplete', timedelta(hours=24, seconds=1), user=user, opens_delta=timedelta(hours=-1))
        profile = self.profile(user)
        self.assertFalse(profile['at_risk'])
        self.assertEqual(profile['next_deadline'], self.now + timedelta(hours=24, seconds=1))

    def test_expired_attempt_is_finalized_before_profile_calculation(self):
        activity, attempt, question = self.create_opportunity(
            'incomplete', timedelta(days=1), opens_delta=timedelta(days=-1),
        )
        DraftAnswer.objects.create(attempt=attempt, question=question, choice=0)
        expired_start = self.now - timedelta(hours=2)
        Attempt.objects.filter(pk=attempt.pk).update(started_at=expired_start)
        profile = self.profile()
        attempt.refresh_from_db()
        self.assertIsNotNone(attempt.submitted_at)
        self.assertEqual(attempt.submitted_at, expired_start + timedelta(minutes=activity.duration_minutes))
        self.assertEqual(profile['effort_count'], 1)
        self.assertEqual(profile['current_streak'], 1)
        self.assertEqual(Answer.objects.filter(attempt=attempt).count(), 1)

    def test_trend_transitions_and_latest_event_timestamps(self):
        rising_user = self.make_student('trend-rising')
        _, rising_attempt, _ = self.create_opportunity('completed', timedelta(days=-1), user=rising_user)
        rising = self.profile(rising_user)
        self.assertEqual(rising['trend'], 'RISING')
        self.assertEqual(rising['trend_updated_at'], rising_attempt.submitted_at)

        declining_user = self.make_student('trend-declining')
        for days_ago in (5, 4, 3, 2):
            self.create_opportunity('completed', timedelta(days=-days_ago), user=declining_user)
        missed, _, _ = self.create_opportunity('missed', timedelta(days=-1), user=declining_user)
        declining = self.profile(declining_user)
        self.assertEqual(declining['trend'], 'DECLINING')
        self.assertEqual(declining['trend_updated_at'], missed.closes_at)

        stable_user = self.make_student('trend-stable')
        self.create_opportunity('missed', timedelta(days=-2), user=stable_user)
        self.create_opportunity('missed', timedelta(days=-1), user=stable_user)
        stable = self.profile(stable_user)
        self.assertEqual(stable['trend'], 'STABLE')
        self.assertEqual(stable['momentum_index'], 0)

    def test_state_threshold_boundaries(self):
        config = dict(settings.SCOPE_MOMENTUM_CONFIG)
        self.assertEqual(_momentum_state(75, config), 'HIGH')
        self.assertEqual(_momentum_state(74, config), 'STEADY')
        self.assertEqual(_momentum_state(40, config), 'STEADY')
        self.assertEqual(_momentum_state(39, config), 'LOW')
        self.assertEqual(_momentum_state(0, config), 'ZERO')

    def test_configuration_changes_recalculate_without_rewriting_history(self):
        for days_ago, outcome in ((3,'completed'), (2,'completed'), (1,'missed')):
            self.create_opportunity(outcome, timedelta(days=-days_ago))
        default_profile = self.profile()
        activities_before = Activity.objects.count()
        attempts_before = Attempt.objects.count()
        config = dict(settings.SCOPE_MOMENTUM_CONFIG)
        config['effort_half_saturation'] = '1'
        with override_settings(SCOPE_MOMENTUM_CONFIG=config):
            changed_effort = self.profile()
        config['velocity_window_size'] = 1
        with override_settings(SCOPE_MOMENTUM_CONFIG=config):
            changed_window = self.profile()
        self.assertNotEqual(default_profile['momentum_index'], changed_effort['momentum_index'])
        self.assertEqual(changed_window['momentum_index'], 0)
        self.assertEqual(changed_window['effort_count'], default_profile['effort_count'])
        self.assertEqual(Activity.objects.count(), activities_before)
        self.assertEqual(Attempt.objects.count(), attempts_before)

    def test_profiles_are_student_isolated_and_legacy_field_contract_remains(self):
        for days_ago in (3, 2):
            self.create_opportunity('completed', timedelta(days=-days_ago), user=self.user)
        other = self.make_student('other-student')
        self.assertEqual(details(self.user)['momentum'], challenge_momentum(self.user))
        self.assertEqual(details(self.user)['momentum'], 2)
        self.assertEqual(details(other)['momentum'], 0)
        self.assertEqual(details(other)['momentum_profile']['effort_count'], 0)

        self.client.force_login(other)
        response = self.client.get('/api/session/')
        self.assertEqual(response.status_code, 200)
        payload = response.json()['user']
        self.assertIn('momentum_profile', payload)
        self.assertEqual(payload['momentum'], 0)
        self.assertEqual(payload['momentum_profile']['total_completed'], 0)
