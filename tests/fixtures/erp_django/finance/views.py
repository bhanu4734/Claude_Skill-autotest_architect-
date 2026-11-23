from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from .models import Invoice


def InvoiceListView(request):
    return JsonResponse(list(Invoice.objects.values()), safe=False)


@login_required
def approve_invoice(request, pk):
    invoice = Invoice.objects.get(pk=pk)
    if invoice.amount <= 0:
        raise ValueError("Invoice amount must be positive")
    invoice.status = "APPROVED"
    invoice.save()
    return JsonResponse({"status": invoice.status})
