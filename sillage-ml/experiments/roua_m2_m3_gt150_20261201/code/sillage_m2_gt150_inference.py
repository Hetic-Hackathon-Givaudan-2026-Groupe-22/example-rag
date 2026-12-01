from pathlib import Path
import sys
import json
import hashlib
import pandas as pd
import numpy as np
from joblib import load

ROOT = Path.home() / "Projects" / "Givaudan"

M2 = ROOT / "SILLAGE_ROUA_PUBLICATION_ISOLEE_20261201/sillage-ml/m2_classifier_v2"
GT = ROOT / "SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv"
MODEL = M2 / "artifacts/comparison_v2/model_v2.joblib"
OUT = ROOT / "SILLAGE_M2_GT150_INFERENCE_20261201"

# Charger les fonctions originales de M2
sys.path.insert(0, str(M2))
from sillage_v2.features import (
    FEATURE_COLUMNS,
    features_for_new_topic
)

# Ne pas écraser une expérience précédente
if OUT.exists():
    raise SystemExit(f"Sortie déjà présente : {OUT}")

# Lecture des données et du modèle local de confiance
data = pd.read_csv(GT, low_memory=False)
saved = load(MODEL)
model = saved["model"]

if list(saved["feature_columns"]) != FEATURE_COLUMNS:
    raise ValueError("Features incompatibles avec le modèle")

required = {
    "topic_id", "country_iso2", "period_start",
    "value", "query_original", "source_url",
    "normalization_scope_id", "is_synthetic",
    "data_status"
}
if not required.issubset(data.columns):
    raise ValueError(f"Colonnes absentes : {required - set(data.columns)}")

# Uniquement les observations réelles admissibles
data = data.loc[
    (data["is_synthetic"].astype(str).str.lower() == "false")
    & (data["data_status"] == "TECHNICAL_PASS_NOT_BUSINESS_VALIDATED")
].copy()

if data.empty:
    raise ValueError("Aucune observation admissible")

# Ne pas inférer sur les sujets de l'entraînement
training_ids = set(saved["training_topic_ids"])
data["topic_id"] = data["topic_id"].astype(str).str.strip()
data = data.loc[~data["topic_id"].isin(training_ids)].copy()

predictions = []
audit = []

for topic, group in data.groupby("topic_id"):
    try:
        if group.duplicated(["country_iso2", "period_start"]).any():
            raise ValueError("Doublons pays/mois")

        scopes = group.groupby("country_iso2")["normalization_scope_id"].nunique()
        if (scopes > 1).any():
            raise ValueError("Plusieurs normalisations pour un pays")

        frame = group.rename(columns={
            "country_iso2": "zone",
            "period_start": "mois",
            "value": "indice_0_100"
        })[["zone", "mois", "indice_0_100"]].copy()

        frame["mois"] = pd.to_datetime(
            frame["mois"], errors="raise"
        ).dt.strftime("%Y-%m")

        # Extraction avec le code M2 historique
        features = features_for_new_topic(frame)

        X = pd.DataFrame([features])[FEATURE_COLUMNS]
        prediction = int(model.predict(X.to_numpy(float))[0])
        score = float(model.predict_proba(X.to_numpy(float))[0, 1])

        predictions.append({
            "topic_id": topic,
            "prediction": "tendance" if prediction == 1 else "buzz",
            "score_tendance_non_calibre": score,
            "n_pays_observes": group["country_iso2"].nunique(),
            "n_observations": len(group),
            "statut": "EXPLORATOIRE_NON_VALIDE",
            **features
        })

        audit.append({"topic_id": topic, "statut": "PREDIT"})

    except (ValueError, KeyError, TypeError) as exc:
        audit.append({
            "topic_id": topic,
            "statut": "EXCLU",
            "motif": str(exc)
        })

OUT.mkdir(parents=True)
pd.DataFrame(predictions).to_csv(
    OUT / "predictions_gt150_exploratoires.csv", index=False
)
pd.DataFrame(audit).to_csv(
    OUT / "audit_gt150.csv", index=False
)

manifest = {
    "source": str(GT),
    "source_sha256": hashlib.sha256(GT.read_bytes()).hexdigest(),
    "model": str(MODEL),
    "model_sha256": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
    "training_topics_excluded": len(training_ids),
    "n_predicted": len(predictions),
    "n_excluded": sum(x["statut"] == "EXCLU" for x in audit),
    "evaluation": "inference_only_no_ground_truth",
    "warning": "Scores non calibres ; aucune validation GT150"
}

(OUT / "manifest.json").write_text(
    json.dumps(manifest, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print("\n=== RESULTATS M2 GT150 ===")
print(json.dumps({
    "predictions": len(predictions),
    "exclusions": manifest["n_excluded"],
    "dossier": str(OUT)
}, indent=2, ensure_ascii=False))
