from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Avg, Count, Exists, F, OuterRef, Subquery, Sum, Q
from django.db.models.functions import TruncDate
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
from decimal import Decimal, ROUND_HALF_UP
from django.http import FileResponse, Http404, HttpResponseRedirect, JsonResponse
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

def profile_directory_redirect(request):
    """Keep the old Django profile URL pointing to the SCOPE learner directory."""
    destination = '/manage/profiles'
    if settings.DEBUG:
        destination = settings.SCOPE_FRONTEND_DEV_ORIGIN + destination
    return HttpResponseRedirect(destination)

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

def _momentum_configuration():
    """Read and validate all Momentum policy values from central Django settings."""
    config = settings.SCOPE_MOMENTUM_CONFIG
    try:
        effort_half_saturation = Decimal(str(config['effort_half_saturation']))
        window_size = int(config['velocity_window_size'])
        high_threshold = int(config['high_threshold'])
        steady_threshold = int(config['steady_threshold'])
        zero_threshold = int(config['zero_threshold'])
        at_risk_warning_hours = int(config['at_risk_warning_hours'])
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise ImproperlyConfigured('SCOPE_MOMENTUM_CONFIG contains an invalid or missing value.') from exc
    if (not effort_half_saturation.is_finite() or effort_half_saturation <= 0 or window_size < 1
            or not 0 <= zero_threshold < steady_threshold < high_threshold <= 100
            or at_risk_warning_hours < 0):
        raise ImproperlyConfigured('SCOPE_MOMENTUM_CONFIG values are outside their supported ranges.')
    return {
        'effort_half_saturation': effort_half_saturation,
        'velocity_window_size': window_size,
        'high_threshold': high_threshold,
        'steady_threshold': steady_threshold,
        'zero_threshold': zero_threshold,
        'at_risk_warning_hours': at_risk_warning_hours,
    }

def _effort_factor(effort_count, effort_half_saturation):
    if effort_count <= 0:
        return Decimal(0)
    effort = Decimal(effort_count)
    return effort / (effort + effort_half_saturation)

