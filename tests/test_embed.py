"""The embedding wrapper, with a stub in place of the downloaded model."""

from app.rag.embed import Embedder


class StubModel:
    """Records which FastEmbed method was used and returns fixed vectors."""

    def __init__(self) -> None:
        self.passage_calls: list[list[str]] = []
        self.query_calls: list[list[str]] = []

    def embed(self, texts):
        self.passage_calls.append(list(texts))
        return [_Vector([0.1, 0.2]) for _ in texts]

    def query_embed(self, texts):
        self.query_calls.append(list(texts))
        return [_Vector([0.3, 0.4]) for _ in texts]


class _Vector(list):
    def tolist(self):
        return list(self)


def make_embedder() -> tuple[Embedder, StubModel]:
    embedder = Embedder(model_name="stub")
    stub = StubModel()
    embedder._model = stub
    return embedder, stub


def test_passages_are_embedded_in_one_batch():
    embedder, stub = make_embedder()

    vectors = embedder.embed_passages(["first chunk", "second chunk"])

    assert vectors == [[0.1, 0.2], [0.1, 0.2]]
    assert stub.passage_calls == [["first chunk", "second chunk"]]
    assert stub.query_calls == []


def test_query_uses_the_query_path():
    embedder, stub = make_embedder()

    vector = embedder.embed_query("which databases has the candidate used")

    assert vector == [0.3, 0.4]
    assert stub.query_calls == [["which databases has the candidate used"]]
