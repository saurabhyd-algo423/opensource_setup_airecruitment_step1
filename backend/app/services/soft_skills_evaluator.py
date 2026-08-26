"""Soft skills evaluation service using Azure OpenAI"""
import json
import logging
from typing import List, Dict, Any, Optional
from openai import AzureOpenAI
from config import (
    AZURE_OPENAI_CHAT_ENDPOINT,
    AZURE_OPENAI_CHAT_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AZURE_OPENAI_CHAT_API_VERSION,
    TEMPERATURE,
    MAX_TOKENS
)

logger = logging.getLogger(__name__)

# Fixed soft skills to evaluate
SOFT_SKILLS = [
    "Communication",
    "Problem Solving",
    "Leadership",
    "Team Collaboration",
    "Adaptability"
]


class SoftSkillsEvaluator:
    """Evaluates soft skills from interview transcript"""
    
    def __init__(self):
        self.client = AzureOpenAI(
            api_key=AZURE_OPENAI_CHAT_KEY,
            api_version=AZURE_OPENAI_CHAT_API_VERSION,
            azure_endpoint=AZURE_OPENAI_CHAT_ENDPOINT
        )
        self.deployment = AZURE_OPENAI_CHAT_DEPLOYMENT
    
    async def evaluate(self, interview_transcript: str, audio_bytes: Optional[bytes] = None,
                       candidate_name: str = "Candidate") -> List[Dict[str, Any]]:
        """
        Evaluate soft skills from interview transcript
        
        Args:
            interview_transcript: Text transcript of the interview
            audio_bytes: Optional audio bytes for additional analysis
            candidate_name: Name of the candidate
        """
        # Audio analysis placeholder - can be enhanced later
        audio_analysis = self._analyze_audio_if_needed(audio_bytes)
        
        prompt = self._build_prompt(interview_transcript, audio_analysis, candidate_name)
        
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": "You are an expert in evaluating soft skills and communication. Return strictly valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            result = self._parse_response(content)
            
            logger.info(f"Soft skills evaluation completed for {candidate_name}")
            return result
            
        except Exception as e:
            logger.error(f"Error in soft skills evaluation: {str(e)}")
            return [{"name": skill, "score": 50} for skill in SOFT_SKILLS]
    
    def _analyze_audio_if_needed(self, audio_bytes: Optional[bytes]) -> Dict[str, Any]:
        """Analyze audio if provided (placeholder for future enhancement)"""
        if audio_bytes:
            # TODO: Integrate Azure Speech Services for prosody analysis
            return {"has_audio": True, "analysis": "Audio analysis not yet implemented"}
        return {"has_audio": False}
    
    def _build_prompt(self, interview_transcript: str, audio_analysis: Dict, candidate_name: str) -> str:
        """Build evaluation prompt"""
        audio_context = ""
        if audio_analysis.get("has_audio"):
            audio_context = "\nAudio analysis available for additional context."
        
        return f"""You are an expert in evaluating soft skills and communication. Evaluate candidate {candidate_name}.

INTERVIEW TRANSCRIPT:
{interview_transcript[:3000]}
{audio_context}

Evaluate the candidate on these exact 5 soft skills (score 0-100):
1. Communication (clarity, articulation, listening)
2. Problem Solving (approach, creativity, analytical thinking)
3. Leadership (initiative, influence, decision-making)
4. Team Collaboration (teamwork, cooperation, openness)
5. Adaptability (flexibility, learning ability, handling ambiguity)

Return ONLY valid JSON with this format:
{{
    "skills": [
        {{"name": "Communication", "score": 85}},
        {{"name": "Problem Solving", "score": 78}},
        {{"name": "Leadership", "score": 72}},
        {{"name": "Team Collaboration", "score": 80}},
        {{"name": "Adaptability", "score": 75}}
    ]
}}

Scores must be based on evidence from the interview transcript. Be specific and justify scores with examples from the interview."""
    
    def _parse_response(self, content: str) -> List[Dict[str, Any]]:
        """Parse JSON response"""
        try:
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            content = content.strip()
            
            data = json.loads(content)
            return data.get("skills", [])
        except Exception as e:
            logger.error(f"Error parsing soft skills evaluation response: {str(e)}")
            return [{"name": skill, "score": 50} for skill in SOFT_SKILLS]
