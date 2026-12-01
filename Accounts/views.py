from rest_framework.decorators import api_view
from rest_framework.response import Response
from .serializers import CompteSerializer
from rest_framework import status

@api_view(["POST"]) #cette vue n'accepte que les post
def authentification(request):
    serializer= CompteSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors,status=status.HTTP_400_BAD_REQUEST)