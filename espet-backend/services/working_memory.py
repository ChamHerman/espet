"""Build the backend-managed task section of the device's MEMORY.md."""

import re

MAX_SECTION_BYTES = 2048
MAX_MEMORY_BYTES = 4095  # Payload of the firmware's 4096-byte context buffer.
_HEADER = "<!-- ESPET:active-tasks -->\n## Active Tasks\n"
_FOOTER = "<!-- /ESPET:active-tasks -->\n"
_BLOCK = re.compile(r"^" + re.escape(_HEADER) + r"(.*?)^" + re.escape(_FOOTER) + r"\n?",
                    re.MULTILINE | re.DOTALL)


def split_markdown(markdown: str) -> tuple[str, str]:
    """Return the managed section and the verbatim manual Markdown."""
    match = _BLOCK.search(markdown)
    if match is None:
        return "", markdown
    return match.group(), markdown[:match.start()] + markdown[match.end():]


def read_tasks(section: str) -> dict[str, str]:
    """Read task titles and their latest status from a generated section."""
    tasks = {}
    for line in section.splitlines():
        if line.startswith("- "):
            task, separator, status = line[2:].partition(": ")
            if separator:
                tasks[task] = status
    return tasks


def update_tasks(
    section: str, manual: str, changes: list, *, allow_completion: bool,
) -> str:
    tasks = read_tasks(section)
    for change in changes:
        if not isinstance(change, dict):
            continue
        title = _one_line(change.get("task"))
        action = change.get("action")
        if not title or ": " in title or len(title.encode("utf-8")) > 120:
            continue
        existing = next((task for task in tasks if task.casefold() == title.casefold()), None)
        if action == "complete" and existing and allow_completion:
            del tasks[existing]
            continue
        if not ((action == "create" and existing is None) or (action == "update" and existing)):
            continue
        status = _one_line(change.get("status"))
        if not status or len(status.encode("utf-8")) > 512:
            continue

        candidate = {**tasks, existing or title: status}
        block = _render(candidate)
        if (len(block.encode("utf-8")) <= MAX_SECTION_BYTES
                and len((block + manual).encode("utf-8")) <= MAX_MEMORY_BYTES):
            tasks = candidate

    return _render(tasks)


def _one_line(value: object) -> str:
    if not isinstance(value, str):
        return ""
    # SPIFFS sync treats NUL as an end-of-string marker.
    clean = value.replace("\x00", "").encode("utf-8", errors="replace").decode("utf-8")
    return " ".join(clean.split())


def _render(tasks: dict[str, str]) -> str:
    if not tasks:
        return ""
    lines = "".join(f"- {task}: {status}\n" for task, status in tasks.items())
    return _HEADER + lines + _FOOTER + "\n"
