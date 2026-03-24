import requests
import json
import datetime

def simulate_case(case_id, score, priority, report):
    tx_data = {"Amount": 100 if priority=="Low" else 500000, "Date": "2022-09-01"}
    bc_payload = {
        'case_id': case_id,
        'transaction_details': tx_data,
        'shap_values': "Simulated SHAP",
        'report': report,
        'risk_score': score,
        'priority': priority
    }
    # Log to node
    req = requests.post('http://localhost:5000/cases/new', json=bc_payload)
    print("New Case Response:", req.text)
    
    # Mine block
    req2 = requests.get('http://localhost:5000/mine')
    print("Mined Block:", req2.text)

if __name__ == "__main__":
    simulate_case("AML-100", 25, "Low", "Transaction behaves normally.")
    simulate_case("AML-101", 95, "Critical", "Transaction exhibits highly anomalous behavior!")
    simulate_case("AML-102", 15, "Low", "Standard payroll transaction.")
