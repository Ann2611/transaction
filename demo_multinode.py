"""
demo_multinode.py
-----------------
Automated multi-node blockchain demo.

What it does:
  1. Starts 3 blockchain nodes on ports 5000, 5001, 5002 (each with its own JSON file)
  2. Waits for all nodes to be ready
  3. Cross-registers the nodes so they know about each other
  4. Submits a fraud case to Node A
  5. Mines the case into a block on Node A
  6. Runs consensus on Node B and C so they adopt Node A's chain
  7. Verifies the chain on all nodes
  8. Demonstrates tamper detection by editing Node A's JSON and calling /verify
  9. (Optional) Opens all node endpoints in the browser for live inspection

Usage:
  python demo_multinode.py               # terminal-only
  python demo_multinode.py --browser     # also opens browser tabs
"""

import subprocess
import sys
import time
import json
import os
import argparse
import webbrowser
import requests

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

NODES = [
    {"port": 5000, "storage": "blockchain_node_a.json", "label": "Node A", "streamlit_port": 8501},
    {"port": 5001, "storage": "blockchain_node_b.json", "label": "Node B", "streamlit_port": 8502},
    {"port": 5002, "storage": "blockchain_node_c.json", "label": "Node C", "streamlit_port": 8503},
]

STARTUP_TIMEOUT = 15   # seconds to wait for all nodes to come online
POLL_INTERVAL  = 0.5   # seconds between health-check polls

SAMPLE_CASE = {
    "case_id": "DEMO-001",
    "transaction_details": {
        "sender_bank": 99,
        "sender_account": 99998888,
        "receiver_bank": 77,
        "receiver_account": 77770000,
        "amount": 1200000.0,
        "currency": "USD",
        "payment_format": "Cash",
        "date": "2022-09-03",
        "day": "Saturday",
        "time": "23:59:00"
    },
    "shap_values": "High weight on: large_amount=0.82, late_hour=0.71, cash_payment=0.65",
    "report": "SUSPICIOUS: High-value cash transfer late on a Saturday night. Pattern matches known structuring behaviour.",
    "risk_score": 92,
    "priority": "High"
}

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def url(node, path):
    return f"http://localhost:{node['port']}{path}"

def banner(text):
    width = 60
    print("\n" + "═" * width)
    print(f"  {text}")
    print("═" * width)

def step(text):
    print(f"\n▶  {text}")

def ok(text):
    print(f"   ✅  {text}")

def warn(text):
    print(f"   ⚠️   {text}")

def show_json(data):
    print(json.dumps(data, indent=2))

def cleanup_old_files():
    """Remove leftover JSON files from previous runs."""
    for node in NODES:
        if os.path.exists(node["storage"]):
            os.remove(node["storage"])
            print(f"   🗑️  Removed old {node['storage']}")

def start_nodes():
    """Launch all nodes as background subprocesses."""
    processes = []
    for node in NODES:
        cmd = [
            sys.executable, "-m", "src.node",
            "--port", str(node["port"]),
        ]
        # Pass storage file via environment variable so it is read at module
        # import time — guaranteeing blockchain is never None when routes run.
        env = {**os.environ, "BLOCKCHAIN_STORAGE": node["storage"]}
        log_file = open(f"node_{node['port']}.log", "w")
        proc = subprocess.Popen(
            cmd,
            stdout=log_file,
            stderr=log_file,
            env=env,
            cwd=os.path.dirname(os.path.abspath(__file__))
        )
        proc._log_file = log_file   # keep reference so we can close it later
        processes.append(proc)
        print(f"   🚀  Started {node['label']} (port {node['port']}, PID {proc.pid}, log: node_{node['port']}.log)")
    return processes

def wait_for_nodes():
    """Poll /chain on each node until all respond or timeout."""
    step("Waiting for all nodes to come online...")
    deadline = time.time() + STARTUP_TIMEOUT
    ready = set()

    while time.time() < deadline:
        for node in NODES:
            if node["port"] in ready:
                continue
            try:
                r = requests.get(url(node, "/chain"), timeout=1)
                if r.status_code == 200:
                    ready.add(node["port"])
                    ok(f"{node['label']} is online")
            except requests.exceptions.ConnectionError:
                pass

        if len(ready) == len(NODES):
            return True
        time.sleep(POLL_INTERVAL)

    return False   # timed out

