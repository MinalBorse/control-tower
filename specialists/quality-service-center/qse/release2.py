"""
release2.py
===========
RELEASE 2 FEATURES, each small and explained:

1. IMAGE-BASED DEFECT DETECTION. Real part photos are confidential, so we GENERATE small 24x24 grey
   images: ok, scratch (a line), burr (a bright blob at the edge), crack (a dark zig-zag).
   A logistic-regression classifier (scikit-learn) learns from them. Below VISION_CONFIDENCE_MIN the
   part goes to a PERSON. With real photos you would retrain the same code (or use a CNN).
2. VOICE OF THE CUSTOMER: service notes -> TF-IDF vectors -> K-means clusters -> the top words of each
   cluster. Finds recurring problems nobody reported formally. Checked against the true topics (purity).
3. FMEA AUTO-UPDATE: the OCCURRENCE rating (1-10) is recalculated from the REAL field failure rate, so the
   risk priority number (RPN = S x O x D) follows reality instead of the guess made at design time.
4. CAPA EFFECTIVENESS: did the action really lower the defect rate? A two-proportion z-test
   (p < 0.05 = a real improvement, not luck).
5. AUDIT READINESS: ISO 9001 requirements (our OWN short summaries, the standard itself is copyrighted)
   mapped to the evidence this system produces.
"""

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from qse import config
from qse.data_generator import load

CLASSES = ["ok", "scratch", "burr", "crack"]


# ---------------------------------------------------------------------------
# 1. Vision
# ---------------------------------------------------------------------------
def make_image(kind: str, rng, size: int = 24) -> np.ndarray:
    img = 0.5 + rng.normal(0, 0.06, (size, size))                         # machined metal: grey with noise
    if kind == "scratch":
        r = int(rng.integers(4, size - 4))
        img[r, 3:size - 3] += 0.35                                         # a thin bright line
    elif kind == "burr":
        c = int(rng.integers(4, size - 4))
        img[0:4, c - 2:c + 2] += 0.45                                      # a bright blob at the top edge
    elif kind == "crack":
        col = int(rng.integers(6, size - 6))
        for row in range(2, size - 2):
            img[row, col + (1 if row % 4 < 2 else -1)] -= 0.35             # a dark zig-zag
    return np.clip(img, 0, 1)


def image_dataset(n_per_class: int, seed: int):
    rng = np.random.default_rng(seed)
    images, labels = [], []
    for kind in CLASSES:
        for _ in range(n_per_class):
            images.append(make_image(kind, rng)); labels.append(kind)
    return np.array(images), np.array(labels)


def train_classifier():
    # 200 images per class: with only 60 the model was right 92 % of the time but rarely CONFIDENT,
    # so most parts went to a person. More examples = sharper probabilities.
    x, y = image_dataset(200, seed=1)
    return LogisticRegression(max_iter=3000, C=5.0).fit(x.reshape(len(x), -1), y)


def inspect_batch(n_per_class: int = 15, noise_boost: float = 0.0) -> pd.DataFrame:
    """Classify new inspection images; low-confidence ones go to a person."""
    model = train_classifier()
    x, y = image_dataset(n_per_class, seed=7)
    if noise_boost:
        x = np.clip(x + np.random.default_rng(3).normal(0, noise_boost, x.shape), 0, 1)
    proba = model.predict_proba(x.reshape(len(x), -1))
    best = proba.argmax(axis=1)
    return pd.DataFrame({"true": y, "predicted": model.classes_[best], "confidence": proba.max(axis=1).round(3),
                         "to_person": proba.max(axis=1) < config.VISION_CONFIDENCE_MIN})


