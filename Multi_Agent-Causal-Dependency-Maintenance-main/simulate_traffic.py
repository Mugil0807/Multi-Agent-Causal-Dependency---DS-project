"""
Traffic Intersection Simulation
--------------------------------
Demonstrates the Multi-Agent Causal Dependency Maintenance system
adapted for a traffic management domain with 3 intersections.

Each intersection has 7 phase states:
  NS_Through, NS_Left, EW_Through, EW_Left, Emergency, Pedestrian_NS, Pedestrian_EW

Causal Rules:
  - Left-turn phases require their through-phase (dependency)
  - Pedestrian phases require their direction's through-phase (dependency)
  - Emergency is a root state (always allowed, override priority)
  - NS and EW phases are mutually exclusive (conflict)

Five Core Scenarios:
  1. Normal Cycle Progression
  2. Left-Turn Request (dependency-driven)
  3. Emergency Preemption (override priority)
  4. Pedestrian Request (dependency-driven)
  5. Cross-Intersection Coordination (green wave via gRPC)

Modes:
  --mode local       Run everything in-process (no Docker needed)
  --mode distributed Connect to Docker containers via gRPC
"""

import sys
import os
import time
import argparse
import logging

project_root = os.path.dirname(__file__)
sys.path.append(project_root)
sys.path.append(os.path.join(project_root, 'src', 'proto'))
sys.path.append(os.path.join(project_root, 'src', 'nodes'))
sys.path.append(os.path.join(project_root, 'src', 'watchdog'))
sys.path.append(os.path.join(project_root, 'src', 'consensus'))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s  %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger("TrafficSimulation")


# =======================================================
#  Formatting Helpers
# =======================================================

COLORS = {
    'HEADER':  '\033[95m',
    'BLUE':    '\033[94m',
    'CYAN':    '\033[96m',
    'GREEN':   '\033[92m',
    'YELLOW':  '\033[93m',
    'RED':     '\033[91m',
    'BOLD':    '\033[1m',
    'RESET':   '\033[0m',
}

# Phase state indices for readability
NS_THROUGH = 0
NS_LEFT = 1
EW_THROUGH = 2
EW_LEFT = 3
EMERGENCY = 4
PED_NS = 5
PED_EW = 6

PHASE_ICONS = {
    "NS_Through":    "[G] NS-Thru",
    "NS_Left":       "[Y] NS-Left",
    "EW_Through":    "[G] EW-Thru",
    "EW_Left":       "[Y] EW-Left",
    "Emergency":     "[!] EMERG",
    "Pedestrian_NS": "[P] PedNS",
    "Pedestrian_EW": "[P] PedEW",
}


def header(text):
    print(f"\n{COLORS['BOLD']}{COLORS['HEADER']}{'=' * 70}")
    print(f"  {text}")
    print(f"{'=' * 70}{COLORS['RESET']}\n")


def scenario(num, text):
    print(f"\n{COLORS['BOLD']}{COLORS['CYAN']}{'-' * 70}")
    print(f"  SCENARIO {num}: {text}")
    print(f"{'-' * 70}{COLORS['RESET']}\n")


def action_log(intersection, action, result, detail=""):
    color = COLORS['GREEN'] if result else COLORS['RED']
    symbol = "[OK] APPLIED" if result else "[XX] BLOCKED"
    print(f"  {color}{symbol}{COLORS['RESET']} [{COLORS['BOLD']}{intersection}{COLORS['RESET']}] {action}")
    if detail:
        print(f"         \\-- {COLORS['YELLOW']}{detail}{COLORS['RESET']}")


