from django.db import models


class Customer(models.Model):
    name = models.CharField(max_length=120)
    credit_limit = models.IntegerField(default=0)
