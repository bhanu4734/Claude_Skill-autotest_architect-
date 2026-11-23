from django.urls import include, path
from rest_framework.routers import DefaultRouter

from hr import views as hr_views
from finance.views import InvoiceListView, approve_invoice

router = DefaultRouter()
router.register(r"hr/departments", hr_views.DepartmentViewSet)

urlpatterns = [
    path("api/hr/employees/", hr_views.EmployeeListView, name="employee-list"),
    path("api/finance/invoices/", InvoiceListView, name="invoice-list"),
    path("api/finance/invoices/<int:pk>/approve/", approve_invoice, name="invoice-approve"),
    path("api/", include(router.urls)),
]
