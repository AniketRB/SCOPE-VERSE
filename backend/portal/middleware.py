from datetime import timedelta
from django.http import HttpResponse

class AdminLoginThrottle:
    """Limit staff login attempts separately by source and account."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'POST' and request.path == '/django-admin/login/':
            from .views import allow_attempt
            ip = request.META.get('REMOTE_ADDR', 'unknown')
            username = request.POST.get('username', '').strip()[:150]
            ip_ok = allow_attempt('admin-ip', ip, 30, timedelta(minutes=15))
            user_ok = allow_attempt('admin-user', username, 8, timedelta(minutes=15))
            if not ip_ok or not user_ok:
                return HttpResponse('Too many sign-in attempts. Please try again later.', status=429)
        return self.get_response(request)
