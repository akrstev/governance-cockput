"""A scripted stand-in for the AI adapter, used at the engine seam."""
import threading


class ScriptedAI:
    model = "fake-judge-v1"

    def __init__(self, grades=None, distinct=None, vectors=None):
        # grades: {subject_id: {criterion_id: grade}}; unspecified criteria are "Met"
        self.grades = grades or {}
        # distinct: {frozenset({id_a, id_b}): bool}; unspecified pairs are explained
        self.distinct = distinct or {}
        self.vectors = vectors or {}
        self.judged: list[str] = []
        self.requests: list = []
        self.embedded: list[list[str]] = []
        self._unique: dict[str, int] = {}
        self._lock = threading.Lock()

    def judge(self, request):
        with self._lock:
            self.judged.append(request.subject_id)
            self.requests.append(request)
        if request.kind == "distinctness":
            pair = frozenset(request.subject_id.split("|"))
            explained = self.distinct.get(pair, True)
            return {"explained": explained, "reason": "scripted"}
        overrides = self.grades.get(request.subject_id, {})
        return {"criteria": {
            c: {"grade": overrides.get(c, "Met"), "explanation": f"scripted {c}"}
            for c in request.criteria
        }}

    def embed(self, texts):
        # vectors: {substring: vector}; the first substring found in a text decides its vector.
        # Other texts get their own one-hot vector, so they are never similar by accident.
        out = []
        for text in texts:
            scripted = next((v for k, v in self.vectors.items() if k in text), None)
            if scripted is None:
                with self._lock:
                    index = self._unique.setdefault(text, len(self._unique))
                vector = [0.0] * 512
                vector[256 + index % 256] = 1.0
            else:
                vector = list(scripted) + [0.0] * (512 - len(scripted))
            out.append(vector)
        with self._lock:
            self.embedded.append(list(texts))
        return out
