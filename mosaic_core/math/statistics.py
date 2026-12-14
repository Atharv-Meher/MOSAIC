"""Statistical and ML baseline engine for CSV dataset analysis (07-mathematical-engine.md)."""

from __future__ import annotations

import io
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from mosaic_core.domain.errors import ValidationError


class StatisticsSolver:
    name = "sklearn_scipy_statistics_solver"
    version = "0.1.0"

    def supports(self, problem_ir: dict[str, Any]) -> bool:
        return problem_ir.get("domain") == "statistics"

    def validate_input(self, problem_ir: dict[str, Any]) -> list[dict[str, str]]:
        issues: list[dict[str, str]] = []
        if not problem_ir.get("_csv_bytes"):
            issues.append({"code": "MISSING_CSV", "message": "Statistics solver requires a CSV dataset artifact."})
        return issues

    def solve(self, problem_ir: dict[str, Any], budget: dict[str, Any] | None = None) -> dict[str, Any]:
        csv_bytes: bytes = problem_ir.get("_csv_bytes", b"")
        if not csv_bytes:
            return {"status": "needs_input", "reason": "No CSV dataset attached."}

        seed = int(problem_ir.get("_seed", 42))
        df = pd.read_csv(io.BytesIO(csv_bytes))
        if df.empty or len(df) < 5:
            raise ValidationError("CSV dataset must have at least 5 rows for statistical split and regression.")

        numeric_cols = [str(c) for c in df.select_dtypes(include=[np.number]).columns]
        if len(numeric_cols) < 1:
            raise ValidationError("CSV dataset must contain at least one numeric column.")

        # Descriptive statistics over complete dataset
        desc: dict[str, dict[str, float]] = {}
        for col in numeric_cols:
            series = df[col].dropna()
            desc[col] = {
                "count": int(len(series)),
                "mean": round(float(series.mean()), 6),
                "std": round(float(series.std(ddof=1)) if len(series) > 1 else 0.0, 6),
                "min": round(float(series.min()), 6),
                "median": round(float(series.median()), 6),
                "max": round(float(series.max()), 6),
            }

        regression_result: dict[str, Any] | None = None
        plot_png: bytes | None = None
        summary_csv: bytes | None = None

        clean_df = df[numeric_cols].dropna()
        if len(numeric_cols) >= 2 and len(clean_df) >= 5:
            # Target is the last numeric column unless 'y' or 'target' exists
            target_col = next((c for c in numeric_cols if c.lower() in ("y", "target")), numeric_cols[-1])
            feature_cols = [c for c in numeric_cols if c != target_col]

            X = clean_df[feature_cols].to_numpy(dtype=float)
            y = clean_df[target_col].to_numpy(dtype=float)

            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=seed
            )

            # Pipeline guarantees preprocessing (StandardScaler) fits ONLY on training split
            pipeline = Pipeline(
                [
                    ("scaler", StandardScaler()),
                    ("regressor", LinearRegression()),
                ]
            )
            pipeline.fit(X_train, y_train)
            y_pred_train = pipeline.predict(X_train)
            y_pred_test = pipeline.predict(X_test)

            # Also fit unscaled OLS for directly interpretable parameter recovery
            raw_ols = LinearRegression().fit(X_train, y_train)
            residuals_train = y_train - y_pred_train
            residuals_test = y_test - y_pred_test
            sigma_train = float(np.std(residuals_train, ddof=1)) if len(residuals_train) > 1 else 0.0
            ci_half = 1.96 * sigma_train
            coverage = (
                float(np.mean(np.abs(residuals_test) <= ci_half)) if ci_half > 0 else 1.0
            )

            regression_result = {
                "target": target_col,
                "features": feature_cols,
                "split": {"strategy": "train_test_split_80_20", "seed": seed, "n_train": int(len(X_train)), "n_test": int(len(X_test))},
                "coefficients": {col: round(float(coef), 6) for col, coef in zip(feature_cols, raw_ols.coef_)},
                "intercept": round(float(raw_ols.intercept_), 6),
                "metrics": {
                    "r2_train": round(float(r2_score(y_train, y_pred_train)), 6),
                    "r2_test": round(float(r2_score(y_test, y_pred_test)) if len(y_test) >= 2 else 1.0, 6),
                    "rmse_test": round(float(np.sqrt(mean_squared_error(y_test, y_pred_test))), 6),
                    "mae_test": round(float(mean_absolute_error(y_test, y_pred_test)), 6),
                    "interval_coverage_95": round(coverage, 4),
                    "residual_std_train": round(sigma_train, 6),
                },
            }

            plot_png = self._render_diagnostic_plot(
                feature_cols=feature_cols,
                target_col=target_col,
                X_train=X_train,
                y_train=y_train,
                X_test=X_test,
                y_test=y_test,
                y_pred_test=y_pred_test,
                raw_ols=raw_ols,
            )

            # Downloadable tabular prediction & residual CSV (UX spec 17 section 5)
            out_df = pd.DataFrame(X_test, columns=feature_cols)
            out_df[f"{target_col}_actual"] = y_test
            out_df[f"{target_col}_predicted"] = y_pred_test
            out_df["residual"] = residuals_test
            summary_csv = out_df.to_csv(index=False).encode("utf-8")

        return {
            "status": "solved",
            "solver": self.name,
            "solver_version": self.version,
            "method": "descriptive_stats_and_ols_regression" if regression_result else "descriptive_stats",
            "seed": seed,
            "solutions": [
                {
                    "row_count": int(len(df)),
                    "numeric_columns": numeric_cols,
                    "descriptive_statistics": desc,
                    "regression": regression_result,
                }
            ],
            "derivation": [
                f"Validated {len(df)} rows and {len(numeric_cols)} numeric columns.",
                (
                    f"Split data (80/20, seed={seed}), fitted StandardScaler + LinearRegression on train split only; "
                    f"test RMSE={regression_result['metrics']['rmse_test']}, R2={regression_result['metrics']['r2_test']}."
                    if regression_result
                    else "Computed descriptive statistics only (need >=2 numeric columns for regression)."
                ),
            ],
            "_artifacts": {
                "plot_png": plot_png,
                "table_csv": summary_csv,
            },
        }

    def _render_diagnostic_plot(
        self,
        *,
        feature_cols: list[str],
        target_col: str,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_test: np.ndarray,
        y_test: np.ndarray,
        y_pred_test: np.ndarray,
        raw_ols: LinearRegression,
    ) -> bytes:
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), dpi=120)
        # Left panel: scatter + fit (first feature if univariate, else actual vs predicted)
        ax0 = axes[0]
        if len(feature_cols) == 1:
            ax0.scatter(X_train[:, 0], y_train, label="Train", alpha=0.75, color="#2563eb")
            ax0.scatter(X_test[:, 0], y_test, label="Test", alpha=0.85, color="#16a34a", marker="^")
            xs = np.linspace(float(min(X_train[:, 0].min(), X_test[:, 0].min())), float(max(X_train[:, 0].max(), X_test[:, 0].max())), 100).reshape(-1, 1)
            ax0.plot(xs[:, 0], raw_ols.predict(xs), color="#dc2626", linewidth=2, label="OLS fit")
            ax0.set_xlabel(f"{feature_cols[0]} (units)")
            ax0.set_ylabel(f"{target_col} (units)")
            ax0.set_title(f"{target_col} vs {feature_cols[0]}")
        else:
            ax0.scatter(y_test, y_pred_test, alpha=0.85, color="#2563eb", label="Test predictions")
            lo, hi = float(min(y_test.min(), y_pred_test.min())), float(max(y_test.max(), y_pred_test.max()))
            ax0.plot([lo, hi], [lo, hi], "--", color="#dc2626", label="Identity y=x")
            ax0.set_xlabel(f"Actual {target_col} (units)")
            ax0.set_ylabel(f"Predicted {target_col} (units)")
            ax0.set_title("Actual vs Predicted (Test)")
        ax0.legend(frameon=False, fontsize=8)
        ax0.grid(alpha=0.25)

        # Right panel: residuals
        ax1 = axes[1]
        residuals = y_test - y_pred_test
        ax1.scatter(y_pred_test, residuals, color="#7c3aed", alpha=0.8)
        ax1.axhline(0.0, color="#6b7280", linestyle="--", linewidth=1.2)
        ax1.set_xlabel(f"Predicted {target_col} (units)")
        ax1.set_ylabel("Residual (actual - predicted)")
        ax1.set_title("Test Residual Diagnostic")
        ax1.grid(alpha=0.25)

        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        return buf.getvalue()
