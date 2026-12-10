from .models import AuditLog


def record_audit(action, *, request=None, barbershop=None, actor=None, details=None):
    if request is not None and actor is None:
        candidate = getattr(request, "user", None)
        if candidate is not None and getattr(candidate, "is_authenticated", False):
            actor = candidate
    ip_address = request.META.get("REMOTE_ADDR") if request is not None else None
    return AuditLog.objects.create(
        action=action,
        ip_address=ip_address,
        barbershop=barbershop,
        actor=actor,
        details=details or {},
    )
