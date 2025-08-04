"""Generate AWS Step Function definitions from WorkflowBuilder nodes."""

import json
from datetime import datetime
from typing import Dict, Any, Optional, List

from ..config import NODE_LAMBDA_FUNCTIONS
from ..models.workflow_models import WorkflowDefinition, WorkflowNode


class DynamicWorkflowGenerator:
    """Generate AWS Step Function definition from ANY WorkflowBuilder node."""
    
    def __init__(self):
        self.node_lambda_functions = NODE_LAMBDA_FUNCTIONS
    
    def generate_workflow_from_nodes(self, nodes_json: Dict[str, Any]) -> Dict[str, Any]:
        """Convert WorkflowBuilder JSON to AWS Step Function definition."""
        print(f"[DEBUG] Generating workflow from {len(nodes_json.get('nodes', []))} nodes")
        
        workflow_def = WorkflowDefinition.from_dict(nodes_json)
        
        if not workflow_def.nodes:
            raise ValueError("No nodes found in the workflow")
        
        # Build connection map
        connection_map = {conn.source: conn.target for conn in workflow_def.connections}
        print(f"[DEBUG] Found {len(workflow_def.connections)} connections")
        
        # Find start node (Trigger)
        start_node = self._find_start_node(workflow_def.nodes)
        if not start_node:
            raise ValueError("No Trigger node found")
        
        # Generate states for ALL nodes
        states = {}
        for node in workflow_def.nodes:
            state_name = self._get_state_name(node)
            state_def = self._create_node_state(node, connection_map, workflow_def.nodes)
            states[state_name] = state_def
            print(f"[DEBUG] Created state: {state_name} (Type: {node.type})")
        
        # Add error handling state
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

    def _find_start_node(self, nodes: List[WorkflowNode]) -> Optional[WorkflowNode]:
        """Find Trigger node or first node."""
        for node in nodes:
            if node.type in ['Trigger', 'trigger']:
                return node
        
        # Fallback to node with 'start' in ID
        for node in nodes:
            if 'start' in node.id.lower():
                return node
                
        return nodes[0] if nodes else None
    
    def _get_state_name(self, node: WorkflowNode) -> str:
        """Generate clean state name."""
        label = node.data.get('label', '')
        name = node.type or label or node.id
        clean_name = name.replace(' ', '').replace('-', '_')
        return clean_name or 'UnknownState'
    
    def _find_node_by_id(self, node_id: str, nodes: List[WorkflowNode]) -> Optional[WorkflowNode]:
        """Find node by ID."""
        for node in nodes:
            if node.id == node_id:
                return node
        return None
    
    def _get_next_state(self, node: WorkflowNode, connection_map: Dict[str, str], nodes: List[WorkflowNode]) -> Optional[str]:
        """Get next state from connections."""
        if node.id in connection_map:
            target_id = connection_map[node.id]
            target_node = self._find_node_by_id(target_id, nodes)
            if target_node:
                return self._get_state_name(target_node)
        return None
    
    def _create_node_state(self, node: WorkflowNode, connection_map: Dict[str, str], nodes: List[WorkflowNode]) -> Dict[str, Any]:
        """Create state based on WorkflowBuilder node type."""
        description = node.data.get('description', f'{node.type} node')
        next_state = self._get_next_state(node, connection_map, nodes)
        
        # Check if this node type needs Lambda function
        function_name = self.node_lambda_functions.get(node.type)
        
        if function_name:
            return self._create_lambda_task_state(node, next_state, description, function_name)
        else:
            return self._create_pass_state(node, next_state, description)
    
    def _create_lambda_task_state(self, node: WorkflowNode, next_state: Optional[str], description: str, function_name: str) -> Dict[str, Any]:
        """Create Lambda task state with proper data flow."""
        state = {
            "Type": "Task",
            "Comment": description,
            "Resource": "arn:aws:states:::lambda:invoke",
            "Parameters": {
                "FunctionName": function_name,
                "Payload": {
                    "requestId.$": "$.requestId",
                    "timestamp.$": "$.timestamp",
                    "candidateId.$": "$.candidateId", 
                    "assessmentType.$": "$.assessmentType",
                    "metadata.$": "$.metadata",
                    "nodeType": node.type,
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
    
    def _create_pass_state(self, node: WorkflowNode, next_state: Optional[str], description: str) -> Dict[str, Any]:
        """Create Pass state that preserves input data."""
        if node.type in ['Trigger', 'trigger']:
            state = {
                "Type": "Pass",
                "Comment": description,
                "Parameters": {
                    "requestId.$": "$.requestId",
                    "timestamp.$": "$.timestamp", 
                    "candidateId.$": "$.candidateId",
                    "assessmentType.$": "$.assessmentType",
                    "metadata.$": "$.metadata",
                    "triggerInfo": {
                        "nodeType": node.type,
                        "status": "started",
                        "triggeredAt.$": "$$.State.EnteredTime"
                    }
                }
            }
        else:
            state = {
                "Type": "Pass",
                "Comment": description,
                "Parameters": {
                    "requestId.$": "$.requestId",
                    "timestamp.$": "$.timestamp",
                    "candidateId.$": "$.candidateId", 
                    "assessmentType.$": "$.assessmentType",
                    "metadata.$": "$.metadata",
                    f"{node.type.replace(' ', '_').lower()}_info": {
                        "nodeType": node.type,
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
