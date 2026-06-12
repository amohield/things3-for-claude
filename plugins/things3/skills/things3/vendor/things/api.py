"""
Module implementing the Things API.

The terms of the API aim to match those used in the Things app and
Things URL Scheme. In some specific cases we instead choose to use terms
that occur in the Things SQL database to closer reflect its underlying
data structures. Whenever that happens, we define the new term here.
"""

import os  # pylint: disable=C0412
import urllib.parse
from shlex import quote
from typing import Dict, List, Union

from things.database import Database


# --------------------------------------------------
# Core functions
# --------------------------------------------------


def tasks(uuid=None, include_items=False, **kwargs):  # noqa: C901
    """
    Read tasks into dicts.

    Note: "task" is a technical term used in the database to refer to a
    to-do, project, or heading. For details, check the "type"-parameter.

    Per default, only tasks marked as incomplete are included. If you
    want to include completed or canceled tasks in the result, check the
    "status"-parameter.

    Parameters
    ----------
    uuid : str or None, optional
        Any valid task uuid. If None, then return all tasks matched.

    include_items : bool, default False
        Include items contained within a task. These might include
        checklist items, headings, and to-dos.

    type : {'to-do', 'heading', 'project', None}, optional
        Only return a specific type of task:
        - `'to-do'`:    may have a checklist; may be in an area and have tags.
        - `'project'`:  may have to-dos and headings; may be in an area and
                        have tags.
        - `'heading'`:  part of a project; groups tasks.
        - `None` (default): return all types of tasks.

    status : {'incomplete', 'completed', 'canceled', None}, optional, \
        default 'incomplete'

        Only include tasks matching that status. If `status == None`,
        then include tasks with any status value.

    start : {'Inbox', 'Anytime', 'Someday', None}, optional
        Only include tasks matching that start value. If the argument is
        `None` (default), then include tasks with any start value.

    area : str or bool or None, optional
        Any valid uuid of an area. Only include tasks matching that area.

    project : str or bool or None, optional
        Any valid uuid of a project. Only include tasks matching that project.

    heading : str or None, optional
        Any valid uuid of a heading. Only include tasks matching that heading.

    tag : str or bool or None, optional
        Any valid title of a tag. Only include tasks matching that tag.

    start_date : bool, str or None, optional
        Filter by start date. See `things.database` for details.

    stop_date : same options as start_date, signifies the date of completion

    deadline : same options as start_date, signifies the deadline

    deadline_suppressed : bool or None, optional

    trashed : bool or None, optional, default False

    context_trashed : bool or None, optional, default False

    last : str, optional
        Limit returned tasks to tasks created within the last X days,
        weeks, or years. For example: '3d', '5w', or '1y'.

    search_query : str, optional
        The string value is passed to the SQL LIKE operator.

    index : {'index', 'todayIndex'}, default 'index'

    count_only : bool, default False

    print_sql : bool, default False

    filepath : str, optional

    database : things.database.Database, optional

    Returns
    -------
    list of dict (default)
        Representing multiple tasks.
    dict (if `uuid` is given)
        Representing a single task.
    int (`count_only == True`)
        Count of matching Tasks.
    """
    database = pop_database(kwargs)
    result = database.get_tasks(
        uuid=uuid, status=kwargs.pop("status", "incomplete"), **kwargs
    )

    if kwargs.get("count_only"):
        return result

    if uuid:
        include_items = True

    for task in result:
        if task.get("tags"):
            task["tags"] = database.get_tags(task=task["uuid"])

        if not include_items:
            continue

        if task["type"] == "to-do":
            if task.get("checklist"):
                task["checklist"] = database.get_checklist_items(task["uuid"])
        elif task["type"] == "project":
            project = task
            project["items"] = items = tasks(
                project=project["uuid"],
                context_trashed=None,
                include_items=True,
                database=database,
            )
            items.sort(key=lambda item: item["type"], reverse=True)
        elif task["type"] == "heading":
            heading = task
            heading["items"] = tasks(
                type="to-do",
                heading=heading["uuid"],
                context_trashed=None,
                include_items=True,
                database=database,
            )

    if uuid:
        result = result[0]

    return result


def areas(uuid=None, include_items=False, **kwargs):
    """Read areas into dicts."""
    database = pop_database(kwargs)
    result = database.get_areas(uuid=uuid, **kwargs)

    if kwargs.get("count_only"):
        return result

    for area in result:
        if area.get("tags"):
            area["tags"] = database.get_tags(area=area["uuid"])
        if include_items:
            area["items"] = tasks(
                area=area["uuid"], include_items=True, database=database
            )

    if uuid:
        result = result[0]

    return result


def tags(title=None, include_items=False, **kwargs):
    """Read tags into dicts."""
    database = pop_database(kwargs)
    result = database.get_tags(title=title, **kwargs)

    if include_items:
        for tag in result:
            tag_title = tag["title"]
            tag["items"] = [
                *areas(tag=tag_title, database=database),
                *tasks(tag=tag_title, database=database),
            ]

    if title:
        result = result[0]

    return result


