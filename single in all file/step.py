import boto3
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List
import sys
import os

# Configuration Variables
REGION_NAME = 'ap-south-1'
STATE_MACHINE_NAME = "assessment-workflow"
ROLE_ARN = "arn:aws:iam::590183714585:role/StepFunctionExecutionRole"
MAX_WAIT_TIME = 600
POLL_INTERVAL = 2
JSON_FILE = "workflow.json"

# Color codes for terminal output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    WHITE = '\033[97m'
    BOLD = '\033[1m'
    END = '\033[0m'

# Status indicators with colored dots and blinking
STATUS_INDICATORS = {
    'RUNNING': f'{Colors.BLUE}●{Colors.END}',
    'SUCCEEDED': f'{Colors.GREEN}●{Colors.END}',
    'FAILED': f'{Colors.RED}●{Colors.END}',
    'TIMED_OUT': f'{Colors.YELLOW}●{Colors.END}',
    'ABORTED': f'{Colors.RED}●{Colors.END}'
}

# Blinking indicators for running states
BLINK_INDICATORS = {
    'ON': f'{Colors.BLUE}●{Colors.END}',
    'OFF': f'{Colors.WHITE}○{Colors.END}'
}

# All node type indicators from your WorkflowBuilder
STATE_INDICATORS = {
    'Trigger': '🚀',
    'trigger': '🚀',
    'Screening AI Call': '📞',
    'ScreeningAICall': '📞',
    'Skill Assessment': '📋',
    'SkillAssessment': '📋',
    'Coding Challenge': '💻',
    'CodingChallenge': '💻',
    'Aptitude Challenge': '🧠',
    'AptitudeChallenge': '🧠',
    'Soft-Skill Screening': '👥',
    'Soft_SkillScreening': '👥',
    'CompleteAssessment': '✅',
    'HandleError': '⚠️',
    'action': '⚙️',
    'pass': '📝',
    'choice': '🔀',
    'end': '🏁'
}

