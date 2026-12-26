"""What can go wrong while writing content."""


class GenerateError(Exception):
    """The content couldn't be written, or nothing in it could be checked."""
