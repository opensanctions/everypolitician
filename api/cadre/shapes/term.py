from cadre.shapes.common import WriteModel


class TermWrite(WriteModel):
    """A legislative term. Both dates accept YYYY, YYYY-MM or YYYY-MM-DD."""

    start_date: str
    end_date: str
    label: str | None = None
    source_url: str | None = None