class DynamicWorkflowGenerator:
    """Generate AWS Step Function definition from ANY WorkflowBuilder node"""
    
    def __init__(self):
        # Lambda function mappings for ALL your node types
        self.node_lambda_functions = {
            'Trigger': None,  # Pass state
            'trigger': None,  # Pass state
            'Screening AI Call': 'screening-ai-call-function',
            'Skill Assessment': 'skill-assessment-function', 
            'Coding Challenge': 'coding-challenge-function',
            'Aptitude Challenge': 'aptitude-challenge-function',
            'Soft-Skill Screening': 'soft-skill-screening-function',
            'CompleteAssessment': None,  # Pass state
            'HandleError': None  # Pass state
        }
    
    def generate_workflow_from_nodes(self, nodes_json: Dict[str, Any]) -> Dict[str, Any]:
        """Convert WorkflowBuilder JSON to AWS Step Function definition"""
        print(f"[DEBUG] Generating workflow from {len(nodes_json.get('nodes', []))} nodes")
        
        nodes = nodes_json.get('nodes', [])
        connections = nodes_json.get('connections', [])
        
        if not nodes:
            raise ValueError("No nodes found in the workflow")
        
        # Build connection map
        connection_map = {}
        for conn in connections:
            connection_map[conn['source']] = conn['target']
        
        print(f"[DEBUG] Found {len(connections)} connections")
        
        # Find start node (Trigger)
        start_node = self._find_start_node(nodes)
        if not start_node:
            raise ValueError("No Trigger node found")
        
        # Generate states for ALL nodes
        states = {}
        for node in nodes:
            state_name = self._get_state_name(node)
            state_def = self._create_node_state(node, connection_map, nodes)
            states[state_name] = state_def
            print(f"[DEBUG] Created state: {state_name} (Type: {node.get('type')})")
        
        # ✅ FIXED: Simple and valid error handling state
        states["HandleError"] = {
            "Type": "Pass",
            "Comment": "Error handling state - captures all error information",
            "Parameters": {
                "status": "failed",
                "error.$": "$.error",
                "failedAt.$": "$$.State.EnteredTime",
                "originalInput.$": "$"
            },
            "End": True
        }
        
        # Create Step Function definition
        start_state_name = self._get_state_name(start_node)
        workflow_definition = {
            "Comment": f"WorkflowBuilder generated workflow - {datetime.now().isoformat()}",
            "StartAt": start_state_name,
            "States": states
        }
        
        print(f"[SUCCESS] Generated workflow: StartAt={start_state_name}, States={len(states)}")
        return workflow_definition

    def _find_start_node(self, nodes: List[Dict]) -> Optional[Dict]:
        """Find Trigger node or first node"""
        for node in nodes:
            if node.get('type') in ['Trigger', 'trigger']:
                return node
        
        # Fallback to node with 'start' in ID
        for node in nodes:
            if 'start' in node.get('id', '').lower():
                return node
                
        return nodes[0] if nodes else None
    
    def _get_state_name(self, node: Dict) -> str:
        """Generate clean state name"""
        node_type = node.get('type', '')
        node_id = node.get('id', '')
        label = node.get('data', {}).get('label', '')
        
        # Use type first, then label, then ID
        name = node_type or label or node_id
        
        # Clean for AWS Step Functions
        clean_name = name.replace(' ', '').replace('-', '_')
        return clean_name or 'UnknownState'
    
    def _find_node_by_id(self, node_id: str, nodes: List[Dict]) -> Optional[Dict]:
        """Find node by ID"""
        for node in nodes:
            if node['id'] == node_id:
                return node
        return None
    
    def _get_next_state(self, node: Dict, connection_map: Dict, nodes: List[Dict]) -> Optional[str]:
        """Get next state from connections"""
        node_id = node['id']
        if node_id in connection_map:
            target_id = connection_map[node_id]
            target_node = self._find_node_by_id(target_id, nodes)
            if target_node:
                return self._get_state_name(target_node)
        return None
    
    def _create_node_state(self, node: Dict, connection_map: Dict, nodes: List[Dict]) -> Dict:
        """Create state based on WorkflowBuilder node type"""
        node_type = node.get('type', '')
        data = node.get('data', {})
        description = data.get('description', f'{node_type} node')
        
        next_state = self._get_next_state(node, connection_map, nodes)
        
        # Check if this node type needs Lambda function
        function_name = self.node_lambda_functions.get(node_type)
        
        if function_name:
            return self._create_lambda_task_state(node, next_state, description, function_name)
        else:
            return self._create_pass_state(node, next_state, description)
    
    def _create_lambda_task_state(self, node: Dict, next_state: Optional[str], description: str, function_name: str) -> Dict:
        """Create Lambda task state with proper data flow"""
        node_type = node.get('type', '')
        
        state = {
            "Type": "Task",
            "Comment": description,
            "Resource": "arn:aws:states:::lambda:invoke",
            "Parameters": {
                "FunctionName": function_name,
                "Payload": {
                    # ✅ FIX: Preserve all input fields
                    "requestId.$": "$.requestId",
                    "timestamp.$": "$.timestamp",
                    "candidateId.$": "$.candidateId", 
                    "assessmentType.$": "$.assessmentType",
                    "metadata.$": "$.metadata",
                    "nodeType": node_type,
                    "input.$": "$"
                }
            },
            "ResultPath": f"$.{self._get_state_name(node)}_result",
            "TimeoutSeconds": 300,
            "Retry": [
                {
                    "ErrorEquals": ["Lambda.ServiceException", "Lambda.AWSLambdaException"],
                    "IntervalSeconds": 2,
                    "MaxAttempts": 3,
                    "BackoffRate": 2.0
                }
            ],
            "Catch": [
                {
                    "ErrorEquals": ["States.ALL"],
                    "Next": "HandleError",
                    "ResultPath": "$.error"
                }
            ]
        }
        
        if next_state:
            state["Next"] = next_state
        else:
            state["End"] = True
            
        return state
    
    def _create_pass_state(self, node: Dict, next_state: Optional[str], description: str) -> Dict:
        """Create Pass state that preserves input data"""
        node_type = node.get('type', '')
        
        # ✅ FIX: For Trigger state, preserve original input and add node info
        if node_type in ['Trigger', 'trigger']:
            state = {
                "Type": "Pass",
                "Comment": description,
                "Parameters": {
                    # Preserve original input fields
                    "requestId.$": "$.requestId",
                    "timestamp.$": "$.timestamp", 
                    "candidateId.$": "$.candidateId",
                    "assessmentType.$": "$.assessmentType",
                    "metadata.$": "$.metadata",
                    # Add trigger-specific data
                    "triggerInfo": {
                        "nodeType": node_type,
                        "status": "started",
                        "triggeredAt.$": "$$.State.EnteredTime"
                    }
                }
            }
        else:
            # For other Pass states, preserve all input data
            state = {
                "Type": "Pass",
                "Comment": description,
                "Parameters": {
                    "requestId.$": "$.requestId",
                    "timestamp.$": "$.timestamp",
                    "candidateId.$": "$.candidateId", 
                    "assessmentType.$": "$.assessmentType",
                    "metadata.$": "$.metadata",
                    # Add current node info
                    f"{node_type.replace(' ', '_').lower()}_info": {
                        "nodeType": node_type,
                        "status": "completed",
                        "processedAt.$": "$$.State.EnteredTime"
                    }
                }
            }
        
        if next_state:
            state["Next"] = next_state
        else:
            state["End"] = True
            
        return state

