"""Role-based access control decorators."""
from functools import wraps
from flask import abort
from flask_login import current_user


def role_required(*roles):
    """Restrict access to specified roles."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def association_access_required(f):
    """Ensure user can only access their own association's data.

    Expects 'association_id' in kwargs or the route.
    bank_admin can access any association.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            abort(401)
        if current_user.role == 'bank_admin':
            return f(*args, **kwargs)
        assoc_id = kwargs.get('association_id') or kwargs.get('id')
        if assoc_id and current_user.association_id != int(assoc_id):
            abort(403)
        return f(*args, **kwargs)
    return decorated_function
