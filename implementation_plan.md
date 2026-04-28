# Real-Time Multi-Agent Traffic Control — Integration Roadmap

## Current State → Target State

```
CURRENT                                    TARGET
─────────────────────                     ──────────────────────
Scripted local sim                   →    CityFlow live simulation
Hardcoded dashboard                  →    Real-time dashboard
Docker configs (untested)            →    3-node Docker cluster verified
LLM module exists (unused)           →    LLM agents making signal decisions
No CityFlow bridge                   →    Closed-loop CityFlow ↔ SCA nodes
```

## Dependency Graph (What Unblocks What)

```mermaid
graph TD
    P1["Phase 1: Docker + gRPC Verification"] --> P2["Phase 2: CityFlow Bridge"]
    P1 --> P3["Phase 3: LLM Agent Integration"]
    P2 --> P4["Phase 4: Live Dashboard"]
    P3 --> P4
    P2 --> P5["Phase 5: Multi-Intersection Coordination"]
    P3 --> P5
    P4 --> P5

    style P1 fill:#1a3a2a,stroke:#22c55e,color:#86efac
    style P2 fill:#0c2d4d,stroke:#3b82f6,color:#7dd3fc
    style P3 fill:#3b1a0e,stroke:#f97316,color:#fdba74
    style P4 fill:#2d1a4d,stroke:#a855f7,color:#d8b4fe
    style P5 fill:#3b0e2e,stroke:#ec4899,color:#f9a8d4
```

> [!IMPORTANT]
> Phases 2 and 3 can proceed in **parallel** once Phase 1 passes. Phase 4 depends on both. Phase 5 is the capstone that brings everything together.

---

## Phase 1: Docker & gRPC Verification (Days 1–2)

### Objective
Prove that 3 intersection containers can boot, elect a Raft leader, and exchange gRPC `ProposeAction` RPCs end-to-end.

### Key Bottleneck: CityFlow in requirements.txt

> [!CAUTION]
> The current `requirements.txt` includes `cityflow`, which requires C++ build tools (CMake, g++) that are NOT present in the `python:3.10-slim` Docker image. The Docker build will **fail** on `pip install cityflow`.

**Decision Required:** Remove `cityflow` from `requirements.txt` and install it **only in the bridge service** (Phase 2), not in the SCA node containers. The SCA nodes don't need CityFlow — they only need `grpcio`, `numpy`, `protobuf`, `torch`, `requests`.

### Technical Decisions

| Decision | Recommendation | Rationale |
|----------|---------------|-----------|
| Split `requirements.txt`? | **Yes** — create `requirements-node.txt` (lightweight) and `requirements-bridge.txt` (includes cityflow) | SCA nodes don't need CityFlow; mixing causes Docker build failure |
| Keep Ollama in traffic compose? | **Yes** — add Ollama service to `docker-compose.traffic.yml` now | Needed for Phase 3; cheap to add now |
| Fix `dir` in CityFlow config? | **Yes** — change `"dir": "examples/"` → `"dir": "./"` | Current config points to nonexistent `examples/` directory |

### Verification Steps

```bash
# Step 1: Fix requirements (remove cityflow from node requirements)
# Step 2: Build and start
docker-compose -f docker-compose.traffic.yml up --build -d

# Step 3: Health check — are all 3 containers running?
docker-compose -f docker-compose.traffic.yml ps

# Step 4: gRPC connectivity test (from host)
python -c "
import grpc
import sys
sys.path.append('src/proto')
import communication_pb2_grpc
for port in [50051, 50052, 50053]:
    ch = grpc.insecure_channel(f'localhost:{port}')
    grpc.channel_ready_future(ch).result(timeout=5)
    print(f'Port {port}: OK')
"

# Step 5: Run distributed simulation
python simulate_traffic.py --mode distributed

# Step 6: Check Raft leader elected
docker-compose -f docker-compose.traffic.yml logs | grep "Became LEADER"
```

