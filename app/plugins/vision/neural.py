"""Small trainable dense classifier, Python standard library only.

A real two-layer network: affine -> ReLU -> affine -> softmax.
Use for small feature vectors, not large vision models. All weight
matrices are stored output-major. Training uses SGD and cross-entropy.
"""
from math import exp, isfinite, sqrt, log
from random import Random


class DenseClassifier:
    MAX_PARAMETERS = 250_000

    def __init__(self, input_size, hidden_size, labels, *, seed=0):
        if (type(input_size) is not int or type(hidden_size) is not int
                or not 1 <= input_size <= 2048 or not 1 <= hidden_size <= 512):
            raise ValueError("Invalid network dimensions.")
        labels = tuple(labels)
        if (not 2 <= len(labels) <= 256 or any(not isinstance(v, str) or not v for v in labels)
                or len(set(labels)) != len(labels)):
            raise ValueError("Use 2–256 unique nonempty string labels.")
        if (input_size + 1) * hidden_size + (hidden_size + 1) * len(labels) > self.MAX_PARAMETERS:
            raise ValueError("Network exceeds the small-model parameter budget.")
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.labels = labels
        self._indices = {v: i for i, v in enumerate(labels)}
        rng = Random(seed)
        a, b = sqrt(6 / (input_size + hidden_size)), sqrt(6 / (hidden_size + len(labels)))
        self.w1 = [[rng.uniform(-a, a) for _ in range(input_size)] for _ in range(hidden_size)]
        self.b1 = [0.] * hidden_size
        self.w2 = [[rng.uniform(-b, b) for _ in range(hidden_size)] for _ in labels]
        self.b2 = [0.] * len(labels)

    def _input(self, features):
        if len(features) != self.input_size or any(
                type(v) not in (int, float) or not isfinite(v) for v in features):
            raise ValueError("Expected a finite feature vector of the configured length.")
        return features

    def _forward(self, x):
        h = [max(0., b + sum(a * v for a, v in zip(row, x))) for row, b in zip(self.w1, self.b1)]
        z = [b + sum(a * v for a, v in zip(row, h)) for row, b in zip(self.w2, self.b2)]
        top = max(z)
        p = [exp(v - top) for v in z]
        total = sum(p)
        return h, [v / total for v in p]

    def predict_proba(self, features):
        return dict(zip(self.labels, self._forward(self._input(features))[1]))

    def predict(self, features):
        probs = self.predict_proba(features)
        label = max(probs, key=probs.get)
        return label, probs[label]

    def train_sample(self, features, label, *, learning_rate=.01):
        """One SGD step. Returns the loss before the step."""
        x = self._input(features)
        if label not in self._indices:
            raise ValueError("Label not in the network.")
        if type(learning_rate) not in (int, float) or not 0 < learning_rate <= 1:
            raise ValueError("Learning rate must be in (0, 1].")
        h, p = self._forward(x)
        k = self._indices[label]
        loss = -log(max(p[k], 1e-12))
        d2 = p[:]
        d2[k] -= 1.
        # Compute hidden gradient using the old second-layer weights.
        d1 = [sum(row[j] * d for row, d in zip(self.w2, d2)) if v > 0 else 0.
              for j, v in enumerate(h)]
        for i, d in enumerate(d2):
            rate = learning_rate * d
            self.b2[i] -= rate
            self.w2[i] = [w - rate * v for w, v in zip(self.w2[i], h)]
        for i, d in enumerate(d1):
            if not d:
                continue
            rate = learning_rate * d
            self.b1[i] -= rate
            self.w1[i] = [w - rate * v for w, v in zip(self.w1[i], x)]
        return loss

    def fit(self, samples, *, epochs=10, learning_rate=.01, seed=0, check=lambda: None):
        """Train from (feature_vector, label) pairs, cooperatively cancellable."""
        if type(epochs) is not int or not 1 <= epochs <= 1000:
            raise ValueError("Epochs must be an integer from 1 to 1000.")
        samples = list(samples)
        if not 1 <= len(samples) <= 100_000:
            raise ValueError("Supply 1–100,000 training examples.")
        rng = Random(seed)
        losses = []
        for _ in range(epochs):
            check()
            rng.shuffle(samples)
            total = 0.
            for x, label in samples:
                check()
                total += self.train_sample(x, label, learning_rate=learning_rate)
            losses.append(total / len(samples))
        return losses

    def to_dict(self):
        return {"version": 1, "input_size": self.input_size, "hidden_size": self.hidden_size,
                "labels": list(self.labels), "w1": [r[:] for r in self.w1], "b1": self.b1[:],
                "w2": [r[:] for r in self.w2], "b2": self.b2[:]}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("Unsupported network format.")
        model = cls(data["input_size"], data["hidden_size"], data["labels"])
        def vector(v, length):
            if (not isinstance(v, list) or len(v) != length or any(
                    type(n) not in (int, float) or not isfinite(n) or abs(n) > 1000 for n in v)):
                raise ValueError("Malformed network weights.")
            return [float(n) for n in v]
        def matrix(m, rows, cols):
            if not isinstance(m, list) or len(m) != rows:
                raise ValueError("Malformed network matrix.")
            return [vector(r, cols) for r in m]
        model.w1 = matrix(data["w1"], model.hidden_size, model.input_size)
        model.b1 = vector(data["b1"], model.hidden_size)
        model.w2 = matrix(data["w2"], len(model.labels), model.hidden_size)
        model.b2 = vector(data["b2"], len(model.labels))
        return model
