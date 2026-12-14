"""Template tags for the JSON i18n layer.

Usage::

    {% load i18n_json %}
    {% t "auth.login.title" %}
    {% t "auth.password_change.too_short" min_length=8 %}
    {% t "app.name" as app_name %}
    {{ value|fmt_number:2 }}  {{ moment|fmt_date }}  {{ moment|fmt_datetime }}
"""

from django import template

from core.i18n import format_date, format_number, t

register = template.Library()


@register.simple_tag(name="t")
def t_tag(key, **params):
    return t(key, **params)


@register.filter
def fmt_number(value, decimals=2):
    return format_number(value, int(decimals))


@register.filter
def fmt_date(value):
    return format_date(value)


@register.filter
def fmt_datetime(value):
    return format_date(value, with_time=True)


@register.filter
def fmt_relative(value):
    from core.i18n import format_relative

    return format_relative(value)
