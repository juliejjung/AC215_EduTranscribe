"""Train and evaluate a classifier for high-error OCR results."""

import argparse
import csv
import hashlib
import io
import json
import math
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import joblib
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


FEATURES = (
    "page_count",
    "ocr_character_count",
    "uncertain_span_count",
    "ocr_needs_review",
)
LABEL = "priority_review_label"


def storage_blob(uri):
    from google.cloud import storage

    bucket_name, separator, object_name = uri.removeprefix("gs://").partition("/")
    if not bucket_name or not separator or not object_name:
        raise ValueError("Expected a Cloud Storage object URI")
    return storage.Client().bucket(bucket_name).blob(object_name)


def read_csv(uri):
    if uri.startswith("gs://"):
        return storage_blob(uri).download_as_bytes()
    return Path(uri).read_bytes()


def save_artifacts(directory, destination):
    if destination.startswith("gs://"):
        for file in directory.iterdir():
            storage_blob(f"{destination.rstrip('/')}/{file.name}").upload_from_filename(
                str(file)
            )
    else:
        shutil.copytree(directory, destination, dirs_exist_ok=True)


def score(labels, predictions):
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, predictions, average="binary", zero_division=0
    )
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "confusion_matrix": confusion_matrix(labels, predictions, labels=[0, 1]).tolist(),
    }


def train(csv_bytes, seed, validation_fraction, train_only_through=None):
    rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    features = [[int(row[name]) for name in FEATURES] for row in rows]
    labels = [int(row[LABEL]) for row in rows]
    counts = Counter(labels)
    if set(counts) != {0, 1} or min(counts.values()) < 2:
        raise ValueError("Training and validation require examples from both classes.")

    eligible = list(range(len(rows)))
    train_only = []
    if train_only_through is not None:
        sample_numbers = [int(row["sample"]) for row in rows]
        if len(set(sample_numbers)) != len(rows):
            raise ValueError("Sample numbers must be unique.")
        eligible = [i for i, number in enumerate(sample_numbers) if number > train_only_through]
        train_only = [i for i, number in enumerate(sample_numbers) if number <= train_only_through]

    validation_size = math.ceil(len(rows) * validation_fraction)
    if not 0 < validation_fraction < 1 or not 2 <= validation_size < len(eligible):
        raise ValueError("The requested validation split is too large or too small.")
    other_train, validation = train_test_split(
        eligible, test_size=validation_size, random_state=seed,
        stratify=[labels[i] for i in eligible],
    )
    training = train_only + other_train
    x_train = [features[i] for i in training]
    y_train = [labels[i] for i in training]
    x_val = [features[i] for i in validation]
    y_val = [labels[i] for i in validation]
    if len(set(y_train)) != 2 or len(set(y_val)) != 2:
        raise ValueError("This split leaves a class out of training or validation.")

    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(solver="liblinear", class_weight="balanced", random_state=seed),
    )
    model.fit(x_train, y_train)
    metrics = {
        "total_examples": len(labels),
        "training_examples": len(y_train),
        "validation_examples": len(y_val),
        "training_positive": sum(y_train),
        "validation_positive": sum(y_val),
        "model": score(y_val, model.predict(x_val)),
        "ocr_flag_baseline": score(y_val, [row[-1] for row in x_val]),
    }
    return model, metrics


def record_wandb(project, config, metrics, work, artifacts):
    import wandb

    with wandb.init(
        project=project, config=config, dir=str(work),
        mode="offline", settings=wandb.Settings(console="off", disable_git=True),
    ) as run:
        for section in ("model", "ocr_flag_baseline"):
            run.log({
                f"{section}/{metric}": value
                for metric, value in metrics[section].items()
                if metric != "confusion_matrix"
            })
        run_dir = Path(run.dir).parent
    shutil.make_archive(
        str(artifacts / "wandb-offline"), "gztar",
        root_dir=run_dir.parent, base_dir=run_dir.name,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Feature CSV, local path or gs:// URI")
    parser.add_argument("--output", required=True, help="Output directory or gs:// prefix")
    parser.add_argument("--seed", type=int, default=216)
    parser.add_argument("--validation-fraction", type=float, default=0.30)
    parser.add_argument(
        "--train-only-through", type=int,
        help="Keep sample numbers up to this value out of validation",
    )
    parser.add_argument("--wandb-project", help="Record aggregate metrics for later sync")
    args = parser.parse_args()

    csv_bytes = read_csv(args.data)
    model, metrics = train(
        csv_bytes, args.seed, args.validation_fraction, args.train_only_through
    )
    config = {
        "seed": args.seed,
        "validation_fraction": args.validation_fraction,
        "train_only_through": args.train_only_through,
        "features": list(FEATURES),
        "label": LABEL,
        "classifier": "balanced logistic regression",
        "data_sha256": hashlib.sha256(csv_bytes).hexdigest(),
        "sklearn_version": sklearn.__version__,
    }
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        artifacts = work / "artifacts"
        artifacts.mkdir()
        joblib.dump({"model": model, "feature_names": FEATURES}, artifacts / "model.joblib")
        (artifacts / "metrics.json").write_text(
            json.dumps({"config": config, "metrics": metrics}, indent=2), encoding="utf-8"
        )
        if args.wandb_project:
            record_wandb(args.wandb_project, config, metrics, work, artifacts)
        save_artifacts(artifacts, args.output)
    print(json.dumps(metrics, indent=2), flush=True)


if __name__ == "__main__":
    main()
