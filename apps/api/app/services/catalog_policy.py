"""Provider safety flags for catalog display; not an age/content classifier."""


def is_adult_title(title) -> bool:
    metadata = getattr(title, "metadata_raw", None)
    return isinstance(metadata, dict) and metadata.get("adult") is True