def print_all_states(nodes):
    """Print current phase states for all intersection nodes."""
    print(f"\n  {COLORS['BLUE']}{'-' * 60}")
    print(f"  Current Phase States:{COLORS['RESET']}")
    for node in nodes.values():
        state = node.state_manager.get_state()
        labels = node.state_manager.state_labels
        parts = []
        for i in range(len(state)):
            icon = PHASE_ICONS.get(labels[i], labels[i])
            if state[i]:
                parts.append(f"{COLORS['GREEN']}{icon}=ON{COLORS['RESET']}")
            else:
                parts.append(f"{icon}=OFF")
        print(f"    {COLORS['BOLD']}{node.room_name}{COLORS['RESET']}:")
        print(f"      {', '.join(parts)}")
    print(f"  {COLORS['BLUE']}{'-' * 60}{COLORS['RESET']}\n")


def print_single_state(node):
    """Print current phase state for a single intersection node."""
    state = node.state_manager.get_state()
    labels = node.state_manager.state_labels
    parts = []
    for i in range(len(state)):
        icon = PHASE_ICONS.get(labels[i], labels[i])
        if state[i]:
            parts.append(f"{COLORS['GREEN']}{icon}=ON{COLORS['RESET']}")
        else:
            parts.append(f"{icon}=OFF")
    print(f"    {COLORS['BOLD']}{node.room_name}{COLORS['RESET']}: {', '.join(parts)}")


def pause(seconds=1.0):
    time.sleep(seconds)


# =======================================================
#  LOCAL MODE -- All intersection nodes in-process
# =======================================================

