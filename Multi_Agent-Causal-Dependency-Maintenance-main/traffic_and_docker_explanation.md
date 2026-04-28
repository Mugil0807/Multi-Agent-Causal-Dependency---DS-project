# Traffic System Adaptation & Docker Deep Dive

## Part 1: How Docker Works In Your Project

### The Mental Model

Think of Docker as "each room gets its own computer." In your smart-home, you have 3 rooms — instead of running them all inside one Python process, Docker gives each room its own isolated mini-server.

### What Happens When You Run `docker-compose up`

```mermaid
graph TD
    DC["docker-compose up --build"] --> B1["Build Dockerfile image"]
    B1 --> C1["Start node1 container<br>Living Room<br>Port 50051"]
    B1 --> C2["Start node2 container<br>Kitchen<br>Port 50052"]  
    B1 --> C3["Start node3 container<br>Bedroom<br>Port 50053"]
    B1 --> OL["Start Ollama container<br>LLaMA 3<br>Port 11434"]
    
    C1 <-->|"gRPC over causal_net"| C2
    C2 <-->|"gRPC over causal_net"| C3
    C1 <-->|"gRPC over causal_net"| C3
    
    C1 -.->|"LLM queries"| OL
    C2 -.->|"LLM queries"| OL
    C3 -.->|"LLM queries"| OL
```

### Step-by-Step Breakdown

#### 1. The Dockerfile — Building The Image
```dockerfile
FROM python:3.10-slim          # Start with a Python 3.10 base
WORKDIR /app                   # Work inside /app
COPY requirements.txt .        # Copy deps
RUN pip install ... -r requirements.txt  # Install grpcio, numpy, etc.
COPY src/ /app/src/            # Copy YOUR code into the container
EXPOSE 50051                   # Open the gRPC port
CMD ["python", "src/nodes/sca_node.py"]  # Run the SCA node on startup
```

Every container runs the **exact same image** (same code). The only thing that makes them different is the **environment variables**.

#### 2. docker-compose.yml — Configuring Each Node

Each node gets a unique identity via environment variables:

| Node | `NODE_ID` | `ROOM_NAME` | External Port | `PEERS` |
|------|-----------|-------------|---------------|---------|
| node1 | `node1` | Living Room | `50051` | `node2=node2:50051, node3=node3:50051` |
| node2 | `node2` | Kitchen | `50052` | `node1=node1:50051, node3=node3:50051` |
| node3 | `node3` | Bedroom | `50053` | `node1=node1:50051, node2=node2:50051` |

> [!IMPORTANT]
> Inside the Docker network (`causal_net`), all containers listen on port **50051**. The port *mapping* (`50051:50051`, `50052:50051`, `50053:50051`) is only for accessing them **from your host machine**.

#### 3. The Network — How Containers Talk

```
Your PC (localhost)
├── localhost:50051 ──► node1 container (Living Room)
├── localhost:50052 ──► node2 container (Kitchen)
├── localhost:50053 ──► node3 container (Bedroom)
└── localhost:11434 ──► ollama container (LLaMA)

Inside Docker (causal_net bridge network):
  node1 ←→ node2 ←→ node3   (all on port 50051)
  all nodes ──→ ollama:11434
```

Docker creates a virtual network called `causal_net`. Containers refer to each other **by service name** (e.g., `node2:50051`), not by IP address.

#### 4. The Lifecycle

```
docker-compose up --build
  ↓
Each container starts → runs sca_node.py
  ↓
sca_node.py reads env vars (NODE_ID, ROOM_NAME, PEERS, PORT)
  ↓
Creates SCANode → starts gRPC server → starts Raft consensus
  ↓
Raft election fires (~1.5-3s timeout) → one node becomes LEADER
  ↓
Leader sends heartbeats, maintains log replication
  ↓
NOW the system is ready for your simulation script:
  python simulate_home.py --mode distributed
  ↓
simulate_home.py connects to localhost:50051/50052/50053 via gRPC
  sends ProposeAction RPCs → nodes validate via CausalWatchdog → respond
```

---

## Part 2: Adapting To A Traffic System

### The Analogy — Smart Home → Traffic

