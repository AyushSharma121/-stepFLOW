"""Configuration settings for the workflow executor."""

# AWS Configuration
REGION_NAME = 'ap-south-1'
STATE_MACHINE_NAME = "assessment-workflow"
ROLE_ARN = "arn:aws:iam::590183714585:role/StepFunctionExecutionRole"

# Execution Settings
MAX_WAIT_TIME = 600
POLL_INTERVAL = 2
JSON_FILE = "ayush2.json"

# Lambda Function Mappings
NODE_LAMBDA_FUNCTIONS = {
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