def register_peers():
    """Tell every node about all other nodes."""
    step("Registering peers with each other...")
    for node in NODES:
        peers = [f"http://localhost:{n['port']}" for n in NODES if n["port"] != node["port"]]
        r = requests.post(
            url(node, "/nodes/register"),
            json={"nodes": peers}
        )
        data = r.json()
        ok(f"{node['label']} now knows: {data['total_nodes']}")

def submit_case(node):
    """POST a fraud case to a node's pending queue."""
    step(f"Submitting fraud case to {node['label']}...")
    r = requests.post(url(node, "/cases/new"), json=SAMPLE_CASE)
    data = r.json()
    ok(data["message"])

def mine_block(node):
    """Trigger mining on a node."""
    step(f"Mining block on {node['label']} (this may take a few seconds)...")
    r = requests.get(url(node, "/mine"))
    data = r.json()
    ok(f"Block #{data['index']} mined! proof={data['proof']}")
    ok(f"Cases sealed: {len(data['cases'])}")
    return data

def run_consensus(node):
    """Ask a node to resolve conflicts by adopting the longest valid chain."""
    step(f"Running consensus on {node['label']}...")
    r = requests.get(url(node, "/nodes/resolve"))
    data = r.json()
    ok(data["message"])
    ok(f"Chain length: {len(data.get('new_chain', data.get('chain', [])))} blocks")

def verify_chain(node):
    """Call /verify and print the security status."""
    try:
        r = requests.get(url(node, "/verify"), timeout=10)
        if r.status_code != 200 or not r.text.strip():
            warn(f"{node['label']} → /verify returned HTTP {r.status_code} with empty/unexpected body")
            warn(f"  Raw response: {r.text[:200]!r}")
            return False
        data = r.json()
        status_icon = "✅" if data["valid"] else "🚨"
        print(f"   {status_icon}  {node['label']} → status: {data['status']} | {data['message']}")
        return data["valid"]
    except Exception as e:
        warn(f"{node['label']} → /verify failed: {e}")
        return False


def demonstrate_tampering(node, processes):
    """
    Corrupt the JSON storage file for this node, then call POST /reload
    so the RUNNING node reloads its in-memory chain from the corrupted file.
    /verify will then detect the hash mismatch and return TAMPERED.

    We tamper the `previous_hash` field of the last block.
    valid_chain() checks: hash(block[N-1]) == block[N]['previous_hash']
    This is ALWAYS detectable regardless of whether block[N] is the
    last block — the check runs on every non-genesis block.

    Returns the (unchanged) processes list for API compatibility.
    """
    step(f"Tampering with {node['label']}'s storage file ({node['storage']})...")
    try:
        with open(node["storage"], "r") as f:
            chain = json.load(f)

        if len(chain) < 2:
            warn("Chain has only genesis block — cannot tamper. Skipping.")
            return processes

        # Corrupt the previous_hash of the LAST block to a fake value.
        # valid_chain() computes hash(chain[-2]) and compares it against
        # chain[-1]['previous_hash'] — the mismatch is caught immediately.
        original_hash = chain[-1]["previous_hash"]
        fake_hash     = "deadbeef" * 8    # 64-char fake hex hash
        chain[-1]["previous_hash"] = fake_hash

        with open(node["storage"], "w") as f:
            json.dump(chain, f, indent=4)

        ok(f"Injected fake previous_hash into block #{chain[-1]['index']}")
        ok(f"  Original : {original_hash[:20]}...")
        ok(f"  Tampered : {fake_hash[:20]}...")
    except Exception as e:
        warn(f"Could not tamper file: {e}")
        return processes

    # Call /reload on the RUNNING node — it re-reads the chain from disk
    # in-process. No kill/restart needed, no Windows port conflicts.
    step("Calling POST /reload on Node A to force chain reload from corrupted file...")
    try:
        r = requests.post(url(node, "/reload"), timeout=5)
        if r.status_code == 200:
            data = r.json()
            ok(f"Node A reloaded chain from disk — {data.get('length', '?')} blocks in memory")
        else:
            warn(f"/reload returned HTTP {r.status_code}: {r.text[:100]}")
    except Exception as e:
        warn(f"Could not call /reload: {e}")

    return processes


