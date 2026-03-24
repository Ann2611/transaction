import hashlib
import json

def verify_ledger(file_path='blockchain.json'):
    try:
        with open(file_path, 'r') as f:
            chain = json.load(f)
    except FileNotFoundError:
        print("❌ Ledger file not found. Ensure 'blockchain.json' exists.")
        return False

    print(f"--- Starting Audit of {len(chain)} Blocks ---")
    
    for i in range(1, len(chain)):
        prev_block = chain[i-1]
        curr_block = chain[i]

        # 1. Verify the Cryptographic Linkage
        expected_prev_hash = hashlib.sha256(json.dumps(prev_block, sort_keys=True).encode()).hexdigest()
        if curr_block['previous_hash'] != expected_prev_hash:
            print(f"❌ TAMPER ALERT: Block {i} link is broken!")
            print(f"Expected: {expected_prev_hash}\nFound:    {curr_block['previous_hash']}")
            return False

        # 2. Verify Proof of Work
        last_proof = prev_block['proof']
        proof = curr_block['proof']
        last_hash = curr_block['previous_hash']
        
        guess = f'{last_proof}{proof}{last_hash}'.encode()
        guess_hash = hashlib.sha256(guess).hexdigest()
        
        if not guess_hash.startswith("0000"):
            print(f"⚠️ SECURITY ALERT: Block {i} proof of work is invalid or tampered!")
            return False

    print("✅ AUDIT COMPLETE: All AI reports are authentic and untampered.")
    return True

if __name__ == "__main__":
    verify_ledger()
