# Multi-Agent Causal Dependency Maintenance

A distributed systems project implementing **multi-agent causal dependency maintenance** using Raft consensus, causal graph validation, and gRPC communication. Demonstrated through a smart-home scenario where autonomous room agents coordinate while respecting causal constraints.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    Smart Home Network                        │
│                                                              │
│  ┌─────────────┐   ┌─────────────┐   ┌─────────────┐       │
│  │ Living Room  │   │   Kitchen   │   │   Bedroom   │       │
│  │  (SCA Node)  │◄──►  (SCA Node) │◄──►  (SCA Node) │       │
│  └──────┬───────┘   └──────┬──────┘   └──────┬──────┘       │
│         │                  │                  │              │
│         └──────────────────┼──────────────────┘              │
│                            │                                 │
│                    Raft Consensus Layer                       │
│              (Leader Election + Log Replication)              │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐     │
│  │                   Ollama (LLaMA 3)                  │     │
│  │              (Optional LLM Reasoning)               │     │
│  └─────────────────────────────────────────────────────┘     │
└──────────────────────────────────────────────────────────────┘
```

### Each SCA Node Contains

| Component | Description |
|---|---|
| **Causal Watchdog** | Validates actions against a causal dependency graph + conflict rules |
| **Raft Consensus** | Leader election, log replication, and distributed commit |
| **State Manager** | Tracks state vector with history and serialisation |
| **gRPC Server** | Receives action proposals and Raft RPCs from peers |
| **gRPC Client** | Sends cross-node action proposals |
| **MLP Generator** | Neural network for action generation (architecture defined) |

## Smart-Home Domain

Each room has **4 states**: `Presence`, `Lights`, `AC`, `Window`

### Causal Rules
- **Lights require Presence** — you can't turn on lights in a room with no one in it
- **AC and Window are mutually exclusive** — running AC with an open window wastes energy

### Scenarios Demonstrated
1. **Central AC Routine** — hot weather triggers coordinated AC activation
2. **User Arrives Home** — presence enables lights (causal dependency)
3. **Bedtime Routine** — cross-room coordination to turn off lights
4. **Kitchen Emergency** — smoke detection forces window open, blocks AC
5. **Recovery** — close windows, resume normal operation

## Quick Start

### Prerequisites
- Python 3.10+
- Docker & Docker Compose (for distributed mode)

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Run Simulation (Local Mode — No Docker Needed)

```bash
python simulate_home.py --mode local
```

This runs all 3 room nodes in-process and demonstrates all causal scenarios with coloured output.

### Run Simulation (Distributed Mode — Docker)

```bash
# Start the 3-node cluster + Ollama
docker-compose up --build -d

# Wait for nodes to elect a leader (~5 seconds)
sleep 5

# Run the simulation against the Docker containers
python simulate_home.py --mode distributed

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

## Run Tests

```bash
# Install pytest
pip install pytest

# Run all tests
pytest -v

# Run specific test suites
pytest test_causal_gate.py -v    # Causal dependency validation
pytest test_raft.py -v           # Raft consensus
pytest test_mlp.py -v            # MLP generator
pytest test_integration.py -v   # End-to-end multi-node scenarios
```

## Project Structure

```
├── simulate_home.py            # Main simulation (local + distributed modes)
├── docker-compose.yml          # 3-node cluster + Ollama
├── Dockerfile                  # Container image for SCA nodes
├── requirements.txt            # Python dependencies
│
├── src/
│   ├── consensus/
│   │   └── raft_server.py      # Raft consensus (election, replication, commits)
│   │
│   ├── watchdog/
│   │   └── causal_gate.py      # Causal Watchdog (dependency + conflict validation)
│   │
│   ├── nodes/
│   │   ├── sca_node.py         # SCA Node (wires all components + gRPC server)
│   │   └── state_manager.py    # State tracking with history & serialisation
│   │
│   ├── models/
│   │   ├── mlp_generator.py    # MLP for action generation
│   │   └── llama_inference.py  # LLaMA 3 via Ollama API
│   │
│   └── proto/
│       ├── communication.proto # gRPC service + Raft message definitions
│       ├── communication_pb2.py
│       └── communication_pb2_grpc.py
│
├── test_causal_gate.py         # Causal watchdog tests
├── test_raft.py                # Raft consensus tests
├── test_mlp.py                 # MLP generator tests
├── test_integration.py         # End-to-end integration tests
│
├── cityflow_config.json        # CityFlow traffic sim config (future work)
├── roadnet.json                # Road network definition
└── flow.json                   # Traffic flow definition
```

## Technology Stack

| Technology | Purpose |
|---|---|
| **Python 3.10** | Core language |
| **gRPC + Protobuf** | Inter-node communication |
| **Raft Consensus** | Distributed agreement |
| **NumPy** | Causal matrix operations |
| **PyTorch** | MLP action generator |
| **Ollama / LLaMA 3** | LLM-based reasoning (optional) |
| **Docker Compose** | Multi-node deployment |
| **CityFlow** | Traffic simulation (future) |

## References

- Ongaro & Ousterhout, *"In Search of an Understandable Consensus Algorithm"* (Raft, 2014)
- CausalPlan papers (included as PDFs in the repository)

## Team

Distributed Systems — Year 4 Project