class SimpleLambdaTracer:
    def __init__(self):
        self.logs_client = boto3.client('logs', region_name=REGION_NAME)
        self.lambda_status = {}
        self.blink_state = False
    
    def get_lambda_logs(self, function_name, minutes_back=1):
        """Get recent Lambda logs"""
        log_group = f"/aws/lambda/{function_name}"
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(minutes=minutes_back)
        
        try:
            response = self.logs_client.filter_log_events(
                logGroupName=log_group,
                startTime=int(start_time.timestamp() * 1000),
                endTime=int(end_time.timestamp() * 1000),
                limit=5
            )
            return response.get('events', [])
        except:
            return []
    
    def check_lambda_activity(self, function_name):
        """Check if Lambda is active"""
        logs = self.get_lambda_logs(function_name)
        if logs:
            latest_log = logs[-1]
            log_time = datetime.fromtimestamp(latest_log['timestamp'] / 1000, tz=timezone.utc)
            time_diff = datetime.now(timezone.utc) - log_time
            
            if time_diff.total_seconds() < 30:
                return 'ACTIVE', latest_log['message'][:30]
            else:
                return 'IDLE', 'No recent activity'
        return 'UNKNOWN', 'No logs found'

class StepFunctionExecutor:
    def __init__(self, region_name: str = REGION_NAME):
        """Initialize Step Function executor"""
        print(f"[DEBUG] Initializing Step Function executor for region: {region_name}")
        self.region_name = region_name
        self.stepfunctions_client = boto3.client('stepfunctions', region_name=region_name)
        self.iam_client = boto3.client('iam', region_name=region_name)
        self.lambda_tracer = SimpleLambdaTracer()
        self.blink_counter = 0
        self.dynamic_state_mapping = {}
        print("[DEBUG] AWS clients initialized successfully")
    
    def set_dynamic_state_mapping(self, workflow_definition: Dict[str, Any]):
        """Build mapping of state names to Lambda functions"""
        states = workflow_definition.get('States', {})
        for state_name, state_def in states.items():
            if state_def.get('Type') == 'Task' and 'lambda:invoke' in state_def.get('Resource', ''):
                function_name = state_def.get('Parameters', {}).get('FunctionName', '')
                if function_name:
                    self.dynamic_state_mapping[state_name] = function_name
                    print(f"[DEBUG] Mapped state '{state_name}' -> Lambda '{function_name}'")
    
    def create_or_update_state_machine(self, state_machine_name: str, definition: Dict[str, Any], role_arn: str) -> str:
        """✅ FIXED: Create or update Step Function state machine with deletion handling"""
        print(f"[DEBUG] Creating/updating state machine: {state_machine_name}")
        
        account_id = boto3.client('sts').get_caller_identity()['Account']
        state_machine_arn = f"arn:aws:states:{self.region_name}:{account_id}:stateMachine:{state_machine_name}"
        
        try:
            print(f"[DEBUG] Attempting to update existing state machine")
            self.stepfunctions_client.update_state_machine(
                stateMachineArn=state_machine_arn,
                definition=json.dumps(definition),
                roleArn=role_arn
            )
            print(f"[SUCCESS] Updated existing state machine: {state_machine_name}")
            return state_machine_arn
            
        except self.stepfunctions_client.exceptions.StateMachineDoesNotExist:
            print("[DEBUG] State machine doesn't exist, creating new one")
            return self._create_new_state_machine(state_machine_name, definition, role_arn)
            
        except Exception as e:
            # ✅ FIX: Handle StateMachineDeleting error
            if "StateMachineDeleting" in str(e):
                print(f"[WARNING] State machine is being deleted, waiting for completion...")
                return self._wait_for_deletion_and_create(state_machine_name, definition, role_arn, state_machine_arn)
            else:
                # For other errors, try to create new one
                print(f"[WARNING] Update failed ({str(e)}), attempting to create new state machine")
                return self._create_new_state_machine(state_machine_name, definition, role_arn)

    def _wait_for_deletion_and_create(self, state_machine_name: str, definition: Dict[str, Any], role_arn: str, state_machine_arn: str) -> str:
        """Wait for state machine deletion to complete, then create new one"""
        max_wait_time = 60  # Wait up to 60 seconds
        check_interval = 5  # Check every 5 seconds
        start_time = time.time()
        
        print(f"[DEBUG] Waiting for state machine deletion to complete...")
        
        while time.time() - start_time < max_wait_time:
            try:
                # Try to describe the state machine
                self.stepfunctions_client.describe_state_machine(stateMachineArn=state_machine_arn)
                print(f"[DEBUG] State machine still exists, waiting...")
                time.sleep(check_interval)
            except self.stepfunctions_client.exceptions.StateMachineDoesNotExist:
                print(f"[DEBUG] State machine deletion completed")
                # Now create new one
                return self._create_new_state_machine(state_machine_name, definition, role_arn)
            except Exception as e:
                if "StateMachineDeleting" in str(e):
                    print(f"[DEBUG] Still deleting, waiting...")
                    time.sleep(check_interval)
                else:
                    # Some other error, try to create anyway
                    print(f"[DEBUG] Unexpected error during wait: {e}")
                    break
        
        # If we've waited too long, try to create anyway
        print(f"[WARNING] Waited {max_wait_time}s for deletion, attempting to create new state machine anyway")
        return self._create_new_state_machine(state_machine_name, definition, role_arn)

    def _create_new_state_machine(self, state_machine_name: str, definition: Dict[str, Any], role_arn: str) -> str:
        """Create a new state machine"""
        try:
            response = self.stepfunctions_client.create_state_machine(
                name=state_machine_name,
                definition=json.dumps(definition),
                roleArn=role_arn,
                type='STANDARD'
            )
            print(f"[SUCCESS] Created new state machine: {state_machine_name}")
            return response['stateMachineArn']
        except Exception as e:
            if "already exists" in str(e).lower():
                # If it already exists, try to update it
                account_id = boto3.client('sts').get_caller_identity()['Account']
                state_machine_arn = f"arn:aws:states:{self.region_name}:{account_id}:stateMachine:{state_machine_name}"
                
                # Wait a bit and try update
                time.sleep(2)
                try:
                    self.stepfunctions_client.update_state_machine(
                        stateMachineArn=state_machine_arn,
                        definition=json.dumps(definition),
                        roleArn=role_arn
                    )
                    print(f"[SUCCESS] Updated state machine after creation conflict: {state_machine_name}")
                    return state_machine_arn
                except Exception as update_error:
                    print(f"[ERROR] Failed to update after creation conflict: {update_error}")
                    raise update_error
            else:
                print(f"[ERROR] Failed to create state machine: {e}")
                raise e

    def start_execution(self, state_machine_arn: str, input_data: Dict[str, Any]) -> str:
        """Start state machine execution"""
        execution_name = f"execution-{uuid.uuid4().hex[:8]}"
        print(f"[DEBUG] Starting execution: {execution_name}")
        
        response = self.stepfunctions_client.start_execution(
            stateMachineArn=state_machine_arn,
            name=execution_name,
            input=json.dumps(input_data)
        )
        print(f"[SUCCESS] Started execution: {execution_name}")
        return response['executionArn']
    
    def get_current_state_and_lambda(self, execution_arn: str) -> tuple:
        """Get current state and Lambda function name"""
        try:
            history = self.stepfunctions_client.get_execution_history(
                executionArn=execution_arn,
                maxResults=10,
                reverseOrder=True
            )
            
            current_state = "Starting..."
            current_activity = "Initializing"
            current_lambda = None
            
            for event in history['events']:
                event_type = event['type']
                
                if event_type == 'TaskStateEntered' and 'stateEnteredEventDetails' in event:
                    current_state = event['stateEnteredEventDetails']['name']
                    current_activity = f"Executing {current_state}"
                    
                    # Use dynamic mapping for ALL states
                    current_lambda = self.dynamic_state_mapping.get(current_state)
                    break
                    
                elif event_type == 'PassStateEntered' and 'stateEnteredEventDetails' in event:
                    current_state = event['stateEnteredEventDetails']['name']
                    current_activity = f"Processing {current_state}"
                    break
            
            return current_state, current_activity, current_lambda
            
        except Exception:
            return "Unknown", "Error getting state", None
    
    def get_blinking_indicator(self, status):
        """Blinking indicator for running status"""
        if status == 'RUNNING':
            self.blink_counter += 1
            if self.blink_counter % 2 == 0:
                return BLINK_INDICATORS['ON']
            else:
                return BLINK_INDICATORS['OFF']
        else:
            return STATUS_INDICATORS.get(status, f'{Colors.WHITE}●{Colors.END}')
    
    def monitor_execution_with_lambda_trace(self, execution_arn: str) -> Dict[str, Any]:
        """Monitor execution with Lambda tracing and blinking indicators"""
        print(f"\n{Colors.BOLD}🔍 LIVE MONITORING WITH LAMBDA TRACE{Colors.END}")
        print("="*70)
        print(f"Legend: {Colors.GREEN}● Success{Colors.END} | {Colors.RED}● Failed{Colors.END} | {Colors.BLUE}● Running{Colors.END} (Blinking)")
        print("-"*70)
        
        start_time = time.time()
        last_state = None
        
        while time.time() - start_time < MAX_WAIT_TIME:
            elapsed = int(time.time() - start_time)
            
            # Get execution status
            response = self.stepfunctions_client.describe_execution(executionArn=execution_arn)
            status = response['status']
            current_state, activity, current_lambda = self.get_current_state_and_lambda(execution_arn)
            
            # Show state transitions
            if current_state != last_state and current_state != "Starting...":
                print(f"\n{Colors.GREEN}●{Colors.END} State: {current_state}")
                if current_lambda:
                    print(f"  🔍 Lambda: {current_lambda}")
                last_state = current_state
            
            # Get Lambda activity if available
            lambda_info = ""
            if current_lambda:
                lambda_status, lambda_msg = self.lambda_tracer.check_lambda_activity(current_lambda)
                if lambda_status == 'ACTIVE':
                    lambda_info = f"| {Colors.GREEN}⚡ ACTIVE{Colors.END}"
                elif lambda_status == 'IDLE':
                    lambda_info = f"| {Colors.YELLOW}💤 IDLE{Colors.END}"
                else:
                    lambda_info = f"| {Colors.WHITE}❓ UNKNOWN{Colors.END}"
            else:
                lambda_info = f"| {Colors.WHITE}📝 NO-LAMBDA{Colors.END}"
            
            # Live status line with blinking
            status_dot = self.get_blinking_indicator(status)
            state_icon = STATE_INDICATORS.get(current_state, '⚙️')
            animation = f"{Colors.BLUE}{'.' * ((elapsed % 3) + 1)}{Colors.END}" if status == 'RUNNING' else ""
            
            print(f"\r{status_dot} {status:10} | {state_icon} {current_state:18} | {activity:25} {lambda_info} | ⏱️ {elapsed:3}s {animation}", 
                  end='', flush=True)
            
            # Check if completed
            if status in ['SUCCEEDED', 'FAILED', 'TIMED_OUT', 'ABORTED']:
                final_dot = STATUS_INDICATORS.get(status, f'{Colors.WHITE}●{Colors.END}')
                print(f"\n\n{final_dot} Execution {status} in {elapsed}s")
                if 'output' in response:
                    response['output'] = json.loads(response['output'])
                return response
                
            time.sleep(POLL_INTERVAL)
            
        raise TimeoutError(f"Execution timeout after {MAX_WAIT_TIME}s")
    
    def get_execution_history(self, execution_arn: str) -> list:
        """Get execution history"""
        print("[DEBUG] Fetching execution history")
        response = self.stepfunctions_client.get_execution_history(
            executionArn=execution_arn,
            maxResults=100,
            reverseOrder=False
        )
        return response['events']
    
    def show_lambda_summary(self, execution_arn: str):
        """Show Lambda execution summary for ALL functions"""
        print(f"\n{Colors.BOLD}🔍 LAMBDA EXECUTION SUMMARY{Colors.END}")
        print("="*60)
        
        # Get all Lambda functions from dynamic mapping
        lambda_funcs = list(self.dynamic_state_mapping.values())
        
        if not lambda_funcs:
            print(f"{Colors.YELLOW}❓{Colors.END} No Lambda functions found in workflow")
            return
        
        for func in lambda_funcs:
            logs = self.lambda_tracer.get_lambda_logs(func, minutes_back=2)
            if logs:
                latest = logs[-1]
                log_time = datetime.fromtimestamp(latest['timestamp'] / 1000, tz=timezone.utc)
                status_icon = f"{Colors.GREEN}✅{Colors.END}" if 'SUCCESS' in latest['message'] else f"{Colors.BLUE}📝{Colors.END}"
                
                print(f"{status_icon} {func}")
                print(f"   ⏰ Latest: {log_time.strftime('%H:%M:%S')}")
                print(f"   📝 Message: {latest['message'][:60]}...")
            else:
                print(f"{Colors.YELLOW}❓{Colors.END} {func} - No recent logs")

