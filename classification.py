import os
import warnings
import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import (accuracy_score, f1_score, classification_report,
                             confusion_matrix, ConfusionMatrixDisplay)

try:
    from IPython.display import display
except ImportError:
    display = print

warnings.filterwarnings("ignore")

DATA_PATH = "aqi.csv"
TARGET = "air_quality_status"
RANDOM_STATE = 42

df = pd.read_csv(DATA_PATH)
print("Raw shape:", df.shape)

# date is in dd-mm-yyyy format
df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")

# drop rows where the important columns are missing
df = df.dropna(subset=["date", "state", "area", TARGET]).copy()

# fill small gaps instead of dropping more rows
df["prominent_pollutants"] = df["prominent_pollutants"].fillna("Unknown")
df["number_of_monitoring_stations"] = df["number_of_monitoring_stations"].fillna(
    df["number_of_monitoring_stations"].median())

# one record per (date, area)
before = len(df)
df = df.drop_duplicates(subset=["date", "area"], keep="last")
print("Duplicates removed:", before - len(df))

df = df.sort_values("date").reset_index(drop=True)
print("Clean shape:", df.shape)
print("Date range:", df["date"].min().date(), "to", df["date"].max().date())
print()
print(df[TARGET].value_counts())

display(df.groupby(TARGET)["aqi_value"].agg(["min", "max", "count"]).sort_values("min"))

POLLUTANTS = ["PM2.5", "PM10", "CO", "NO2", "O3", "SO2", "NH3"]

def has_pollutant(text, name):
    return int(name in [p.strip() for p in str(text).split(",")])

for p in POLLUTANTS:
    df["has_" + p.replace(".", "")] = df["prominent_pollutants"].apply(lambda t: has_pollutant(t, p))

df["month"] = df["date"].dt.month
df["dayofweek"] = df["date"].dt.dayofweek
df["dayofyear"] = df["date"].dt.dayofyear

CAT_COLS = ["state", "area"]
NUM_COLS = (["number_of_monitoring_stations", "month", "dayofweek", "dayofyear"]
            + ["has_" + p.replace(".", "") for p in POLLUTANTS])
FEATURES = CAT_COLS + NUM_COLS

assert "aqi_value" not in FEATURES   # safety check against leakage
print("Features used:", FEATURES)

unique_dates = np.sort(df["date"].unique())
cutoff = unique_dates[int(len(unique_dates) * 0.80)]

train_df = df[df["date"] < cutoff]
test_df = df[df["date"] >= cutoff]

X_train, y_train = train_df[FEATURES], train_df[TARGET]
X_test, y_test = test_df[FEATURES], test_df[TARGET]

print("Train:", len(train_df), "|", train_df["date"].min().date(), "to", train_df["date"].max().date())
print("Test :", len(test_df), "|", test_df["date"].min().date(), "to", test_df["date"].max().date())
print()
print("Test class counts:")
print(y_test.value_counts())

def make_pipeline(model):
    prep = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT_COLS)],
        remainder="passthrough")
    return Pipeline([("prep", prep), ("model", model)])

models = {
    "Baseline (most frequent)": DummyClassifier(strategy="most_frequent"),
    "Random Forest": RandomForestClassifier(
        n_estimators=200, min_samples_leaf=3, class_weight="balanced_subsample",
        n_jobs=-1, random_state=RANDOM_STATE),
    "Hist Gradient Boosting": HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.1, random_state=RANDOM_STATE),
}

fitted, rows = {}, []
for name, m in models.items():
    pipe = make_pipeline(m).fit(X_train, y_train)
    pred = pipe.predict(X_test)
    fitted[name] = pipe
    rows.append({
        "Model": name,
        "Accuracy": accuracy_score(y_test, pred),
        "Macro F1": f1_score(y_test, pred, average="macro", zero_division=0),
        "Weighted F1": f1_score(y_test, pred, average="weighted", zero_division=0),
    })

results = pd.DataFrame(rows).sort_values("Macro F1", ascending=False).reset_index(drop=True)
display(results.round(4))

real_models = results[results["Model"] != "Baseline (most frequent)"]
best_name = real_models.iloc[0]["Model"]
best_model = fitted[best_name]
y_pred = best_model.predict(X_test)

baseline_f1 = results.loc[results["Model"] == "Baseline (most frequent)", "Macro F1"].iloc[0]
best_f1 = real_models.iloc[0]["Macro F1"]
print(f"Best model: {best_name}")
print(f"Macro F1 = {best_f1:.4f}  (baseline = {baseline_f1:.4f})")
print()
print(classification_report(y_test, y_pred, zero_division=0))

labels = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]
labels = [l for l in labels if l in set(y_test) | set(y_pred)]

cm = confusion_matrix(y_test, y_pred, labels=labels)
fig, ax = plt.subplots(figsize=(7, 6))
ConfusionMatrixDisplay(cm, display_labels=labels).plot(ax=ax, cmap="Blues", xticks_rotation=45, colorbar=False)
ax.set_title(f"Confusion matrix — {best_name}")
plt.tight_layout()
plt.show()

# row-normalised version: how much of each actual class is found (= recall)
cm_pct = pd.DataFrame(cm, index=labels, columns=labels)
display((cm_pct.div(cm_pct.sum(axis=1), axis=0) * 100).round(1))

from sklearn.inspection import permutation_importance

sample = test_df.sample(n=min(5000, len(test_df)), random_state=RANDOM_STATE)
imp = permutation_importance(best_model, sample[FEATURES], sample[TARGET],
                             scoring="f1_macro", n_repeats=3, random_state=RANDOM_STATE, n_jobs=1)

imp_df = (pd.DataFrame({"Feature": FEATURES, "Importance": imp.importances_mean})
          .sort_values("Importance", ascending=False).head(10))
display(imp_df.round(4))

os.makedirs("models", exist_ok=True)
joblib.dump({"pipeline": best_model, "features": FEATURES}, "models/air_quality_status_classifier.pkl")
print("Model saved: models/air_quality_status_classifier.pkl")

new_record = pd.DataFrame([{
    "state": "Gujarat", "area": "Ahmedabad",
    "number_of_monitoring_stations": 8,
    "month": 4, "dayofweek": 2, "dayofyear": 110,
    **{"has_" + p.replace(".", ""): int(p in ["PM2.5", "PM10"]) for p in POLLUTANTS},
}])[FEATURES]

print("Predicted status:", best_model.predict(new_record)[0])

# class probabilities (if the model supports them)
if hasattr(best_model, "predict_proba"):
    probs = pd.Series(best_model.predict_proba(new_record)[0], index=best_model.classes_)
    display(probs.sort_values(ascending=False).round(3))

