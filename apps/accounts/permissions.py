from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import UserRole


def _is_authenticated_user(user) -> bool:
    return bool(user and user.is_authenticated and getattr(user, 'is_active', False))


class IsAdminRole(BasePermission):
    message = 'Admin role is required for this action.'

    def has_permission(self, request, view):
        user = request.user
        return _is_authenticated_user(user) and (
            user.is_superuser or getattr(user, 'role', None) == UserRole.ADMIN
        )


class IsEditorOrAdmin(BasePermission):
    message = 'Editor or Admin role is required for this action.'

    def has_permission(self, request, view):
        user = request.user
        return _is_authenticated_user(user) and (
            user.is_superuser
            or getattr(user, 'role', None) in (UserRole.ADMIN, UserRole.EDITOR)
        )


class IsViewerOrAbove(BasePermission):
    message = 'Authentication is required.'

    def has_permission(self, request, view):
        user = request.user
        return _is_authenticated_user(user) and (
            user.is_superuser
            or getattr(user, 'role', None)
            in (UserRole.ADMIN, UserRole.EDITOR, UserRole.VIEWER)
        )


class PublicReadEditorWrite(BasePermission):
    message = 'Editor or Admin role is required to modify this resource.'

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return IsEditorOrAdmin().has_permission(request, view)


class PublicReadAdminWrite(BasePermission):
    message = 'Admin role is required to modify this resource.'

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return IsAdminRole().has_permission(request, view)


class ViewerReadEditorWrite(BasePermission):
    message = 'Editor or Admin role is required to modify this resource.'

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return IsViewerOrAbove().has_permission(request, view)
        return IsEditorOrAdmin().has_permission(request, view)
