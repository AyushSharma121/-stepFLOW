"""AWS Step Functions execution and monitoring."""

import boto3
import json
import time
import uuid
from datetime import datetime
from typing import Dict, Any, Tuple, List

from ..config import REGION_NAME, MAX_WAIT_TIME, POLL_INTERVAL
from ..utils.colors import Colors, STATUS_INDICATORS, BLINK_INDICATORS, STATE_INDICATORS
from ..monitors.lambda_tracer import SimpleLambdaTracer


class StepFunctionExecutor:
    """Execute and monitor AWS Step Functions."""
    
    def __init__(self, region_name: str = REGION_NAME):
        print(f"[DEBUG] Initializing Step Function executor for region: {region_name}")
        self.region_name = region_name
        self.stepfunctions_client = boto3.client('stepfunctions', region_name=region_name)
        self.iam_client = boto3.client('iam', region_name=region_name)
        self.lambda_tracer = SimpleLambdaTracer()
        self.blink_counter = 0
        self.dynamic_state_mapping = {}
        print("[DEBUG] AWS clients initialized successfully")
    
    def set_dynamic_state_mapping(self, workflow_definition: Dict[str, Any]):
        """Build mapping of state names to Lambda functions."""
        states = workflow_definition.get('States', {})
        for state_name, state_def in states.items():
            if state_def.get('Type') == 'Task' and 'lambda:invoke' in state_def.get('Resource', ''):
                function_name = state_def.get('Parameters', {}).get('FunctionName', '')
                if function_name:
                    self.dynamic_state_mapping[state_name] = function_name
                    print(f"[DEBUG] Mapped state '{state_name}' -> Lambda '{function_name}'")
    
    def create_or_update_state_machine(self, state_machine_name: str, definition: Dict[str, Any], role_arn: str) -> str:
        """Create or update Step Function state machine with deletion handling."""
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
            if "StateMachineDeleting" in str(e):
                print(f"[WARNING] State machine is being deleted, waiting for completion...")
                return self._wait_for_deletion_and_create(state_machine_name, definition, role_arn, state_machine_arn)
            else:
                print(f"[WARNING] Update failed ({str(e)}), attempting to create new state machine")
                return self._create_new_state_machine(state_machine_name, definition, role_arn)

    def _wait_for_deletion_and_create(self, state_machine_name: str, definition: Dict[str, Any], role_arn: str, state_machine_arn: str) -> str:
        """Wait for state machine deletion to complete, then create new one."""
        max_wait_time = 60
        check_interval = 5
        start_time = time.time()
        
        print(f"[DEBUG] Waiting for state machine deletion to complete...")
        
        while time.time() - start_time < max_wait_time:
            try:
                self.stepfunctions_client.describe_state_machine(stateMachineArn=state_machine_arn)
                print(f"[DEBUG] State machine still exists, waiting...")
                time.sleep(check_interval)
            except self.stepfunctions_client.exceptions.StateMachineDoesNotExist:
                print(f"[DEBUG] State machine deletion completed")
                return self._create_new_state_machine(state_machine_name, definition, role_arn)
            except Exception as e:
                if "StateMachineDeleting" in str(e):
                    print(f"[DEBUG] Still deleting, waiting...")
                    time.sleep(check_interval)
                else:
                    print(f"[DEBUG] Unexpected error during wait: {e}")
                    break
        
        print(f"[WARNING] Waited {max_wait_time}s for deletion, attempting to create new state machine anyway")
        return self._create_new_state_machine(state_machine_name, definition, role_arn)

    def _create_new_state_machine(self, state_machine_name: str, definition: Dict[str, Any], role_arn: str) -> str:
        """Create a new state machine."""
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
                account_id = boto3.client('sts').get_caller_identity()['Account']
                state_machine_arn = f"arn:aws:states:{self.region_name}:{account_id}:stateMachine:{state_machine_name}"
                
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
        """Start state machine execution."""
        execution_name = f"execution-{uuid.uuid4().hex[:8]}"
        print(f"[DEBUG] Starting execution: {execution_name}")
        
        response = self.stepfunctions_client.start_execution(
            stateMachineArn=state_machine_arn,
            name=execution_name,
            input=json.dumps(input_data)
        )
        print(f"[SUCCESS] Started execution: {execution_name}")
        return response['executionArn']
    
    def get_current_state_and_lambda(self, execution_arn: str) -> Tuple[str, str, str]:
        """Get current state and Lambda function name."""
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
                    current_lambda = self.dynamic_state_mapping.get(current_state)
                    break
                    
                elif event_type == 'PassStateEntered' and 'stateEnteredEventDetails' in event:
                    current_state = event['stateEnteredEventDetails']['name']
                    current_activity = f"Processing {current_state}"
                    break
            
            return current_state, current_activity, current_lambda
            
        except Exception:
            return "Unknown", "Error getting state", None
    
    def get_blinking_indicator(self, status: str) -> str:
        """Blinking indicator for running status."""
        if status == 'RUNNING':
            self.blink_counter += 1
            if self.blink_counter % 2 == 0:
                return BLINK_INDICATORS['ON']
            else:
                return BLINK_INDICATORS['OFF']
        else:
            return STATUS_INDICATORS.get(status, f'{Colors.WHITE}●{Colors.END}')
    
    def monitor_execution_with_lambda_trace(self, execution_arn: str) -> Dict[str, Any]:
        """Monitor execution with Lambda tracing and blinking indicators."""
        print(f"\n{Colors.BOLD}🔍 LIVE MONITORING WITH LAMBDA TRACE{Colors.END}")
        print("="*70)
        print(f"Legend: {Colors.GREEN}● Success{Colors.END} | {Colors.RED}● Failed{Colors.END} | {Colors.BLUE}● Running{Colors.END} (Blinking)")
        print("-"*70)
        
        start_time = time.time()
        last_state = None
        
        while time.time() - start_time < MAX_WAIT_TIME:
            elapsed = int(time.time() - start_time)
            
            response = self.stepfunctions_client.describe_execution(executionArn=execution_arn)
            status = response['status']
            current_state, activity, current_lambda = self.get_current_state_and_lambda(execution_arn)
            
            if current_state != last_state and current_state != "Starting...":
                print(f"\n{Colors.GREEN}●{Colors.END} State: {current_state}")
                if current_lambda:
                    print(f"  🔍 Lambda: {current_lambda}")
                last_state = current_state
            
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
            
            status_dot = self.get_blinking_indicator(status)
            state_icon = STATE_INDICATORS.get(current_state, '⚙️')
            animation = f"{Colors.BLUE}{'.' * ((elapsed % 3) + 1)}{Colors.END}" if status == 'RUNNING' else ""
            
            print(f"\r{status_dot} {status:10} | {state_icon} {current_state:18} | {activity:25} {lambda_info} | ⏱️ {elapsed:3}s {animation}", 
                  end='', flush=True)
            
            if status in ['SUCCEEDED', 'FAILED', 'TIMED_OUT', 'ABORTED']:
                final_dot = STATUS_INDICATORS.get(status, f'{Colors.WHITE}●{Colors.END}')
                print(f"\n\n{final_dot} Execution {status} in {elapsed}s")
                if 'output' in response:
                    response['output'] = json.loads(response['output'])
                return response
                
            time.sleep(POLL_INTERVAL)
            
        raise TimeoutError(f"Execution timeout after {MAX_WAIT_TIME}s")
    
    def get_execution_history(self, execution_arn: str) -> List[Dict[str, Any]]:
        """Get execution history."""
        print("[DEBUG] Fetching execution history")
        response = self.stepfunctions_client.get_execution_history(
            executionArn=execution_arn,
            maxResults=100,
            reverseOrder=False
        )
        return response['events']
    
    def show_lambda_summary(self, execution_arn: str):
        """Show Lambda execution summary for ALL functions."""
        print(f"\n{Colors.BOLD}🔍 LAMBDA EXECUTION SUMMARY{Colors.END}")
        print("="*60)
        
        lambda_funcs = list(self.dynamic_state_mapping.values())
        
        if not lambda_funcs:
            print(f"{Colors.YELLOW}❓{Colors.END} No Lambda functions found in workflow")
            return
        
        for func in lambda_funcs:
            logs = self.lambda_tracer.get_lambda_logs(func, minutes_back=2)
            if logs:
                latest = logs[-1]
                log_time = datetime.fromtimestamp(latest['timestamp'] / 1000)
                status_icon = f"{Colors.GREEN}✅{Colors.END}" if 'SUCCESS' in latest['message'] else f"{Colors.BLUE}📝{Colors.END}"
                
                print(f"{status_icon} {func}")
                print(f"   ⏰ Latest: {log_time.strftime('%H:%M:%S')}")
                print(f"   📝 Message: {latest['message'][:60]}...")
            else:
                print(f"{Colors.YELLOW}❓{Colors.END} {func} - No recent logs")
