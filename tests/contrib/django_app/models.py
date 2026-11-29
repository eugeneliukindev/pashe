"""A model of the tests of pashe.contrib.django."""

from __future__ import annotations

from typing import override

from django.db import models


class Product(models.Model):
    name: models.CharField[str, str] = models.CharField(max_length=100)

    class Meta:
        app_label = "django_app"

    @override
    def __str__(self) -> str:
        return self.name