def checklist_items(todo_uuid, **kwargs):
    """Read checklist items of to-dos into dicts."""
    database = pop_database(kwargs)
    return database.get_checklist_items(todo_uuid=todo_uuid)


def search(query: str, **kwargs) -> List[Dict]:
    """Search tasks by title and notes."""
    return tasks(search_query=query, **kwargs)


def get(uuid, default=None, **kwargs):
    """Find an object by uuid. If not found, return `default`."""
    try:
        return tasks(uuid=uuid, **kwargs)
    except ValueError:
        pass

    try:
        return areas(uuid=uuid, **kwargs)
    except ValueError:
        pass

    for tag in tags(**kwargs):
        if tag["uuid"] == uuid:
            return tag

    return default


def todos(uuid=None, **kwargs):
    """Read to-dos into dicts."""
    return tasks(uuid=uuid, type="to-do", **kwargs)


def projects(uuid=None, **kwargs):
    """Read projects into dicts."""
    return tasks(uuid=uuid, type="project", **kwargs)


def inbox(**kwargs):
    """Read Inbox into dicts."""
    return tasks(start="Inbox", **kwargs)


def today(**kwargs):
    """Read Today's tasks into dicts."""
    database = pop_database(kwargs)
    kwargs["database"] = database

    regular_today_tasks = tasks(
        start_date=True,
        start="Anytime",
        index="todayIndex",
        **kwargs,
    )

    unconfirmed_scheduled_tasks = tasks(
        start_date="past",
        start="Someday",
        index="todayIndex",
        **kwargs,
    )

    unconfirmed_overdue_tasks = tasks(
        start_date=False,
        deadline="past",
        deadline_suppressed=False,
        **kwargs,
    )

    result = [
        *regular_today_tasks,
        *unconfirmed_scheduled_tasks,
        *unconfirmed_overdue_tasks,
    ]
    result.sort(key=lambda task: (task["today_index"], task["start_date"] or ""))

    return result


def upcoming(**kwargs):
    """Read Upcoming tasks into dicts."""
    return tasks(start_date="future", start="Someday", **kwargs)


def anytime(**kwargs):
    """Read Anytime tasks into dicts."""
    return tasks(start="Anytime", **kwargs)


def someday(**kwargs):
    """Read Someday tasks into dicts."""
    return tasks(start_date=False, start="Someday", **kwargs)


def logbook(**kwargs):
    """Read Logbook tasks into dicts."""
    result = [*canceled(**kwargs), *completed(**kwargs)]
    result.sort(key=lambda task: task["stop_date"], reverse=True)
    return result


def trash(**kwargs):
    """Read Trash tasks into dicts."""
    return tasks(
        trashed=True,
        context_trashed=kwargs.pop("context_trashed", None),
        status=kwargs.pop("status", None),
        **kwargs,
    )


def canceled(**kwargs):
    """Read canceled tasks into dicts."""
    return tasks(status="canceled", **kwargs)


def completed(**kwargs):
    """Read completed tasks into dicts."""
    return tasks(status="completed", **kwargs)


def deadlines(**kwargs):
    """Read tasks with deadlines into dicts."""
    result = tasks(deadline=True, **kwargs)
    result.sort(key=lambda task: task["deadline"])
    return result


def last(offset, **kwargs):
    """Read tasks created within last X days, weeks, or years into dicts."""
    if offset is None:
        raise ValueError(f"Invalid offset type: {offset!r}")

    result = tasks(last=offset, **kwargs)
    if result:
        result.sort(key=lambda task: task["created"], reverse=True)

    return result


def token(**kwargs) -> Union[str, None]:
    """Read the Things URL scheme authentication token."""
    database = pop_database(kwargs)
    return database.get_url_scheme_auth_token()


def url(uuid=None, command="show", **query_parameters) -> str:
    """Return a things:///<command>?<query> url."""
    if uuid is not None:
        query_parameters = {"id": uuid, **query_parameters}

    if command in ("update", "update-project"):
        auth_token = query_parameters["auth-token"] = token()
        if not auth_token:
            raise ValueError("Things URL scheme authentication token could not be read")

    query_string = urllib.parse.urlencode(
        query_parameters, quote_via=urllib.parse.quote
    )

    return f"things:///{command}?{query_string}"  # noqa


link = url


def show(uuid):  # noqa
    """Show a certain uuid in the Things app."""
    uri = url(uuid=uuid)
    os.system(f"open {quote(uri)}")


def complete(uuid):  # noqa
    """Set the status of a certain uuid to complete."""
    uri = url(uuid=uuid, command="update", completed=True)
    os.system(f"open {quote(uri)}")


def pop_database(kwargs):
    """Instantiate non-default database from `kwargs` if provided."""
    filepath = kwargs.pop("filepath", None)
    database = kwargs.pop("database", None)
    print_sql = kwargs.pop("print_sql", False)

    if not database:
        database = Database(filepath=filepath, print_sql=print_sql)
    return database
