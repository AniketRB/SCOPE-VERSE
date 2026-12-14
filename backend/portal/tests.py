from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from .models import Activity, Answer, AppleAward, DraftAnswer, PlatformSettings, Question, Profile, Attempt, PointsEntry
from .views import challenge_momentum, finalize_expired_attempts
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
