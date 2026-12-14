import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_asgi_app = get_asgi_application()  # inicializa Django antes de importar lo demás

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402
from django.conf import settings  # noqa: E402

from inventario.routing import websocket_urlpatterns  # noqa: E402
from utils.ws_auth import JWTAuthMiddleware  # noqa: E402

_websocket = JWTAuthMiddleware(URLRouter(websocket_urlpatterns))
if not settings.DEBUG:
    _websocket = AllowedHostsOriginValidator(_websocket)  # en producción solo orígenes permitidos

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": _websocket,
})
