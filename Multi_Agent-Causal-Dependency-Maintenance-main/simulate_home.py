"""
Multi-Room Smart Home Simulation
─────────────────────────────────
Demonstrates the Multi-Agent Causal Dependency Maintenance system
using a smart-home scenario with 3 rooms (Living Room, Kitchen, Bedroom).

Each room has 4 states: Presence, Lights, AC, Window.

Causal Rules:
  - Lights require Presence (causal dependency)
  - AC and Window are mutually exclusive (conflict)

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
logger = logging.getLogger("Simulation")


# ═══════════════════════════════════════════════════════
#  Formatting Helpers
# ═══════════════════════════════════════════════════════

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

def header(text):
    print(f"\n{COLORS['BOLD']}{COLORS['HEADER']}{'=' * 60}")
    print(f"  {text}")
    print(f"{'=' * 60}{COLORS['RESET']}\n")

def scenario(text):
    print(f"\n{COLORS['BOLD']}{COLORS['CYAN']}-- {text} --{COLORS['RESET']}")

def action_log(room, action, result, detail=""):
    color = COLORS['GREEN'] if result else COLORS['RED']
    symbol = "[OK]" if result else "[BLOCKED]"
    print(f"  {color}{symbol}{COLORS['RESET']} [{COLORS['BOLD']}{room}{COLORS['RESET']}] {action}")
    if detail:
        print(f"    \\-- {COLORS['YELLOW']}{detail}{COLORS['RESET']}")

def print_all_states(nodes):
    print(f"\n  {COLORS['BLUE']}{'-' * 50}")
    print(f"  Current States:{COLORS['RESET']}")
    for node in nodes.values():
        state = node.state_manager.get_state()
        labels = node.state_manager.state_labels
        parts = []
        for i in range(len(state)):
            val = "ON" if state[i] else "OFF"
            c = COLORS['GREEN'] if state[i] else ''
            r = COLORS['RESET'] if state[i] else ''
            parts.append(f"{labels[i]}={c}{val}{r}")
        print(f"    {node.room_name}: {', '.join(parts)}")
    print(f"  {COLORS['BLUE']}{'-' * 50}{COLORS['RESET']}\n")

def pause(seconds=1.0):
    time.sleep(seconds)


# ═══════════════════════════════════════════════════════
#  LOCAL MODE — All nodes in-process
# ═══════════════════════════════════════════════════════

def run_local_simulation():
    """Run the full simulation locally (no Docker, no gRPC networking)."""
    from sca_node import SCANode

    header("MULTI-ROOM SMART HOME SIMULATION (Local Mode)")

    # Create 3 room nodes (no peers for local mode — in-process communication)
    living_room = SCANode(node_id="node1", room_name="Living Room", port=50061, peers={})
    kitchen     = SCANode(node_id="node2", room_name="Kitchen",     port=50062, peers={})
    bedroom     = SCANode(node_id="node3", room_name="Bedroom",     port=50063, peers={})

    nodes = {
        "Living Room": living_room,
        "Kitchen": kitchen,
        "Bedroom": bedroom,
    }

    print("  Nodes initialised (Local Mode - no gRPC networking)")
    print_all_states(nodes)
    pause()

    # ── SCENARIO 1: Central AC Routine ──
    scenario("SCENARIO 1: Central AC Routine")
    print("  Living Room detects hot temperature -> turn on AC in all rooms\n")

    # Living Room turns on its own AC
    ok, msg = living_room.attempt_local_action("Turn on Local AC", [0, 0, 1, 0])
    action_log("Living Room", "Turn on AC locally", ok, msg if not ok else "")
    pause(0.5)

    # Living Room requests Kitchen to turn on AC (simulated cross-room)
    ok, msg = kitchen.attempt_local_action(
        "Sync AC with Living Room (remote request)", [0, 0, 1, 0]
    )
    action_log("Kitchen", "Turn on AC (requested by Living Room)", ok, msg if not ok else "")
    pause(0.5)

    # Living Room requests Bedroom to turn on AC
    ok, msg = bedroom.attempt_local_action(
        "Sync AC with Living Room (remote request)", [0, 0, 1, 0]
    )
    action_log("Bedroom", "Turn on AC (requested by Living Room)", ok, msg if not ok else "")

    print_all_states(nodes)
    pause()

    # ── SCENARIO 2: User Comes Home ──
    scenario("SCENARIO 2: User Arrives Home")
    print("  User enters Living Room -> presence detected -> lights turn on\n")

    # Detect presence
    ok, msg = living_room.attempt_local_action("Presence Detected", [1, 0, 0, 0])
    action_log("Living Room", "Presence Detected", ok)
    pause(0.5)

    # Turn on lights (should succeed -- presence is active)
    ok, msg = living_room.attempt_local_action("Turn on Lights", [0, 1, 0, 0])
    action_log("Living Room", "Turn on Lights", ok)
    pause(0.5)

    # Try to turn on lights in Kitchen WITHOUT presence (should FAIL)
    ok, msg = kitchen.attempt_local_action("Turn on Lights (no one home)", [0, 1, 0, 0])
    action_log("Kitchen", "Turn on Lights (no presence)", ok,
               msg if not ok else "")

    print_all_states(nodes)
    pause()

    # ── SCENARIO 3: Bedtime Routine ──
    scenario("SCENARIO 3: Bedtime Routine")
    print("  User goes to Bedroom -> turn off lights everywhere\n")

    # Bedroom presence
    ok, msg = bedroom.attempt_local_action("User Entered Bedroom", [1, 0, 0, 0])
    action_log("Bedroom", "Presence Detected", ok)
    pause(0.5)

    # Turn off lights in Living Room
    ok, msg = living_room.attempt_local_action("Bedtime - Lights Off", [0, -1, 0, 0])
    action_log("Living Room", "Lights OFF (bedtime)", ok)
    pause(0.5)

    # Turn off lights in Kitchen
    ok, msg = kitchen.attempt_local_action("Bedtime - Lights Off", [0, -1, 0, 0])
    action_log("Kitchen", "Lights OFF (bedtime)", ok)

    print_all_states(nodes)
    pause()

    # ── SCENARIO 4: Kitchen Emergency ──
    scenario("SCENARIO 4: Kitchen Emergency (Smoke Detected)")
    print("  Kitchen detects smoke -> open window (turns off AC) -> ventilate\n")

    # Kitchen: turn off AC and open window
    ok, msg = kitchen.attempt_local_action(
        "Smoke Detected - Turn off AC, Open Window", [0, 0, -1, 1]
    )
    action_log("Kitchen", "Turn off AC + Open Window", ok)
    pause(0.5)

    # Kitchen requests Living Room to also open window for ventilation
    ok, msg = living_room.attempt_local_action(
        "Ventilation Protocol - Open Window", [0, 0, 0, 1]
    )
    action_log("Living Room", "Open Window (ventilation)", ok)
    pause(0.5)

    # Now Living Room tries to turn AC back on -- but window is open (CONFLICT!)
    ok, msg = living_room.attempt_local_action(
        "Resume AC Schedule", [0, 0, 1, 0]
    )
    action_log("Living Room", "Turn on AC (window still open)", ok,
               msg if not ok else "")

    print_all_states(nodes)
    pause()

    # ── SCENARIO 5: Recovery ──
    scenario("SCENARIO 5: Recovery - Close Window, Resume AC")
    print("  Smoke cleared -> close windows -> resume AC\n")

    # Close window in Kitchen
    ok, msg = kitchen.attempt_local_action("Close Window", [0, 0, 0, -1])
    action_log("Kitchen", "Close Window", ok)
    pause(0.5)

    # Close window in Living Room
    ok, msg = living_room.attempt_local_action("Close Window", [0, 0, 0, -1])
    action_log("Living Room", "Close Window", ok)
    pause(0.5)

    # Now AC can be turned on again
    ok, msg = living_room.attempt_local_action("Resume AC", [0, 0, 1, 0])
    action_log("Living Room", "Turn on AC (window closed)", ok)

    print_all_states(nodes)

    # ── Summary ──
    header("SIMULATION COMPLETE")
    print("  State History Summary:")
    for name, node in nodes.items():
        history = node.state_manager.get_history()
        print(f"    {name}: {len(history)} state transitions")
    print()


# ═══════════════════════════════════════════════════════
#  DISTRIBUTED MODE — Connect to Docker containers
# ═══════════════════════════════════════════════════════

def run_distributed_simulation():
    """Connect to running Docker containers via gRPC and run scenarios."""
    import grpc
    import communication_pb2
    import communication_pb2_grpc

    header("MULTI-ROOM SMART HOME SIMULATION (Distributed Mode)")

    # Node addresses (matching docker-compose port mapping)
    nodes_config = {
        "Living Room": "localhost:50051",
        "Kitchen":     "localhost:50052",
        "Bedroom":     "localhost:50053",
    }

    print("  Connecting to Docker nodes...")
    stubs = {}
    for room, address in nodes_config.items():
        try:
            channel = grpc.insecure_channel(address)
            grpc.channel_ready_future(channel).result(timeout=5)
            stubs[room] = communication_pb2_grpc.NodeCommunicationStub(channel)
            print(f"    ✓ {room} at {address}")
        except Exception as e:
            print(f"    ✗ {room} at {address} — {e}")
            print(f"\n  ERROR: Could not connect to all nodes.")
            print(f"  Make sure Docker containers are running: docker-compose up")
            return

    def send_action(source_room, target_room, action_name, action_vector):
        """Send an action proposal via gRPC."""
        stub = stubs[target_room]
        request = communication_pb2.ActionRequest(
            node_id=source_room,
            action_type=action_name,
            action_vector=[float(v) for v in action_vector],
            source_room=source_room,
            target_room=target_room,
            timestamp=int(time.time()),
        )
        try:
            response = stub.ProposeAction(request, timeout=5.0)
            action_log(target_room, action_name, response.success,
                       response.message if not response.success else "")
            return response.success
        except Exception as e:
            action_log(target_room, action_name, False, str(e))
            return False

    pause()

    # ── Run same scenarios via gRPC ──
    scenario("SCENARIO 1: Central AC Routine")
    send_action("Living Room", "Living Room", "Turn on Local AC", [0, 0, 1, 0])
    pause(0.5)
    send_action("Living Room", "Kitchen", "Sync AC with Living Room", [0, 0, 1, 0])
    pause()

    scenario("SCENARIO 2: User Arrives Home")
    send_action("User", "Living Room", "Presence Detected", [1, 0, 0, 0])
    pause(0.5)
    send_action("User", "Living Room", "Turn on Lights", [0, 1, 0, 0])
    pause(0.5)
    send_action("User", "Kitchen", "Turn on Lights (no presence)", [0, 1, 0, 0])
    pause()

    scenario("SCENARIO 3: Kitchen Emergency")
    send_action("Kitchen", "Kitchen", "Smoke — Off AC + Open Window", [0, 0, -1, 1])
    pause(0.5)
    send_action("Kitchen", "Living Room", "Ventilation — Open Window", [0, 0, 0, 1])
    pause(0.5)
    send_action("Living Room", "Living Room", "Resume AC (should fail)", [0, 0, 1, 0])
    pause()

    header("DISTRIBUTED SIMULATION COMPLETE")


# ═══════════════════════════════════════════════════════
#  Entry Point
# ═══════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Multi-Room Smart Home Simulation for Causal Dependency Maintenance"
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