Your project already has a **CityFlow** config with a single intersection and 4 approach roads. Here's the direct mapping:

| Smart Home | Traffic System |
|---|---|
| Room (Living Room, Kitchen, Bedroom) | **Intersection** (each intersection is a node) |
| Room States [Presence, Lights, AC, Window] | **Traffic Light Phases** [NS-Green, NS-Left, EW-Green, EW-Left] |
| Causal Rule: Lights need Presence | Causal Rule: **Left-turn needs green** (can't have protected left without the through-phase) |
| Conflict: AC ↔ Window | Conflict: **NS-Green ↔ EW-Green** (opposing directions can't both be green) |
| Action: "Turn on AC" | Action: **"Switch to Phase 2"** (change traffic signal) |
| SCA Node per room | **SCA Node per intersection** |

### Your CityFlow Road Network

Your `roadnet.json` defines a single intersection (`intersection_1_1`) with 4 approaches:

```
                    road_1_2_3 (South→North)
                         │
                         ▼
road_0_1_0 (West→East) ──►[intersection_1_1]──► road_1_1_0 (→East)
                         │
                         ▼
                    road_1_1_1 (→South)
                    
Roads coming IN:
  road_0_1_0  (from West)
  road_1_0_1  (from South)  
  road_2_1_2  (from East)
  road_1_2_3  (from North)
```

Each road has **7 lanes** and the intersection has **8 traffic light phases** (4 main + 4 transition).

### Traffic State Vector & Causal Rules

For each intersection node, define the state as the current phase configuration:

```python
# Traffic State Labels (per intersection)
STATE_LABELS = [
    "NS_Through",    # North-South through traffic (green)
    "NS_Left",       # North-South left-turn arrow
    "EW_Through",    # East-West through traffic (green)  
    "EW_Left",       # East-West left-turn arrow
    "Emergency",     # Emergency vehicle preemption
    "Pedestrian_NS", # Pedestrian crossing NS direction
    "Pedestrian_EW", # Pedestrian crossing EW direction
]

# Causal Matrix: A[i][j]=1 means i must be active for j to activate
# Left-turn requires its direction's through-phase (or at least recently active)
CAUSAL_MATRIX = [
    [1, 1, 0, 0, 0, 1, 0],  # NS_Through → NS_Left, Pedestrian_NS
    [0, 1, 0, 0, 0, 0, 0],  # NS_Left (needs parent)
    [0, 0, 1, 1, 0, 0, 1],  # EW_Through → EW_Left, Pedestrian_EW
    [0, 0, 0, 1, 0, 0, 0],  # EW_Left (needs parent)
    [0, 0, 0, 0, 1, 0, 0],  # Emergency (root — always allowed)
    [0, 0, 0, 0, 0, 1, 0],  # Pedestrian_NS (needs NS_Through)
    [0, 0, 0, 0, 0, 0, 1],  # Pedestrian_EW (needs EW_Through)
]

# Conflicts: opposing directions can't both be green
CONFLICT_PAIRS = [
    (0, 2),  # NS_Through ↔ EW_Through (NEVER both green)
    (0, 3),  # NS_Through ↔ EW_Left
    (1, 2),  # NS_Left ↔ EW_Through
    (1, 3),  # NS_Left ↔ EW_Left
    (5, 6),  # Pedestrian_NS ↔ Pedestrian_EW
]
```

### The Key Causal Scenarios (Replaces Your 5 Smart-Home Scenarios)

| # | Scenario | What Happens | Causal Rule Demonstrated |
|---|----------|-------------|--------------------------|
| 1 | **Normal Cycle** | NS goes green → after timer → switch to EW green | Conflict: NS ↔ EW can't both be green |
| 2 | **Left-Turn Request** | Cars waiting for left turn → activate NS_Left | Dependency: NS_Left **requires** NS_Through |
| 3 | **Emergency Preemption** | Ambulance detected → all directions red except emergency corridor | Emergency overrides, conflicts enforced |
| 4 | **Pedestrian Request** | Pedestrian button pressed → allow crossing if direction is green | Dependency: Pedestrian_NS requires NS_Through |
| 5 | **Cross-Intersection Coordination** | Green wave: Intersection A tells Intersection B to sync phase timing | Cross-node action via gRPC (like Living Room telling Kitchen to turn on AC) |

### Simulation Script Structure (`simulate_traffic.py`)

This would mirror your `simulate_home.py` but with traffic semantics:

```python
# Instead of rooms, create intersection nodes:
intersection_A = SCATrafficNode(node_id="intA", name="Main & 1st", port=50061)
intersection_B = SCATrafficNode(node_id="intB", name="Main & 2nd", port=50062)
intersection_C = SCATrafficNode(node_id="intC", name="Main & 3rd", port=50063)

# SCENARIO 1: Normal phase transition
#  NS_Through is active → deactivate NS, activate EW
ok, msg = intersection_A.attempt_local_action(
    "Phase Change: NS→EW", [−1, 0, 1, 0, 0, 0, 0]
)

# SCENARIO 2: Left-turn without through (SHOULD FAIL)
ok, msg = intersection_A.attempt_local_action(
    "Activate NS Left Turn", [0, 1, 0, 0, 0, 0, 0]
)  # BLOCKED: NS_Left requires NS_Through to be active

# SCENARIO 3: Both directions green (SHOULD FAIL)
ok, msg = intersection_A.attempt_local_action(
    "Activate EW while NS active", [0, 0, 1, 0, 0, 0, 0]
)  # BLOCKED: NS_Through ↔ EW_Through conflict

# SCENARIO 4: Cross-intersection green wave
ok, msg = intersection_B.attempt_local_action(
    "Sync with Intersection A (green wave)", [1, 0, −1, 0, 0, 0, 0]
)
```

### Docker For Traffic — How It Changes

The Docker setup is nearly identical, just swap room names for intersection names:

```yaml
# docker-compose.traffic.yml
services:
  intersection_a:
    build: .
    ports: ["50051:50051"]
    environment:
      - NODE_ID=intA
      - ROOM_NAME=Main & 1st St
      - PORT=50051
      - PEERS=intB=intersection_b:50051,intC=intersection_c:50051
      
  intersection_b:
    build: .
    ports: ["50052:50051"]
    environment:
      - NODE_ID=intB
      - ROOM_NAME=Main & 2nd St
      - PORT=50051
      - PEERS=intA=intersection_a:50051,intC=intersection_c:50051
      
  intersection_c:
    build: .
    ports: ["50053:50051"]
    environment:
      - NODE_ID=intC
      - ROOM_NAME=Main & 3rd St
      - PORT=50051
      - PEERS=intA=intersection_a:50051,intB=intersection_b:50051
```

> [!TIP]
> The beauty of your architecture is that **you don't need to change the core components** (Raft, gRPC, CausalWatchdog). You only change the **domain configuration** — state labels, causal matrix, conflict pairs, and scenarios.

### CityFlow Integration (The Full Version)

If you want to integrate with the actual CityFlow simulator (not just simulate scenarios), you'd add a bridge:

```mermaid
graph LR
    CF["CityFlow Engine<br>(reads roadnet.json + flow.json)"] -->|"vehicle counts<br>wait times"| Bridge["CityFlow Bridge<br>(Python adapter)"]
    Bridge -->|"state observation"| SCA["SCA Traffic Nodes<br>(your existing system)"]
    SCA -->|"phase change action"| Bridge
    Bridge -->|"set_tl_phase()"| CF
```

The bridge reads CityFlow observations (queue lengths, waiting vehicles) and converts them into state vectors your nodes understand. When your nodes decide on a phase change, the bridge calls CityFlow's API.

---

## Summary: What You Need To Build

| Component | Effort | Description |
|---|---|---|
| `simulate_traffic.py` | **Medium** | New simulation script (mirror of `simulate_home.py` with traffic scenarios) |
| Traffic causal matrix | **Low** | New state labels, causal matrix, conflict pairs (constants only) |
| `docker-compose.traffic.yml` | **Low** | Copy of docker-compose with intersection names |
| CityFlow bridge (optional) | **High** | Adapter connecting CityFlow engine to your SCA nodes |

> [!IMPORTANT]
> The **entire core system is reusable as-is**: Raft consensus, gRPC communication, Causal Watchdog, State Manager. You're only changing the **domain layer** on top.
