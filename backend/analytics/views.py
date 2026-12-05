from rest_framework.response import Response
from rest_framework.views import APIView

from . import services


class DashboardView(APIView):
    def get(self, request):
        weeks = request.query_params.get("weeks", "8")
        weeks = int(weeks) if weeks.isdigit() and 1 <= int(weeks) <= 26 else 8
        return Response(services.dashboard(request.user, weeks=weeks))