# ---------------------------------------------------------------------------
# 2. Voice of the customer
# ---------------------------------------------------------------------------
def voice_of_customer(k: int = 5) -> dict:
    notes = load("service_notes")
    # Filler words that appear in EVERY topic ("customer unhappy", "fixed on site") would blur the clusters.
    filler = ["customer", "unhappy", "fixed", "site", "needs", "follow", "replaced"]
    vectorizer = TfidfVectorizer(stop_words=list(TfidfVectorizer(stop_words="english").get_stop_words()) + filler)
    x = vectorizer.fit_transform(notes["text"])
    km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(x)
    notes = notes.assign(cluster=km.labels_)
    words = np.array(vectorizer.get_feature_names_out())
    clusters = []
    for c in range(k):
        top = words[np.argsort(-km.cluster_centers_[c])[:4]]
        part = notes[notes["cluster"] == c]
        clusters.append({"cluster": c, "notes": len(part), "top_words": ", ".join(top), "main_true_topic": part["true_topic"].mode()[0],
                         "purity": round(float((part["true_topic"] == part["true_topic"].mode()[0]).mean()), 2)})
    purity = sum(c["purity"] * c["notes"] for c in clusters) / len(notes)
    return {"clusters": pd.DataFrame(clusters), "purity": round(float(purity), 2), "notes": notes}


# ---------------------------------------------------------------------------
# 3. FMEA auto-update and 4. CAPA effectiveness
# ---------------------------------------------------------------------------
def occurrence_from_rate(rate: float) -> int:
    """Field failure rate (share of units) -> occurrence rating 1-10 (a simplified AIAG-style scale)."""
    for limit, rating in [(0.0001, 1), (0.001, 2), (0.005, 3), (0.01, 4), (0.02, 5), (0.05, 6), (0.1, 7), (0.2, 8), (0.5, 9)]:
        if rate <= limit:
            return rating
    return 10


def fmea_updated() -> pd.DataFrame:
    from qse.reliability import validate_claims
    fmea = load("fmea").copy()
    claims = validate_claims()
    valid = claims[claims["verdict"] == "valid"]
    units = len(load("units"))
    mode_of = {"FM-01": "bore leak / noise", "FM-02": "seal leak"}
    new_o = []
    for row in fmea.itertuples():
        mode = mode_of.get(row.fmea_id)
        new_o.append(occurrence_from_rate((valid["failure_mode"] == mode).sum() / units) if mode else row.occurrence)
    fmea["occurrence_field"] = new_o
    fmea["rpn_design"] = fmea["severity"] * fmea["occurrence"] * fmea["detection"]
    fmea["rpn_field"] = fmea["severity"] * fmea["occurrence_field"] * fmea["detection"]
    return fmea.sort_values("rpn_field", ascending=False)


def capa_effectiveness() -> pd.DataFrame:
    rows = []
    for c in load("capa").itertuples():
        p1, p2 = c.defects_before / c.parts_before, c.defects_after / c.parts_after
        pooled = (c.defects_before + c.defects_after) / (c.parts_before + c.parts_after)
        se = np.sqrt(pooled * (1 - pooled) * (1 / c.parts_before + 1 / c.parts_after))
        z = (p1 - p2) / se if se else 0.0
        p_value = 1 - norm.cdf(z)                                         # one-sided: did it go DOWN?
        rows.append({"capa_id": c.capa_id, "action": c.action, "rate_before_pct": round(p1 * 100, 2), "rate_after_pct": round(p2 * 100, 2),
                     "p_value": round(float(p_value), 4), "effective": bool(p_value < 0.05)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 5. Audit readiness
# ---------------------------------------------------------------------------
AUDIT = [   # (clause, OUR short summary, evidence produced by this system)
    ("ISO 9001 7.1.5", "Measuring equipment must be fit for purpose", "gauge R&R study per gauge"),
    ("ISO 9001 8.5.1", "Production under controlled conditions", "control charts with run rules"),
    ("ISO 9001 8.5.2", "Identification and traceability", "batch -> serial -> customer genealogy"),
    ("ISO 9001 8.7", "Control of nonconforming output", "recall scope and containment decisions"),
    ("ISO 9001 9.1.3", "Analysis and evaluation of data", "Cpk, Weibull, cost of poor quality"),
    ("ISO 9001 10.2", "Nonconformity and corrective action", "8D cases and CAPA effectiveness tests"),
    ("ISO 9001 7.5", "Documented information", "audit log of every decision"),
]


def audit_readiness() -> pd.DataFrame:
    from qse import memory
    decisions = len(memory.get_audit_log(500))
    rows = []
    for clause, summary, evidence in AUDIT:
        available = True if "audit log" not in evidence else decisions > 0
        rows.append({"clause": clause, "requirement (our summary)": summary, "evidence": evidence, "available": available})
    return pd.DataFrame(rows)
