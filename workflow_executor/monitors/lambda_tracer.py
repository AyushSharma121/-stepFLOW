"""Lambda function monitoring and tracing utilities."""

import boto3
from datetime import datetime, timedelta, timezone
from typing import Tuple, List, Dict, Any

from ..config import REGION_NAME


class SimpleLambdaTracer:
    """Monitor Lambda function execution and logs."""
    
    def __init__(self):
        self.logs_client = boto3.client('logs', region_name=REGION_NAME)
        self.lambda_status = {}
        self.blink_state = False
    
    def get_lambda_logs(self, function_name: str, minutes_back: int = 1) -> List[Dict[str, Any]]:
        """Get recent Lambda logs."""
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
        except Exception:
            return []
    
    def check_lambda_activity(self, function_name: str) -> Tuple[str, str]:
        """Check if Lambda is active."""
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
