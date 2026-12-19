"""Authenticated APIs for explorer worlds and SCOPE Mission Control."""
from io import BytesIO
from datetime import datetime, time, timedelta
from django.contrib.auth import authenticate, get_user_model, login
from django.contrib.auth.password_validation import validate_password
from django.contrib.admin.models import LogEntry, ADDITION, CHANGE
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum, Count, Avg, Max, F, FloatField, ExpressionWrapper
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.dateparse import parse_datetime, parse_date
from django.views.decorators.csrf import csrf_protect
from rest_framework.decorators import api_view, permission_classes
from rest_framework import permissions
from rest_framework.response import Response
from openpyxl import Workbook
from .models import Activity, Question, Attempt, Profile, PlatformSettings, PointsEntry, ExplorerWorld, SignalHuntRun, default_unlocks
from .views import details, allow_auth_request, allow_attempt, finalize_expired_attempts, StudentAccount
from .customization import appearance, validate_customization, validate_placements

User = get_user_model()
ITEMS = [('flag', 'Explorer flag', '⚑'), ('rock', 'Moon rock', '◒'), ('beacon', 'Signal beacon', '✦'), ('crystal','Crystal cluster','◇'), ('flower','Cosmic flower','✿'), ('mushroom','Moon mushroom','♧'), ('tree', 'Apple tree', '♣'), ('observatory', 'Observatory', '◉'), ('satellite', 'Satellite', '✧'), ('habitat', 'Traveller habitat', '⌂')]

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@csrf_protect
def admin_login(request):
    if not allow_auth_request(request, 'control-login'):
        return Response({'error': 'Too many attempts. Try again later.'}, status=429)
    user = authenticate(request, username=request.data.get('username', ''), password=request.data.get('password', ''))
    if not user or not user.is_staff:
        return Response({'error': 'Incorrect administrator credentials.'}, status=400)
    login(request, user)
    return Response({'user': details(user), 'csrfToken': get_token(request)})

@api_view(['GET', 'POST'])
def world(request):
    if request.user.is_staff or not hasattr(request.user, 'profile'):
        return Response({'error': 'Use a student account to build a planet.'}, status=403)
    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.pk)
        obj, _ = ExplorerWorld.objects.get_or_create(user=request.user)
        config, _ = PlatformSettings.objects.get_or_create(pk=1)
        points = PointsEntry.objects.filter(student=request.user).filter(Q(kind='participation') | Q(attempt__activity__reveal_at__isnull=True) | Q(attempt__activity__reveal_at__lte=timezone.now())).aggregate(n=Sum('amount'))['n'] or 0
        catalogue = [{'id': key, 'label': label, 'icon': icon, 'points': config.planet_unlocks.get(key, 0)} for key, label, icon in ITEMS]
        unlocked = set(obj.unlocked) | {item['id'] for item in catalogue if points >= item['points']}
        if request.method == 'POST':
            data = request.data
            name = str(data.get('name', obj.name)).strip()
            palette = data.get('palette', obj.palette)
            avatar = data.get('avatar', obj.avatar)
            placements = data.get('placements', obj.placements)
            if not 1 <= len(name) <= 40 or palette not in ('mint', 'rose', 'ocean') or avatar not in ('astronaut', 'star', 'rocket', 'planet'):
                return Response({'error': 'Check your planet name, colour, and avatar.'}, status=400)
            try:
                clean = validate_placements(placements,unlocked)
                customization = validate_customization(obj.customization,data.get('customization',{}))
            except ValidationError as e:
                return Response({'error':' '.join(e.messages)},status=400)
            obj.name, obj.palette, obj.avatar, obj.placements = name, palette, avatar, clean
            obj.customization = customization
        obj.unlocked = sorted(unlocked)
        obj.save()
    return Response({'name': obj.name, 'palette': obj.palette, 'avatar': obj.avatar, 'placements': obj.placements, 'unlocked': obj.unlocked, 'catalogue': catalogue, 'points': points, 'customization':appearance(obj.customization), 'defaults':appearance()})

