"""The search index: cut texts into chunks, and find the chunks that fit a question."""
CHUNK_SIZE = 1200  # characters. Most trials fit in one chunk, and a chunk has one or two topics.


def split(title: str, body: str) -> list[str]:
    """Cut a text into chunks of whole paragraphs, so that no sentence is cut in two.

    Every chunk starts with the title, because a paragraph from the middle of a text often does
    not say what the text is about.
    """
    chunks, current = [], ""
    for paragraph in body.splitlines():
        if current and len(current) + len(paragraph) > CHUNK_SIZE:
            chunks.append(current)
            current = ""
        current = f"{current}\n{paragraph}".strip()
    if current:
        chunks.append(current)
    return [f"{title}\n{chunk}" for chunk in chunks] or [title]