# Core workflow functions
def create_input_data() -> Dict[str, Any]:
    """Create sample input data with all required fields"""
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
    """Print execution results"""
    print(f"\n{Colors.BOLD}📊 EXECUTION RESULTS{Colors.END}")
    print("="*50)
    
    status_dot = STATUS_INDICATORS.get(result['status'], f'{Colors.WHITE}●{Colors.END}')
    print(f"{status_dot} Status: {result['status']}")
    print(f"🕐 Duration: {result['startDate']} → {result.get('stopDate', 'N/A')}")
    
    if result['status'] == 'SUCCEEDED':
        print(f"\n{Colors.GREEN}●{Colors.END} Output:")
        print(json.dumps(result.get('output', {}), indent=2))

def print_history(events: list, num_events: int = 10):
    """Print execution history"""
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

def execute_dynamic_workflow(nodes_json_file: str) -> bool:
    """Execute workflow from WorkflowBuilder node JSON"""
    try:
        # Step 1: Load nodes JSON
        print(f"[DEBUG] Loading WorkflowBuilder JSON: {nodes_json_file}")
        with open(nodes_json_file, 'r') as f:
            nodes_data = json.load(f)
        
        print(f"[DEBUG] Loaded {len(nodes_data.get('nodes', []))} nodes")
        
        # Step 2: Generate Step Function definition
        generator = DynamicWorkflowGenerator()
        workflow_definition = generator.generate_workflow_from_nodes(nodes_data)
        
        # Step 3: Save generated workflow to existing folder
        output_dir = os.path.dirname(os.path.abspath(nodes_json_file))
        generated_file = os.path.join(output_dir, 'generated_workflow.json')
        
        with open(generated_file, 'w') as f:
            json.dump(workflow_definition, f, indent=2)
        print(f"[SUCCESS] Saved generated workflow to: {generated_file}")
        
        # Step 4: Execute workflow  
        executor = StepFunctionExecutor()
        executor.set_dynamic_state_mapping(workflow_definition)
        
        print(f"[DEBUG] Using role: {ROLE_ARN}")
        state_machine_arn = executor.create_or_update_state_machine(
            STATE_MACHINE_NAME, workflow_definition, ROLE_ARN
        )
        
        # Step 5: Start execution
        input_data = create_input_data()
        print(f"[DEBUG] Input: requestId={input_data['requestId']}")
        execution_arn = executor.start_execution(state_machine_arn, input_data)
        
        # Step 6: Monitor execution
        result = executor.monitor_execution_with_lambda_trace(execution_arn)
        
        # Step 7: Print results
        print_results(result)
        executor.show_lambda_summary(execution_arn)
        history = executor.get_execution_history(execution_arn)
        print_history(history)
        
        return result['status'] == 'SUCCEEDED'
        
    except Exception as e:
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Main entry point"""
    print(f"{Colors.BOLD}🚀 WORKFLOWBUILDER TO AWS STEP FUNCTIONS{Colors.END}")
    print("="*65)
    
    # Parse arguments
    json_file = JSON_FILE
    
    for arg in sys.argv[1:]:
        if not arg.startswith("--"):
            json_file = arg
    
    print(f"[DEBUG] WorkflowBuilder JSON file: {json_file}")
    
    # Execute dynamic workflow
    success = execute_dynamic_workflow(json_file)
    
    # Final result
    if success:
        print(f"\n{Colors.GREEN}●{Colors.END} [SUCCESS] Workflow execution completed!")
    else:
        print(f"\n{Colors.RED}●{Colors.END} [ERROR] Workflow execution failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()
