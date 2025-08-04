#!/usr/bin/env python3
import json
import os
import sys
import traceback
from typing import Dict, Any

from .config import STATE_MACHINE_NAME, ROLE_ARN, JSON_FILE
from .generators.workflow_generator import DynamicWorkflowGenerator
from .executors.stepfunction_executor import StepFunctionExecutor
from .utils.colors import Colors
from .utils.helpers import create_input_data, print_results, print_history


def execute_dynamic_workflow(nodes_json_file: str) -> bool:
    """Execute workflow from WorkflowBuilder node JSON."""
    try:
        # Step 1: Load nodes JSON
        print(f"[DEBUG] Loading WorkflowBuilder JSON: {nodes_json_file}")
        with open(nodes_json_file, 'r') as f:
            nodes_data = json.load(f)
        
        print(f"[DEBUG] Loaded {len(nodes_data.get('nodes', []))} nodes")
        
        # Step 2: Generate Step Function definition
        generator = DynamicWorkflowGenerator()
        workflow_definition = generator.generate_workflow_from_nodes(nodes_data)
        
        # Step 3: Save generated workflow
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
        traceback.print_exc()
        return False


def main():
    """Main entry point."""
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


# Command executor
# python -m workflow_executor.main ayush2.json