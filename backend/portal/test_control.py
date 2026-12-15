from django.test import TestCase
from django.contrib.auth import get_user_model
from .models import Profile, Activity, Question, Attempt

class ControlTests(TestCase):
    def test_duplicate_started_challenge_is_an_independent_draft(self):
        from django.utils import timezone
        from datetime import timedelta
        source=Activity.objects.create(title='Original challenge',kind='challenge',published=True,opens_at=timezone.now(),closes_at=timezone.now()+timedelta(days=1),participation_points=12,correct_points=3)
        Question.objects.create(activity=source,prompt='A question',choices=['a','b','c','d'],correct_choice=1,explanation='Because b.')
        Attempt.objects.create(student=self.student,activity=source)
        self.client.force_login(self.admin)
        response=self.post(f'/api/control/activities/{source.pk}/duplicate/',{})
        self.assertEqual(response.status_code,200,response.content)
        copy=Activity.objects.get(pk=response.json()['id'])
        self.assertNotEqual(copy.pk,source.pk)
        self.assertFalse(copy.published)
        self.assertIsNone(copy.opens_at)
        self.assertIsNone(copy.closes_at)
        self.assertFalse(copy.attempts.exists())
        self.assertEqual(copy.questions.get().correct_choice,1)
        self.assertEqual(copy.participation_points,12)
        self.assertEqual(self.post(f'/api/control/activities/{copy.pk}/',{'published':True}).status_code,400)
        self.client.force_login(self.student)
        self.assertEqual(self.post(f'/api/control/activities/{source.pk}/duplicate/',{}).status_code,403)

    def test_report_unique_counts_inclusive_dates_and_safe_export(self):
        from datetime import datetime
        from django.utils import timezone
        from .models import Answer
        from openpyxl import load_workbook
        from io import BytesIO
        a=Activity.objects.create(title='=FORMULA()',kind='quiz')
        b=Activity.objects.create(title='Another activity',kind='quiz')
        q=Question.objects.create(activity=a,prompt='=question',choices=['=answer','b','c','d'],correct_choice=0,explanation='=explanation')
        start=timezone.make_aware(datetime(2026,12,10,23,59))
        first=Attempt.objects.create(student=self.student,activity=a,school_snapshot='=SCHOOL',submitted_at=start)
        second=Attempt.objects.create(student=self.student,activity=b,school_snapshot='=SCHOOL',submitted_at=start)
        Attempt.objects.filter(pk__in=[first.pk,second.pk]).update(started_at=start)
        Answer.objects.create(attempt=first,question=q,choice=0)
        self.client.force_login(self.admin)
        query='/api/control/reports/?from=2026-12-10&to=2026-12-10'
        self.assertEqual(self.client.get(query).json()['summary'],{'attempts':2,'students':1,'completed':2,'schools':1})
        self.assertEqual(self.client.get('/api/control/reports/?from=2026-12-11').json()['count'],0)
        self.assertEqual(self.client.get('/api/control/reports/?from=2026-02-31').status_code,400)
        book=load_workbook(BytesIO(self.client.get(query+'&export=xlsx').content))
        self.assertEqual(book['Student results'].max_row,3)
        self.assertEqual(book['School summary'].cell(2,3).value,1)
        self.assertEqual(book['Answers'].cell(2,4).value,'=answer')
        self.assertTrue(all(cell.data_type!='f' for sheet in book for row in sheet for cell in row))

    def test_new_cosmetic_options_merge_and_validate(self):
        self.client.force_login(self.student)
        response=self.post('/api/world/',{'customization':{'planet':{'weather':'aurora','ring_style':'double','tagline':'My home base'},'avatar':{'face':'round','eye_color':'#234567','hair':'braids','headgear':'headphones','freckles':True,'backpack':True}}})
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['customization']['avatar']['face'],'round')
        self.assertEqual(response.json()['customization']['planet']['tagline'],'My home base')
        self.assertEqual(self.post('/api/world/',{'customization':{'avatar':{'freckles':'yes'}}}).status_code,400)

    def test_layered_design_and_free_placement_persist(self):
        self.client.force_login(self.student)
        payload={'name':'Deep orbit','customization':{'planet':{'biome':'crystal','ocean':'#5733ff','seed':1234,'rings':True,'moons':3},'avatar':{'skin':'#b77752','hair':'ponytail','headgear':'antenna','expression':'wink'},'passport':{'callsign':'Captain Curiosity','show_school':False},'portal':{'order':['planet','welcome','stats','neuton','activities','guide','history','passport'],'hidden':['guide'],'widths':{'planet':8,'welcome':4,'stats':12,'neuton':12,'activities':8,'guide':4,'history':12,'passport':12}}},'placements':[{'id':'rock-1','item':'rock','x':44.5,'y':58,'rotation':35,'scale':1.6,'tint':'#ffcc00','flip':True}]}
        r=self.post('/api/world/',payload)
        self.assertEqual(r.status_code,200,r.content)
        saved=self.client.get('/api/world/').json()
        self.assertEqual(saved['customization']['planet']['biome'],'crystal')
        self.assertEqual(saved['customization']['planet']['stars'],65)
        self.assertEqual(saved['placements'][0]['x'],44.5)
        self.assertEqual(saved['customization']['portal']['order'][0],'planet')
        self.post('/api/world/',{'customization':{'passport':{'motto':'To the stars.'}}})
        updated=self.client.get('/api/world/').json()
        self.assertEqual(updated['customization']['avatar']['headgear'],'antenna')
        self.assertEqual(updated['customization']['passport']['callsign'],'Captain Curiosity')

    def test_invalid_customizations_are_atomic(self):
        self.client.force_login(self.student)
        baseline=self.client.get('/api/world/').json()
        bad=[{'planet':{'ocean':'url(evil)'}},{'planet':{'stars':100000}},{'planet':{'moons':True}},{'avatar':{'hair':'unrecognized'}},{'portal':{'order':['planet','planet']}},{'portal':{'hidden':['not-a-widget']}},{'portal':{'widths':{'planet':999}}},{'passport':{'motto':'x'*161}},{'planet':{'custom_css':'background:red'}}]
        for customization in bad:
            with self.subTest(customization=customization):
                self.assertEqual(self.post('/api/world/',{'name':'Should not save','customization':customization}).status_code,400)
        saved=self.client.get('/api/world/').json()
        self.assertEqual(saved['customization'],baseline['customization'])
        self.assertEqual(saved['name'],baseline['name'])

    def test_invalid_free_placements_and_excess_objects_rejected(self):
        self.client.force_login(self.student)
        p={'id':'object-one','item':'rock','x':50,'y':50,'scale':1,'rotation':0,'tint':'#3157ff','flip':False}
        for bad in ({**p,'x':200},{**p,'scale':20},{**p,'rotation':float('inf')},{**p,'item':[]},{**p,'item':'habitat'},{**p,'tint':'<script>'}):
            self.assertEqual(self.post('/api/world/',{'placements':[bad]}).status_code,400)
        self.assertEqual(self.post('/api/world/',{'placements':[p,p]}).status_code,400)
        self.assertEqual(self.post('/api/world/',{'placements':[{**p,'id':str(i)} for i in range(49)]}).status_code,400)

    def setUp(self):
        self.student=get_user_model().objects.create_user('traveller',password='Explorer-pass-8765')
        Profile.objects.create(user=self.student,full_name='Traveller',phone='9876543210')
        self.admin=get_user_model().objects.create_superuser('commander','owner@example.test','Commander-pass-8765')

    def post(self,url,data):
        return self.client.post(url,data,content_type='application/json')

    def test_student_cannot_read_control_or_answers(self):
        self.client.force_login(self.student)
        for path in ('overview','activities','reports','students','settings','admins'):
            self.assertEqual(self.client.get('/api/control/'+path+'/').status_code,403)

    def test_staff_student_login_rejected_without_session(self):
        r=self.post('/api/login/',{'username':'commander','password':'Commander-pass-8765'})
        self.assertEqual(r.status_code,403)
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_admin_login_has_csrf_protection(self):
        from django.test import Client
        c=Client(enforce_csrf_checks=True)
        self.assertEqual(c.post('/api/admin/login/',{'username':'commander','password':'Commander-pass-8765'},content_type='application/json').status_code,403)

    def test_world_persists_and_rejects_locked_items(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get('/api/world/').status_code,200)
        payload={'name':'Orbit One','palette':'rose','avatar':'star','placements':[{'item':'flag','slot':2}]}
        self.assertEqual(self.post('/api/world/',payload).status_code,200)
        self.assertEqual(self.client.get('/api/world/').json()['name'],'Orbit One')
        payload['placements']=[{'item':'habitat','slot':1}]
        self.assertEqual(self.post('/api/world/',payload).status_code,400)
        self.assertEqual(self.client.get('/api/world/').json()['placements'],[{'item':'flag','slot':2}])

    def test_world_is_owned_by_signed_in_student(self):
        self.client.force_login(self.student)
        self.post('/api/world/',{'name':'Private orbit'})
        other=get_user_model().objects.create_user('other')
        Profile.objects.create(user=other,full_name='Other',phone='9876543210')
        self.client.force_login(other)
        self.assertEqual(self.client.get('/api/world/').json()['name'],'My little universe')

    def test_activity_creation_atomic_validation_and_lock(self):
        self.client.force_login(self.admin)
        data={'title':'Test expedition','kind':'quiz','questions':[{'prompt':'Two plus two?','choices':['1','2','3','4'],'correct_choice':3}], 'published':True}
        r=self.post('/api/control/activities/',data)
        self.assertEqual(r.status_code,200,r.content)
        aid=r.json()['id']
        Attempt.objects.create(student=self.student,activity_id=aid)
        self.assertEqual(self.post(f'/api/control/activities/{aid}/',{'title':'Changed'}).status_code,409)
        self.assertEqual(self.post(f'/api/control/activities/{aid}/',{'hidden':True}).status_code,200)
        data['title']='Invalid';data['questions'][0]['choices']=[]
        self.assertEqual(self.post('/api/control/activities/',data).status_code,400)
        self.assertEqual(Activity.objects.count(),1)

    def test_report_export_uses_same_filters(self):
        a=Activity.objects.create(title='Expedition',kind='quiz')
        Attempt.objects.create(student=self.student,activity=a,school_snapshot='Local school')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/api/control/reports/?school=missing').json()['count'],0)
        from openpyxl import load_workbook
        from io import BytesIO
        r=self.client.get('/api/control/reports/?school=Local&export=xlsx')
        self.assertEqual(load_workbook(BytesIO(r.content)).active.max_row,2)

    def test_non_owner_cannot_create_admin(self):
        self.admin.is_superuser=False;self.admin.save()
        self.client.force_login(self.admin)
        self.assertEqual(self.post('/api/control/admins/',{'username':'escalation','password':'Strong-8765-pass'}).status_code,403)

    def test_unlocks_persist_when_milestones_change(self):
        from .models import PlatformSettings
        config=PlatformSettings.objects.create(planet_unlocks={'tree':0,'observatory':30,'satellite':60,'habitat':100})
        self.client.force_login(self.student)
        self.assertIn('tree',self.client.get('/api/world/').json()['unlocked'])
        config.planet_unlocks['tree']=500;config.save()
        self.assertIn('tree',self.client.get('/api/world/').json()['unlocked'])

    def test_student_edit_is_atomic_and_snapshots_do_not_change(self):
        a=Activity.objects.create(title='Historical expedition',kind='quiz')
        attempt=Attempt.objects.create(student=self.student,activity=a,school_snapshot='Original school')
        self.client.force_login(self.admin)
        url=f'/api/control/students/{self.student.profile.pk}/'
        self.assertEqual(self.post(url,{'school':'New school','phone':'invalid'}).status_code,400)
        self.student.profile.refresh_from_db()
        self.assertEqual(self.student.profile.school,'')
        self.assertEqual(self.post(url,{'school':'New school','phone':'9876543210','active':False}).status_code,200)
        attempt.refresh_from_db();self.assertEqual(attempt.school_snapshot,'Original school')
        self.student.refresh_from_db();self.assertFalse(self.student.is_active)

    def test_only_admin_can_inspect_attempt_answers(self):
        a=Activity.objects.create(title='Private answers',kind='quiz')
        q=Question.objects.create(activity=a,prompt='Secret question',choices=['a','b','c','d'],correct_choice=2)
        attempt=Attempt.objects.create(student=self.student,activity=a)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f'/api/control/attempts/{attempt.pk}/').status_code,403)
        self.client.force_login(self.admin)
        r=self.client.get(f'/api/control/attempts/{attempt.pk}/')
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['questions'][0]['correct'],q.correct_choice)
