"""Color utilities for terminal output."""

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    WHITE = '\033[97m'
    BOLD = '\033[1m'
    END = '\033[0m'


# Status indicators with colored dots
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


# Node type indicators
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
