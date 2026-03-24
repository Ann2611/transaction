import uuid
import os
from flask import Flask, jsonify, request
from src.blockchain import Blockchain
import argparse

# Instantiate the Node
app = Flask(__name__)

# Generate a globally unique address for this node
node_identifier = str(uuid.uuid4()).replace('-', '')

# Read storage file from env var (set by demo_multinode.py for each subprocess).
# Falls back to 'blockchain.json' when run manually.
_storage_file = os.environ.get('BLOCKCHAIN_STORAGE', 'blockchain.json')

# Blockchain is always initialised at module level — never None when routes run.
blockchain = Blockchain(storage_file=_storage_file)

@app.route('/mine', methods=['GET'])
def mine():
    # We run the proof of work algorithm to get the next proof...
    last_block = blockchain.last_block
    proof = blockchain.proof_of_work(last_block)

    # We must receive a reward for finding the proof.
    # The sender is "0" to signify that this node has mined a new case.
    # For this implementation, we might not need "rewards" since it's just storing data,
    # but we can add a system log case if needed, or simply leave the cases from the pending pool.

    # Forge the new Block by adding it to the chain
    previous_hash = blockchain.hash(last_block)
    block = blockchain.new_block(proof, previous_hash)

    response = {
        'message': "New Block Forged",
        'index': block['index'],
        'cases': block['cases'],
        'proof': block['proof'],
        'previous_hash': block['previous_hash'],
    }
    return jsonify(response), 200

@app.route('/cases/new', methods=['POST'])
def new_case():
    values = request.get_json()

    # Check that the required fields are in the POST'ed data
    required = ['case_id', 'transaction_details', 'shap_values', 'report', 'risk_score', 'priority']
    if not all(k in values for k in required):
        return 'Missing values', 400

    # Create a new case record
    index = blockchain.new_case(
        values['case_id'],
        values['transaction_details'],
        values['shap_values'],
        values['report'],
        values['risk_score'],
        values['priority']
    )

    response = {'message': f'Case will be added to Block {index}'}
    return jsonify(response), 201

@app.route('/chain', methods=['GET'])
def full_chain():
    response = {
        'chain': blockchain.chain,
        'length': len(blockchain.chain),
    }
    return jsonify(response), 200

@app.route('/nodes/register', methods=['POST'])
def register_nodes():
    values = request.get_json()

    nodes = values.get('nodes')
    if nodes is None:
        return "Error: Please supply a valid list of nodes", 400

    for node in nodes:
        blockchain.register_node(node)

    response = {
        'message': 'New nodes have been added',
        'total_nodes': list(blockchain.nodes),
    }
    return jsonify(response), 201

@app.route('/nodes/resolve', methods=['GET'])
def consensus():
    replaced = blockchain.resolve_conflicts()

    if replaced:
        response = {
            'message': 'Our chain was replaced',
            'new_chain': blockchain.chain
        }
    else:
        response = {
            'message': 'Our chain is authoritative',
            'chain': blockchain.chain
        }

    return jsonify(response), 200

@app.route('/verify', methods=['GET'])
def verify_reports():
    try:
        is_valid = blockchain.valid_chain(blockchain.chain)
        if is_valid:
            response = {
                'status': 'Secure',
                'valid': True,
                'message': 'All anomaly reports are verified and secure.'
            }
        else:
            response = {
                'status': 'TAMPERED',
                'valid': False,
                'message': 'ALARM: Report history has been tampered with!'
            }
    except Exception as e:
        response = {
            'status': 'ERROR',
            'valid': False,
            'message': f'Verification failed with error: {str(e)}'
        }
    return jsonify(response), 200

@app.route('/reload', methods=['POST'])
def reload_chain():
    """
    Force-reload the chain from the storage file on disk.
    Used by the tamper demo: after corrupting the JSON file we call /reload
    so the in-memory chain reflects the tampered data, then /verify detects it.
    This avoids killing/restarting the node (which causes Windows port conflicts).
    """
    try:
        blockchain.chain = []
        blockchain.load_chain()
        return jsonify({
            'message': 'Chain reloaded from disk',
            'length': len(blockchain.chain)
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run a Blockchain node.')
    parser.add_argument('-p', '--port', type=int, default=5000, help='port to listen on')
    parser.add_argument('-s', '--storage', type=str, default=None,
                        help='storage JSON file (overrides BLOCKCHAIN_STORAGE env var)')
    args = parser.parse_args()

    # If --storage was given on the CLI, re-initialise blockchain with that file.
    if args.storage and args.storage != _storage_file:
        blockchain = Blockchain(storage_file=args.storage)

    app.run(host='0.0.0.0', port=args.port, use_reloader=False, threaded=True)
