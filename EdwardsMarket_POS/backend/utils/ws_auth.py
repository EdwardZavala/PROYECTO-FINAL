from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ObjectDoesNotExist
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken


@database_sync_to_async
def _usuario_desde_token(token):
    try:
        datos = AccessToken(token)  # valida firma y expiración
        return get_user_model().objects.get(pk=datos["user_id"], is_active=True)
    except (TokenError, InvalidToken, KeyError, ObjectDoesNotExist):
        return AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    """Autentica el WebSocket con el mismo JWT de la API: ws://host/ws/...?token=<access>
    (el navegador no permite enviar cabeceras personalizadas en un WebSocket)."""

    async def __call__(self, scope, receive, send):
        consulta = parse_qs(scope.get("query_string", b"").decode())
        token = (consulta.get("token") or [None])[0]
        scope["user"] = await _usuario_desde_token(token) if token else AnonymousUser()
        return await super().__call__(scope, receive, send)
