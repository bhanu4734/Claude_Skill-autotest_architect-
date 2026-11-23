from django.db import models


class Invoice(models.Model):
    STATUS_CHOICES = [("DRAFT", "Draft"), ("APPROVED", "Approved"), ("PAID", "Paid")]

    number = models.CharField(max_length=30, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, default="DRAFT")
    customer = models.ForeignKey("sales.Customer", on_delete=models.CASCADE)