### Go/No-Go Checkpoint
- [ ] All 3 containers start without error
- [ ] gRPC channels ready on ports 50051, 50052, 50053
- [ ] Raft leader election succeeds (logs show "Became LEADER")
- [ ] `simulate_traffic.py --mode distributed` runs Scenario 1 (conflict detected)

### Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| CityFlow build failure in Docker | **Very High** | Blocks entire build | Split requirements files immediately |
| Port conflicts (50051-50053) | Medium | Blocks connectivity | `netstat -ano | findstr :5005` before starting |
| Raft election timeout with 3 nodes | Low | Delayed startup | Election timeout is 1.5-3s; `sleep 5` before sim |
| Windows Docker networking issues | Medium | gRPC fails from host | Use `host.docker.internal` or verify WSL2 backend |

---

## Phase 2: CityFlow Bridge (Days 2–5)

### Objective
Create a `cityflow_bridge.py` adapter that runs the CityFlow simulation engine and creates a closed control loop: **CityFlow observations → SCA node decisions → CityFlow phase changes**.

### Architecture Decision: Where Does the Bridge Run?

> [!IMPORTANT]
> **Recommended: Sidecar service in Docker Compose (separate container), NOT embedded in SCA nodes.**

| Option | Pros | Cons |
|--------|------|------|
| **A) Sidecar container** | Clean separation; CityFlow install isolated; bridge can restart independently | Extra container; minor network hop |
| **B) Embedded in each node** | No extra service | CityFlow needs C++ build tools in every node image; single intersection only needs one engine |
| **C) Host-side script** | Simplest to develop | Breaks "everything in Docker" guarantee; host dependency |

**Recommendation:** Start with **Option C (host-side script)** for rapid development, then migrate to **Option A (sidecar)** for the final demo. The bridge is a single Python process that connects to the SCA nodes via gRPC.

### CityFlow → SCA State Vector Mapping

Your `roadnet.json` defines **1 intersection** (`intersection_1_1`) with **8 traffic light phases** and **4 incoming roads** with **7 lanes each**. The mapping to your 7-state vector:

```python
# CityFlow has 8 phases (4 main + 4 transition/yellow)
# Map to your 7 SCA states:
CITYFLOW_PHASE_TO_SCA = {
    0: [1, 0, 0, 0, 0, 0, 0],  # Phase 0: NS through (EW=go_straight, WE=turn_left)
    1: [0, 0, 0, 0, 0, 0, 0],  # Phase 1: Yellow/transition
    2: [0, 1, 0, 0, 0, 0, 0],  # Phase 2: NS left turn
    3: [0, 0, 0, 0, 0, 0, 0],  # Phase 3: Yellow/transition
    4: [0, 0, 1, 0, 0, 0, 0],  # Phase 4: EW through
    5: [0, 0, 0, 0, 0, 0, 0],  # Phase 5: Yellow/transition
    6: [0, 0, 0, 1, 0, 0, 0],  # Phase 6: EW left turn
    7: [0, 0, 0, 0, 0, 0, 0],  # Phase 7: Yellow/transition
}

# Incoming roads → lane groups for queue length observation
ROAD_TO_DIRECTION = {
    "road_0_1_0": "West→East",   # EW direction
    "road_2_1_2": "East→West",   # EW direction
    "road_1_0_1": "South→North", # NS direction
    "road_1_2_3": "North→South", # NS direction
}
```

### Bridge Control Loop (Pseudocode)

