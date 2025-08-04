"""Helper utilities for workflow execution."""

import uuid
import json
from datetime import datetime
from typing import Dict, Any
from .colors import Colors, STATUS_INDICATORS, STATE_INDICATORS


def create_input_data() -> Dict[str, Any]:
    """Create sample input data with all required fields."""
    return {
        "requestId": str(uuid.uuid4()),
        "timestamp": datetime.now().isoformat(),
        "candidateId": "candidate-123",
        "assessmentType": "full",
        "metadata": {
            "source": "recruitment-portal",
            "priority": "normal"
        }
    }


def print_results(result: Dict[str, Any]):
    """Print execution results."""
    print(f"\n{Colors.BOLD}📊 EXECUTION RESULTS{Colors.END}")
    print("="*50)
    
    status_dot = STATUS_INDICATORS.get(result['status'], f'{Colors.WHITE}●{Colors.END}')
    print(f"{status_dot} Status: {result['status']}")
    print(f"🕐 Duration: {result['startDate']} → {result.get('stopDate', 'N/A')}")
    
    if result['status'] == 'SUCCEEDED':
        print(f"\n{Colors.GREEN}●{Colors.END} Output:")
        print(json.dumps(result.get('output', {}), indent=2))


def print_history(events: list, num_events: int = 10):
    """Print execution history."""
    print(f"\n{Colors.BOLD}📜 EXECUTION HISTORY{Colors.END}")
    print("="*50)
    
    for event in events[-num_events:]:
        timestamp = event['timestamp'].strftime("%H:%M:%S")
        event_type = event['type']
        
        # Simple colored dots
        if 'Succeeded' in event_type:
            dot = f"{Colors.GREEN}●{Colors.END}"
        elif 'Failed' in event_type:
            dot = f"{Colors.RED}●{Colors.END}"
        elif 'Started' in event_type or 'Entered' in event_type:
            dot = f"{Colors.BLUE}●{Colors.END}"
        else:
            dot = f"{Colors.WHITE}●{Colors.END}"
        
        # Extract state info
        details = ""
        if 'stateEnteredEventDetails' in event:
            state_name = event['stateEnteredEventDetails']['name']
            icon = STATE_INDICATORS.get(state_name, '⚙️')
            details = f"{icon} {state_name}"
        elif 'stateExitedEventDetails' in event:
            state_name = event['stateExitedEventDetails']['name']
            icon = STATE_INDICATORS.get(state_name, '⚙️')
            details = f"{icon} {state_name}"
        
        print(f"{dot} [{timestamp}] {event_type}: {details}")
