"""Small template helpers shared by every app's templates."""
from django import template

register = template.Library()


@register.filter
def bs(field):
    """Render a bound form field's widget with the right Bootstrap 5 classes."""
    widget_type = getattr(field, 'widget_type', '')
    if widget_type in {'checkbox'}:
        css = 'form-check-input'
    elif widget_type in {'select', 'selectmultiple', 'nullbooleanselect'}:
        css = 'form-select'
    else:
        css = 'form-control'
    if field.errors:
        css += ' is-invalid'
    existing = field.field.widget.attrs.get('class', '')
    return field.as_widget(attrs={'class': f'{existing} {css}'.strip()})


@register.simple_tag(takes_context=True)
def query_with(context, **kwargs):
    """Return the current query string with some keys replaced (for pagination/filters)."""
    request = context['request']
    params = request.GET.copy()
    for key, value in kwargs.items():
        if value in (None, ''):
            params.pop(key, None)
        else:
            params[key] = value
    encoded = params.urlencode()
    return f'?{encoded}' if encoded else '?'


@register.filter
def split_csv(value):
    return [v.strip() for v in (value or '').split(',') if v.strip()]


@register.filter
def hue(value):
    """A stable colour hue (0-359) for a username, used by initials avatars."""
    return sum(ord(c) * (i + 1) for i, c in enumerate(str(value))) % 360


@register.filter
def percent(value):
    try:
        return max(0, min(100, round(float(value) * 100)))
    except (TypeError, ValueError):
        return 0
