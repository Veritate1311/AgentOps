"""The fixed local built-ins shared by direct tests and approved resume."""

from .models import now


def execute_builtin(operation, arguments):
    if operation == "utc_time":
        return {"utc": now().isoformat()}
    if operation == "text_stats":
        text = arguments["text"]
        return {"characters": len(text), "words": len(text.split()), "lines": len(text.splitlines())}
    raise ValueError("Unsupported local built-in")