def activity_data(a):
    return {**{f: getattr(a, f) for f in ('id','title','description','kind','suggested_level','min_age','max_age','institution','opens_at','closes_at','reveal_at','duration_minutes','participation_points','correct_points','published','hidden')}, 'locked': a.attempts.exists(), 'questions': list(a.questions.values('id','prompt','choices','correct_choice','explanation','position'))}

@api_view(['GET', 'POST'])
@permission_classes([permissions.IsAdminUser])
def activities(request, activity_id=None):
    if request.method == 'GET':
        if activity_id:
            a = Activity.objects.filter(pk=activity_id).first()
            return Response(activity_data(a)) if a else Response({'error': 'Activity not found.'}, status=404)
        return Response([activity_data(a) for a in Activity.objects.order_by('-created_at').prefetch_related('questions')])
    try:
        with transaction.atomic():
            a = Activity.objects.select_for_update().get(pk=activity_id) if activity_id else Activity()
            data = request.data
            locked = bool(a.pk and a.attempts.exists())
            if locked:
                if set(data) - {'published','hidden'}:
                    return Response({'error': 'Submissions have started. Only visibility can change. Create a new activity for revised questions.'}, status=409)
            fields = ('title','description','kind','suggested_level','min_age','max_age','institution','duration_minutes','participation_points','correct_points','published','hidden','opens_at','closes_at','reveal_at')
            for field in fields:
                if field not in data:
                    continue
                value = data[field]
                if field.endswith('_at'):
                    value = parse_datetime(str(value)) if value else None
                    if data[field] and (value is None or timezone.is_naive(value)):
                        raise ValidationError('Use a date and time including a timezone.')
                if field in ('published','hidden') and type(value) is not bool:
                    raise ValidationError('Visibility must be true or false.')
                if field in ('duration_minutes','participation_points','correct_points','min_age','max_age') and value is not None and type(value) is not int:
                    raise ValidationError('Use whole numbers for ages, duration, and points.')
                setattr(a, field, value)
            a.full_clean()
            raw = data.get('questions')
            prepared = []
            if raw is not None:
                if not isinstance(raw, list) or len(raw) > 200:
                    raise ValidationError('Use at most 200 questions.')
                for i, q in enumerate(raw):
                    if not isinstance(q, dict):
                        raise ValidationError('Invalid question.')
                    item = Question(activity=a, prompt=q.get('prompt',''), choices=q.get('choices'), correct_choice=q.get('correct_choice'), explanation=q.get('explanation',''), position=i)
                    item.full_clean(exclude=['activity'])
                    prepared.append(item)
            if a.published and not (prepared if raw is not None else a.pk and a.questions.exists()):
                raise ValidationError('Add at least one question before publishing.')
            a.save()
            if raw is not None and not locked:
                a.questions.all().delete()
                Question.objects.bulk_create(prepared)
            LogEntry.objects.log_actions(user_id=request.user.pk, queryset=[a], action_flag=CHANGE if activity_id else ADDITION, change_message='Updated through Mission Control')
            return Response(activity_data(a))
    except Activity.DoesNotExist:
        return Response({'error': 'Activity not found.'}, status=404)
    except (ValidationError, ValueError, TypeError) as e:
        return Response({'error': ' '.join(e.messages) if isinstance(e, ValidationError) else 'Check the activity fields.'}, status=400)

