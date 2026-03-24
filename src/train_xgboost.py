import numpy as np

import pandas as pd
import joblib
import os
import json
from imblearn.under_sampling import RandomUnderSampler
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBClassifier

def run_eda_and_train(dataset_path: str):
    print(f"Loading dataset from: {dataset_path}")
    df = pd.read_csv(dataset_path)
    df.drop_duplicates(inplace=True)
    
    # Process Timestamps
    df["Timestamp"] = pd.to_datetime(df["Timestamp"])
    df["Date"] = df["Timestamp"].dt.date
    df["Day"] = df["Timestamp"].dt.day_name()
    df["Time"] = df["Timestamp"].dt.time
    df.drop(columns=["Timestamp"], inplace=True)

    print("--- Running EDA ---")
    total_tx = len(df)
    fraud_tx = df["Is Laundering"].sum()
    fraud_pct = (fraud_tx / total_tx) * 100
    
    # Calculate some generic statistics for the Agent to use
    eda_summary = {
        "dataset_statistics": {
            "total_transactions_analyzed": int(total_tx),
            "total_fraud_detected": int(fraud_tx),
            "fraud_percentage": f"{fraud_pct:.2f}%"
        },
        "top_receiving_currencies": df['Receiving Currency'].value_counts().head(5).to_dict(),
        "top_payment_formats": dict((str(k), v) for k, v in df['Payment Format'].value_counts().head(5).items())
    }
    
    # Save the EDA context
    os.makedirs('src', exist_ok=True)
    with open('src/eda_summary.json', 'w') as f:
        json.dump(eda_summary, f, indent=4)
        
    print("EDA Saved to src/eda_summary.json")
    print(json.dumps(eda_summary, indent=2))

    print("--- Training XGBoost Model ---")
    X = df.drop(['Is Laundering'], axis=1)
    y = df['Is Laundering']

    undersampler = RandomUnderSampler()
    X_res, y_res = undersampler.fit_resample(X, y)

    X_train, X_test, y_train, y_test = train_test_split(X_res, y_res, test_size=0.2, random_state=42)

    categorical = ['From Bank', 'Account', 'To Bank', 'Account.1', 'Receiving Currency', 'Payment Currency', 'Payment Format', 'Day']
    numeric = ['Amount Received', 'Amount Paid']
    
    # Ensure all categorical columns are mostly treated as strings
    for col in categorical:
        if col in X_train.columns:
            X_train[col] = X_train[col].astype(str)
            X_test[col] = X_test[col].astype(str)

    ohe = Pipeline([('Encoder', OneHotEncoder(drop='first', handle_unknown='ignore'))])
    transformer = ColumnTransformer([
        ('One Hot Encoding', ohe, categorical),
        ('Numeric', 'passthrough', numeric)
    ], remainder='drop')

    model = Pipeline([
        ('Transformer', transformer),
        ('Estimator', XGBClassifier(random_state=42, eval_metric='logloss'))
    ])

    model.fit(X_train, y_train)
    
    print(f"Training accuracy: {model.score(X_train, y_train):.2f}")
    print(f"Testing accuracy: {model.score(X_test, y_test):.2f}")

    joblib.dump(model, 'src/model.joblib')
    print("Model successfully saved to src/model.joblib!")

if __name__ == "__main__":
    dataset_path = r"C:\Users\annma\Downloads\HI-Small_Trans.csv"
    run_eda_and_train(dataset_path)
