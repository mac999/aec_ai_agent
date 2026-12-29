"""Read side: what people look at, taken from the files and the graph the pipeline made.

Nothing here knows about HTTP. File layouts under output/ are known here and
in the pipeline, nowhere else.
"""


class NotFound(LookupError):
    """There is no such record."""