def page(request, queryset, serializer):
    try:
        number = max(1, int(request.query_params.get('page', '1')))
    except ValueError:
        number = 1
    count = queryset.count()
    return Response({'count': count, 'page': number, 'pages': max(1, (count+24)//25), 'results': [serializer(x) for x in queryset[(number-1)*25:number*25]]})

def attempts_query(request):
    qs = Attempt.objects.select_related('student__profile','activity').order_by('-started_at')
    for key, field in [('school','school_snapshot__icontains'),('level','level_snapshot__icontains'),('institution','activity__institution__icontains')]:
        if request.query_params.get(key):
            qs = qs.filter(**{field: request.query_params[key]})
    if request.query_params.get('activity','').isdigit():
        qs = qs.filter(activity_id=request.query_params['activity'])
    if request.query_params.get('state') in ('completed','in_progress'):
        qs = qs.filter(submitted_at__isnull=request.query_params['state']=='in_progress')
    if request.query_params.get('q'):
        q = request.query_params['q']
        qs = qs.filter(Q(student__username__icontains=q)|Q(student__profile__full_name__icontains=q)|Q(activity__title__icontains=q))
    for key in ('from','to'):
        if request.query_params.get(key):
            date=parse_date(request.query_params[key])
            if date is None: raise ValidationError('Choose a valid report date.')
            boundary=timezone.make_aware(datetime.combine(date+(timedelta(days=1) if key=='to' else timedelta()),time.min))
            qs=qs.filter(**{('started_at__gte' if key=='from' else 'started_at__lt'):boundary})
    return qs

def attempt_data(a):
    p = getattr(a.student, 'profile', None)
    return {'id': a.id, 'username': a.student.username, 'name': p.full_name if p else a.student.username, 'title': a.activity.title, 'school': a.school_snapshot, 'level': a.level_snapshot, 'institution': a.activity.institution, 'status': 'Completed' if a.submitted_at else 'In progress', 'score': a.score, 'total': a.total, 'submitted_at': a.submitted_at}

@api_view(['GET'])
@permission_classes([permissions.IsAdminUser])
def reports(request):
    finalize_expired_attempts()
    try: qs = attempts_query(request)
    except (ValueError,ValidationError): return Response({'error':'Choose valid report dates.'},status=400)
    completed=qs.filter(submitted_at__isnull=False)
    summary_data={'attempts':qs.count(),'students':qs.values('student_id').distinct().count(),'completed':completed.count(),'schools':qs.exclude(school_snapshot='').values('school_snapshot').distinct().count()}
    if request.query_params.get('export') == 'xlsx':
        book = Workbook()
        sheet = book.active
        sheet.title = 'Student results'
        keys = ['username','name','title','school','level','institution','status','score','total','submitted_at']
        sheet.append(keys + ['phone','email'])
        schools = {}
        for a in qs.iterator(chunk_size=200):
            row = attempt_data(a)
            row['submitted_at'] = timezone.localtime(a.submitted_at).strftime('%Y-%m-%d %H:%M:%S IST') if a.submitted_at else ''
            p = getattr(a.student, 'profile', None)
            sheet.append([row[k] for k in keys] + [p.phone if p else '', a.student.email])
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value, str): cell.data_type = 's'
            school=schools.setdefault(row['school'] or 'Not provided',{'attempts':0,'students':set(),'completed':0})
            school['attempts']+=1;school['students'].add(a.student_id);school['completed']+=bool(a.submitted_at)
        summary = book.create_sheet('School summary')
        summary.append(['School','Attempts','Unique students','Completed submissions'])
        for school, counts in sorted(schools.items()):
            summary.append([school,counts['attempts'],len(counts['students']),counts['completed']]); summary.cell(summary.max_row,1).data_type='s'
        overview_sheet=book.create_sheet('Report summary')
        overview_sheet.append(['Metric','Value'])
        for key,value in summary_data.items(): overview_sheet.append([key,value])
        overview_sheet.append(['Date timezone','Asia/Kolkata']);overview_sheet.append(['Generated',timezone.localtime().strftime('%Y-%m-%d %H:%M:%S')])
        details_sheet=book.create_sheet('Answers')
        details_sheet.append(['Username','Activity','Question','Selected answer','Correct answer','Explanation'])
        for a in qs.prefetch_related('answers__question').iterator(chunk_size=200):
            for answer in a.answers.all():
                q=answer.question
                details_sheet.append([a.student.username,a.activity.title,q.prompt,q.choices[answer.choice],q.choices[q.correct_choice] if q.correct_choice is not None else 'Participation only',q.explanation])
                for cell in details_sheet[details_sheet.max_row]:
                    if isinstance(cell.value,str): cell.data_type='s'
        for ws in book:
            ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
            for column in ws.columns: ws.column_dimensions[column[0].column_letter].width=min(55,max(16,max(len(str(c.value or '')) for c in column[:100])+2))
        out = BytesIO(); book.save(out)
        response = HttpResponse(out.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="scope-results.xlsx"'
        return response
    response=page(request, qs, attempt_data);response.data['summary']=summary_data
    return response

@api_view(['POST'])
@permission_classes([permissions.IsAdminUser])
def duplicate_activity(request,activity_id):
    with transaction.atomic():
        source=Activity.objects.select_for_update().filter(pk=activity_id).first()
        if not source: return Response({'error':'Activity not found.'},status=404)
        fields={f:getattr(source,f) for f in ('description','kind','suggested_level','min_age','max_age','institution','duration_minutes','participation_points','correct_points')}
        # Copies deliberately return to draft, with a fresh schedule required for challenges.
        copy=Activity.objects.create(title=source.title[:145]+' (copy)',published=False,hidden=False,**fields)
        Question.objects.bulk_create([Question(activity=copy,prompt=q.prompt,choices=q.choices,correct_choice=q.correct_choice,explanation=q.explanation,position=q.position) for q in source.questions.all()])
        LogEntry.objects.log_actions(user_id=request.user.pk,queryset=[copy],action_flag=ADDITION,change_message=f'Duplicated activity {source.pk} as draft')
    return Response(activity_data(copy))

@api_view(['GET'])
@permission_classes([permissions.IsAdminUser])
def attempt_detail(request, attempt_id):
    a = Attempt.objects.select_related('activity','student__profile').filter(pk=attempt_id).first()
    if not a: return Response({'error':'Attempt not found.'},status=404)
    selected = dict(a.answers.values_list('question_id','choice')) if a.submitted_at else dict(a.draft_answers.values_list('question_id','choice'))
    return Response({'attempt':attempt_data(a),'questions':[{'prompt':q.prompt,'choices':q.choices,'selected':selected.get(q.id),'correct':q.correct_choice,'explanation':q.explanation} for q in a.activity.questions.all()]})

@api_view(['GET','POST'])
@permission_classes([permissions.IsAdminUser])
def students(request, student_id=None):
    qs = Profile.objects.select_related('user').filter(user__is_staff=False).order_by('full_name','pk')
    if student_id:
        p = qs.filter(pk=student_id).first()
        if not p: return Response({'error':'Student not found.'}, status=404)
        if request.method == 'POST':
            try:
                import re
                with transaction.atomic():
                    p=Profile.objects.select_for_update().select_related('user').get(pk=p.pk)
                    for f in ('full_name','phone','school','level','age'):
                        if f in request.data: setattr(p,f,request.data[f])
                    if not re.fullmatch(r'[0-9]{10}',str(p.phone)) or (p.age is not None and (type(p.age) is not int or not 1<=p.age<=120)):
                        raise ValidationError('Use a 10-digit phone number and an age between 1 and 120.')
                    p.full_clean();p.save()
                    if 'email' in request.data: p.user.email=request.data['email']
                    if 'active' in request.data:
                        if type(request.data['active']) is not bool: raise ValidationError('Invalid account state.')
                        p.user.is_active=request.data['active']
                    p.user.full_clean(exclude=['password']);p.user.save(update_fields=['email','is_active'])
                    LogEntry.objects.log_actions(user_id=request.user.pk,queryset=[p],action_flag=CHANGE,change_message='Updated explorer details through Mission Control')
            except ValidationError as e: return Response({'error':' '.join(e.messages)},status=400)
        return Response({'profile': {**details(p.user), 'active':p.user.is_active}, 'history':[attempt_data(a) for a in Attempt.objects.filter(student=p.user).select_related('activity','student__profile').order_by('-started_at')[:200]], 'ledger':list(PointsEntry.objects.filter(student=p.user).order_by('-created_at').values('kind','amount','created_at','attempt__activity__title')[:200])})
    if request.method == 'POST': return Response({'error':'Select an explorer to edit.'},status=400)
    if request.query_params.get('q'):
        q=request.query_params['q']; qs=qs.filter(Q(full_name__icontains=q)|Q(user__username__icontains=q))
    for f in ('school','level'):
        if request.query_params.get(f): qs=qs.filter(**{f+'__icontains':request.query_params[f]})
    if request.query_params.get('active') in ('true','false'): qs=qs.filter(user__is_active=request.query_params['active']=='true')
    return page(request, qs, lambda p:{'id':p.id,'name':p.full_name,'username':p.user.username,'school':p.school,'level':p.level,'phone':p.phone,'email':p.user.email,'active':p.user.is_active})

@api_view(['GET','POST'])
@permission_classes([permissions.IsAdminUser])
def config(request):
    obj,_=PlatformSettings.objects.get_or_create(pk=1)
    if request.method=='POST':
        unlocks=request.data.get('planet_unlocks',obj.planet_unlocks)
        age=request.data.get('age_filter_enabled',obj.age_filter_enabled)
        signals=request.data.get('signal_hunt_enabled',obj.signal_hunt_enabled)
        if type(signals) is not bool or type(age) is not bool or not isinstance(unlocks,dict) or set(unlocks)!=set(default_unlocks()) or any(type(v) is not int or not 0 <= v <= 1000000 for v in unlocks.values()):
            return Response({'error':'Use a valid safeguard setting and nonnegative whole-number milestones.'},status=400)
        obj.age_filter_enabled=age; obj.planet_unlocks=unlocks; obj.signal_hunt_enabled=signals; obj.save()
        LogEntry.objects.log_actions(user_id=request.user.pk,queryset=[obj],action_flag=CHANGE,change_message='Updated audience safeguards and planet milestones')
    return Response({'age_filter_enabled':obj.age_filter_enabled,'planet_unlocks':obj.planet_unlocks,'signal_hunt_enabled':obj.signal_hunt_enabled})

@api_view(['GET','POST'])
@permission_classes([permissions.IsAdminUser])
def admins(request):
    if not request.user.is_superuser: return Response({'error':'Only the owner can manage administrators.'},status=403)
    if request.method=='POST':
        try:
            u=User(username=str(request.data.get('username','')).strip(),email=str(request.data.get('email','')).strip(),is_staff=True)
            u.full_clean(exclude=['password']); validate_password(request.data.get('password',''),u)
            u.set_password(request.data.get('password','')); u.save()
        except ValidationError as e: return Response({'error':' '.join(e.messages)},status=400)
    return Response(list(User.objects.filter(is_staff=True).values('id','username','email','is_superuser','is_active')))

@api_view(['GET'])
@permission_classes([permissions.IsAdminUser])
def overview(request):
    now=timezone.now()
    return Response({'students':Profile.objects.filter(user__is_staff=False).count(),'activities':Activity.objects.count(),'open':Activity.objects.filter(published=True,hidden=False).filter(Q(opens_at__isnull=True)|Q(opens_at__lte=now)).filter(Q(closes_at__isnull=True)|Q(closes_at__gt=now)).count(),'submissions':Attempt.objects.filter(submitted_at__isnull=False).count(),'recent':[attempt_data(a) for a in Attempt.objects.select_related('activity','student__profile').order_by('-started_at')[:6]],'owner':request.user.is_superuser})

@api_view(['GET'])
@permission_classes([permissions.IsAdminUser])
def analytics(request):
    today=timezone.localdate()
    first=today-timedelta(days=13)
    start=timezone.make_aware(datetime.combine(first,time.min))
    end=timezone.make_aware(datetime.combine(today+timedelta(days=1),time.min))
    attempts=Attempt.objects.all()
    counts=attempts.aggregate(attempts=Count('id'),completed=Count('id',filter=Q(submitted_at__isnull=False)))
    scored=attempts.filter(submitted_at__isnull=False,total__gt=0).annotate(percentage=ExpressionWrapper(F('score')*100.0/F('total'),output_field=FloatField()))
    bands=scored.aggregate(**{str(i):Count('id',filter=Q(percentage__gte=lo,percentage__lt=hi)) for i,(lo,hi) in enumerate([(0,50),(50,75),(75,90),(90,101)])})
    attempt_days=dict(attempts.filter(submitted_at__gte=start,submitted_at__lt=end).annotate(day=TruncDate('submitted_at')).values('day').annotate(value=Count('id')).values_list('day','value'))
    point_days=dict(PointsEntry.objects.filter(created_at__gte=start,created_at__lt=end).annotate(day=TruncDate('created_at')).values('day').annotate(value=Sum('amount')).values_list('day','value'))
    return Response({**counts,'average_score':round(scored.aggregate(n=Avg('percentage'))['n'] or 0),'points_awarded':PointsEntry.objects.aggregate(n=Sum('amount'))['n'] or 0,
        'attempt_trend':[{'date':(first+timedelta(days=i)).isoformat(),'attempts':attempt_days.get(first+timedelta(days=i),0),'points':point_days.get(first+timedelta(days=i),0)} for i in range(14)],
        'score_bands':[{'label':label,'count':bands[str(i)]} for i,label in enumerate(['Under 50%','50–74%','75–89%','90–100%'])],
        'activities':list(Activity.objects.annotate(attempts_count=Count('attempts'),completed_count=Count('attempts',filter=Q(attempts__submitted_at__isnull=False))).order_by('-attempts_count','pk').values('id','title','attempts_count','completed_count')[:8]),
        'timezone':str(timezone.get_current_timezone())})

def signal_patterns(day):
    import random
    generator=random.Random('scope-signal-hunt-v1:'+day.isoformat())
    return [[generator.randrange(4) for _ in range(length)] for length in (3,4,5)]

@api_view(['GET','POST'])
@permission_classes([StudentAccount])
def signal_hunt(request):
    day=timezone.localdate()
    config=PlatformSettings.objects.filter(pk=1).first()
    enabled=config.signal_hunt_enabled if config else True
    if not enabled:
        return Response({'enabled':False}) if request.method=='GET' else Response({'error':'Signal Hunt is taking a break.'},status=409)
    patterns=signal_patterns(day)
    score=None
    if request.method=='POST':
        if not isinstance(request.data,dict):
            return Response({'error':'Send the three signal replies as a game result.'},status=400)
        if request.data.get('signal_date')!=day.isoformat():
            return Response({'error':'A new signal set is ready. Load today’s game to play.'},status=409)
        guesses=request.data.get('answers')
        if not isinstance(guesses,list) or len(guesses)!=3 or any(not isinstance(row,list) or len(row)!=len(patterns[i]) or any(type(v) is not int or not 0<=v<4 for v in row) for i,row in enumerate(guesses)):
            return Response({'error':'Complete all three signal rounds before sending your result.'},status=400)
        if not allow_attempt('signal-hunt',str(request.user.pk),30,timedelta(minutes=5)):
            return Response({'error':'Take a short break before your next signal run.'},status=429)
        score=sum(guess==pattern for guess,pattern in zip(guesses,patterns))
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            run,_=SignalHuntRun.objects.get_or_create(student=request.user,signal_date=day)
            run.best_score=max(run.best_score,score)
            run.plays+=1
            run.save()
    run=SignalHuntRun.objects.filter(student=request.user,signal_date=day).first()
    personal=SignalHuntRun.objects.filter(student=request.user).aggregate(best=Max('best_score'),days=Count('id'))
    tomorrow=timezone.make_aware(datetime.combine(day+timedelta(days=1),time.min))
    return Response({'enabled':True,'signal_date':day,'refresh_at':tomorrow,'patterns':patterns,'best_score':run.best_score if run else None,'plays':run.plays if run else 0,'personal_best':personal['best'],'days_played':personal['days'],'score':score})
