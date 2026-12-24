from signals import search


def test_a_short_text_is_one_chunk_with_its_title():
    assert search.split("Title", "One paragraph.\nAnother one.") == ["Title\nOne paragraph.\nAnother one."]


def test_a_long_text_is_cut_between_paragraphs_and_loses_nothing():
    paragraphs = [f"Paragraph {number}. " + "word " * 60 for number in range(12)]
    chunks = search.split("Title", "\n".join(paragraphs))
    assert len(chunks) > 1 and all(chunk.startswith("Title\n") for chunk in chunks)
    assert all(len(chunk) <= search.CHUNK_SIZE + len("Title\n") for chunk in chunks)
    lines = [line for chunk in chunks for line in chunk.split("\n")[1:]]
    assert lines == [paragraph.strip() for paragraph in paragraphs]


def test_a_text_without_a_body_is_still_searchable():
    assert search.split("Only a title", "") == ["Only a title"]
