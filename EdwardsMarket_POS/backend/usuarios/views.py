from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .serializers import LoginSerializer, UsuarioSerializer


class LoginView(TokenObtainPairView):
    """Devuelve los tokens JWT y los datos del usuario (incluido su rol)."""
    serializer_class = LoginSerializer


class PerfilView(APIView):
    def get(self, request):
        return Response(UsuarioSerializer(request.user).data)
