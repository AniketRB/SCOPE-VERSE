from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from .models import Activity, Attempt, PlatformSettings, PointsEntry, Profile, SignalHuntRun


class EngagementTests(TestCase):
    def setUp(self):
        self.student=get_user_model().objects.create_user('signal-explorer')
        Profile.objects.create(user=self.student,full_name='Signal Explorer',phone='9876543210')
        self.client.force_login(self.student)

    def send(self,payload):
        return self.client.post('/api/signal-hunt/',payload,content_type='application/json')

    def test_signal_patterns_are_stable_per_day_and_change_next_day(self):
        game=self.client.get('/api/signal-hunt/').json()
        self.assertEqual([len(p) for p in game['patterns']],[3,4,5])
        self.assertEqual(self.client.get('/api/signal-hunt/').json()['patterns'],game['patterns'])
        self.assertFalse(SignalHuntRun.objects.exists())
        with patch('portal.control.timezone.localdate',return_value=timezone.localdate()+timedelta(days=1)):
            tomorrow=self.client.get('/api/signal-hunt/').json()
        self.assertNotEqual(game['patterns'],tomorrow['patterns'])
        self.assertEqual(tomorrow['plays'],0)

    def test_saved_best_cannot_decrease_or_change_quiz_rewards(self):
        game=self.client.get('/api/signal-hunt/').json()
        result=self.send({'signal_date':game['signal_date'],'answers':game['patterns']})
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(result.json()['score'],3)
        wrong=[[(value+1)%4 for value in row] for row in game['patterns']]
        second=self.send({'signal_date':game['signal_date'],'answers':wrong}).json()
        self.assertEqual(second['score'],0)
        self.assertEqual(second['best_score'],3)
        self.assertEqual(second['plays'],2)
        self.assertEqual(second['days_played'],1)
        self.assertEqual(PointsEntry.objects.count(),0)
        self.assertEqual(Attempt.objects.count(),0)

    def test_bad_guesses_and_stale_signal_do_not_create_records(self):
        day=self.client.get('/api/signal-hunt/').json()['signal_date']
        for guesses in ([],[[0,1,2]],[[True]*3,[0]*4,[0]*5],[[4]*3,[0]*4,[0]*5]):
            self.assertEqual(self.send({'signal_date':day,'answers':guesses}).status_code,400)
        self.assertEqual(self.send({'signal_date':'2000-01-01','answers':[[0]*3,[0]*4,[0]*5]}).status_code,409)
        self.assertFalse(SignalHuntRun.objects.exists())

    def test_game_records_are_owned_and_staff_cannot_play(self):
        game=self.client.get('/api/signal-hunt/').json()
        self.send({'signal_date':game['signal_date'],'answers':game['patterns']})
        other=get_user_model().objects.create_user('another-explorer')
        Profile.objects.create(user=other,full_name='Other',phone='9876543210')
        self.client.force_login(other)
        self.assertEqual(self.client.get('/api/signal-hunt/').json()['plays'],0)
        staff=get_user_model().objects.create_user('commander',is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get('/api/signal-hunt/').status_code,403)
        self.client.logout()
        self.assertEqual(self.client.get('/api/signal-hunt/').status_code,403)

    def test_admin_can_pause_game_and_only_admin_can_read_analytics(self):
        self.assertEqual(self.client.get('/api/control/analytics/').status_code,403)
        staff=get_user_model().objects.create_user('commander',is_staff=True)
        self.client.force_login(staff)
        response=self.client.post('/api/control/settings/',{'signal_hunt_enabled':False},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertFalse(PlatformSettings.objects.get(pk=1).signal_hunt_enabled)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get('/api/signal-hunt/').json(),{'enabled':False})
        self.assertEqual(self.send({}).status_code,409)

    def test_student_ledger_excludes_other_students_and_unreleased_correctness(self):
        a=Activity.objects.create(title='Pending result',kind='quiz',reveal_at=timezone.now()+timedelta(days=1))
        attempt=Attempt.objects.create(student=self.student,activity=a)
        PointsEntry.objects.create(attempt=attempt,student=self.student,kind='participation',amount=5)
        PointsEntry.objects.create(attempt=attempt,student=self.student,kind='correct',amount=10)
        other=get_user_model().objects.create_user('private-explorer')
        second=Attempt.objects.create(student=other,activity=a)
        PointsEntry.objects.create(attempt=second,student=other,kind='participation',amount=999)
        ledger=self.client.get('/api/points/history/').json()
        self.assertEqual([entry['amount'] for entry in ledger],[5])
        a.reveal_at=timezone.now()-timedelta(seconds=1);a.save()
        self.assertEqual(len(self.client.get('/api/points/history/').json()),2)

    def test_analytics_aggregate_all_attempts_beyond_one_hundred(self):
        now=timezone.now()
        activities=Activity.objects.bulk_create([Activity(title=f'Activity {i}',kind='quiz') for i in range(125)])
        Attempt.objects.bulk_create([Attempt(student=self.student,activity=a,submitted_at=now,score=3,total=4) for a in activities])
        staff=get_user_model().objects.create_user('commander',is_staff=True)
        self.client.force_login(staff)
        response=self.client.get('/api/control/analytics/')
        self.assertEqual(response.status_code,200,response.content)
        data=response.json()
        self.assertEqual(data['attempts'],125)
        self.assertEqual(data['completed'],125)
        self.assertEqual(data['average_score'],75)
        self.assertEqual(sum(p['attempts'] for p in data['attempt_trend']),125)
        self.assertEqual(data['score_bands'][2]['count'],125)
