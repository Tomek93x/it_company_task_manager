"""Who may do what. One place for the rules, used by views, templates and the API.

Roles (Worker.role):
- admin: everything, including people, teams and dictionaries;
- team lead: projects and tasks of the teams they lead;
- member: tasks they are assigned to or created, new tasks in their team's projects.

Everyone signed in can see every project and task (one company, open by
default) and comment on any task.
"""


def is_admin(user):
    return user.is_authenticated and user.is_admin


def leads_team(user, team_id):
    if not user.is_authenticated or team_id is None:
        return False
    return user.is_lead and any(team.pk == team_id for team in led_teams(user))


def led_teams(user):
    """The teams a user leads, cached on the user object for the request."""
    if not hasattr(user, "_led_teams_cache"):
        user._led_teams_cache = list(user.led_teams.all()) if user.is_authenticated else []
    return user._led_teams_cache


def can_manage_people(user):
    """Workers, positions, task types, teams and labels."""
    return is_admin(user)


def can_create_project(user):
    return is_admin(user) or (user.is_authenticated and user.is_lead)


def can_edit_project(user, project):
    return is_admin(user) or leads_team(user, project.team_id)


def can_create_task(user, project=None):
    if is_admin(user):
        return True
    if not user.is_authenticated:
        return False
    if project is None:
        return user.is_lead
    return leads_team(user, project.team_id) or (
        project.team_id is not None and project.team_id == user.team_id
    )


def team_of(task):
    return task.project.team_id if task.project_id else None


def can_edit_task(user, task):
    if is_admin(user):
        return True
    if not user.is_authenticated:
        return False
    if leads_team(user, team_of(task)):
        return True
    if task.created_by_id == user.pk:
        return True
    return any(person.pk == user.pk for person in task.assignees.all())


def can_delete_task(user, task):
    return is_admin(user) or leads_team(user, team_of(task))


def can_delete_attachment(user, attachment):
    return attachment.uploaded_by_id == user.pk or can_delete_task(user, attachment.task)