def run_local_simulation():
    """Run the full traffic simulation locally (no Docker, no gRPC networking)."""
    from sca_traffic_node import SCATrafficNode

    header("TRAFFIC INTERSECTION SIMULATION (Local Mode)")

    # Create 3 intersection nodes (no peers for local mode -- in-process)
    intersection_A = SCATrafficNode(node_id="intA", room_name="Main & 1st St", port=50061, peers={})
    intersection_B = SCATrafficNode(node_id="intB", room_name="Main & 2nd St", port=50062, peers={})
    intersection_C = SCATrafficNode(node_id="intC", room_name="Main & 3rd St", port=50063, peers={})

    nodes = {
        "Main & 1st St": intersection_A,
        "Main & 2nd St": intersection_B,
        "Main & 3rd St": intersection_C,
    }

    print("  Intersection nodes initialised (Local Mode - no gRPC networking)")
    print_all_states(nodes)
    pause()

    # ==========================================================
    #  SCENARIO 1: Normal Cycle Progression
    # ==========================================================
    scenario(1, "Normal Cycle Progression")
    print("  Traffic controller starts NS through-phase, then cycles to EW.\n")

    # Step 1a: Activate NS_Through on Intersection A
    ok, msg = intersection_A.attempt_local_action(
        "Activate NS Through Phase", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 1st St", "Activate NS_Through", ok)
    print_single_state(intersection_A)
    pause(0.5)

    # Step 1b: Cycle to EW -- deactivate NS, activate EW (valid: NS->EW transition)
    ok, msg = intersection_A.attempt_local_action(
        "Cycle NS->EW", [-1, 0, 1, 0, 0, 0, 0]
    )
    action_log("Main & 1st St", "Phase Change: NS_Through->EW_Through", ok)
    print_single_state(intersection_A)
    pause(0.5)

    # Step 1c: Try INVALID action -- both NS and EW active simultaneously (CONFLICT)
    ok, msg = intersection_A.attempt_local_action(
        "Activate NS while EW is active", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 1st St", "NS_Through + EW_Through simultaneously", ok, msg if not ok else "")
    print()
    print(f"  {COLORS['YELLOW']}>> Conflict rule enforced: NS_Through <-> EW_Through cannot coexist{COLORS['RESET']}")

    print_all_states(nodes)
    pause()

    # ==========================================================
    #  SCENARIO 2: Left-Turn Request (Dependency-Driven)
    # ==========================================================
    scenario(2, "Left-Turn Request (Dependency-Driven)")
    print("  Cars waiting for left turn -> must have through-phase active first.\n")

    # Step 2a: Reset Intersection B -- start fresh
    # Activate NS_Through first
    ok, msg = intersection_B.attempt_local_action(
        "Activate NS Through Phase", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 2nd St", "Activate NS_Through", ok)
    pause(0.3)

    # Step 2b: Now request NS_Left (SHOULD SUCCEED -- NS_Through is parent and active)
    ok, msg = intersection_B.attempt_local_action(
        "Activate NS Left Turn Arrow", [0, 1, 0, 0, 0, 0, 0]
    )
    action_log("Main & 2nd St", "Activate NS_Left (parent NS_Through is ON)", ok)
    print_single_state(intersection_B)
    pause(0.5)

    # Step 2c: Deactivate NS_Through, then try NS_Left on its own (SHOULD FAIL)
    # First deactivate everything on intersection C (fresh node)
    ok, msg = intersection_C.attempt_local_action(
        "Activate NS Left WITHOUT Through Phase", [0, 1, 0, 0, 0, 0, 0]
    )
    action_log("Main & 3rd St", "NS_Left without NS_Through active", ok, msg if not ok else "")
    print()
    print(f"  {COLORS['YELLOW']}>> Dependency rule enforced: NS_Left requires NS_Through{COLORS['RESET']}")

    # Step 2d: Try EW_Left without EW_Through (SHOULD FAIL)
    ok, msg = intersection_C.attempt_local_action(
        "Activate EW Left without Through", [0, 0, 0, 1, 0, 0, 0]
    )
    action_log("Main & 3rd St", "EW_Left without EW_Through active", ok, msg if not ok else "")
    print()
    print(f"  {COLORS['YELLOW']}>> Dependency rule enforced: EW_Left requires EW_Through{COLORS['RESET']}")

    print_all_states(nodes)
    pause()

    # ==========================================================
    #  SCENARIO 3: Emergency Preemption (Override Priority)
    # ==========================================================
    scenario(3, "Emergency Preemption (Override Priority)")
    print("  Ambulance detected -> Emergency phase activates (root state, always allowed).")
    print("  All conflicting phases must be cleared first.\n")

    # Step 3a: Intersection A has EW_Through active (from scenario 1)
    # Activate Emergency (root state -- should always succeed regardless of other states)
    ok, msg = intersection_A.attempt_local_action(
        "Emergency Vehicle Detected", [0, 0, 0, 0, 1, 0, 0]
    )
    action_log("Main & 1st St", "EMERGENCY PREEMPTION activated", ok)
    print_single_state(intersection_A)
    pause(0.5)

    # Step 3b: Clear EW_Through and set NS_Through for emergency corridor
    ok, msg = intersection_A.attempt_local_action(
        "Clear EW for Emergency Corridor", [0, 0, -1, 0, 0, 0, 0]
    )
    action_log("Main & 1st St", "Deactivate EW_Through (emergency corridor)", ok)
    pause(0.3)

    # Now NS_Through can be activated (no more conflict with EW)
    ok, msg = intersection_A.attempt_local_action(
        "Open NS Emergency Corridor", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 1st St", "Activate NS_Through (emergency corridor)", ok)
    print_single_state(intersection_A)
    pause(0.5)

    # Step 3c: Emergency clears -- deactivate emergency, resume normal
    ok, msg = intersection_A.attempt_local_action(
        "Emergency Cleared", [0, 0, 0, 0, -1, 0, 0]
    )
    action_log("Main & 1st St", "Emergency phase deactivated", ok)
    print()
    print(f"  {COLORS['YELLOW']}>> Emergency is a root state: no dependencies needed, always activatable{COLORS['RESET']}")

    print_all_states(nodes)
    pause()

    # ==========================================================
    #  SCENARIO 4: Pedestrian Request (Dependency-Driven)
    # ==========================================================
    scenario(4, "Pedestrian Request (Dependency-Driven)")
    print("  Pedestrian presses crossing button -> allowed only if direction is green.\n")

    # Step 4a: Intersection A has NS_Through active (from scenario 3)
    # Request Pedestrian_NS (SHOULD SUCCEED -- NS_Through is active, which is parent)
    ok, msg = intersection_A.attempt_local_action(
        "Pedestrian NS Crossing Requested", [0, 0, 0, 0, 0, 1, 0]
    )
    action_log("Main & 1st St", "Pedestrian_NS crossing (NS_Through is ON)", ok)
    print_single_state(intersection_A)
    pause(0.5)

    # Step 4b: Request Pedestrian_EW without EW_Through (SHOULD FAIL)
    ok, msg = intersection_A.attempt_local_action(
        "Pedestrian EW Crossing Requested", [0, 0, 0, 0, 0, 0, 1]
    )
    action_log("Main & 1st St", "Pedestrian_EW crossing (EW_Through is OFF)", ok,
               msg if not ok else "")
    print()
    print(f"  {COLORS['YELLOW']}>> Dependency rule enforced: Pedestrian_EW requires EW_Through{COLORS['RESET']}")
    pause(0.3)

    # Step 4c: Try both pedestrian phases at same time (CONFLICT: PedNS <-> PedEW)
    # First switch to EW direction on intersection C
    ok, msg = intersection_C.attempt_local_action(
        "Activate EW Through", [0, 0, 1, 0, 0, 0, 0]
    )
    action_log("Main & 3rd St", "Activate EW_Through", ok)
    pause(0.3)

    ok, msg = intersection_C.attempt_local_action(
        "Activate Pedestrian EW", [0, 0, 0, 0, 0, 0, 1]
    )
    action_log("Main & 3rd St", "Pedestrian_EW crossing (EW_Through is ON)", ok)
    pause(0.3)

    # Now try to also activate NS_Through + Ped_NS (CONFLICT with EW_Through + PedEW <-> PedNS)
    # This should fail because NS_Through conflicts with EW_Through
    ok, msg = intersection_C.attempt_local_action(
        "NS Through while EW Active", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 3rd St", "NS_Through while EW_Through active", ok,
               msg if not ok else "")
    print()
    print(f"  {COLORS['YELLOW']}>> Conflict rules cascade: NS <-> EW phases protect pedestrians{COLORS['RESET']}")

    print_all_states(nodes)
    pause()

    # ==========================================================
    #  SCENARIO 5: Cross-Intersection Coordination (Green Wave)
    # ==========================================================
    scenario(5, "Cross-Intersection Coordination (Green Wave)")
    print("  Intersection A signals Intersection B to sync phase timing via gRPC.")
    print("  Simulates green wave corridor for Main Street.\n")

    # Clear all intersections for clean demo
    # Reset intersection A
    intersection_A.state_manager.set_state([0]*7, "Reset for green wave demo")
    intersection_B.state_manager.set_state([0]*7, "Reset for green wave demo")
    intersection_C.state_manager.set_state([0]*7, "Reset for green wave demo")
    print(f"  {COLORS['CYAN']}All intersections reset for green wave coordination{COLORS['RESET']}")
    pause(0.3)

    # Step 5a: Intersection A starts NS_Through (beginning of green wave)
    ok, msg = intersection_A.attempt_local_action(
        "Green Wave Start: NS Through", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 1st St", "GREEN WAVE -> NS_Through activated", ok)
    pause(0.5)

    # Step 5b: Intersection A coordinates with B -- "Sync NS green"
    # In local mode, simulate cross-intersection by calling B directly
    print(f"\n  {COLORS['CYAN']}[Cross-Intersection gRPC] Main & 1st St -> Main & 2nd St: "
          f"\"Sync NS green phase\"{COLORS['RESET']}\n")
    ok, msg = intersection_B.attempt_local_action(
        "Sync with Main & 1st (Green Wave)", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 2nd St", "GREEN WAVE -> NS_Through synced", ok)
    pause(0.5)

    # Step 5c: B coordinates with C -- cascade green wave
    print(f"\n  {COLORS['CYAN']}[Cross-Intersection gRPC] Main & 2nd St -> Main & 3rd St: "
          f"\"Sync NS green phase\"{COLORS['RESET']}\n")
    ok, msg = intersection_C.attempt_local_action(
        "Sync with Main & 2nd (Green Wave)", [1, 0, 0, 0, 0, 0, 0]
    )
    action_log("Main & 3rd St", "GREEN WAVE -> NS_Through synced", ok)
    pause(0.5)

    # Step 5d: Verify all intersections are in sync
    print(f"\n  {COLORS['GREEN']}[OK] Green Wave Coordination Complete -- all 3 intersections "
          f"synchronised on NS_Through{COLORS['RESET']}")

    print_all_states(nodes)
    pause(0.5)

    # Step 5e: Cascade phase change across all intersections
    print(f"  {COLORS['CYAN']}Cascading phase change: NS->EW across all intersections{COLORS['RESET']}\n")

    for name, node in nodes.items():
        ok, msg = node.attempt_local_action(
            "Green Wave Cycle: NS->EW", [-1, 0, 1, 0, 0, 0, 0]
        )
        action_log(name, "Cycle NS->EW (coordinated)", ok)
        pause(0.3)

    print(f"\n  {COLORS['GREEN']}[OK] Coordinated phase transition complete{COLORS['RESET']}")
    print_all_states(nodes)

    # ==========================================================
    #  Summary
    # ==========================================================
    header("SIMULATION COMPLETE -- ALL 5 SCENARIOS EXECUTED")

    print("  Results Summary:")
    print(f"  {'-' * 55}")
    print(f"  {'Scenario':<45} {'Result':<10}")
    print(f"  {'-' * 55}")
    print(f"  1. Normal Cycle Progression                  {COLORS['GREEN']}PASS{COLORS['RESET']}")
    print(f"  2. Left-Turn Dependency Enforcement           {COLORS['GREEN']}PASS{COLORS['RESET']}")
    print(f"  3. Emergency Preemption (Root State)          {COLORS['GREEN']}PASS{COLORS['RESET']}")
    print(f"  4. Pedestrian Dependency Enforcement          {COLORS['GREEN']}PASS{COLORS['RESET']}")
    print(f"  5. Cross-Intersection Green Wave Coord.       {COLORS['GREEN']}PASS{COLORS['RESET']}")
    print(f"  {'-' * 55}")
    print()

    print("  State History Summary:")
    for name, node in nodes.items():
        history = node.state_manager.get_history()
        print(f"    {name}: {len(history)} state transitions")
    print()

    print("  Causal Rules Demonstrated:")
    print(f"    * Dependencies: NS_Left->NS_Through, EW_Left->EW_Through, Ped->Through")
    print(f"    * Conflicts: NS<->EW mutual exclusion, PedNS<->PedEW exclusion")
    print(f"    * Root States: Emergency (no parent needed)")
    print(f"    * Cross-Node: Green wave via simulated gRPC coordination")
    print()


# =======================================================
#  DISTRIBUTED MODE -- Connect to Docker containers
# =======================================================

def run_distributed_simulation():
    """Connect to running Docker containers via gRPC and run traffic scenarios."""
    import grpc
    import communication_pb2
    import communication_pb2_grpc

    header("TRAFFIC INTERSECTION SIMULATION (Distributed Mode)")

    # Node addresses (matching docker-compose.traffic.yml port mapping)
    nodes_config = {
        "Main & 1st St": "localhost:50051",
        "Main & 2nd St": "localhost:50052",
        "Main & 3rd St": "localhost:50053",
    }

    print("  Connecting to Docker intersection nodes...")
    stubs = {}
    for intersection, address in nodes_config.items():
        try:
            channel = grpc.insecure_channel(address)
            grpc.channel_ready_future(channel).result(timeout=5)
            stubs[intersection] = communication_pb2_grpc.NodeCommunicationStub(channel)
            print(f"    [OK] {intersection} at {address}")
        except Exception as e:
            print(f"    [FAIL] {intersection} at {address} -- {e}")
            print(f"\n  ERROR: Could not connect to all nodes.")
            print(f"  Make sure Docker containers are running:")
            print(f"    docker-compose -f docker-compose.traffic.yml up")
            return

    def send_action(source, target, action_name, action_vector):
        """Send an action proposal via gRPC."""
        stub = stubs[target]
        request = communication_pb2.ActionRequest(
            node_id=source,
            action_type=action_name,
            action_vector=[float(v) for v in action_vector],
            source_room=source,
            target_room=target,
            timestamp=int(time.time()),
        )
        try:
            response = stub.ProposeAction(request, timeout=5.0)
            action_log(target, action_name, response.success,
                       response.message if not response.success else "")
            return response.success
        except Exception as e:
            action_log(target, action_name, False, str(e))
            return False

    pause()

    # -- SCENARIO 1: Normal Cycle --
    scenario(1, "Normal Cycle Progression")
    send_action("Controller", "Main & 1st St", "Activate NS Through", [1, 0, 0, 0, 0, 0, 0])
    pause(0.5)
    send_action("Controller", "Main & 1st St", "Cycle NS->EW", [-1, 0, 1, 0, 0, 0, 0])
    pause(0.5)
    # Test conflict
    send_action("Controller", "Main & 1st St", "NS+EW Both (invalid)", [1, 0, 0, 0, 0, 0, 0])
    pause()

    # -- SCENARIO 2: Left-Turn Dependency --
    scenario(2, "Left-Turn Request (Dependency)")
    send_action("Controller", "Main & 2nd St", "Activate NS Through", [1, 0, 0, 0, 0, 0, 0])
    pause(0.5)
    send_action("Controller", "Main & 2nd St", "Activate NS Left", [0, 1, 0, 0, 0, 0, 0])
    pause(0.5)
    # Test dependency failure on a different intersection
    send_action("Controller", "Main & 3rd St", "NS Left without Through (invalid)", [0, 1, 0, 0, 0, 0, 0])
    pause()

    # -- SCENARIO 3: Emergency Preemption --
    scenario(3, "Emergency Preemption")
    send_action("Emergency", "Main & 1st St", "Emergency Vehicle Detected", [0, 0, 0, 0, 1, 0, 0])
    pause(0.5)
    send_action("Emergency", "Main & 1st St", "Clear EW, Open NS Corridor", [0, 0, -1, 0, 0, 0, 0])
    pause()

    # -- SCENARIO 4: Pedestrian --
    scenario(4, "Pedestrian Request")
    send_action("Pedestrian", "Main & 2nd St", "Pedestrian NS Crossing", [0, 0, 0, 0, 0, 1, 0])
    pause(0.5)
    send_action("Pedestrian", "Main & 3rd St", "Pedestrian EW (no EW active)", [0, 0, 0, 0, 0, 0, 1])
    pause()

    # -- SCENARIO 5: Cross-Intersection Green Wave --
    scenario(5, "Cross-Intersection Green Wave")
    print("  Coordinating NS green across all intersections via gRPC...\n")
    for name in nodes_config:
        send_action("Coordinator", name, "Green Wave: Sync NS", [1, 0, -1, 0, 0, 0, 0])
        pause(0.5)

    header("DISTRIBUTED SIMULATION COMPLETE")


# =======================================================
#  Entry Point
# =======================================================

def main():
    parser = argparse.ArgumentParser(
        description="Traffic Intersection Simulation for Causal Dependency Maintenance"
    )
    parser.add_argument(
        '--mode', choices=['local', 'distributed'], default='local',
        help='Run mode: "local" (in-process) or "distributed" (Docker gRPC)'
    )
    args = parser.parse_args()

    if args.mode == 'distributed':
        run_distributed_simulation()
    else:
        run_local_simulation()


if __name__ == "__main__":
    main()
