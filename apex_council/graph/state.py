from typing import TypedDict, List, Dict, Annotated, Optional
import operator

class CouncilState(TypedDict):
    problem: str
    client_context: str
    client_id: Optional[str]
    initial_analyses: Dict[str, str]
    debate_history: Annotated[List[str], operator.add]
    critiques: Dict[str, str]
    revised_positions: Dict[str, str]
    votes: Dict[str, Dict]
    consensus_reached: bool
    consensus_score: float
    final_synthesis: str
    confidence: float
    human_feedback: Optional[str]
    awaiting_human: bool
    human_approved: bool
    current_round: int
    max_rounds: int
    phase: str