def _momentum_index(effort_count, recent_completed, recent_resolved, effort_half_saturation):
    """Calculate the rounded index with Decimal so large counts never overflow float conversion."""
    if effort_count <= 0 or recent_resolved <= 0:
        return 0
    effort_factor = _effort_factor(effort_count, effort_half_saturation)
    velocity = Decimal(recent_completed) / Decimal(recent_resolved)
    return int((Decimal(100) * effort_factor * velocity).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def _momentum_state(index, config):
    if index >= config['high_threshold']:
        return 'HIGH'
    if index >= config['steady_threshold']:
        return 'STEADY'
    if index > config['zero_threshold']:
        return 'LOW'
    return 'ZERO'

def _momentum_trend(current_index, previous_index):
    if current_index > previous_index:
        return 'RISING'
    if current_index < previous_index:
        return 'DECLINING'
    return 'STABLE'

def _empty_momentum_profile(config):
    return {
        'momentum_index': 0,
        'effort_count': 0,
        'effort_factor': 0.0,
        'participation_velocity': 0.0,
        'recent_completed': 0,
        'recent_resolved': 0,
        'velocity_window_size': config['velocity_window_size'],
        'state': 'ZERO',
        'trend': 'STABLE',
        'trend_updated_at': None,
        'current_streak': 0,
        'longest_streak': 0,
        'total_completed': 0,
        'at_risk': False,
        'next_deadline': None,
    }

def momentum_profile(user):
    """Build an isolated, current Momentum snapshot from this student's challenge history."""
    config = _momentum_configuration()
    if user.is_staff or not getattr(user, 'is_authenticated', False) or not hasattr(user, 'profile'):
        return _empty_momentum_profile(config)

    # Resolve expired attempts before deriving completed/missed opportunity outcomes.
    finalize_expired_attempts(user)
    now = timezone.now()
    with transaction.atomic():
        # Challenge submission takes the same user-row lock. Holding it for the
        # profile snapshot prevents concurrent submissions from mixing query states.
        User.objects.select_for_update().only('pk').get(pk=user.pk)
        eligible = visible_activities(user).filter(
            kind=Activity.CHALLENGE,
            opens_at__lte=now,
            closes_at__gt=user.date_joined,
        )
        valid_attempts = Attempt.objects.filter(
            student=user,
            activity_id=OuterRef('pk'),
            submitted_at__isnull=False,
            answers__isnull=False,
        )
        annotated = eligible.annotate(
            _is_completed=Exists(valid_attempts),
            _completed_at=Subquery(valid_attempts.order_by('-submitted_at').values('submitted_at')[:1]),
        )

        # The aggregate counts each eligible Activity once; the unique
        # (activity, student) constraint and Exists avoid answer-join duplicates.
        effort_count = annotated.filter(_is_completed=True).count()
        resolved = annotated.filter(Q(_is_completed=True) | Q(closes_at__lte=now))
        window_size = config['velocity_window_size']
        recent_events = list(
            resolved.order_by('-closes_at', '-pk')
            .values('closes_at', '_is_completed', '_completed_at')[:window_size + 1]
        )
        current_window = recent_events[:window_size]
        recent_resolved = len(current_window)
        recent_completed = sum(bool(event['_is_completed']) for event in current_window)
        current_velocity = (Decimal(recent_completed) / Decimal(recent_resolved)) if recent_resolved else Decimal(0)
        index = _momentum_index(
            effort_count, recent_completed, recent_resolved, config['effort_half_saturation'],
        )

        # Longest streak is reconstructed from persisted opportunity outcomes.
        # iterator() keeps application memory bounded for long student histories.
        current_streak = 0
        longest_streak = 0
        for completed in resolved.order_by('closes_at', 'pk').values_list('_is_completed', flat=True).iterator():
            if completed:
                current_streak += 1
                longest_streak = max(longest_streak, current_streak)
            else:
                current_streak = 0

        trend = 'STABLE'
        trend_updated_at = None
        if recent_events:
            latest = recent_events[0]
            trend_updated_at = (latest['_completed_at'] if latest['_is_completed'] else latest['closes_at'])
            previous_window = recent_events[1:window_size + 1]
            previous_completed = sum(bool(event['_is_completed']) for event in previous_window)
            previous_resolved = len(previous_window)
            previous_effort = effort_count - int(bool(latest['_is_completed']))
            previous_index = _momentum_index(
                previous_effort, previous_completed, previous_resolved,
                config['effort_half_saturation'],
            )
            trend = _momentum_trend(index, previous_index)

        next_deadline = annotated.filter(
            closes_at__gt=now,
            _is_completed=False,
        ).order_by('closes_at', 'pk').values_list('closes_at', flat=True).first()
        at_risk = bool(
            next_deadline is not None
            and next_deadline <= now + timedelta(hours=config['at_risk_warning_hours'])
        )

        return {
            'momentum_index': index,
            'effort_count': effort_count,
            'effort_factor': float(_effort_factor(effort_count, config['effort_half_saturation'])),
            'participation_velocity': float(current_velocity),
            'recent_completed': recent_completed,
            'recent_resolved': recent_resolved,
            'velocity_window_size': window_size,
            'state': _momentum_state(index, config),
            'trend': trend,
            'trend_updated_at': trend_updated_at,
            'current_streak': current_streak,
            'longest_streak': longest_streak,
            'total_completed': effort_count,
            'at_risk': at_risk,
            'next_deadline': next_deadline,
        }

def details(user):
    p = getattr(user, 'profile', None)
    if p is None:
        profile = _empty_momentum_profile(_momentum_configuration())
        return {'username': user.username, 'full_name': user.get_full_name() or user.username, 'phone': '', 'email': user.email, 'school': '', 'level': '', 'momentum': 0, 'momentum_profile': profile, 'apples': 0, 'points': 0, 'is_staff': user.is_staff}
    profile = momentum_profile(user)
    legacy_momentum = challenge_momentum(user) if user.is_staff else profile['current_streak']
    return {'username': user.username, 'full_name': p.full_name, 'phone': p.phone, 'email': user.email, 'school': p.school, 'level': p.level, 'age': p.age, 'momentum': legacy_momentum, 'momentum_profile': profile, 'apples': AppleAward.objects.filter(student=user).count(), 'points': PointsEntry.objects.filter(Q(kind='participation') | Q(attempt__activity__reveal_at__isnull=True) | Q(attempt__activity__reveal_at__lte=timezone.now()), student=user).aggregate(total=Sum('amount'))['total'] or 0, 'is_staff': user.is_staff}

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
    rows = [{'id': a.id, 'activity_id': a.activity_id, 'name': a.student.profile.full_name, 'username': a.student.username,
             'title': a.activity.title, 'institution': a.activity.institution, 'school': a.school_snapshot,
             'level': a.level_snapshot, 'status': 'Completed' if a.submitted_at else 'In progress',
             'score': a.score, 'total': a.total, 'submitted_at': a.submitted_at}
            for a in results[:100]]

    # The dashboard reads the actual student, group, activity and award records.
    # Keep its overview independent from the optional filters applied to the table.
    from django.contrib.auth.models import Group
    now = timezone.now()
    students = User.objects.filter(is_staff=False, is_superuser=False, profile__isnull=False)
    visible_points = Q(point_entries__kind='participation') | Q(point_entries__attempt__activity__reveal_at__isnull=True) | Q(point_entries__attempt__activity__reveal_at__lte=now)
    leaderboard = students.select_related('profile').prefetch_related('groups').annotate(
        points_total=Sum('point_entries__amount', filter=visible_points)
    ).order_by('-points_total', 'profile__full_name')[:40]
    leaderboard_rows = [{
        'name': user.profile.full_name,
        'username': user.username,
        'school': user.profile.school,
        'points': user.points_total or 0,
        'groups': [group.name for group in user.groups.all()],
    } for user in leaderboard]

    today = timezone.localdate()
    first_day = today - timedelta(days=13)
    attempt_days = Attempt.objects.filter(submitted_at__date__gte=first_day, submitted_at__date__lte=today).annotate(
        day=TruncDate('submitted_at')
    ).values('day').annotate(value=Count('id')).order_by('day')
    point_days = PointsEntry.objects.filter(created_at__date__gte=first_day, created_at__date__lte=today).annotate(
        day=TruncDate('created_at')
    ).values('day').annotate(value=Sum('amount')).order_by('day')
    attempt_lookup = {row['day']: row['value'] for row in attempt_days}
    points_lookup = {row['day']: row['value'] for row in point_days}
    activity_breakdown = list(Activity.objects.annotate(attempt_count=Count('attempts')).order_by('-attempt_count', 'title').values(
        'id', 'title', 'kind', 'attempt_count'
    )[:8])
    group_breakdown = list(Group.objects.annotate(student_count=Count('user', filter=Q(
        user__is_staff=False, user__is_superuser=False, user__profile__isnull=False
    ))).order_by('-student_count', 'name').values('id', 'name', 'student_count'))
    score_totals = Attempt.objects.filter(submitted_at__isnull=False, total__gt=0).aggregate(
        average=Avg(F('score') * 100.0 / F('total'))
    )
    score_values = list(Attempt.objects.filter(submitted_at__isnull=False, total__gt=0).values_list('score', 'total'))
    score_bands = [
        {'label': label, 'value': sum(1 for score, possible in score_values if lower <= (score * 100 / possible) < upper)}
        for label, lower, upper in [('0-49%', 0, 50), ('50-74%', 50, 75), ('75-89%', 75, 90), ('90-100%', 90, 101)]
    ]
    overview = {
        'students': students.count(),
        'groups': Group.objects.count(),
        'activities': Activity.objects.count(),
        'attempts': Attempt.objects.count(),
        'completed': Attempt.objects.filter(submitted_at__isnull=False).count(),
        'points_awarded': PointsEntry.objects.aggregate(total=Sum('amount'))['total'] or 0,
        'average_score': round(score_totals['average'] or 0),
        'attempt_trend': [{'date': (first_day + timedelta(days=i)).isoformat(), 'value': attempt_lookup.get(first_day + timedelta(days=i), 0)} for i in range(14)],
        'points_trend': [{'date': (first_day + timedelta(days=i)).isoformat(), 'value': points_lookup.get(first_day + timedelta(days=i), 0)} for i in range(14)],
        'activity_breakdown': activity_breakdown,
        'groups_list': group_breakdown,
        'leaderboard': leaderboard_rows,
        'score_bands': score_bands,
    }
    return Response({'count': total, 'completed': completed, 'in_progress': total-completed,
                     'results': rows, 'truncated': total > 100,
                     'activities': list(Activity.objects.order_by('title').values('id', 'title')),
                     'overview': overview})

@api_view(['GET'])
@permission_classes([permissions.IsAdminUser])
def admin_profiles(request):
    """Return student roster data for the branded SCOPE admin directory."""
    now = timezone.now()
    visible_points = Q(kind='participation') | Q(attempt__activity__reveal_at__isnull=True) | Q(attempt__activity__reveal_at__lte=now)
    points_by_student = dict(PointsEntry.objects.filter(visible_points).values('student_id').annotate(
        total=Sum('amount')
    ).values_list('student_id', 'total'))
    profiles = Profile.objects.filter(user__is_staff=False, user__is_superuser=False).select_related(
        'user'
    ).prefetch_related('user__groups').order_by('full_name', 'user__username')
    return Response({
        'profiles': [{
            'id': profile.pk,
            'name': profile.full_name,
            'username': profile.user.username,
            'school': profile.school,
            'level': profile.level,
            'groups': [group.name for group in profile.user.groups.all()],
            'points': points_by_student.get(profile.user_id, 0) or 0,
        } for profile in profiles],
    })