```python
class CityFlowBridge:
    def __init__(self, config_path, sca_node_address):
        self.eng = cityflow.Engine(config_path, thread_num=1)
        self.stub = grpc_connect(sca_node_address)
        self.step_interval = 1.0  # seconds per sim step

    def run_loop(self, total_steps=3600):
        for step in range(total_steps):
            # 1. OBSERVE: Get lane vehicle counts
            lane_counts = self.eng.get_lane_vehicle_count()
            ns_queue = sum_lanes(lane_counts, ["road_1_0_1", "road_1_2_3"])
            ew_queue = sum_lanes(lane_counts, ["road_0_1_0", "road_2_1_2"])

            # 2. DECIDE: Ask SCA node (which consults LLM in Phase 3)
            #    For now, use simple threshold logic
            action_vector = self.decide_phase(ns_queue, ew_queue)

            # 3. VALIDATE: Send to SCA node via gRPC ProposeAction
            response = self.stub.ProposeAction(action_request)

            # 4. ACTUATE: If SCA approved, apply to CityFlow
            if response.success:
                phase_id = sca_to_cityflow_phase(action_vector)
                self.eng.set_tl_phase("intersection_1_1", phase_id)

            # 5. ADVANCE: Step the simulation
            self.eng.next_step()
            time.sleep(self.step_interval)  # real-time pacing
```

### Technical Decisions

| Decision | Recommendation | Rationale |
|----------|---------------|-----------|
| `rlTrafficLight` in config? | **Must set to `true`** | Currently `false`; CityFlow ignores `set_tl_phase()` calls when false |
| Sim step interval? | **1.0 second** (`"interval": 1.0` already in config) | Matches real-time; each step = 1 simulated second |
| Decision frequency? | **Every 5-10 steps** (not every step) | Traffic lights don't change every second; minimum green time ~15-30s |
| Queue threshold for phase change? | Start with simple: change when opposing queue > 2× current | Gives LLM something to improve on later |

### Verification Steps

1. **Standalone CityFlow test** — Run CityFlow for 100 steps, print lane counts
2. **Bridge → SCA (one-way)** — Bridge sends observations, SCA validates
3. **Closed loop** — Bridge sends, SCA approves, phase actually changes in CityFlow
4. **Metric: average wait time** — Compare fixed-timer vs. bridge-controlled

### Go/No-Go Checkpoint
- [ ] CityFlow engine starts and produces lane counts
- [ ] Bridge reads counts and sends `ProposeAction` to SCA node
- [ ] SCA Causal Watchdog correctly blocks conflicting phase changes
- [ ] CityFlow phase actually changes when SCA approves

### Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| CityFlow won't install on Windows | Medium | Blocks Phase 2 | Use WSL2 or build bridge in Docker container |
| `rlTrafficLight: false` silently ignores phase changes | **High** | Bridge appears to work but does nothing | Fix config FIRST — change to `true` |
| Phase mapping mismatch (8 CityFlow phases vs 7 SCA states) | Medium | Wrong signals | Validate mapping against `roadnet.json` `lightphases` |
| Real-time pacing too slow/fast | Low | Demo looks wrong | Make `step_interval` configurable |

---

## Phase 3: LLM Agent Integration (Days 3–6)

### Objective
Each SCA traffic node consults Ollama (centralized LLaMA instance) to **reason about phase change decisions** based on traffic observations. The LLM acts as a reasoning layer *above* the Causal Watchdog.

### Architecture: Agent Decision Pipeline

```
CityFlow Observations (queue lengths, wait times)
        │
        ▼
┌─────────────────────────────────────┐
│  LLM Agent (via Ollama)             │
│  "Given NS queue=15, EW queue=3,    │
│   current phase=NS_Through for 25s, │
│   should I switch to EW?"           │
│                                     │
│  LLM Output: "SWITCH_TO_EW"        │
│  → Parse to action_vector           │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│  Causal Watchdog (HARD CONSTRAINT)  │
│  Validates: no conflicts, deps met  │
│  APPROVE or BLOCK                   │
└────────────┬────────────────────────┘
             │
             ▼
     Apply to CityFlow (if approved)
```

### Latency Model

> [!WARNING]
> This is the critical bottleneck for real-time operation.

