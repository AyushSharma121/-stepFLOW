"""Data models for workflow components."""

from dataclasses import dataclass
from typing import Dict, Any, Optional, List


@dataclass
class WorkflowNode:
    """Represents a single workflow node."""
    id: str
    type: str
    data: Dict[str, Any]
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowNode':
        return cls(
            id=data.get('id', ''),
            type=data.get('type', ''),
            data=data.get('data', {})
        )


@dataclass
class WorkflowConnection:
    """Represents a connection between nodes."""
    source: str
    target: str
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowConnection':
        return cls(
            source=data.get('source', ''),
            target=data.get('target', '')
        )


@dataclass
class WorkflowDefinition:
    """Represents the complete workflow definition."""
    nodes: List[WorkflowNode]
    connections: List[WorkflowConnection]
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowDefinition':
        nodes = [WorkflowNode.from_dict(node) for node in data.get('nodes', [])]
        connections = [WorkflowConnection.from_dict(conn) for conn in data.get('connections', [])]
        return cls(nodes=nodes, connections=connections)
