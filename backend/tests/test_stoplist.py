from app.detection.stoplist import clean_ner_spans
from app.detection.types import Span


def _ner(text: str, sub: str, etype: str = "PERSON", source: str = "ner") -> Span:
    i = text.index(sub)
    return Span(etype, i, i + len(sub), sub, 0.8, "MEDIUM", source)


def test_tech_terms_are_dropped() -> None:
    text = "I use Python and React daily"
    spans = [_ner(text, "Python", "ORG"), _ner(text, "React", "ORG")]
    assert clean_ner_spans(spans, text) == []


def test_hinglish_words_trimmed_from_edges() -> None:
    text = "Bhai Rohan ko bol"
    out = clean_ner_spans([_ner(text, "Bhai Rohan")], text)
    assert [(s.text, s.start) for s in out] == [("Rohan", 5)]
    assert clean_ner_spans([_ner(text, "Bhai")], text) == []


def test_other_sources_untouched() -> None:
    text = "Python"
    span = _ner(text, "Python", "ORG", source="gazetteer")
    assert clean_ner_spans([span], text) == [span]