| Component | Expected Latency | Notes |
|-----------|-----------------|-------|
| CityFlow observation | <1ms | In-memory Python API call |
| gRPC round-trip (Docker network) | 1-5ms | Local Docker bridge, no TLS |
| **Ollama LLM inference** | **2-10 seconds** | Depends on model size, GPU, prompt length |
| Causal Watchdog validation | <1ms | NumPy matrix operations |
| CityFlow `set_tl_phase` | <1ms | In-memory API call |
| **Total per decision** | **2-10 seconds** | Dominated by LLM |

**Key Insight:** At 2-10s per LLM call, you **cannot** make a decision every simulation step (1s). This is actually fine for traffic signals — they change every 15-60 seconds.

### Decision Frequency Strategy

```python
class TrafficAgent:
    MIN_GREEN_TIME = 15  # seconds — minimum time before considering change
    DECISION_INTERVAL = 10  # seconds — how often to consult LLM

    def should_consult_llm(self, current_step, last_change_step):
        time_since_change = current_step - last_change_step
        if time_since_change < self.MIN_GREEN_TIME:
            return False  # Too early to change
        if current_step % self.DECISION_INTERVAL != 0:
            return False  # Not a decision point
        return True
```

### LLM Prompt Template

```python
TRAFFIC_AGENT_PROMPT = """You are an AI traffic signal controller for intersection "{intersection_name}".

CURRENT STATE:
- Active phase: {current_phase} (active for {duration}s)
- NS queue: {ns_queue} vehicles waiting
- EW queue: {ew_queue} vehicles waiting
- NS throughput last cycle: {ns_throughput} vehicles
- EW throughput last cycle: {ew_throughput} vehicles

RULES:
- Minimum green time is 15 seconds
- NS and EW cannot both be green (safety constraint enforced by Causal Watchdog)
- Left-turn requires through-phase active first
- Emergency overrides all other phases

DECISION: Should the signal change? Respond with exactly one of:
- KEEP_CURRENT (if current phase should continue)
- SWITCH_NS_THROUGH (activate North-South through)
- SWITCH_EW_THROUGH (activate East-West through)
- ACTIVATE_NS_LEFT (add NS left-turn arrow, requires NS through)
- ACTIVATE_EW_LEFT (add EW left-turn arrow, requires EW through)
- EMERGENCY (emergency vehicle detected)

Respond with the action name only, followed by a brief reason on the next line.
"""
```

### LLM Response Parser

```python
ACTION_MAP = {
    "KEEP_CURRENT":      [0, 0, 0, 0, 0, 0, 0],
    "SWITCH_NS_THROUGH": [1, 0, -1, 0, 0, 0, 0],  # Activate NS, deactivate EW
    "SWITCH_EW_THROUGH": [-1, 0, 1, 0, 0, 0, 0],   # Activate EW, deactivate NS
    "ACTIVATE_NS_LEFT":  [0, 1, 0, 0, 0, 0, 0],
    "ACTIVATE_EW_LEFT":  [0, 0, 0, 1, 0, 0, 0],
    "EMERGENCY":         [0, 0, 0, 0, 1, 0, 0],
}
```

### Technical Decisions

| Decision | Recommendation | Rationale |
|----------|---------------|-----------|
| LLM model? | `llama3` (8B parameter) | Already configured in Ollama; small enough for CPU inference |
| Async LLM calls? | **Yes** — fire-and-forget with callback | Don't block the sim loop waiting for LLM |
| Fallback if LLM is slow/down? | **Simple timer fallback** — cycle NS↔EW every 30s | System must work without LLM (graceful degradation) |
| Parse failures? | Map to `KEEP_CURRENT` | LLM may produce unexpected output |
| All 3 agents hit same Ollama? | **Yes** — serialized via Ollama's queue | Ollama handles request queuing internally |

### Verification Steps

