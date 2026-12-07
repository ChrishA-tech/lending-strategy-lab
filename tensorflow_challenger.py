"""Benchmark a TensorFlow default challenger on a larger, dated loan holdout."""
import argparse
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "1")
os.environ.setdefault("TF_NUM_INTEROP_THREADS", "1")

import numpy as np
import tensorflow as tf
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from build import FEATURES, ROOT, load, scores

SEED = 42


def run(snapshot):
    tf.keras.utils.set_random_seed(SEED)
    tf.config.experimental.enable_op_determinism()
    data, _ = load(snapshot)
    train = data[data.LoanDate.between("2015-01-01", "2017-12-31")]
    tune = data[data.LoanDate.between("2018-01-01", "2018-12-31")]
    test = data[data.LoanDate.between("2020-01-01", "2020-06-30")]
    preprocessor = ColumnTransformer([
        ("rating", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["Rating"]),
        ("numeric", StandardScaler(), ["Amount", "LoanDuration"]),
    ])
    x_train = preprocessor.fit_transform(train[FEATURES]).astype("float32")
    x_tune = preprocessor.transform(tune[FEATURES]).astype("float32")
    x_test = preprocessor.transform(test[FEATURES]).astype("float32")
    y_train, y_tune, y_test = (part.default12.to_numpy() for part in (train, tune, test))
    logistic = LogisticRegression(max_iter=1000).fit(x_train, y_train)
    neural = tf.keras.Sequential([
        tf.keras.Input(shape=(x_train.shape[1],)),
        tf.keras.layers.Dense(16, activation="relu", kernel_regularizer=tf.keras.regularizers.L2(0.001)),
        tf.keras.layers.Dense(1, activation="sigmoid"),
    ])
    neural.compile(optimizer=tf.keras.optimizers.Adam(0.001), loss="binary_crossentropy")
    rng = np.random.default_rng(SEED)
    best_loss, best_epoch, best_weights = np.inf, 0, None
    for epoch in range(1, 61):
        for batch in np.array_split(rng.permutation(len(train)), 64):
            neural.train_on_batch(x_train[batch], y_train[batch])
        loss = log_loss(y_tune, neural(x_tune, training=False).numpy().ravel())
        if loss < best_loss - 1e-4:
            best_loss, best_epoch, best_weights = loss, epoch, neural.get_weights()
        if epoch - best_epoch >= 8:
            break
    neural.set_weights(best_weights)
    predictions = {"logistic": logistic.predict_proba(x_test)[:, 1],
                   "tensorflow": neural(x_test, training=False).numpy().ravel()}
    metrics = {name: scores(y_test, prediction) for name, prediction in predictions.items()}
    bootstrap = np.random.default_rng(SEED + 1)
    positive, negative = np.flatnonzero(y_test), np.flatnonzero(1 - y_test)
    differences = []
    for _ in range(2000):
        sample = np.concatenate([bootstrap.choice(group, len(group), replace=True)
                                 for group in (positive, negative)])
        differences.append(roc_auc_score(y_test[sample], predictions["tensorflow"][sample])
                           - roc_auc_score(y_test[sample], predictions["logistic"][sample]))
    ci = np.quantile(differences, [0.025, 0.975]).tolist()
    with snapshot.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"source_sha256": checksum, "train": len(train), "tune": len(tune), "holdout": len(test),
            "seed": SEED, "tensorflow_version": tf.__version__, "best_tuning_epoch": best_epoch,
            "metrics": metrics, "paired_auc_difference_ci95": ci,
            "holdout_default_rate": float(y_test.mean()),
            "holdout_mean_pd": {n: float(v.mean()) for n, v in predictions.items()},
            "advance_challenger": bool(ci[0] > 0 and metrics["tensorflow"]["brier"] <= metrics["logistic"]["brier"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    result = run(parser.parse_args().snapshot)
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    (ROOT / "data/tensorflow_challenger.json").write_text(rendered)
    print(rendered)
