from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum, Q
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect
from django.utils import timezone
from datetime import timedelta
import hashlib
import logging
import base64
import re
from email.utils import formataddr, parseaddr
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.html import format_html
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from .models import Activity, Answer, AppleAward, Attempt, DraftAnswer, PlatformSettings, PointsEntry, Profile, Question, RateLimitWindow

User = get_user_model()
logger = logging.getLogger(__name__)

class StudentAccount(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and not request.user.is_staff and hasattr(request.user, 'profile')

def csrf_failure(request, reason=''):
    """Keep API security failures machine-readable; retain Django's admin error page."""
    if request.path.startswith('/api/'):
        message = 'Your security token expired or could not be verified. Refresh the page and try again.'
        if settings.DEBUG and reason:
            message += f' (Development detail: {reason})'
        return JsonResponse({'error': message}, status=403)
    from django.views.csrf import csrf_failure as default_csrf_failure
    return default_csrf_failure(request, reason=reason)

def frontend_app(request, path=''):
    """Serve the built React application as a same-origin SPA in production."""
    index = settings.FRONTEND_DIST / 'index.html'
    if not index.is_file():
        raise Http404('The React build is not installed.')
    return FileResponse(index.open('rb'), content_type='text/html; charset=utf-8')

def allow_attempt(action, identifier, limit, period):
    key = hashlib.sha256((action + ':' + identifier.casefold()).encode()).hexdigest()
    now = timezone.now()
    with transaction.atomic():
        row, _ = RateLimitWindow.objects.get_or_create(key=key, defaults={'started_at': now})
        row = RateLimitWindow.objects.select_for_update().get(pk=row.pk)
        if now - row.started_at >= period:
            row.started_at, row.count = now, 0
        row.count += 1
        row.save(update_fields=['started_at', 'count'])
        return row.count <= limit

def allow_auth_request(request, action):
    ip = request.META.get('REMOTE_ADDR', 'unknown')
    username = str(request.data.get('username', request.data.get('uid', ''))).strip()[:150]
    # Apply two independent limits; never trust a user-supplied forwarding header.
    ip_ok = allow_attempt(action + '-ip', ip, 30, timedelta(minutes=15))
    user_ok = allow_attempt(action + '-user', username, 8, timedelta(minutes=15))
    return ip_ok and user_ok

def send_recovery_sms(phone, link):
    """Use Twilio only when explicitly configured; report failure for email fallback."""
    sid, token, sender = settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN, settings.TWILIO_FROM
    if not re.fullmatch(r'AC[0-9a-fA-F]{32}', sid) or not token or not sender or not re.fullmatch(r'[0-9]{10}', phone):
        return False
    credentials = base64.b64encode(f'{sid}:{token}'.encode()).decode()
    payload = urlencode({'To': '+91' + phone, 'From': sender, 'Body': f'Reset your SCOPE password: {link}'}).encode()
    message = Request(f'https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json', data=payload,
                      headers={'Authorization': f'Basic {credentials}'}, method='POST')
    try:
        with urlopen(message, timeout=5) as response:
            return 200 <= response.status < 300
    except (OSError, ValueError):
        logger.warning('Password recovery SMS provider did not accept a message')
        return False

def visible_activities(user):
    activities = Activity.objects.filter(published=True, hidden=False)
    settings = PlatformSettings.objects.filter(pk=1).first()
    if settings and settings.age_filter_enabled:
        profile = getattr(user, 'profile', None)
        age = profile.age if profile else None
        if age is None:
            return activities.filter(min_age__isnull=True, max_age__isnull=True)
        activities = activities.filter(Q(min_age__isnull=True) | Q(min_age__lte=age)).filter(Q(max_age__isnull=True) | Q(max_age__gte=age))
    return activities

def award_apple_if_complete(user, at):
    from datetime import datetime, time
    local_day = timezone.localdate(at)
    start_of_day = timezone.make_aware(datetime.combine(local_day, time.min))
    end_of_day = start_of_day + timedelta(days=1)
    scheduled = set(visible_activities(user).filter(kind=Activity.CHALLENGE,
        opens_at__lt=end_of_day, closes_at__gt=max(start_of_day, user.date_joined)).values_list('id', flat=True))
    completed = set(Attempt.objects.filter(student=user, submitted_at__isnull=False, answers__isnull=False,
        activity_id__in=scheduled).values_list('activity_id', flat=True))
    if scheduled and not scheduled - completed:
        _, created = AppleAward.objects.get_or_create(student=user, award_date=local_day)
        return created
    return False

def finalize_expired_attempts(user=None):
    """Finish timed-out attempts from answers saved before their deadline."""
    now = timezone.now()
    candidates = Attempt.objects.filter(submitted_at__isnull=True)
    if user is not None:
        candidates = candidates.filter(student=user)
    for attempt_id, student_id in candidates.values_list('id', 'student_id').iterator():
        with transaction.atomic():
            student = User.objects.select_for_update().get(pk=student_id)
            attempt = Attempt.objects.select_for_update().select_related('activity').get(pk=attempt_id)
            activity = attempt.activity
            deadline = attempt.started_at + timedelta(minutes=activity.duration_minutes)
            if activity.closes_at:
                deadline = min(deadline, activity.closes_at)
            if attempt.submitted_at is not None or now < deadline:
                continue
            questions = list(activity.questions.all())
            drafts = list(attempt.draft_answers.select_related('question'))
            for draft in drafts:
                Answer.objects.get_or_create(attempt=attempt, question=draft.question, defaults={'choice': draft.choice})
            attempt.score = sum(d.question.correct_choice == d.choice for d in drafts if d.question.correct_choice is not None)
            attempt.total = sum(q.correct_choice is not None for q in questions)
            attempt.submitted_at = deadline
            attempt.save(update_fields=['score', 'total', 'submitted_at'])
            if drafts:
                PointsEntry.objects.get_or_create(attempt=attempt, student=attempt.student, kind='participation', defaults={'amount': activity.participation_points})
                if attempt.score and activity.correct_points:
                    PointsEntry.objects.get_or_create(attempt=attempt, student=attempt.student, kind='correct', defaults={'amount': attempt.score * activity.correct_points})
                if activity.kind == Activity.CHALLENGE:
                    award_apple_if_complete(student, deadline)

def challenge_momentum(user):
    """Count submitted challenge rounds since the most recent missed closed round."""
    now = timezone.now()
    challenges = visible_activities(user).filter(kind=Activity.CHALLENGE,
        opens_at__lte=now, closes_at__gt=user.date_joined).order_by('closes_at', 'id')
    submitted = set(Attempt.objects.filter(student=user, submitted_at__isnull=False, answers__isnull=False,
        activity__kind=Activity.CHALLENGE).values_list('activity_id', flat=True))
    momentum = 0
    for challenge in challenges:
        if challenge.id in submitted:
            momentum += 1
        elif challenge.closes_at <= now:
            momentum = 0
    return momentum

def details(user):
    p = getattr(user, 'profile', None)
    if p is None:
        return {'username': user.username, 'full_name': user.get_full_name() or user.username, 'phone': '', 'email': user.email, 'school': '', 'level': '', 'momentum': 0, 'apples': 0, 'points': 0, 'is_staff': user.is_staff}
    return {'username': user.username, 'full_name': p.full_name, 'phone': p.phone, 'email': user.email, 'school': p.school, 'level': p.level, 'age': p.age, 'momentum': challenge_momentum(user), 'apples': AppleAward.objects.filter(student=user).count(), 'points': PointsEntry.objects.filter(Q(kind='participation') | Q(attempt__activity__reveal_at__isnull=True) | Q(attempt__activity__reveal_at__lte=timezone.now()), student=user).aggregate(total=Sum('amount'))['total'] or 0, 'is_staff': user.is_staff}

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception:
        return Response({'ok': False}, status=503)
    return Response({'ok': True})

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def session_info(request):
    return Response({'csrfToken': get_token(request), 'user': details(request.user) if request.user.is_authenticated else None})

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@csrf_protect
def register(request):
    username = str(request.data.get('username', '')).strip()
    password = str(request.data.get('password', ''))
    name = str(request.data.get('full_name', '')).strip()
    phone = str(request.data.get('phone', '')).strip()
    email = str(request.data.get('email', '')).strip()
    school = str(request.data.get('school', '')).strip()
    level = str(request.data.get('level', '')).strip()
    raw_age = request.data.get('age', '')
    try:
        age = int(raw_age) if raw_age not in ('', None) else None
    except (ValueError, TypeError):
        return Response({'error': 'Enter a valid age.'}, status=400)
    if age is not None and (isinstance(raw_age, bool) or not 1 <= age <= 120):
        return Response({'error': 'Enter an age between 1 and 120.'}, status=400)
    if not username or len(username)>150 or not name or len(name)>120 or not phone.isascii() or not phone.isdigit() or len(phone)!=10 or len(email)>254 or len(school)>200 or len(level)>80:
        return Response({'error':'Enter a username, name, and a 10-digit phone number; check field lengths.'}, status=400)
    try:
        validate_password(password, User(username=username, email=email))
        if email:
            from django.core.validators import validate_email
            validate_email(email)
        with transaction.atomic():
            user = User.objects.create_user(username=username, email=email, password=password)
            Profile.objects.create(user=user, full_name=name, phone=phone, school=school, level=level, age=age)
    except ValidationError as e:
        return Response({'error': ' '.join(e.messages)}, status=400)
    except IntegrityError:
        return Response({'error':'That username is not available.'}, status=400)
    return Response({'created': True}, status=201)

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@csrf_protect
def sign_in(request):
    if not allow_auth_request(request, 'login'):
        return Response({'error': 'Too many attempts. Please try again later.'}, status=429)
    user = authenticate(request, username=request.data.get('username',''), password=request.data.get('password',''))
    if user is None or (not user.is_staff and not hasattr(user, 'profile')):
        return Response({'error':'Incorrect username or password.'}, status=400)
    if user.is_staff:
        return Response({'error':'This is an administrator account. Sign in at /admin/ to open Mission Control.'}, status=403)
    login(request, user)
    return Response({'user': details(user), 'csrfToken': get_token(request)})

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@csrf_protect
def request_recovery(request):
    if not allow_auth_request(request, 'recovery'):
        return Response({'error': 'Too many attempts. Please try again later.'}, status=429)
    username = str(request.data.get('username', '')).strip()[:150]
    user = User.objects.filter(username=username, is_active=True).first()
    profile = getattr(user, 'profile', None) if user else None
    if user and settings.SCOPE_PUBLIC_ORIGIN:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        link = f'{settings.SCOPE_PUBLIC_ORIGIN}/reset/{uid}/{token}'
        sent_sms = send_recovery_sms(profile.phone if profile else '', link)
        if not sent_sms and user.email and settings.SCOPE_MAIL_ENABLED:
            try:
                sender = formataddr(('SCOPE', parseaddr(settings.DEFAULT_FROM_EMAIL)[1]))
                minutes = settings.PASSWORD_RESET_TIMEOUT // 60
                body = f'Hi {user.username},\n\nReset the password for your SCOPE account: {user.username}\n\nUse this link to choose a new password: {link}\n\nThis link expires in {minutes} minutes and can be used once.\nIf you did not request this, ignore this message. Your password has not changed.\n\nSCOPE · Know your potential'
                html = format_html('<div style="font-family:Arial,sans-serif;color:#111;max-width:520px;margin:auto;border:2px solid #111"><div style="background:#ffe500;padding:24px;font-weight:bold;font-size:26px">SCOPE</div><div style="padding:24px"><h1 style="font-size:24px">Reset your password</h1><p>Hi {},</p><p>You requested a password reset for your SCOPE account <strong>{}</strong>.</p><p style="margin:28px 0"><a href="{}" style="display:inline-block;background:#3157ff;color:white;padding:14px 20px;text-decoration:none;font-weight:bold">Choose a new password →</a></p><p>This link expires in {} minutes and works once.</p><p>If you did not request this, ignore this message. Your password has not changed.</p><p style="font-size:12px;color:#555">Button not opening? Copy this link into your browser:<br><a href="{}">{}</a></p></div></div>', user.username, user.username, link, minutes, link, link)
                accepted = send_mail('Reset your SCOPE password', body, sender, [user.email], fail_silently=False, html_message=html)
                if accepted != 1:
                    logger.warning('Password recovery email provider did not accept a message')
            except Exception:
                logger.exception('Password recovery email could not be sent')
    return Response({'message': 'If recovery is available, instructions will be sent by SMS or to the account email.'})

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
@csrf_protect
def complete_recovery(request):
    if not allow_auth_request(request, 'recovery-confirm'):
        return Response({'error': 'Too many attempts. Please try again later.'}, status=429)
    with transaction.atomic():
        try:
            user = User.objects.select_for_update().get(pk=force_str(urlsafe_base64_decode(str(request.data.get('uid', '')))))
        except (TypeError, ValueError, OverflowError, User.DoesNotExist, ValidationError):
            return Response({'error': 'This reset link is invalid, expired, or already used.', 'code': 'invalid_reset_link'}, status=400)
        if not user.is_active or not default_token_generator.check_token(user, str(request.data.get('token', ''))):
            return Response({'error': 'This reset link is invalid, expired, or already used.', 'code': 'invalid_reset_link'}, status=400)
        password = str(request.data.get('password', ''))
        try:
            validate_password(password, user)
        except ValidationError as error:
            return Response({'error': ' '.join(error.messages)}, status=400)
        user.set_password(password)
        user.save(update_fields=['password'])
    return Response({'ok': True})

@api_view(['POST'])
def sign_out(request):
    logout(request)
    return Response({'ok': True, 'csrfToken': get_token(request)})

@api_view(['POST'])
@permission_classes([StudentAccount])
def update_profile(request):
    profile = getattr(request.user, 'profile', None)
    if profile is None:
        return Response({'error': 'A student profile is required.'}, status=403)
    level = str(request.data.get('level', '')).strip()
    school = str(request.data.get('school', '')).strip()
    raw_age = request.data.get('age', '')
    try:
        age = int(raw_age) if raw_age not in ('', None) else None
    except (ValueError, TypeError):
        return Response({'error': 'Enter a valid age.'}, status=400)
    if isinstance(raw_age, bool) or (age is not None and not 1 <= age <= 120) or len(level) > 80 or len(school) > 200:
        return Response({'error': 'Check the age, level, and school values.'}, status=400)
    profile.age, profile.level, profile.school = age, level, school
    profile.save(update_fields=['age', 'level', 'school'])
    return Response({'user': details(request.user)})

@api_view(['GET'])
@permission_classes([StudentAccount])
def catalog(request):
    now = timezone.now()
    activities = visible_activities(request.user).order_by('-created_at')
    data = []
    for a in activities:
        available = (a.opens_at is None or a.opens_at <= now) and (a.closes_at is None or now < a.closes_at)
        attempt = Attempt.objects.filter(student=request.user, activity=a).first()
        data.append({'id':a.pk, 'title':a.title, 'description':a.description, 'kind':a.kind, 'level':a.suggested_level, 'institution':a.institution, 'opens_at':a.opens_at, 'closes_at':a.closes_at, 'duration_minutes':a.duration_minutes, 'available':available, 'attempt_id':attempt.pk if attempt else None, 'submitted':bool(attempt and attempt.submitted_at)})
    return Response(data)

@api_view(['POST'])
@permission_classes([StudentAccount])
def start(request, activity_id):
    if not hasattr(request.user, 'profile'):
        return Response({'error':'A student profile is required.'}, status=403)
    finalize_expired_attempts(request.user)
    now = timezone.now()
    a = visible_activities(request.user).filter(pk=activity_id).first()
    if not a or (a.opens_at and now < a.opens_at) or (a.closes_at and now >= a.closes_at):
        return Response({'error':'Activity is not currently available.'}, status=404)
    if not a.questions.exists():
        return Response({'error':'This activity is not ready yet.'}, status=409)
    with transaction.atomic():
        a = Activity.objects.select_for_update().get(pk=a.pk)
        now = timezone.now()
        if not a.published or a.hidden or (a.opens_at and now < a.opens_at) or (a.closes_at and now >= a.closes_at) or not a.questions.exists():
            return Response({'error':'Activity is not currently available.'}, status=409)
        attempt, _ = Attempt.objects.get_or_create(student=request.user, activity=a, defaults={'school_snapshot':request.user.profile.school, 'level_snapshot':request.user.profile.level})
    if attempt.submitted_at:
        return Response({'error':'You have already submitted this activity.'}, status=409)
    return Response({'attempt_id':attempt.pk, 'title':a.title, 'started_at':attempt.started_at, 'duration_minutes':a.duration_minutes, 'closes_at':a.closes_at, 'saved_answers':{str(d.question_id):d.choice for d in attempt.draft_answers.all()}, 'questions':[{'id':q.id,'prompt':q.prompt,'choices':q.choices} for q in a.questions.all()]})

@api_view(['POST'])
@permission_classes([StudentAccount])
def save_draft(request, attempt_id):
    from datetime import timedelta
    with transaction.atomic():
        attempt = Attempt.objects.select_for_update().select_related('activity').filter(pk=attempt_id, student=request.user).first()
        if not attempt:
            return Response({'error':'Attempt not found.'}, status=404)
        now = timezone.now()
        if attempt.submitted_at or (attempt.activity.closes_at and now >= attempt.activity.closes_at) or now >= attempt.started_at + timedelta(minutes=attempt.activity.duration_minutes):
            return Response({'error':'The submission deadline has passed.'}, status=409)
        qid = request.data.get('question_id')
        value = request.data.get('choice')
        if type(qid) is not int or type(value) is not int:
            return Response({'error':'Invalid answer.'}, status=400)
        question = Question.objects.filter(pk=qid, activity=attempt.activity).first()
        if question is None or value < 0 or value >= len(question.choices):
            return Response({'error':'Invalid answer.'}, status=400)
        DraftAnswer.objects.update_or_create(attempt=attempt, question=question, defaults={'choice':value})
    return Response({'saved': True})

@api_view(['POST'])
@permission_classes([StudentAccount])
def submit(request, attempt_id):
    finalize_expired_attempts(request.user)
    with transaction.atomic():
        # Serialize awards for multiple simultaneous challenge submissions.
        User.objects.select_for_update().get(pk=request.user.pk)
        attempt = Attempt.objects.select_for_update().select_related('activity').filter(pk=attempt_id, student=request.user).first()
        if not attempt:
            return Response({'error':'Attempt not found.'}, status=404)
        a = attempt.activity
        if attempt.submitted_at:
            return Response({'error':'Already submitted.'}, status=409)
        now = timezone.now()
        from datetime import timedelta
        if (a.closes_at and now >= a.closes_at) or now >= attempt.started_at + timedelta(minutes=a.duration_minutes):
            return Response({'error':'The submission deadline has passed.'}, status=409)
        raw = request.data.get('answers')
        if not isinstance(raw, dict):
            return Response({'error':'Answers must be supplied.'}, status=400)
        questions = list(a.questions.all())
        prepared = []
        for q in questions:
            value = raw.get(str(q.pk))
            if value is None:
                continue
            if type(value) is not int or value < 0 or value >= len(q.choices):
                return Response({'error':'Invalid answer.'}, status=400)
            prepared.append((q, value))
        if not prepared:
            return Response({'error':'Choose at least one answer.'}, status=400)
        if a.kind == Activity.CHALLENGE and len(prepared) != len(questions):
            return Response({'error':'Answer all challenge questions.'}, status=400)
        for q,value in prepared:
            Answer.objects.create(attempt=attempt, question=q, choice=value)
        attempt.score = sum(q.correct_choice == value for q,value in prepared if q.correct_choice is not None)
        attempt.total = sum(q.correct_choice is not None for q in questions)
        attempt.submitted_at = now
        attempt.save(update_fields=['score','total','submitted_at'])
        PointsEntry.objects.create(attempt=attempt, student=request.user, kind='participation', amount=a.participation_points)
        if attempt.score and a.correct_points:
            PointsEntry.objects.create(attempt=attempt, student=request.user, kind='correct', amount=attempt.score*a.correct_points)
        apple_earned = award_apple_if_complete(request.user, now) if a.kind == Activity.CHALLENGE else False
    return Response({'submitted':True, 'apple_earned':apple_earned, 'result_available':not a.reveal_at or now >= a.reveal_at})

@api_view(['GET'])
@permission_classes([StudentAccount])
def history(request):
    finalize_expired_attempts(request.user)
    now=timezone.now()
    result=[]
    for a in Attempt.objects.filter(student=request.user, submitted_at__isnull=False).select_related('activity').order_by('-submitted_at'):
        released = not a.activity.reveal_at or now >= a.activity.reveal_at
        result.append({'id':a.id, 'title':a.activity.title, 'kind':a.activity.kind, 'submitted_at':a.submitted_at, 'result_available':released, 'score':a.score if released else None, 'total':a.total if released else None})
    return Response(result)

@api_view(['GET'])
@permission_classes([StudentAccount])
def points_history(request):
    """Return the signed-in student's visible points ledger for their portal."""
    now = timezone.now()
    visible = Q(kind='participation') | Q(attempt__activity__reveal_at__isnull=True) | Q(attempt__activity__reveal_at__lte=now)
    entries = PointsEntry.objects.filter(student=request.user).filter(visible).select_related('attempt__activity').order_by('-created_at')[:40]
    return Response([{
        'id': entry.pk,
        'activity': entry.attempt.activity.title,
        'kind': entry.kind,
        'amount': entry.amount,
        'created_at': entry.created_at,
    } for entry in entries])

@api_view(['GET'])
@permission_classes([StudentAccount])
def result_detail(request, attempt_id):
    attempt = Attempt.objects.filter(pk=attempt_id, student=request.user, submitted_at__isnull=False).select_related('activity').first()
    if not attempt:
        return Response({'error':'Result not found.'}, status=404)
    if attempt.activity.reveal_at and timezone.now() < attempt.activity.reveal_at:
        return Response({'error':'This result has not been released yet.'}, status=403)
    selected = {answer.question_id: answer.choice for answer in attempt.answers.all()}
    return Response({'title': attempt.activity.title, 'score': attempt.score, 'total': attempt.total,
        'submitted_at': attempt.submitted_at, 'questions': [
            {'prompt': q.prompt, 'choices': q.choices, 'selected_choice': selected.get(q.pk),
             'correct_choice': q.correct_choice, 'explanation': q.explanation}
            for q in attempt.activity.questions.all()]})

@api_view(['GET'])
@permission_classes([permissions.IsAdminUser])
def admin_report(request):
    results = Attempt.objects.select_related('student__profile', 'activity').order_by('-started_at')
    for param, field in [('activity', 'activity_id'), ('school', 'school_snapshot__icontains'),
                         ('level', 'level_snapshot__icontains'), ('institution', 'activity__institution__icontains')]:
        value = request.query_params.get(param, '').strip()
        if value:
            if param == 'activity' and not value.isdigit():
                return Response({'error': 'Invalid activity.'}, status=400)
            results = results.filter(**{field: value})
    state = request.query_params.get('state', '')
    if state in ('completed', 'in_progress'):
        results = results.filter(submitted_at__isnull=(state == 'in_progress'))
    total = results.count()
    completed = results.filter(submitted_at__isnull=False).count()
    rows = [{'id': a.id, 'name': a.student.profile.full_name, 'username': a.student.username,
             'title': a.activity.title, 'institution': a.activity.institution, 'school': a.school_snapshot,
             'level': a.level_snapshot, 'status': 'Completed' if a.submitted_at else 'In progress',
             'score': a.score, 'total': a.total, 'submitted_at': a.submitted_at}
            for a in results[:100]]
    return Response({'count': total, 'completed': completed, 'in_progress': total-completed,
                     'results': rows, 'truncated': total > 100,
                     'activities': list(Activity.objects.order_by('title').values('id', 'title'))})