1. Test Ollama is reachable from Docker: `docker exec intersection_a python -c "import requests; print(requests.get('http://ollama:11434').status_code)"`
2. Test prompt → response → parse → action_vector pipeline standalone
3. Test fallback: kill Ollama, confirm timer-based cycling continues
4. Measure actual latency per LLM call (log timestamps)

### Go/No-Go Checkpoint
- [ ] Ollama responds to prompts from inside Docker containers
- [ ] LLM output reliably parses to valid action names (>90% of attempts)
- [ ] Causal Watchdog blocks invalid LLM suggestions (test: LLM says SWITCH_NS while EW active — should block, then LLM retries with proper deactivation)
- [ ] Fallback timer works when Ollama is unreachable
- [ ] End-to-end latency measured and within 10s per decision

### Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| LLM outputs unparseable text | Medium | Agent does nothing | Robust parser with `KEEP_CURRENT` default |
| Ollama too slow on CPU | Medium | Decisions lag behind traffic | Reduce `max_tokens` to 50; use smaller model |
| All 3 agents serialize on one Ollama | **High** | 3× latency | Stagger decision times; agents decide at offset intervals |
| LLM "hallucinates" dangerous actions | Low | Blocked by Watchdog | Causal Watchdog is the safety net — never bypassed |
| Docker Ollama needs GPU passthrough | Medium | Very slow on CPU | Accept CPU for PoC; document GPU setup for production |

---

## Phase 4: Live Dashboard (Days 5–8)

### Objective
Transform the Streamlit dashboard from hardcoded demo data to a real-time display of live system state — reading from the running simulation.

### Architecture Decision: Data Transport

| Approach | Latency | Complexity | Recommendation |
|----------|---------|------------|----------------|
| **A) JSON file polling** | 1-2s (file write + Streamlit poll) | Low | **✅ Recommended for PoC** |
| B) SQLite/DB | 1-2s (write + poll) | Medium | Overkill for 3 nodes |
| C) gRPC streaming | <100ms | High | Requires proto changes + Streamlit async |
| D) WebSocket | <100ms | High | Streamlit doesn't natively support WS |

**Recommendation: JSON file approach** — The bridge/sim writes events to a JSON lines file. Streamlit polls every 1-2 seconds.

> [!TIP]
> Streamlit's `st.experimental_rerun()` (or `st.rerun()`) with `time.sleep(2)` creates an auto-refresh loop. Combined with `st.cache_data(ttl=2)`, this gives near-real-time feel with minimal code changes.

### Data Flow

```
CityFlow Bridge                    JSON File                    Streamlit
─────────────                    ─────────                    ─────────
 Observe → Decide → Log ───→ events.jsonl ←─── Read + Display
                                                   ↓
                                              Auto-refresh (2s)
```

### Event Format (JSON Lines)

```json
{"ts": 1714234567.0, "step": 42, "intersection": "Main & 1st St",
 "action": "Switch to EW Through", "result": "APPLIED",
 "state_before": [1,0,0,0,0,0,0], "state_after": [0,0,1,0,0,0,0],
 "ns_queue": 3, "ew_queue": 15, "llm_reasoning": "EW queue critical",
 "event_type": "action", "tags": ["phase_change", "llm_decision"]}
```

### Dashboard Changes

The existing `app.py` already has the perfect UI structure. Changes needed:

1. **Replace `load_events()`** — read from `events.jsonl` instead of hardcoded data
2. **Add auto-refresh** — `st.rerun()` with TTL-based cache
3. **Add live metrics** — real-time queue lengths, throughput, LLM decision rate
4. **Add "Live" indicator** — pulsing green dot showing system is running

### Verification Steps
- [ ] Bridge writes events to `events.jsonl`
- [ ] Dashboard reads and displays events without manual refresh
- [ ] New events appear within 2-3 seconds of occurring
- [ ] Existing UI components (timeline, heatmaps, cards) work with live data format

---

## Phase 5: Multi-Intersection Coordination (Days 7–10)

