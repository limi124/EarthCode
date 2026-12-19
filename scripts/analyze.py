"""Explore tables, train a supervised baseline and produce checked artifacts."""

import argparse
import json
from pathlib import Path
import sqlite3

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, confusion_matrix, mean_absolute_error
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from research import fingerprint, save


def read_table(source, sheet, query):
    match source.suffix.lower():
        case ".csv":
            return pd.read_csv(source)
        case ".xlsx":
            return pd.read_excel(source, sheet_name=sheet)
        case ".parquet":
            return pd.read_parquet(source)
        case ".sqlite" | ".db":
            if not query:
                raise ValueError("SQLite 输入需要 --query，使用只读连接。")
            with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as database:
                return pd.read_sql_query(query, database)
    raise ValueError("支持 CSV、XLSX、Parquet 和 SQLite 查询。")


def split_frame(frame, target, split, split_column, mode, seed):
    if split == "time":
        stamps = pd.to_datetime(frame[split_column], errors="raise", utc=True)
        if stamps.isna().any() or stamps.nunique() < 2:
            raise ValueError("时间划分至少需要两个有效时点。")
        ordered = sorted(stamps.unique())
        cutoff = ordered[min(len(ordered) - 1, max(1, int(len(ordered) * 0.75))) ]
        return frame[stamps < cutoff], frame[stamps >= cutoff], {"cutoff": str(cutoff)}
    if split in {"group", "spatial"}:
        groups = frame[split_column]
        if groups.isna().any() or groups.nunique() < 2:
            raise ValueError("组或空间分区至少需要两个完整分组。")
        train, test = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed).split(frame, groups=groups))
        return frame.iloc[train], frame.iloc[test], {"test_groups": sorted(map(str, groups.iloc[test].unique()))}
    train, test = train_test_split(frame, test_size=0.25, random_state=seed,
                                   stratify=frame[target] if mode == "classification" else None)
    return train, test, {}


def prepare(frame, numeric, category):
    matrix = frame[[*numeric, *category]].copy()
    matrix[numeric] = matrix[numeric].apply(pd.to_numeric, errors="coerce").replace([float("inf"), -float("inf")], float("nan"))
    for name in category:
        matrix[name] = matrix[name].map(lambda value: "__missing__" if pd.isna(value) else str(value))
    return matrix


def train_model(frame, args, output):
    if args.split != "random" and (not args.split_column or args.split_column == args.target):
        raise ValueError("分组、空间和时间划分需要与目标不同的 --split-column。")
    frame = frame.dropna(subset=[args.target])
    training, testing, detail = split_frame(frame, args.target, args.split, args.split_column, args.mode, args.seed)
    features = [name for name in frame if name not in {args.target, args.split_column, *args.exclude}]
    if not features:
        raise ValueError("没有可用特征。")
    numeric = list(training[features].select_dtypes(include="number"))
    category = [name for name in features if name not in numeric]
    x_train, x_test = (prepare(dataset, numeric, category) for dataset in (training, testing))
    prep = ColumnTransformer([("numeric", SimpleImputer(strategy="median", keep_empty_features=True), numeric),
                              ("category", OneHotEncoder(handle_unknown="ignore"), category)])
    cls = args.mode == "classification"
    y_train, y_test = training[args.target], testing[args.target]
    if cls and (y_train.nunique() < 2 or not set(y_test).issubset(set(y_train))):
        raise ValueError("训练集缺少类别，或测试集出现未训练类别。")
    baseline = DummyClassifier(strategy="most_frequent") if cls else DummyRegressor(strategy="mean")
    estimator = (RandomForestClassifier if cls else RandomForestRegressor)(n_estimators=120, random_state=args.seed)
    model = make_pipeline(prep, estimator).fit(x_train, y_train)
    reference = baseline.fit(x_train, y_train).predict(x_test)
    predicted = model.predict(x_test)
    metric = accuracy_score if cls else mean_absolute_error
    scores = {"metric": "accuracy" if cls else "MAE", "model": float(metric(y_test, predicted)),
              "baseline": float(metric(y_test, reference)), "seed": args.seed, "split": args.split,
              "split_column": args.split_column, "train_rows": len(training), "test_rows": len(testing),
              "features": features, "numeric": numeric, "categorical": category, **detail}
    save(output / "metrics.json", scores)
    pd.DataFrame({"observed": y_test, "baseline": reference, "predicted": predicted}).to_csv(output / "predictions.csv", index_label="row_id")
    joblib.dump(model, output / "model.joblib")
    figure, axes = plt.subplots(1, 2 if not cls else 1, figsize=(9 if not cls else 6, 4), layout="constrained")
    if cls:
        labels = sorted(set(y_test) | set(predicted))
        grid = axes.imshow(confusion_matrix(y_test, predicted, labels=labels), cmap="Blues")
        axes.set(xticks=range(len(labels)), yticks=range(len(labels)), xticklabels=labels, yticklabels=labels,
                 xlabel="Predicted", ylabel="Observed", title="Held-out confusion matrix")
        figure.colorbar(grid, ax=axes)
    else:
        start, stop = min(y_test.min(), predicted.min()), max(y_test.max(), predicted.max())
        axes[0].scatter(y_test, predicted, s=15, alpha=.7, color="#007e87")
        axes[0].plot([start, stop], [start, stop], "--", color="#364955")
        axes[0].set(xlabel="Observed", ylabel="Predicted", title="Held-out predictions")
        axes[1].scatter(predicted, y_test - predicted, s=15, alpha=.7, color="#007e87")
        axes[1].axhline(0, ls="--", color="#364955")
        axes[1].set(xlabel="Predicted", ylabel="Observed − predicted", title="Residuals")
    for extension in ("png", "svg", "pdf"):
        figure.savefig(output / f"diagnostics.{extension}", dpi=180)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["explore", "regression", "classification", "predict"])
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sheet")
    parser.add_argument("--query")
    parser.add_argument("--target")
    parser.add_argument("--split", choices=["random", "time", "group", "spatial"], default="random")
    parser.add_argument("--split-column")
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--deduplicate", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    frame = read_table(source, args.sheet or 0, args.query)
    if frame.empty:
        parser.error("输入数据为空。")
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    if args.mode == "predict":
        if not args.model_dir:
            parser.error("推理需要 --model-dir，指向本项目生成且来源可信的模型目录。")
        from research import load
        schema = load(args.model_dir / "metrics.json")
        model = joblib.load(args.model_dir / "model.joblib")
        predicted = model.predict(prepare(frame, schema["numeric"], schema["categorical"]))
        pd.Series(predicted, name="predicted").to_csv(output / "predictions.csv", index_label="row_id")
        return
    duplicate_count = int(frame.duplicated().sum())
    save(output / "profile.json", {"source": source.name, "sha256": fingerprint(source), "rows": len(frame),
                                   "duplicates": duplicate_count, "duplicates_removed": duplicate_count if args.deduplicate else 0,
                                   "fields": {col: {"type": str(frame[col].dtype), "missing": int(frame[col].isna().sum()),
                                                    "unique": int(frame[col].nunique())} for col in frame}})
    if args.deduplicate:
        frame = frame.drop_duplicates()
    frame.to_csv(output / "clean.csv", index=False)
    if args.mode != "explore":
        if args.target not in frame:
            parser.error("请指定存在的 --target。")
        train_model(frame, args, output)


if __name__ == "__main__":
    main()
