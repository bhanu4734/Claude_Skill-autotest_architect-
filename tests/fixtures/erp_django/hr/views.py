from rest_framework import viewsets
from rest_framework.decorators import api_view
from rest_framework.permissions import IsAuthenticated

from .models import Department


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.all()
    permission_classes = [IsAuthenticated]


@api_view(["GET", "POST"])
def EmployeeListView(request):
    if request.method == "POST" and not request.data.get("full_name"):
        raise ValueError("Employee full name is required")
    return None