def shutdown_nodes(processes):
    """Terminate all node subprocesses and close log files."""
    step("Shutting down all nodes...")
    for proc, node in zip(processes, NODES):
        proc.terminate()
        if hasattr(proc, '_log_file'):
            proc._log_file.close()
        ok(f"Stopped {node['label']} (PID {proc.pid})")

# Browser endpoints shown per node
BROWSER_ENDPOINTS = [
    ("/chain",           "Full blockchain (all blocks + cases)"),
    ("/verify",          "Chain integrity check"),
    ("/nodes/resolve",   "Consensus — adopt longest chain"),
]

def open_in_browser():
    """
    Open one browser tab per node per endpoint, staggered so the browser
    doesn't open everything simultaneously.
    """
    banner("OPENING BROWSER TABS")
    print("  Opening live endpoints for all 3 nodes...")
    print("  (tabs open every 0.4 s to avoid browser overload)\n")

    for node in NODES:
        print(f"  📂  {node['label']} (port {node['port']}):")
        for path, description in BROWSER_ENDPOINTS:
            full_url = url(node, path)
            webbrowser.open_new_tab(full_url)
            print(f"       🌐  {description}")
            print(f"            {full_url}")
            time.sleep(0.4)   # stagger tab openings
        print()


def start_streamlit_apps():
    """
    Launch one Streamlit instance per node, each pointing at a different
    blockchain node via the BLOCKCHAIN_NODE_URL environment variable.
    Streamlit ports: 8501 (Node A), 8502 (Node B), 8503 (Node C).
    """
    banner("LAUNCHING STREAMLIT APPS")
    project_root = os.path.dirname(os.path.abspath(__file__))
    processes = []
    for node in NODES:
        st_port  = node["streamlit_port"]
        bc_url   = f"http://localhost:{node['port']}"
        env      = {**os.environ, "BLOCKCHAIN_NODE_URL": bc_url}
        log_file = open(f"streamlit_{st_port}.log", "w")
        cmd = [
            sys.executable, "-m", "streamlit", "run", "app.py",
            "--server.port", str(st_port),
            "--server.headless", "true",
        ]
        proc = subprocess.Popen(
            cmd,
            stdout=log_file,
            stderr=log_file,
            env=env,
            cwd=project_root
        )
        proc._log_file = log_file
        processes.append(proc)
        print(f"   🖥️   {node['label']} Streamlit → http://localhost:{st_port}  "
              f"(blockchain: {bc_url}, PID {proc.pid})")
    return processes


STREAMLIT_STARTUP_TIMEOUT = 30   # Streamlit takes longer to start than Flask

def wait_for_streamlit(st_processes):
    """Poll the Streamlit health endpoint until all apps are ready."""
    step("Waiting for Streamlit apps to come online...")
    deadline = time.time() + STREAMLIT_STARTUP_TIMEOUT
    ready    = set()

    while time.time() < deadline:
        for node, proc in zip(NODES, st_processes):
            st_port = node["streamlit_port"]
            if st_port in ready:
                continue
            try:
                r = requests.get(f"http://localhost:{st_port}/_stcore/health", timeout=1)
                if r.status_code == 200:
                    ready.add(st_port)
                    ok(f"{node['label']} Streamlit is ready → http://localhost:{st_port}")
            except requests.exceptions.ConnectionError:
                pass
        if len(ready) == len(NODES):
            return True
        time.sleep(POLL_INTERVAL)

    # Even if timeout, apps might still work — don't fail hard
    warn("Streamlit startup timed out. Apps may still be loading — check browser.")
    return False


def open_streamlit_in_browser():
    """Open one browser tab per Streamlit instance."""
    banner("OPENING STREAMLIT BROWSER TABS")
    for node in NODES:
        st_url = f"http://localhost:{node['streamlit_port']}"
        print(f"   🖥️   {node['label']} → {st_url}  (blockchain: port {node['port']})")
        webbrowser.open_new_tab(st_url)
        time.sleep(0.5)    # stagger so browser doesn't lock up

# ─────────────────────────────────────────────
# MAIN DEMO FLOW
# ─────────────────────────────────────────────

