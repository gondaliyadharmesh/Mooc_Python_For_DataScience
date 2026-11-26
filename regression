import os
import warnings
import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

try:
    from IPython.display import display
except ImportError:
    display = print

warnings.filterwarnings("ignore")

DATA_PATH = "wildfires.csv"
RANDOM_STATE = 42
EXCLUDE_YEARS = [2024]     # 2024 looks incomplete — see the check below
N_TEST_YEARS = 2           # the latest 2 usable years are kept for testing

raw = pd.read_csv(DATA_PATH)
df = raw.rename(columns={raw.columns[3]: "burnt_share"})   # short name for the long column
print("Raw shape:", df.shape)

df = df.dropna(subset=["Entity", "Year", "burnt_share"]).copy()

# regions and continents have no country Code (or an OWID_ code) — remove them
is_country = df["Code"].notna() & ~df["Code"].astype(str).str.startswith("OWID")
removed = sorted(df.loc[~is_country, "Entity"].unique())
print(f"Removed {len(removed)} non-country entities, e.g.:", removed[:8])
df = df[is_country].copy()

print("Countries kept:", df["Entity"].nunique())
print("Years:", df["Year"].min(), "to", df["Year"].max())

year_check = df.groupby("Year")["burnt_share"].agg(["mean", "median", "count"]).round(3)
display(year_check)

ax = year_check["mean"].plot(kind="bar", figsize=(8, 3.5), color="#2A6BBF")
ax.set_ylabel("Mean burnt share (%)")
ax.set_title("Average burnt share by year")
plt.tight_layout()
plt.show()

df = df[~df["Year"].isin(EXCLUDE_YEARS)].copy()
print("Excluded years:", EXCLUDE_YEARS, "| remaining rows:", len(df))

df = df.sort_values(["Entity", "Year"]).reset_index(drop=True)
g = df.groupby("Entity")["burnt_share"]

df["lag1"] = g.shift(1)
df["lag2"] = g.shift(2)
df["lag3"] = g.shift(3)
df["roll3"] = g.transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
df["hist_mean"] = g.transform(lambda s: s.shift(1).expanding().mean())

FEATURES = ["lag1", "lag2", "lag3", "roll3", "hist_mean"]
TARGET = "burnt_share"

data = df.dropna(subset=FEATURES).copy()
print("Rows with full history:", len(data))
print("Years available:", [int(y) for y in sorted(data["Year"].unique())])

                           years = [int(y) for y in sorted(data["Year"].unique())]
test_years = years[-N_TEST_YEARS:]
train_years = years[:-N_TEST_YEARS]

train_df = data[data["Year"].isin(train_years)]
test_df = data[data["Year"].isin(test_years)]

X_train, y_train = train_df[FEATURES], train_df[TARGET]
X_test, y_test = test_df[FEATURES], test_df[TARGET]

print("Train years:", train_years[0], "-", train_years[-1], "| rows:", len(train_df))
print("Test years :", test_years, "| rows:", len(test_df))

                                    def evaluate(name, y_true, y_hat):
    mse = mean_squared_error(y_true, y_hat)
    return {"Model": name,
            "MAE": mean_absolute_error(y_true, y_hat),
            "MSE": mse,
            "RMSE": np.sqrt(mse),
            "R2": r2_score(y_true, y_hat)}

rows = [
    evaluate("Baseline: last year's value", y_test, X_test["lag1"]),
    evaluate("Baseline: country average", y_test, X_test["hist_mean"]),
]

models = {
    "Linear Regression": LinearRegression(),
    "Random Forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=3,
                                           n_jobs=-1, random_state=RANDOM_STATE),
    "Gradient Boosting": GradientBoostingRegressor(n_estimators=200, learning_rate=0.05,
                                                   max_depth=3, random_state=RANDOM_STATE),
}

fitted = {}
for name, m in models.items():
    m.fit(X_train, y_train)
    pred = np.clip(m.predict(X_test), 0, 100)      # share cannot be below 0 or above 100
    fitted[name] = m
    rows.append(evaluate(name, y_test, pred))

results = pd.DataFrame(rows).sort_values("RMSE").reset_index(drop=True)
display(results.round(4))

                                    real = results[~results["Model"].str.startswith("Baseline")]
best_name = real.iloc[0]["Model"]
best_model = fitted[best_name]
best_pred = np.clip(best_model.predict(X_test), 0, 100)

best_row = real.iloc[0]
base_rmse = results.loc[results["Model"].str.startswith("Baseline"), "RMSE"].min()
print(f"Best model: {best_name}")
print(f"RMSE = {best_row['RMSE']:.3f} | R2 = {best_row['R2']:.3f} | best baseline RMSE = {base_rmse:.3f}")
if best_row["RMSE"] >= base_rmse:
    print("Note: the model does not beat the best simple baseline.")

comparison = test_df[["Entity", "Year"]].copy()
comparison["Actual"] = y_test.values
comparison["Predicted"] = best_pred
comparison["Abs error"] = (comparison["Actual"] - comparison["Predicted"]).abs()

print("\nBiggest errors:")
display(comparison.sort_values("Abs error", ascending=False).head(10).round(3))

                                    fig, ax = plt.subplots(figsize=(5.5, 5.5))
ax.scatter(comparison["Actual"], comparison["Predicted"], s=14, alpha=0.6, color="#2A6BBF")
lim = max(comparison["Actual"].max(), comparison["Predicted"].max()) * 1.05
ax.plot([0, lim], [0, lim], "--", color="#F5B02E", label="perfect prediction")
ax.set_xlabel("Actual burnt share (%)")
ax.set_ylabel("Predicted burnt share (%)")
ax.set_title(f"Actual vs Predicted — {best_name}")
ax.legend()
plt.tight_layout()
plt.show()

if hasattr(best_model, "feature_importances_"):
    display(pd.Series(best_model.feature_importances_, index=FEATURES)
            .sort_values(ascending=False).round(3).rename("Importance"))

                                    os.makedirs("models", exist_ok=True)
joblib.dump({"model": best_model, "features": FEATURES}, "models/wildfire_regressor.pkl")
print("Model saved: models/wildfire_regressor.pkl")

def forecast_next_year(country):
    hist = df[df["Entity"] == country].sort_values("Year")
    if len(hist) < 3:
        raise ValueError("Need at least 3 past years for this country")
    s = hist["burnt_share"]
    row = pd.DataFrame([{
        "lag1": s.iloc[-1], "lag2": s.iloc[-2], "lag3": s.iloc[-3],
        "roll3": s.iloc[-3:].mean(), "hist_mean": s.mean(),
    }])[FEATURES]
    next_year = int(hist["Year"].iloc[-1]) + 1
    return next_year, float(np.clip(best_model.predict(row)[0], 0, 100))

example_country = test_df["Entity"].iloc[0]
year, value = forecast_next_year(example_country)
print(f"{example_country}: predicted burnt share for {year} (year after the last year used) = {value:.3f} %")

                                    
