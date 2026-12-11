"""Small presentation helpers shared by the templates."""

from django import template
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from catalog import permissions
from catalog.models import Task

register = template.Library()

PRIORITY_STYLE = {
    Task.Priority.URGENT: ("badge-red", "↑↑"),
    Task.Priority.HIGH: ("badge-amber", "↑"),
    Task.Priority.NORMAL: ("badge-slate", "–"),
    Task.Priority.LOW: ("badge-sky", "↓"),
}
STATUS_STYLE = {
    Task.Status.TODO: "badge-slate",
    Task.Status.IN_PROGRESS: "badge-sky",
    Task.Status.REVIEW: "badge-amber",
    Task.Status.DONE: "badge-green",
}


@register.simple_tag
def priority_badge(task):
    style, arrow = PRIORITY_STYLE[task.priority]
    return format_html(
        '<span class="badge {}" title="Priority"><span aria-hidden="true">{}</span> {}</span>',
        style,
        arrow,
        task.get_priority_display(),
    )


@register.simple_tag
def status_badge(task):
    return format_html(
        '<span class="badge {}"><span class="dot dot-{}"></span>{}</span>',
        STATUS_STYLE[task.status],
        task.status,
        task.get_status_display(),
    )


@register.simple_tag
def label_badge(label):
    return format_html('<span class="badge badge-{}">{}</span>', label.color, label.name)


@register.simple_tag
def deadline_badge(task):
    """Due date with urgency: overdue (red), due within 2 days (amber)."""
    days = (task.deadline - timezone.localdate()).days
    if task.is_completed:
        style, text = "badge-slate", task.deadline.strftime("%d %b")
    elif days < 0:
        style, text = "badge-red", f"{-days}d overdue"
    elif days == 0:
        style, text = "badge-amber", "Due today"
    elif days <= 2:
        style, text = "badge-amber", f"In {days}d"
    else:
        style, text = "badge-slate", task.deadline.strftime("%d %b")
    return format_html(
        '<time class="badge {}" datetime="{}" title="Deadline {}">{}</time>',
        style,
        task.deadline.isoformat(),
        task.deadline.strftime("%Y-%m-%d"),
        text,
    )


@register.filter
def can_edit(user, task):
    return permissions.can_edit_task(user, task)


@register.filter
def can_delete(user, task):
    return permissions.can_delete_task(user, task)


@register.filter
def can_edit_project(user, project):
    return permissions.can_edit_project(user, project)


@register.filter
def can_delete_attachment(user, attachment):
    return permissions.can_delete_attachment(user, attachment)


@register.simple_tag(takes_context=True)
def query(context, **changes):
    """The current query string with some parameters replaced (pagination, sorting)."""
    params = context["request"].GET.copy()
    for key, value in changes.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"


@register.filter
def filesize(size):
    for unit in ("B", "KB", "MB"):
        if size < 1024 or unit == "MB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} MB"


@register.filter
def percent(part, whole):
    return round(100 * part / whole) if whole else 0


@register.simple_tag(takes_context=True)
def nav_current(context, *url_names):
    """aria-current="page" on the navigation link of the current section."""
    match = getattr(context.get("request"), "resolver_match", None)
    if match and match.url_name in url_names:
        return mark_safe('aria-current="page"')
    return ""


@register.simple_tag
def activity_lines(activity):
    """Human-readable lines for one activity log entry."""
    changes = activity.changes or {}
    verb = activity.verb
    if verb == "commented":
        return [f"“{changes.get('text', '')}”"]
    if verb in ("attached", "detached"):
        return [changes.get("name", "")]
    lines = []
    for field, change in changes.items():
        if change is None:
            lines.append(f"changed the {field}")
        elif isinstance(change, dict):
            if change.get("added"):
                lines.append(f"added {', '.join(change['added'])} to {field}")
            if change.get("removed"):
                lines.append(f"removed {', '.join(change['removed'])} from {field}")
        else:
            old, new = change
            lines.append(f"{field}: {old} → {new}")
    return lines


_TINT = "bg-{0}-100 text-{0}-700 dark:bg-{0}-500/15 dark:text-{0}-300"
# Full class names spelled out, so Tailwind finds them when scanning this file:
# bg-brand-100 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300
# bg-sky-100 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300
# bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300
# bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300
# bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300
ACTIVITY_ICON = {
    "created": ("sparkles", _TINT.format("brand")),
    "updated": ("pencil", "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300"),
    "moved": ("arrow-right", _TINT.format("sky")),
    "commented": ("message", _TINT.format("amber")),
    "attached": ("paperclip", _TINT.format("emerald")),
    "detached": ("trash", _TINT.format("red")),
}


@register.simple_tag
def activity_style(activity):
    return ACTIVITY_ICON.get(activity.verb, ACTIVITY_ICON["updated"])


@register.filter
def slice_at(values, index):
    """values[index] in templates (table views of chart data)."""
    try:
        return values[int(index)]
    except (IndexError, TypeError, ValueError):
        return ""