### Objective
Extend from single-intersection CityFlow to 3 intersections coordinating via gRPC — demonstrating the green wave and cross-intersection dependency enforcement.

### Key Challenge
Your current `roadnet.json` defines only **1 intersection** (`intersection_1_1`). For 3-intersection coordination, you need either:

**Option A:** Create a new `roadnet_3x.json` with 3 connected intersections (requires CityFlow multi-intersection network design).

**Option B (Recommended for PoC):** Run 3 **separate CityFlow instances**, one per intersection, with the bridge simulating inter-intersection vehicle flow. This avoids complex CityFlow network design and directly demonstrates the gRPC coordination.

### Multi-Agent Coordination Pattern

```
                    Ollama (shared LLM)
                   /        |        \
                  /         |         \
            Agent A     Agent B     Agent C
            (Int A)     (Int B)     (Int C)
               |           |           |
               └─── gRPC ──┘─── gRPC ──┘
                      |
              Raft Consensus
              (coordinated state)
```

Each agent independently:
1. Observes its own CityFlow instance
2. Consults Ollama for decision
3. Sends `ProposeAction` to its own SCA node
4. SCA node may coordinate with peers via gRPC (green wave)

### Verification Steps
- [ ] 3 CityFlow instances running (or 1 multi-intersection)
- [ ] Green wave scenario: Agent A switches to NS → propagates to B,C via gRPC
- [ ] Dashboard shows cross-intersection events
- [ ] Raft log shows coordinated commits across all 3 nodes

---

## Parallel vs Sequential Work

```
Day 1   Day 2   Day 3   Day 4   Day 5   Day 6   Day 7   Day 8   Day 9  Day 10
──────  ──────  ──────  ──────  ──────  ──────  ──────  ──────  ──────  ──────
[===== Phase 1: Docker/gRPC =====]
                [========== Phase 2: CityFlow Bridge ==========]
                [========== Phase 3: LLM Agents ================]
                                        [======= Phase 4: Live Dashboard =======]
                                                        [=== Phase 5: Multi-Int ===]
```

| Phase | Depends On | Can Parallel With |
|-------|-----------|-------------------|
| Phase 1 | Nothing | Nothing (must go first) |
| Phase 2 | Phase 1 | **Phase 3** |
| Phase 3 | Phase 1 | **Phase 2** |
| Phase 4 | Phase 2 + 3 | — |
| Phase 5 | Phase 2 + 3 + 4 | — |

---

## Architectural Assumptions

1. **CityFlow runs on the host or in a dedicated bridge container** — not inside each SCA node container
2. **Ollama runs on CPU** for the PoC (GPU passthrough is a production concern, not PoC)
3. **1 CityFlow step = 1 simulated second** (matches `"interval": 1.0` in config)
4. **LLM decisions happen every 10-15 sim seconds**, not every step — traffic lights don't change every second
5. **The Causal Watchdog is the hard safety layer** — LLM can suggest anything, but Watchdog enforces constraints
6. **JSON file is sufficient for dashboard data transport** — sub-second latency not required for traffic monitoring
7. **The existing 7-state model maps adequately to CityFlow's 8 phases** — yellow/transition phases are implicit (CityFlow handles them internally)

---

## Immediate Next Steps (Start Phase 1 Now)

1. **Split `requirements.txt`** into `requirements-node.txt` (no cityflow) and `requirements-bridge.txt` (with cityflow)
2. **Fix `cityflow_config.json`** — set `"rlTrafficLight": true` and `"dir": "./"`
3. **Add Ollama service to `docker-compose.traffic.yml`**
4. **Run `docker-compose -f docker-compose.traffic.yml up --build`** and debug any failures
5. **Test gRPC connectivity** from host to all 3 containers

> [!TIP]
> Each of these can be done in 15-30 minutes. If all pass, you're ready for Phases 2+3 in parallel.
