from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated


def rol_de(usuario):
    """Los superusuarios siempre se tratan como ADMIN."""
    if getattr(usuario, "is_superuser", False):
        return "ADMIN"
    return getattr(usuario, "rol", None)


def roles_permitidos(*roles):
    class RolPermitido(BasePermission):
        message = f"Acceso restringido a los roles: {', '.join(roles)}."

        def has_permission(self, request, view):
            usuario = request.user
            return bool(usuario and usuario.is_authenticated and rol_de(usuario) in roles)

    return RolPermitido


SoloAdmin = roles_permitidos("ADMIN")
AdminOSupervisor = roles_permitidos("ADMIN", "SUPERVISOR")


class LecturaTodosEscrituraRoles:
    """Mixin: cualquier usuario autenticado lee; solo ADMIN/SUPERVISOR modifican."""

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]
        return [AdminOSupervisor()]