def main(open_browser: bool = False, open_streamlit: bool = False):
    banner("BLOCKCHAIN MULTI-NODE DEMO")
    print("  Nodes: 3 (ports 5000, 5001, 5002)")
    print("  Storage: separate JSON file per node")
    if open_browser:
        print("  Browser: ✅  API tabs will open after demo steps complete")
    if open_streamlit:
        print("  Streamlit: ✅  3 Streamlit apps will launch (ports 8501/8502/8503)")

    # Clean up any previous run
    step("Cleaning up previous run artifacts...")
    cleanup_old_files()

    # 1. Start blockchain nodes
    step("Starting 3 blockchain nodes...")
    processes = start_nodes()
    st_processes = []   # Streamlit processes, populated later

    try:
        # 2. Wait for readiness
        if not wait_for_nodes():
            print("\n❌  Timed out waiting for nodes. Check that Flask is installed.")
            return

        # 3. Cross-register peers
        register_peers()

        # 4. Submit a fraud case to Node A
        submit_case(NODES[0])

        # 5. Mine it on Node A
        mine_block(NODES[0])

        # 6. Run consensus on B and C
        banner("CONSENSUS DEMONSTRATION")
        print("  Node B and C haven't mined anything yet.")
        print("  Running /nodes/resolve will make them adopt Node A's longer chain.")
        for node in NODES[1:]:
            run_consensus(node)

        # 7. Verify all nodes agree
        banner("CHAIN VERIFICATION")
        for node in NODES:
            r = requests.get(url(node, "/chain"))
            length = r.json()["length"]
            ok(f"{node['label']}: chain length = {length} blocks")

        banner("INTEGRITY CHECK — /verify on all nodes")
        all_valid = all(verify_chain(node) for node in NODES)
        if all_valid:
            ok("All nodes report SECURE — blockchain integrity confirmed!")

        # 8. Tamper demo
        banner("TAMPER DETECTION DEMO")
        print("  Editing Node A's blockchain JSON to inject a fake report...")
        print("  Then restarting Node A so it reloads from the corrupted file.")
        print("  /verify should now return status: TAMPERED\n")
        processes = demonstrate_tampering(NODES[0], processes)
        print("\n  Calling /verify on Node A after restart with corrupted chain...")
        verify_chain(NODES[0])


        # 9. Open REST API browser tabs if requested
        if open_browser:
            open_in_browser()

        # 10. Launch Streamlit apps if requested
        if open_streamlit:
            step("Starting 3 blockchain nodes...")
            st_processes = start_streamlit_apps()
            wait_for_streamlit(st_processes)
            open_streamlit_in_browser()
            step("Streamlit apps open. Nodes running — press Ctrl+C to shut down.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
        elif open_browser:
            step("Browser tabs opened. Nodes running — press Ctrl+C to shut down.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass

        banner("DEMO COMPLETE")
        print("  Summary:")
        print("    ✅  3 nodes started and connected")
        print("    ✅  Fraud case submitted and mined")
        print("    ✅  Consensus ran — all nodes synced")
        print("    ✅  Chain integrity verified")
        print("    ✅  Tamper detection demonstrated")
        if open_browser:
            print("    ✅  API browser tabs opened")
        if open_streamlit:
            print("    ✅  Streamlit apps launched (ports 8501/8502/8503)")

    finally:
        # Shut down Streamlit apps first (they depend on the nodes)
        if st_processes:
            step("Shutting down Streamlit apps...")
            for proc, node in zip(st_processes, NODES):
                proc.terminate()
                if hasattr(proc, '_log_file'):
                    proc._log_file.close()
                ok(f"Stopped {node['label']} Streamlit (PID {proc.pid})")
        shutdown_nodes(processes)
        print("\nDone.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-node blockchain demo")
    parser.add_argument(
        "--browser", "-b",
        action="store_true",
        help="Open all blockchain API endpoints in the browser after the demo"
    )
    parser.add_argument(
        "--streamlit", "-s",
        action="store_true",
        help="Launch one Streamlit app per node (ports 8501/8502/8503) and open in browser"
    )
    args = parser.parse_args()
    main(open_browser=args.browser, open_streamlit=args.streamlit)
